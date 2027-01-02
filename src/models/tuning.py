"""Validation-only search, independent calibration, one-shot test, and M1 freeze gate."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import platform
import time
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from scipy.optimize import minimize_scalar
from scipy.special import expit
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.preprocessing import StandardScaler
from torch import nn

from src.config import MLRUNS_DIR, ROOT, SEED
from src.data import load_ember
from src.data.preprocessing import (
    code_revision,
    sha256_file,
    verify_manifest_artifacts,
    write_json_atomic,
)
from src.evaluation.binary import binary_metrics, threshold_at_tpr
from src.models.frozen import BUNDLE_FILES, PREPROCESSING, make_model, transform
from src.models.sampling import index_hash, sample_indices, validation_partitions
from src.utils.provenance import package_version, resolve_device
from src.utils.seed import set_seed

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Trial:
    architecture: str = "mlp"
    hidden: tuple[int, ...] = (256, 128)
    dropout: float = 0.2
    learning_rate: float = 0.001
    batch_size: int = 256
    epochs: int = 10
    optimizer: str = "adam"
    weight_decay: float = 0.0
    lr_scheduler: str = "none"
    grad_clip: float | None = None

    def validate(self):
        if (
            self.optimizer not in {"adam", "adamw"}
            or not np.isfinite(self.weight_decay)
            or not 0 <= self.weight_decay <= 1
        ):
            raise ValueError("Invalid optimizer/weight decay")
        if self.lr_scheduler not in {"none", "cosine"}:
            raise ValueError("Invalid learning rate scheduler")
        if self.grad_clip is not None and (not np.isfinite(self.grad_clip) or self.grad_clip <= 0):
            raise ValueError("Invalid gradient clip")
        if self.architecture not in {"mlp", "cnn"}:
            raise ValueError("Unknown architecture")
        if not self.hidden or min(self.hidden) < 1 or max(self.hidden) > 2048:
            raise ValueError("Invalid hidden widths")
        if not 0 <= self.dropout < 1 or not 0 < self.learning_rate <= 1:
            raise ValueError("Invalid learning rate/dropout")
        if self.batch_size < 2 or self.epochs < 1:
            raise ValueError("Invalid training counts")


def default_trials(epochs=10):
    """Small predeclared CPU search; vary each requested hyperparameter and try CNN."""
    base = Trial(epochs=epochs)
    return (
        base,
        replace(base, learning_rate=0.0003),
        replace(base, hidden=(512, 256, 128)),
        replace(base, dropout=0.4),
        replace(base, batch_size=512),
        replace(base, architecture="cnn"),
    )


def fit_temperature(logits, y):
    logits = np.asarray(logits, dtype=np.float64)

    def loss(log_temperature):
        z = logits / np.exp(log_temperature)
        return float(np.mean(np.logaddexp(0, z) - y * z))

    result = minimize_scalar(loss, bounds=(-5, 5), method="bounded")
    if not result.success or not np.isfinite(result.fun):
        raise ValueError("Calibration failed")
    # Identity is a valid candidate: never worsen the calibration partition's NLL.
    return float(np.exp(result.x)) if result.fun < loss(0) else 1.0


def probability_metrics(y, logits, temperature):
    scores = expit(np.asarray(logits, dtype=np.float64) / temperature)
    return {
        **binary_metrics(y, scores, 0.5),
        "brier_score": float(brier_score_loss(y, scores)),
        "log_loss": float(log_loss(y, scores, labels=[0, 1])),
    }


def _iter_minibatches(
    X,
    y,
    indices,
    mean,
    scale,
    batch_size: int,
    generator: torch.Generator,
    *,
    drop_last: bool = False,
    pin_memory: bool = False,
):
    order = torch.randperm(len(indices), generator=generator).numpy()
    limit = len(order) - (len(order) % batch_size if drop_last else 0)
    for start in range(0, limit, batch_size):
        batch_indices = indices[order[start : start + batch_size]]
        batch = torch.from_numpy(transform(X[batch_indices], mean, scale))
        labels = torch.from_numpy(np.asarray(y[batch_indices], dtype=np.float32))
        if pin_memory:
            batch = batch.pin_memory()
            labels = labels.pin_memory()
        yield batch, labels


def logits_for(model, X, indices, mean, scale):
    model.eval()
    device = next(model.parameters()).device
    values = []
    with torch.inference_mode():
        for start in range(0, len(indices), 512):
            batch = transform(X[indices[start : start + 512]], mean, scale)
            values.append(model(torch.from_numpy(batch).to(device)).cpu().numpy())
    result = np.concatenate(values)
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite logits")
    return result


def preload_scaled(X, y, indices, mean, scale, *, preload: str = "none"):
    """Optionally scale ``X[indices]`` once into CPU RAM or CUDA float32 tensors."""
    if preload not in {"none", "ram", "cuda"}:
        raise ValueError("preload must be none, ram, or cuda")
    if preload == "none":
        return None
    if preload == "cuda":
        resolve_device("cuda")
    target = torch.device("cuda" if preload == "cuda" else "cpu")
    scaled = np.empty((len(indices), X.shape[1]), dtype=np.float32)
    for start in range(0, len(indices), 1024):
        stop = min(start + 1024, len(indices))
        scaled[start:stop] = transform(X[indices[start:stop]], mean, scale)
    labels = np.asarray(y[indices], dtype=np.float32)
    return torch.from_numpy(scaled).to(target), torch.from_numpy(labels).to(target)


def _iter_preloaded_minibatches(
    X_tensor: torch.Tensor,
    y_tensor: torch.Tensor,
    batch_size: int,
    generator: torch.Generator,
    *,
    drop_last: bool = False,
):
    order = torch.randperm(len(X_tensor), generator=generator).to(X_tensor.device)
    limit = len(order) - (len(order) % batch_size if drop_last else 0)
    for start in range(0, limit, batch_size):
        idx = order[start : start + batch_size]
        yield X_tensor[idx], y_tensor[idx]


def _logits_for_tensor(model, X_tensor: torch.Tensor):
    model.eval()
    device = next(model.parameters()).device
    values = []
    with torch.inference_mode():
        for start in range(0, len(X_tensor), 1024):
            batch = X_tensor[start : start + 1024].to(device)
            values.append(model(batch).cpu().numpy())
    result = np.concatenate(values)
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite logits")
    return result


def _fit(
    X,
    y,
    train_indices,
    val_X,
    val_y,
    selection,
    mean,
    scale,
    trial,
    seed,
    threads=1,
    device="cpu",
    *,
    preloaded_train=None,
    preloaded_selection=None,
):
    set_seed(seed)
    # set_seed establishes a conservative one-thread default; honor the
    # explicit CPU budget recorded by this experiment after seeding.
    torch.set_num_threads(threads)
    model = make_model(asdict(trial), X.shape[1]).to(device)
    optimizer_class = torch.optim.AdamW if trial.optimizer == "adamw" else torch.optim.Adam
    optimizer = optimizer_class(
        model.parameters(), lr=trial.learning_rate, weight_decay=trial.weight_decay
    )
    scheduler = (
        torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=trial.epochs)
        if trial.lr_scheduler == "cosine"
        else None
    )
    generator = torch.Generator().manual_seed(seed)
    drop_last = len(train_indices) % trial.batch_size == 1
    pin_memory = device == "cuda" and preloaded_train is None
    best_loss, best_state, best_epoch = float("inf"), None, None
    history = []
    for epoch in range(trial.epochs):
        model.train()
        total, count = 0.0, 0
        batches = (
            _iter_preloaded_minibatches(
                preloaded_train[0],
                preloaded_train[1],
                trial.batch_size,
                generator,
                drop_last=drop_last,
            )
            if preloaded_train is not None
            else _iter_minibatches(
                X,
                y,
                train_indices,
                mean,
                scale,
                trial.batch_size,
                generator,
                drop_last=drop_last,
                pin_memory=pin_memory,
            )
        )
        for batch, labels in batches:
            batch, labels = batch.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = nn.functional.binary_cross_entropy_with_logits(model(batch), labels)
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite training loss")
            loss.backward()
            if trial.grad_clip is not None:
                nn.utils.clip_grad_norm_(model.parameters(), trial.grad_clip)
            optimizer.step()
            total += loss.item() * len(labels)
            count += len(labels)
        if scheduler is not None:
            scheduler.step()
        logits = (
            _logits_for_tensor(model, preloaded_selection[0])
            if preloaded_selection is not None
            else logits_for(model, val_X, selection, mean, scale)
        )
        val_loss = float(np.mean(np.logaddexp(0, logits) - val_y[selection] * logits))
        val_acc = float(np.mean((logits >= 0) == val_y[selection]))
        history.append(
            {
                "epoch": epoch + 1,
                "train_loss": total / count,
                "selection_nll": val_loss,
                "selection_accuracy": val_acc,
            }
        )
        logger.info("%s epoch %s selection NLL %.5f", trial.architecture, epoch + 1, val_loss)
        if val_loss < best_loss:
            best_loss, best_state, best_epoch = (
                val_loss,
                copy.deepcopy(model.state_dict()),
                epoch + 1,
            )
    if best_state is None:
        raise ValueError("No finite checkpoint")
    model.load_state_dict(best_state)
    return model, history, best_epoch, best_loss


def tune_baseline(
    data_root: Path,
    output_dir: Path,
    *,
    trials: tuple[Trial, ...] | None = None,
    max_train: int | None = None,
    max_val: int | None = None,
    seed: int = SEED,
    threads: int = 2,
    log_mlflow: bool = True,
    tracking_uri: str | None = None,
    device: str = "cpu",
    allow_test: bool = True,
    preload: str = "none",
) -> dict:
    """Write a new immutable experiment directory. Test is never used for model choice.

    Subset experiments never open test or receive baseline_v1. Full runs below
    93% on validation also stop before test. Setting ``allow_test=False`` keeps
    qualifying candidates locked at ``qualified_validation_pending_test`` so
    multiple model families can be compared on validation before a single-shot
    official test evaluation. Setting ``preload`` to ``"ram"`` or ``"cuda"``
    scales train/selection arrays once for high-RAM or GPU hosts. A final test
    miss blocks M1; do not retune on that test result. No existing experiment
    can be overwritten.
    """
    run_started = time.perf_counter()
    trials = default_trials() if trials is None else trials
    resolve_device(device)
    if preload not in {"none", "ram", "cuda"}:
        raise ValueError("preload must be none, ram, or cuda")
    if preload == "cuda" and device != "cuda":
        raise ValueError("preload='cuda' requires device='cuda'")
    if device == "cuda":
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
    if not trials or threads < 1:
        raise ValueError("Trials and positive thread count required")
    for trial in trials:
        trial.validate()
    for limit in (max_train, max_val):
        if limit is not None and limit < 16:
            raise ValueError("Sample limits must be >=16")
    data_root, output_dir = Path(data_root), Path(output_dir)
    manifest_path = data_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["dataset"] != "ember2018":
        raise ValueError("Sprint 4 uses primary EMBER domain only")
    required = ["train_X", "train_y", "val_X", "val_y", "feature_names", "label_mapping"]
    artifacts = manifest["artifacts"]
    if any(key not in artifacts for key in required):
        raise ValueError("Missing training artifacts")
    for key in required:
        suffix = ".json" if key in {"feature_names", "label_mapping"} else ".npy"
        if artifacts[key]["file"] != key + suffix:
            raise ValueError("Incompatible artifact filename")
    failures = verify_manifest_artifacts(
        {"artifacts": {key: artifacts[key] for key in required}}, data_root, require_hashes=True
    )
    if failures:
        raise ValueError("Training artifact verification failed: " + "; ".join(failures))
    train, val = (load_ember(split, root=data_root, mmap_mode="r") for split in ("train", "val"))
    if len(train.feature_names) != 2381 or train.feature_names != val.feature_names:
        raise ValueError("Expected matching EMBER v2 schemas")
    for split in (train, val):
        if set(np.unique(split.y)) != {0, 1}:
            raise ValueError("Both binary classes required")

    # Select indices without materializing the multi-gigabyte train matrix.
    train_indices = sample_indices(train.y, max_train, seed)
    val_indices = sample_indices(val.y, max_val, seed)
    selection, calibration, operating = validation_partitions(val.y[val_indices], seed)
    selection, calibration, operating = (
        val_indices[p] for p in (selection, calibration, operating)
    )
    subset = bool(
        manifest.get("subset") or len(train_indices) < len(train) or len(val_indices) < len(val)
    )
    scaler = StandardScaler()
    range_max = 0.0
    for start in range(0, len(train_indices), 512):
        raw = np.asarray(train.X[train_indices[start : start + 512]], dtype=np.float64)
        if not np.isfinite(raw).all():
            raise ValueError("Nonfinite training data")
        range_max = max(range_max, float(np.abs(raw).max()))
        scaler.partial_fit(np.sign(raw) * np.log1p(np.abs(raw)))
    output_dir.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(threads)
    preloaded_train = preload_scaled(
        train.X, train.y, train_indices, scaler.mean_, scaler.scale_, preload=preload
    )
    preloaded_selection = preload_scaled(
        val.X, val.y, selection, scaler.mean_, scaler.scale_, preload=preload
    )
    records, best_model, best_loss, selected = [], None, float("inf"), None
    selected_epoch, selected_trial = None, None
    for trial_index, trial in enumerate(trials):
        started = time.perf_counter()
        model, history, epoch, loss = _fit(
            train.X,
            train.y,
            train_indices,
            val.X,
            val.y,
            selection,
            scaler.mean_,
            scaler.scale_,
            trial,
            seed,
            threads,
            device,
            preloaded_train=preloaded_train,
            preloaded_selection=preloaded_selection,
        )
        logits = (
            _logits_for_tensor(model, preloaded_selection[0])
            if preloaded_selection is not None
            else logits_for(model, val.X, selection, scaler.mean_, scaler.scale_)
        )
        records.append(
            {
                "config": asdict(trial),
                "history": history,
                "best_epoch": epoch,
                "selection_metrics": probability_metrics(val.y[selection], logits, 1),
                "training_seconds": time.perf_counter() - started,
            }
        )
        if loss < best_loss:
            best_model, best_loss, selected = model, loss, asdict(trial)
            selected_epoch, selected_trial = epoch, trial_index
    # Final calibration and official evaluation use CPU, matching deployment.
    best_model.cpu()
    calibration_logits = logits_for(best_model, val.X, calibration, scaler.mean_, scaler.scale_)
    temperature = fit_temperature(calibration_logits, val.y[calibration])
    operating_logits = logits_for(best_model, val.X, operating, scaler.mean_, scaler.scale_)
    operating_scores = expit(operating_logits.astype(np.float64) / temperature)
    threshold = threshold_at_tpr(val.y[operating], operating_scores)
    val_metrics = probability_metrics(val.y[operating], operating_logits, temperature)
    status = "blocked_subset" if subset else "blocked_validation_accuracy"
    test_metrics, test_operating = None, None
    test_evaluated = False
    # Lock the model choice before opening test, with no test-driven retries in this directory.
    torch.save(best_model.state_dict(), output_dir / "weights.pt")
    np.savez(output_dir / "scaler.npz", mean=scaler.mean_, scale=scaler.scale_)
    (output_dir / "features.json").write_bytes((data_root / "feature_names.json").read_bytes())
    bundle_artifacts = {
        key: {
            "file": filename,
            "size_bytes": (output_dir / filename).stat().st_size,
            "sha256": sha256_file(output_dir / filename),
        }
        for key, filename in BUNDLE_FILES.items()
    }
    preprocessing_sha = hashlib.sha256(
        (PREPROCESSING + bundle_artifacts["scaler"]["sha256"]).encode()
    ).hexdigest()
    report = {
        "schema_version": 1,
        "dataset": "ember2018",
        "feature_count": 2381,
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "seed": seed,
        "threads": threads,
        "training_device": device,
        "training_device_name": torch.cuda.get_device_name(0) if device == "cuda" else "CPU",
        "evaluation_device": "cpu",
        "python_version": platform.python_version(),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "numpy_version": np.__version__,
        "sklearn_version": package_version("scikit-learn"),
        "source_code_sha256": {
            filename: sha256_file(ROOT / filename)
            for filename in (
                "src/models/tuning.py",
                "src/models/sampling.py",
                "src/models/frozen.py",
                "src/models/tabular.py",
                "src/evaluation/binary.py",
                "src/utils/provenance.py",
                "src/utils/seed.py",
            )
        },
        "manifest_sha256": sha256_file(manifest_path),
        "feature_schema_sha256": sha256_file(data_root / "feature_names.json"),
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "train_raw_max_abs": range_max,
        "subset": subset,
        "train_rows": len(train_indices),
        "val_rows": len(val_indices),
        "partitions": {
            name: {"rows": len(indices), "indices_sha256": index_hash(indices)}
            for name, indices in (
                ("train", train_indices),
                ("selection", selection),
                ("calibration", calibration),
                ("operating", operating),
            )
        },
        "selection_rule": "minimum selection NLL; first trial wins ties",
        "trials": records,
        "selected_config": selected,
        "selected_epoch": selected_epoch,
        "selected_trial": selected_trial,
        "temperature": temperature,
        "calibration": {
            "before": probability_metrics(val.y[calibration], calibration_logits, 1),
            "after": probability_metrics(val.y[calibration], calibration_logits, temperature),
        },
        "validation_metrics": val_metrics,
        "operating_threshold": threshold,
        "target_tpr": 0.95,
        "validation_operating_point": binary_metrics(val.y[operating], operating_scores, threshold),
        "artifacts": bundle_artifacts,
        "mlflow_run_id": None,
        "status": status,
        "model_version": "sprint4_candidate",
        "test_evaluated": False,
    }
    write_json_atomic(output_dir / "selection.json", report)
    if not subset and val_metrics["accuracy"] >= 0.93 and not allow_test:
        status = "qualified_validation_pending_test"
    elif not subset and val_metrics["accuracy"] >= 0.93:
        test_required = ["test_X", "test_y"]
        if any(key not in artifacts for key in test_required) or verify_manifest_artifacts(
            {"artifacts": {key: artifacts[key] for key in test_required}},
            data_root,
            require_hashes=True,
        ):
            raise ValueError("Test artifact verification failed; selection remains locked")
        if any(artifacts[key]["file"] != key + ".npy" for key in test_required):
            raise ValueError("Incompatible test artifact filename")
        test = load_ember("test", root=data_root, mmap_mode="r")
        if test.feature_names != train.feature_names or set(np.unique(test.y)) != {0, 1}:
            raise ValueError("Invalid test schema/classes")
        started = time.perf_counter()
        test_logits = logits_for(
            best_model, test.X, np.arange(len(test)), scaler.mean_, scaler.scale_
        )
        report["test_inference_ms_per_row"] = (time.perf_counter() - started) * 1000 / len(test)
        test_metrics = probability_metrics(test.y, test_logits, temperature)
        test_operating = binary_metrics(
            test.y, expit(test_logits.astype(np.float64) / temperature), threshold
        )
        test_evaluated = True
        status = "frozen" if test_metrics["accuracy"] >= 0.93 else "blocked_test_accuracy"
    report.update(
        status=status,
        test_evaluated=test_evaluated,
        test_metrics=test_metrics,
        test_operating_point=test_operating,
        model_version="baseline_v1" if status == "frozen" else "sprint4_candidate",
        wall_time_seconds=float(time.perf_counter() - run_started),
    )
    # Preserve final measured evidence even if the tracking store is unavailable.
    write_json_atomic(output_dir / "bundle.json", report)
    if log_mlflow:
        import mlflow

        os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
        mlflow.set_tracking_uri(tracking_uri or MLRUNS_DIR.as_uri())
        mlflow.set_experiment("sprint4-baseline")
        with mlflow.start_run(run_name=output_dir.name) as run:
            report["mlflow_run_id"] = run.info.run_id
            mlflow.log_params(
                {
                    "seed": seed,
                    "manifest_sha256": report["manifest_sha256"],
                    "selected_config": json.dumps(selected),
                    "subset": subset,
                }
            )
            mlflow.log_metrics(
                {"validation_accuracy": val_metrics["accuracy"], "temperature": temperature}
            )
            mlflow.log_dict(report, "result.json")
    write_json_atomic(output_dir / "bundle.json", report)
    return report

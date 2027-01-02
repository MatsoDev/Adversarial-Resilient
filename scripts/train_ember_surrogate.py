"""Train a converged EMBER2018 transfer surrogate bundle without opening test.

Reuses the target bundle's exact signed-log1p scaler, seed, and train/val
partitions so ``src/attacks/transfer.py`` accepts the surrogate as a distinct
source model. Checkpoints the best validation-NLL weights to ``--output-dir``
and never evaluates or freezes against the official 200,000-row test split.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import logging
import os
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import torch
from scipy.special import expit
from src.config import EMBER_PROCESSED_DIR, MLRUNS_DIR, ROOT
from src.data.loader import load_ember
from src.data.preprocessing import (
    code_revision,
    sha256_file,
    verify_manifest_artifacts,
    write_json_atomic,
)
from src.evaluation.binary import binary_metrics, threshold_at_tpr
from src.models.frozen import BUNDLE_FILES, PREPROCESSING, FrozenBaseline, make_model
from src.models.sampling import index_hash, validation_partitions
from src.models.tuning import (
    _iter_minibatches,
    _iter_preloaded_minibatches,
    _logits_for_tensor,
    fit_temperature,
    logits_for,
    preload_scaled,
    probability_metrics,
)
from src.utils.provenance import resolve_device, runtime_provenance
from src.utils.seed import set_seed
from torch import nn

logger = logging.getLogger(__name__)


def _parse_hidden(raw: str) -> list[int]:
    values = [int(item.strip()) for item in raw.split(",") if item.strip()]
    if not values or min(values) < 1 or max(values) > 2048:
        raise ValueError("Hidden widths must be positive integers <= 2048")
    return values


def train_surrogate(
    data_dir: Path,
    target_bundle: Path,
    output_dir: Path,
    *,
    architecture: str = "cnn",
    hidden: tuple[int, ...] = (256, 128),
    dropout: float = 0.2,
    epochs: int = 20,
    batch_size: int = 512,
    learning_rate: float = 0.001,
    optimizer_name: str = "adamw",
    weight_decay: float = 0.0001,
    lr_scheduler: str = "cosine",
    grad_clip: float | None = 1.0,
    patience: int = 5,
    device: str = "cpu",
    preload: str = "none",
    threads: int = 2,
    log_mlflow: bool = True,
    tracking_uri: str | None = None,
) -> dict:
    """Train a distinct multi-epoch surrogate aligned to ``target_bundle``."""
    started = time.perf_counter()
    if architecture not in {"cnn", "mlp"}:
        raise ValueError("Surrogate architecture must be cnn or mlp")
    if optimizer_name not in {"adam", "adamw"}:
        raise ValueError("Optimizer must be adam or adamw")
    if lr_scheduler not in {"none", "cosine"}:
        raise ValueError("Scheduler must be none or cosine")
    if epochs < 1 or batch_size < 2 or patience < 1 or threads < 1:
        raise ValueError("Epoch, batch, patience, and thread counts must be valid positive ints")
    if not 0 <= dropout < 1 or not 0 < learning_rate <= 1 or not 0 <= weight_decay <= 1:
        raise ValueError("Invalid dropout, learning rate, or weight decay")
    if grad_clip is not None and (not np.isfinite(grad_clip) or grad_clip <= 0):
        raise ValueError("grad_clip must be positive and finite")
    resolved_device = resolve_device(device)
    if preload not in {"none", "ram", "cuda"}:
        raise ValueError("preload must be none, ram, or cuda")
    if preload == "cuda" and resolved_device != "cuda":
        raise ValueError("preload='cuda' requires device='cuda'")
    if resolved_device == "cuda":
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False

    data_dir, target_bundle, output_dir = map(Path, (data_dir, target_bundle, output_dir))
    if output_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing surrogate directory: {output_dir}")

    target = FrozenBaseline(target_bundle, require_frozen=False)
    target_record = target.record
    manifest_path = data_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataset") != "ember2018":
        raise ValueError("Expected EMBER2018 manifest")
    if sha256_file(manifest_path) != target_record["manifest_sha256"]:
        raise ValueError("Dataset manifest does not match target bundle")

    required = ["train_X", "train_y", "val_X", "val_y", "feature_names", "label_mapping"]
    artifacts = manifest["artifacts"]
    for key in required:
        suffix = ".json" if key in {"feature_names", "label_mapping"} else ".npy"
        if key not in artifacts or artifacts[key]["file"] != key + suffix:
            raise ValueError(f"Incompatible or missing dataset artifact: {key}")
    failures = verify_manifest_artifacts(
        {"artifacts": {k: artifacts[k] for k in required}}, data_dir, require_hashes=True
    )
    if failures:
        raise ValueError("Training artifact verification failed: " + "; ".join(failures))
    if sha256_file(data_dir / "feature_names.json") != target_record["feature_schema_sha256"]:
        raise ValueError("Feature schema does not match target bundle")

    train, val = (load_ember(split, root=data_dir, mmap_mode="r") for split in ("train", "val"))
    seed = int(target_record["seed"])
    train_indices = np.arange(len(train.y), dtype=np.int64)
    selection, calibration, operating = validation_partitions(val.y, seed)
    expected_partitions = {
        "train": {"rows": len(train_indices), "indices_sha256": index_hash(train_indices)},
        "selection": {"rows": len(selection), "indices_sha256": index_hash(selection)},
        "calibration": {"rows": len(calibration), "indices_sha256": index_hash(calibration)},
        "operating": {"rows": len(operating), "indices_sha256": index_hash(operating)},
    }
    if target_record.get("partitions") != expected_partitions:
        raise ValueError("Target bundle partitions do not match reconstructed full train/val")

    selected_config = {
        "architecture": architecture,
        "hidden": list(hidden),
        "dropout": float(dropout),
        "learning_rate": float(learning_rate),
        "batch_size": int(batch_size),
        "epochs": int(epochs),
        "optimizer": optimizer_name,
        "weight_decay": float(weight_decay),
        "lr_scheduler": lr_scheduler,
        "grad_clip": float(grad_clip) if grad_clip is not None else None,
    }
    # Derive an independent initialization seed from target seed while preserving
    # the target's recorded partition/data seed in bundle metadata.
    init_seed = seed + (1000 if architecture == "cnn" else 2000)
    set_seed(init_seed)
    torch.set_num_threads(threads)
    model = make_model(selected_config, train.X.shape[1]).to(resolved_device)
    optimizer_cls = torch.optim.AdamW if optimizer_name == "adamw" else torch.optim.Adam
    optimizer = optimizer_cls(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    scheduler = (
        torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
        if lr_scheduler == "cosine"
        else None
    )
    generator = torch.Generator().manual_seed(init_seed)
    drop_last = len(train_indices) % batch_size == 1
    preloaded_train = preload_scaled(
        train.X, train.y, train_indices, target.mean, target.scale, preload=preload
    )
    preloaded_selection = preload_scaled(
        val.X, val.y, selection, target.mean, target.scale, preload=preload
    )
    pin_memory = resolved_device == "cuda" and preloaded_train is None

    output_dir.mkdir(parents=True, exist_ok=False)
    best_loss, best_state, best_epoch = float("inf"), None, None
    stale_epochs = 0
    history: list[dict[str, float | int]] = []
    for epoch in range(epochs):
        model.train()
        total_loss, total_count = 0.0, 0
        batches = (
            _iter_preloaded_minibatches(
                preloaded_train[0], preloaded_train[1], batch_size, generator, drop_last=drop_last
            )
            if preloaded_train is not None
            else _iter_minibatches(
                train.X,
                train.y,
                train_indices,
                target.mean,
                target.scale,
                batch_size,
                generator,
                drop_last=drop_last,
                pin_memory=pin_memory,
            )
        )
        for batch, labels_t in batches:
            batch, labels_t = batch.to(resolved_device), labels_t.to(resolved_device)
            optimizer.zero_grad()
            loss = nn.functional.binary_cross_entropy_with_logits(model(batch), labels_t)
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite surrogate training loss")
            loss.backward()
            if grad_clip is not None:
                nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
            optimizer.step()
            total_loss += float(loss.item()) * len(labels_t)
            total_count += len(labels_t)
        if scheduler is not None:
            scheduler.step()
        val_logits = (
            _logits_for_tensor(model, preloaded_selection[0])
            if preloaded_selection is not None
            else logits_for(model, val.X, selection, target.mean, target.scale)
        )
        val_nll = float(
            np.mean(np.logaddexp(0, val_logits) - val_y_sel(val.y, selection) * val_logits)
        )
        val_acc = float(np.mean((val_logits >= 0) == val.y[selection]))
        history.append(
            {
                "epoch": epoch + 1,
                "train_loss": total_loss / total_count,
                "selection_nll": val_nll,
                "selection_accuracy": val_acc,
            }
        )
        logger.info(
            "surrogate %s epoch %d/%d: train_loss=%.5f sel_nll=%.5f sel_acc=%.4f",
            architecture,
            epoch + 1,
            epochs,
            total_loss / total_count,
            val_nll,
            val_acc,
        )
        if val_nll < best_loss:
            best_loss = val_nll
            best_epoch = epoch + 1
            best_state = copy.deepcopy({k: v.cpu() for k, v in model.state_dict().items()})
            torch.save(best_state, output_dir / "weights.pt")
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= patience:
                logger.info("Early stopping after %d epochs without improvement", patience)
                break

    if best_state is None:
        raise ValueError("No finite surrogate checkpoint produced")
    model.cpu()
    model.load_state_dict(best_state)
    torch.save(best_state, output_dir / "weights.pt")
    shutil.copyfile(target_bundle / "scaler.npz", output_dir / "scaler.npz")
    shutil.copyfile(target_bundle / "features.json", output_dir / "features.json")

    calibration_logits = logits_for(model, val.X, calibration, target.mean, target.scale)
    temperature = fit_temperature(calibration_logits, val.y[calibration])
    operating_logits = logits_for(model, val.X, operating, target.mean, target.scale)
    operating_scores = expit(operating_logits.astype(np.float64) / temperature)
    threshold = threshold_at_tpr(val.y[operating], operating_scores)
    val_metrics = probability_metrics(val.y[operating], operating_logits, temperature)

    bundle_artifacts = {
        key: {
            "file": filename,
            "size_bytes": (output_dir / filename).stat().st_size,
            "sha256": sha256_file(output_dir / filename),
        }
        for key, filename in BUNDLE_FILES.items()
    }
    if bundle_artifacts["weights"]["sha256"] == target_record["artifacts"]["weights"]["sha256"]:
        raise ValueError("Surrogate weights must differ from target weights")
    preprocessing_sha = hashlib.sha256(
        (PREPROCESSING + bundle_artifacts["scaler"]["sha256"]).encode()
    ).hexdigest()
    if preprocessing_sha != target_record["preprocessing_sha256"]:
        raise ValueError("Copied scaler failed to preserve target preprocessing SHA-256")

    runtime = runtime_provenance(resolved_device, wall_time_seconds=time.perf_counter() - started)
    report: dict = {
        "schema_version": 1,
        "dataset": "ember2018",
        "feature_count": int(train.X.shape[1]),
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "seed": seed,
        "init_seed": init_seed,
        "threads": threads,
        "surrogate_role": "transfer_source",
        "target_bundle_sha256": sha256_file(target_bundle / "bundle.json"),
        "target_weights_sha256": target_record["artifacts"]["weights"]["sha256"],
        "manifest_sha256": target_record["manifest_sha256"],
        "feature_schema_sha256": target_record["feature_schema_sha256"],
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "subset": bool(manifest.get("subset", False)),
        "train_rows": int(len(train_indices)),
        "val_rows": int(len(val.y)),
        "partitions": expected_partitions,
        "selected_config": selected_config,
        "best_epoch": best_epoch,
        "stopped_epoch": len(history),
        "patience": patience,
        "history": history,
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
        "runtime": runtime,
        "source_code_sha256": {
            filename: sha256_file(ROOT / filename)
            for filename in (
                "scripts/train_ember_surrogate.py",
                "src/models/tabular.py",
                "src/models/tuning.py",
                "src/models/frozen.py",
                "src/models/sampling.py",
                "src/utils/provenance.py",
            )
        },
        "mlflow_run_id": None,
        "status": "blocked_validation_accuracy",
        "model_version": "sprint4_candidate",
        "test_evaluated": False,
        "test_metrics": None,
        "test_operating_point": None,
    }
    write_json_atomic(output_dir / "bundle.json", report)
    if log_mlflow:
        import mlflow

        os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
        mlflow.set_tracking_uri(tracking_uri or MLRUNS_DIR.as_uri())
        mlflow.set_experiment("ember-transfer-surrogate")
        with mlflow.start_run(run_name=output_dir.name) as run:
            report["mlflow_run_id"] = run.info.run_id
            mlflow.log_params(
                {
                    "architecture": architecture,
                    "epochs": epochs,
                    "best_epoch": best_epoch,
                    "seed": seed,
                    "init_seed": init_seed,
                    "manifest_sha256": report["manifest_sha256"],
                }
            )
            mlflow.log_metrics(
                {
                    "validation_accuracy": val_metrics["accuracy"],
                    "validation_roc_auc": val_metrics["roc_auc"],
                    "temperature": temperature,
                }
            )
            mlflow.log_dict(report, "bundle.json")
        write_json_atomic(output_dir / "bundle.json", report)
    return report


def val_y_sel(val_y: np.ndarray, indices: np.ndarray) -> np.ndarray:
    return np.asarray(val_y[indices], dtype=np.float64)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=EMBER_PROCESSED_DIR)
    parser.add_argument("--target-bundle", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--architecture", choices=["cnn", "mlp"], default="cnn")
    parser.add_argument("--hidden", default="256,128")
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=512)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--optimizer", choices=["adam", "adamw"], default="adamw")
    parser.add_argument("--weight-decay", type=float, default=0.0001)
    parser.add_argument("--lr-scheduler", choices=["none", "cosine"], default="cosine")
    parser.add_argument("--grad-clip", type=float, default=1.0)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument(
        "--preload",
        choices=["none", "ram", "cuda"],
        default="none",
        help="Scale train/selection once into CPU RAM or CUDA VRAM for faster multi-epoch runs",
    )
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--tracking-uri")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        report = train_surrogate(
            args.data_dir,
            args.target_bundle,
            args.output_dir,
            architecture=args.architecture,
            hidden=tuple(_parse_hidden(args.hidden)),
            dropout=args.dropout,
            epochs=args.epochs,
            batch_size=args.batch_size,
            learning_rate=args.lr,
            optimizer_name=args.optimizer,
            weight_decay=args.weight_decay,
            lr_scheduler=args.lr_scheduler,
            grad_clip=args.grad_clip if args.grad_clip > 0 else None,
            patience=args.patience,
            device=args.device,
            preload=args.preload,
            threads=args.threads,
            log_mlflow=not args.no_mlflow,
            tracking_uri=args.tracking_uri,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        logging.error("Surrogate training failed: %s", error)
        return 1
    if args.report:
        write_json_atomic(args.report, report)
    logging.info(
        "Saved surrogate (%s, best_epoch=%d, op_val_acc=%.4f) -> %s",
        report["selected_config"]["architecture"],
        report["best_epoch"],
        report["validation_metrics"]["accuracy"],
        args.output_dir,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

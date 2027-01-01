"""Benchmark GBDT models (HistGBDT + optional LightGBM) on EMBER2018 M1 splits.

Uses the exact same signed-log1p standardization, train/val partitions, and
validation-only selection rule as ``scripts/tune_baseline.py``. The official
200,000-row test split is NEVER opened unless ``--allow-test-once`` is passed
explicitly AND the locked validation accuracy meets ``>= 93%``.

Note: GBDT checkpoints are non-differentiable tabular benchmarks; FastAPI
serving and white-box FGSM/PGD/CW-L2 attacks target PyTorch bundles only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
from scipy.special import expit, logit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from src.config import EMBER_PROCESSED_DIR, SEED
from src.data import load_ember
from src.data.preprocessing import (
    code_revision,
    sha256_file,
    verify_manifest_artifacts,
    write_json_atomic,
)
from src.evaluation.binary import binary_metrics, threshold_at_tpr
from src.models.frozen import PREPROCESSING, transform
from src.models.sampling import index_hash, sample_indices, validation_partitions
from src.models.tuning import fit_temperature, probability_metrics
from src.utils.provenance import package_version, runtime_provenance
from src.utils.seed import set_seed

logger = logging.getLogger(__name__)

DEFAULT_HIST_CONFIGS: tuple[dict, ...] = (
    {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 63, "min_samples_leaf": 50},
    {"max_iter": 400, "learning_rate": 0.05, "max_leaf_nodes": 127, "min_samples_leaf": 50},
)
DEFAULT_LGBM_CONFIGS: tuple[dict, ...] = (
    {
        "n_estimators": 1000,
        "learning_rate": 0.05,
        "num_leaves": 128,
        "colsample_bytree": 0.8,
        "subsample": 0.8,
    },
    {
        "n_estimators": 1500,
        "learning_rate": 0.03,
        "num_leaves": 255,
        "colsample_bytree": 0.7,
        "subsample": 0.8,
    },
)


def _materialize_scaled(X, indices: np.ndarray, mean: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Transform memmap rows into a single float32 array in chunks to bound peak RAM."""
    out = np.empty((len(indices), X.shape[1]), dtype=np.float32)
    for start in range(0, len(indices), 1024):
        stop = min(start + 1024, len(indices))
        out[start:stop] = transform(X[indices[start:stop]], mean, scale)
    return out


def _prob_to_logit(probs: np.ndarray) -> np.ndarray:
    clipped = np.clip(np.asarray(probs, dtype=np.float64), 1e-6, 1.0 - 1e-6)
    return logit(clipped)


def _fit_hist_gbdt(X_train, y_train, X_sel, y_sel, config: dict, seed: int):
    model = HistGradientBoostingClassifier(
        random_state=seed,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=20,
        **config,
    )
    model.fit(X_train, y_train)
    sel_logits = _prob_to_logit(model.predict_proba(X_sel)[:, 1])
    sel_nll = float(np.mean(np.logaddexp(0, sel_logits) - y_sel * sel_logits))
    return model, sel_logits, sel_nll


def _fit_lightgbm(X_train, y_train, X_sel, y_sel, config: dict, seed: int, threads: int):
    import lightgbm as lgb

    model = lgb.LGBMClassifier(
        random_state=seed,
        n_jobs=threads,
        verbose=-1,
        **config,
    )
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_sel, y_sel)],
        callbacks=[lgb.early_stopping(stopping_rounds=50, verbose=False)],
    )
    sel_logits = _prob_to_logit(model.predict_proba(X_sel)[:, 1])
    sel_nll = float(np.mean(np.logaddexp(0, sel_logits) - y_sel * sel_logits))
    return model, sel_logits, sel_nll


def benchmark_gbdt(
    data_dir: Path,
    output_dir: Path,
    *,
    models: tuple[str, ...] = ("hist_gbdt", "lightgbm"),
    max_train: int | None = None,
    max_val: int | None = None,
    seed: int = SEED,
    threads: int = 4,
    allow_test_once: bool = False,
    configs_override: dict[str, list[dict]] | None = None,
) -> dict:
    """Train GBDT candidates on shared M1 EMBER partitions with strict test gating."""
    run_started = time.perf_counter()
    allowed = {"hist_gbdt", "lightgbm"}
    if not models or set(models) - allowed or len(set(models)) != len(models):
        raise ValueError("models must be unique subset of {'hist_gbdt', 'lightgbm'}")
    if threads < 1:
        raise ValueError("threads must be positive")
    for limit in (max_train, max_val):
        if limit is not None and limit < 16:
            raise ValueError("Sample limits must be >=16")

    data_dir, output_dir = Path(data_dir), Path(output_dir)
    if output_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing output directory: {output_dir}")
    manifest_path = data_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataset") != "ember2018":
        raise ValueError("Expected EMBER2018 manifest")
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

    set_seed(seed)
    train, val = (load_ember(split, root=data_dir, mmap_mode="r") for split in ("train", "val"))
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
    for start in range(0, len(train_indices), 512):
        raw = np.asarray(train.X[train_indices[start : start + 512]], dtype=np.float64)
        if not np.isfinite(raw).all():
            raise ValueError("Nonfinite training data")
        scaler.partial_fit(np.sign(raw) * np.log1p(np.abs(raw)))

    logger.info(
        "Materializing scaled train/val matrices for GBDT (%d train rows)", len(train_indices)
    )
    X_train = _materialize_scaled(train.X, train_indices, scaler.mean_, scaler.scale_)
    y_train = np.asarray(train.y[train_indices], dtype=np.int64)
    X_sel = _materialize_scaled(val.X, selection, scaler.mean_, scaler.scale_)
    y_sel = np.asarray(val.y[selection], dtype=np.int64)
    X_cal = _materialize_scaled(val.X, calibration, scaler.mean_, scaler.scale_)
    y_cal = np.asarray(val.y[calibration], dtype=np.int64)
    X_op = _materialize_scaled(val.X, operating, scaler.mean_, scaler.scale_)
    y_op = np.asarray(val.y[operating], dtype=np.int64)

    output_dir.mkdir(parents=True, exist_ok=False)
    np.savez(output_dir / "scaler.npz", mean=scaler.mean_, scale=scaler.scale_)
    (output_dir / "features.json").write_bytes((data_dir / "feature_names.json").read_bytes())
    scaler_sha = sha256_file(output_dir / "scaler.npz")
    preprocessing_sha = hashlib.sha256((PREPROCESSING + scaler_sha).encode()).hexdigest()

    results: dict[str, dict] = {}
    fitted_models: dict[str, tuple[object, float, float]] = {}
    best_family: str | None = None
    best_sel_nll = float("inf")

    for family in models:
        if family == "lightgbm" and package_version("lightgbm") is None:
            results[family] = {
                "status": "skipped_not_installed",
                "reason": "Optional package lightgbm is not installed",
            }
            logger.warning("Skipping lightgbm: package is not installed")
            continue
        configs = (
            tuple(configs_override[family])
            if configs_override and family in configs_override
            else (DEFAULT_HIST_CONFIGS if family == "hist_gbdt" else DEFAULT_LGBM_CONFIGS)
        )
        trials = []
        family_best_model = None
        family_best_cfg = None
        family_best_nll = float("inf")
        for cfg in configs:
            started = time.perf_counter()
            if family == "hist_gbdt":
                model, sel_logits, sel_nll = _fit_hist_gbdt(
                    X_train, y_train, X_sel, y_sel, cfg, seed
                )
            else:
                model, sel_logits, sel_nll = _fit_lightgbm(
                    X_train, y_train, X_sel, y_sel, cfg, seed, threads
                )
            elapsed = time.perf_counter() - started
            trials.append(
                {
                    "config": cfg,
                    "selection_nll": sel_nll,
                    "selection_metrics": probability_metrics(y_sel, sel_logits, 1),
                    "training_seconds": float(elapsed),
                }
            )
            logger.info("%s trial %s: sel_nll=%.5f (%.1fs)", family, cfg, sel_nll, elapsed)
            if sel_nll < family_best_nll:
                family_best_nll = sel_nll
                family_best_model = model
                family_best_cfg = cfg

        cal_logits = _prob_to_logit(family_best_model.predict_proba(X_cal)[:, 1])
        temperature = fit_temperature(cal_logits, y_cal)
        op_logits = _prob_to_logit(family_best_model.predict_proba(X_op)[:, 1])
        op_scores = expit(op_logits / temperature)
        threshold = threshold_at_tpr(y_op, op_scores)
        op_metrics = probability_metrics(y_op, op_logits, temperature)
        model_path = output_dir / f"{family}.joblib"
        # Local trusted checkpoint only; never loaded over HTTP.
        joblib.dump(family_best_model, model_path)
        results[family] = {
            "status": "completed",
            "selected_config": family_best_cfg,
            "selection_nll": family_best_nll,
            "trials": trials,
            "temperature": temperature,
            "calibration": {
                "before": probability_metrics(y_cal, cal_logits, 1),
                "after": probability_metrics(y_cal, cal_logits, temperature),
            },
            "validation_metrics": op_metrics,
            "operating_threshold": threshold,
            "target_tpr": 0.95,
            "validation_operating_point": binary_metrics(y_op, op_scores, threshold),
            "checkpoint": {
                "file": model_path.name,
                "size_bytes": model_path.stat().st_size,
                "sha256": sha256_file(model_path),
            },
            "test_evaluated": False,
            "test_metrics": None,
            "test_operating_point": None,
        }
        fitted_models[family] = (family_best_model, temperature, threshold)
        if family_best_nll < best_sel_nll:
            best_sel_nll = family_best_nll
            best_family = family

    best_val_acc = results[best_family]["validation_metrics"]["accuracy"] if best_family else 0.0
    if subset:
        status = "blocked_subset"
    elif best_val_acc < 0.93:
        status = "blocked_validation_accuracy"
    elif not allow_test_once:
        status = "qualified_validation_pending_test"
    else:
        status = "evaluated_test"

    report: dict = {
        "schema_version": 1,
        "dataset": "ember2018",
        "feature_count": int(train.X.shape[1]),
        "model_pool": list(models),
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "seed": seed,
        "threads": threads,
        "subset": subset,
        "train_rows": int(len(train_indices)),
        "val_rows": int(len(val_indices)),
        "manifest_sha256": sha256_file(manifest_path),
        "feature_schema_sha256": sha256_file(data_dir / "feature_names.json"),
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "partitions": {
            name: {"rows": int(len(indices)), "indices_sha256": index_hash(indices)}
            for name, indices in (
                ("train", train_indices),
                ("selection", selection),
                ("calibration", calibration),
                ("operating", operating),
            )
        },
        "selected_family": best_family,
        "selection_rule": "minimum selection NLL across completed GBDT families",
        "results": results,
        "lightgbm_version": package_version("lightgbm"),
        "runtime": runtime_provenance("cpu", wall_time_seconds=time.perf_counter() - run_started),
        "status": status,
        "test_evaluated": False,
        "note": (
            "Non-differentiable GBDT benchmark; FastAPI serving and white-box "
            "FGSM/PGD/CW-L2 attacks target PyTorch bundles (TabularMLP/TabularCNN)."
        ),
    }
    write_json_atomic(output_dir / "selection.json", report)

    if status == "evaluated_test" and best_family is not None:
        test_required = ["test_X", "test_y"]
        if any(k not in artifacts for k in test_required) or verify_manifest_artifacts(
            {"artifacts": {k: artifacts[k] for k in test_required}}, data_dir, require_hashes=True
        ):
            raise ValueError("Test artifact verification failed; selection remains locked")
        test = load_ember("test", root=data_dir, mmap_mode="r")
        X_test = _materialize_scaled(
            test.X, np.arange(len(test), dtype=np.int64), scaler.mean_, scaler.scale_
        )
        model, temperature, threshold = fitted_models[best_family]
        started = time.perf_counter()
        test_logits = _prob_to_logit(model.predict_proba(X_test)[:, 1])
        elapsed_ms = (time.perf_counter() - started) * 1000 / len(test)
        test_metrics = probability_metrics(test.y, test_logits, temperature)
        test_op = binary_metrics(test.y, expit(test_logits / temperature), threshold)
        results[best_family].update(
            test_evaluated=True,
            test_metrics=test_metrics,
            test_operating_point=test_op,
            test_inference_ms_per_row=elapsed_ms,
        )
        report["test_evaluated"] = True
        report["status"] = (
            "passed_test_gate" if test_metrics["accuracy"] >= 0.93 else "blocked_test_accuracy"
        )
        report["runtime"] = runtime_provenance(
            "cpu", wall_time_seconds=time.perf_counter() - run_started
        )
    write_json_atomic(output_dir / "report.json", report)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=EMBER_PROCESSED_DIR)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--models",
        nargs="+",
        choices=["hist_gbdt", "lightgbm"],
        default=["hist_gbdt", "lightgbm"],
    )
    parser.add_argument("--configs-json", type=Path)
    parser.add_argument("--max-train", type=int)
    parser.add_argument("--max-val", type=int)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument(
        "--allow-test-once",
        action="store_true",
        help="Evaluate official 200k test split once ONLY if locked val accuracy >= 93%%",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        override = (
            json.loads(args.configs_json.read_text(encoding="utf-8")) if args.configs_json else None
        )
        report = benchmark_gbdt(
            args.data_dir,
            args.output_dir,
            models=tuple(args.models),
            max_train=args.max_train,
            max_val=args.max_val,
            seed=args.seed,
            threads=args.threads,
            allow_test_once=args.allow_test_once,
            configs_override=override,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        logging.error("GBDT benchmark failed: %s", error)
        return 1
    if args.report:
        write_json_atomic(args.report, report)
    logging.info("GBDT benchmark status: %s -> %s", report["status"], args.output_dir)
    return 0 if report["status"] in {"passed_test_gate", "qualified_validation_pending_test"} else 2


if __name__ == "__main__":
    raise SystemExit(main())

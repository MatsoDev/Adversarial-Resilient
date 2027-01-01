"""Export local candidate bundles to TorchScript and measure real CPU latency."""

from __future__ import annotations

import argparse
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import torch
from src.config import MODELS_DIR, RESULTS_DIR, SEED, SPRINT4_MODELS_DIR
from src.data.preprocessing import write_json_atomic
from src.models.export import (
    benchmark_cpu_latency,
    check_onnx_availability,
    export_torchscript,
)

DEFAULT_OUTPUT_DIR = MODELS_DIR / "sprint13"
DEFAULT_REPORT_PATH = RESULTS_DIR / "sprint13_inference_latency.json"
DEFAULT_BUNDLES = (
    ("cpu_candidate_v1", SPRINT4_MODELS_DIR / "cpu_candidate_v1"),
    ("hardened_v1", MODELS_DIR / "sprint9" / "hardened_v1"),
)


def run_benchmark(
    *,
    bundles: tuple[tuple[str, Path], ...] = DEFAULT_BUNDLES,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
    batch_sizes: tuple[int, ...] = (1, 8, 32),
    warmup: int = 10,
    iterations: int = 50,
    seed: int = SEED,
) -> dict[str, Any]:
    onnx_status = check_onnx_availability()
    models_report: dict[str, Any] = {}

    for name, bundle_dir in bundles:
        if not (bundle_dir / "bundle.json").is_file():
            models_report[name] = {
                "status": "unavailable",
                "reason": f"Local bundle missing at {bundle_dir.name}",
            }
            continue
        meta, scripted, eager = export_torchscript(
            bundle_dir,
            output_dir,
            artifact_name=name,
            mode="trace",
            seed=seed,
        )
        eager_latency = benchmark_cpu_latency(
            eager,
            input_dim=int(meta["feature_count"]),
            batch_sizes=batch_sizes,
            warmup=warmup,
            iterations=iterations,
            seed=seed,
        )
        ts_latency = benchmark_cpu_latency(
            scripted,
            input_dim=int(meta["feature_count"]),
            batch_sizes=batch_sizes,
            warmup=warmup,
            iterations=iterations,
            seed=seed,
        )
        models_report[name] = {
            "status": "benchmarked",
            "model_version": meta["model_version"],
            "bundle_status": meta["bundle_status"],
            "evidence_stage": meta["evidence_stage"],
            "baseline_frozen": meta["baseline_frozen"],
            "architecture": meta["architecture"],
            "feature_count": meta["feature_count"],
            "artifact_file": meta["artifact_file"],
            "artifact_sha256": meta["artifact_sha256"],
            "artifact_size_bytes": meta["artifact_size_bytes"],
            "source_weights_sha256": meta["source_weights_sha256"],
            "export_mode": meta["export_mode"],
            "parity_samples": meta["parity_samples"],
            "max_abs_logit_diff": meta["max_abs_logit_diff"],
            "max_abs_prob_diff": meta["max_abs_prob_diff"],
            "parity_passed": meta["parity_passed"],
            "latency_ms": {
                "eager_pytorch": eager_latency,
                "torchscript": ts_latency,
            },
        }

    report: dict[str, Any] = {
        "schema_version": 1,
        "sprint": 13,
        "release": "v1.0.0",
        "evidence_stage": "candidate_exploratory",
        "baseline_frozen": False,
        "m1_status": (
            "M1 blocked at 92.5778% unarchived owner-host GPU / 92.18% extended / "
            "91.4311% committed GPU / 90.9467% CPU < 93%; official test unopened. "
            "Benchmarks below measure local candidate/exploratory bundles only."
        ),
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "device": "cpu",
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "torch_version": torch.__version__,
            "torch_num_threads": torch.get_num_threads(),
            "numpy_version": np.__version__,
        },
        "protocol": {
            "batch_sizes": list(batch_sizes),
            "warmup": warmup,
            "iterations": iterations,
            "seed": seed,
            "input_dtype": "float32",
            "note": "Forward-pass latency on synthetic float32 input tensors (no disk I/O).",
        },
        "onnx_export": onnx_status,
        "models": models_report,
    }
    write_json_atomic(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-path", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--iterations", type=int, default=50)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    run_benchmark(
        output_dir=args.output_dir,
        report_path=args.report_path,
        warmup=args.warmup,
        iterations=args.iterations,
        seed=args.seed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

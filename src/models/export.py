"""Model export (TorchScript) and CPU inference latency benchmarking.

ONNX is not installed in the pinned CPU serving environment; no unpinned
dependencies are added. ``check_onnx_availability()`` reports
``skipped_missing_dependency`` cleanly.
"""

from __future__ import annotations

import importlib.util
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch

from src.data.preprocessing import sha256_file, write_json_atomic
from src.models.frozen import FrozenBaseline


def check_onnx_availability() -> dict[str, Any]:
    """Return honest ONNX export status without requiring the package."""
    spec = importlib.util.find_spec("onnx")
    if spec is None:
        return {
            "status": "skipped_missing_dependency",
            "package": "onnx",
            "reason": (
                "onnx is not installed in the pinned serving environment; "
                "no unpinned dependency was added."
            ),
        }
    return {
        "status": "available",
        "package": "onnx",
        "reason": "onnx package is installed in the active environment.",
    }


def export_torchscript(
    bundle_dir: Path,
    output_dir: Path,
    *,
    artifact_name: str | None = None,
    mode: str = "trace",
    feature_count: int = 2381,
    parity_samples: int = 16,
    tol: float = 1e-5,
    seed: int = 42,
) -> tuple[dict[str, Any], torch.jit.ScriptModule, torch.nn.Module]:
    """Export a verified local neural bundle to TorchScript with numerical parity check.

    Loads bundles with ``require_frozen=False`` solely for offline candidate
    export/benchmarking; never lowers or bypasses the M1 93% freeze gate.
    """
    if mode not in {"trace", "script"}:
        raise ValueError("mode must be 'trace' or 'script'")
    bundle_path = Path(bundle_dir).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    name = artifact_name or bundle_path.name

    baseline = FrozenBaseline(bundle_path, require_frozen=False)
    eager = baseline.model.eval()
    temperature = float(baseline.record["temperature"])
    status = str(baseline.record.get("status", "unknown"))
    evidence_stage = "frozen_baseline" if status == "frozen" else "candidate_exploratory"

    gen = torch.Generator().manual_seed(seed)
    sample_x = torch.randn((parity_samples, feature_count), generator=gen, dtype=torch.float32)

    with torch.inference_mode():
        if mode == "trace":
            scripted = torch.jit.trace(eager, sample_x[:1])
        else:
            scripted = torch.jit.script(eager)
        scripted.eval()

    pt_path = out_dir / f"{name}.torchscript.pt"
    torch.jit.save(scripted, str(pt_path))
    reloaded = torch.jit.load(str(pt_path), map_location="cpu")
    reloaded.eval()

    with torch.inference_mode():
        eager_logits = eager(sample_x).cpu().numpy().astype(np.float64)
        ts_logits = reloaded(sample_x).cpu().numpy().astype(np.float64)
        eager_probs = torch.sigmoid(torch.from_numpy(eager_logits) / temperature).numpy()
        ts_probs = torch.sigmoid(torch.from_numpy(ts_logits) / temperature).numpy()

    if not np.isfinite(ts_logits).all() or not np.isfinite(ts_probs).all():
        raise ValueError("Nonfinite output detected in reloaded TorchScript module")

    max_abs_logit_diff = float(np.max(np.abs(eager_logits - ts_logits)))
    max_abs_prob_diff = float(np.max(np.abs(eager_probs - ts_probs)))
    if max_abs_logit_diff > tol:
        raise ValueError(
            f"TorchScript numerical parity failed for {name}: "
            f"max_abs_logit_diff={max_abs_logit_diff:.3e} > tol={tol:.3e}"
        )

    metadata: dict[str, Any] = {
        "schema_version": 1,
        "artifact_name": name,
        "source_bundle": bundle_path.name,
        "model_version": baseline.record["model_version"],
        "bundle_status": status,
        "evidence_stage": evidence_stage,
        "baseline_frozen": status == "frozen",
        "architecture": baseline.record["selected_config"]["architecture"],
        "feature_count": feature_count,
        "temperature": temperature,
        "export_format": "torchscript",
        "export_mode": mode,
        "artifact_file": pt_path.name,
        "artifact_sha256": sha256_file(pt_path),
        "artifact_size_bytes": pt_path.stat().st_size,
        "source_weights_sha256": baseline.record["artifacts"]["weights"]["sha256"],
        "preprocessing_sha256": baseline.record["preprocessing_sha256"],
        "feature_schema_sha256": baseline.record["feature_schema_sha256"],
        "parity_samples": parity_samples,
        "parity_tolerance": tol,
        "max_abs_logit_diff": max_abs_logit_diff,
        "max_abs_prob_diff": max_abs_prob_diff,
        "parity_passed": True,
        "torch_version": torch.__version__,
        "numpy_version": np.__version__,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    write_json_atomic(out_dir / f"{name}.torchscript.json", metadata)
    return metadata, reloaded, eager


def benchmark_cpu_latency(
    model: Any,
    *,
    input_dim: int = 2381,
    batch_sizes: tuple[int, ...] = (1, 8, 32),
    warmup: int = 10,
    iterations: int = 50,
    seed: int = 42,
) -> dict[str, dict[str, float]]:
    """Measure real CPU forward-pass latency percentiles across batch sizes."""
    if warmup < 0 or iterations < 1:
        raise ValueError("warmup must be >= 0 and iterations must be >= 1")
    results: dict[str, dict[str, float]] = {}
    gen = torch.Generator().manual_seed(seed)
    with torch.inference_mode():
        for bs in batch_sizes:
            x = torch.randn((bs, input_dim), generator=gen, dtype=torch.float32)
            for _ in range(warmup):
                _ = model(x)
            samples_ms: list[float] = []
            for _ in range(iterations):
                started = time.perf_counter()
                _ = model(x)
                samples_ms.append((time.perf_counter() - started) * 1000.0)
            arr = np.asarray(samples_ms, dtype=np.float64)
            mean_ms = float(np.mean(arr))
            results[str(bs)] = {
                "batch_size": int(bs),
                "warmup": int(warmup),
                "iterations": int(iterations),
                "p50_ms": round(float(np.percentile(arr, 50)), 4),
                "p95_ms": round(float(np.percentile(arr, 95)), 4),
                "p99_ms": round(float(np.percentile(arr, 99)), 4),
                "mean_ms": round(mean_ms, 4),
                "min_ms": round(float(np.min(arr)), 4),
                "max_ms": round(float(np.max(arr)), 4),
                "throughput_rows_per_sec": round(float(bs / (mean_ms / 1000.0)), 2)
                if mean_ms > 0
                else 0.0,
            }
    return results

"""Runtime and environment provenance helpers for reproducible experiments."""

from __future__ import annotations

import platform
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import numpy as np
import torch

from src.data.preprocessing import code_revision


def package_version(name: str) -> str | None:
    """Return installed distribution version or None when the package is absent."""
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def resolve_device(device: str) -> str:
    """Validate and return ``'cpu'`` or ``'cuda'``, refusing unavailable CUDA."""
    if device not in {"cpu", "cuda"}:
        raise ValueError("Device must be cpu or cuda")
    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA requested but the existing torch runtime has no usable GPU")
    return device


def runtime_provenance(
    device: str = "cpu",
    *,
    wall_time_seconds: float | None = None,
    art_version: str | None = None,
) -> dict[str, Any]:
    """Collect compact runtime, hardware, library, and Git revision provenance."""
    resolved = resolve_device(device)
    gpu_name = torch.cuda.get_device_name(0) if resolved == "cuda" else "CPU"
    record: dict[str, Any] = {
        "python_version": platform.python_version(),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "numpy_version": np.__version__,
        "sklearn_version": package_version("scikit-learn"),
        "device": resolved,
        "gpu_name": gpu_name,
        "threads": torch.get_num_threads(),
        "code_revision": code_revision(),
    }
    if art_version is not None:
        record["art_version"] = art_version
    if wall_time_seconds is not None:
        record["wall_time_seconds"] = float(wall_time_seconds)
    return record

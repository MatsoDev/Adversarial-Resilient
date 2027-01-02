"""Additive Phase 2 CIC-IDS-2017 defense protocol, policy, and scaler helpers.

Keeps ``src/defenses/protocol.py`` (EMBER2018 Phase 2 legacy contract) intact
until Stage 4 retires EMBER Phase 2 leftovers cleanly.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.preprocessing import StandardScaler

from src.attacks.constraints import FeaturePolicy
from src.config import SEED
from src.data.loader import load_cicids2017
from src.data.preprocessing import sha256_file, verify_manifest_artifacts
from src.models.frozen import transform
from src.models.sampling import index_hash, sample_indices
from src.utils.provenance import runtime_provenance

CICIDS_FEATURE_DIM = 77
CICIDS_PREPROCESSING = "signed-log1p-standardize-v1"
CICIDS_PROTOCOL_ID = "phase2-cicids2017-v1"
CICIDS_POLICY_RELPATH = "docs/cicids2017_scalar_policy.json"
ALERT_ADVISORY = (
    "Alert != Malware/Attack; unavailable != clean. "
    "Numeric feature-space perturbations do not establish valid PCAP traffic."
)


@dataclass(frozen=True)
class CicidsCohort:
    """Deterministic stratified CIC-IDS-2017 evaluation cohort."""

    X_raw: np.ndarray
    X_scaled: np.ndarray
    y: np.ndarray
    split: str
    split_indices: np.ndarray
    indices_sha256: str


def verify_cicids_splits_manifest(
    data_dir: Path,
    splits: tuple[str, ...] = ("train", "val", "test"),
) -> dict[str, Any]:
    """Verify processed CIC-IDS-2017 ``manifest.json`` and artifact SHA-256 digests."""
    root = Path(data_dir).resolve()
    manifest_path = (root / "manifest.json").resolve()
    if not manifest_path.is_relative_to(root) or not manifest_path.is_file():
        raise FileNotFoundError(f"Missing CIC-IDS-2017 manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataset") != "cicids2017":
        raise ValueError(f"Expected dataset='cicids2017', got {manifest.get('dataset')!r}")
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("Invalid CIC-IDS-2017 manifest artifacts")
    required = ["feature_names", "label_mapping"]
    for split in splits:
        required.extend([f"{split}_X", f"{split}_y_binary"])
    missing = [key for key in required if key not in artifacts]
    if missing:
        raise ValueError(f"Missing required CIC-IDS-2017 artifacts: {missing}")
    failures = verify_manifest_artifacts(
        {"artifacts": {key: artifacts[key] for key in required}},
        root,
        require_hashes=True,
    )
    if failures:
        raise ValueError(f"CIC-IDS-2017 artifact verification failed: {failures}")
    return manifest


def fit_signed_log_scaler(
    X: np.ndarray,
    indices: np.ndarray | None = None,
    *,
    chunk_size: int = 8192,
) -> tuple[np.ndarray, np.ndarray]:
    """Fit a train-only signed-log1p ``StandardScaler`` in chunks without copying ``X``."""
    scaler = StandardScaler()
    n_rows = len(X) if indices is None else len(indices)
    for start in range(0, n_rows, chunk_size):
        stop = min(start + chunk_size, n_rows)
        rows = X[start:stop] if indices is None else X[indices[start:stop]]
        raw = np.asarray(rows, dtype=np.float64)
        if not np.isfinite(raw).all():
            raise ValueError("Nonfinite training features encountered while fitting scaler")
        scaler.partial_fit(np.sign(raw) * np.log1p(np.abs(raw)))
    mean = np.asarray(scaler.mean_, dtype=np.float64)
    scale = np.asarray(scaler.scale_, dtype=np.float64).copy()
    scale[~np.isfinite(scale) | (scale <= 0)] = 1.0
    return mean, scale


def scale_in_chunks(
    X: np.ndarray,
    mean: np.ndarray,
    scale: np.ndarray,
    indices: np.ndarray | None = None,
    *,
    chunk_size: int = 16384,
) -> np.ndarray:
    """Apply ``signed-log1p-standardize`` into a compact float32 array in chunks."""
    n_rows = len(X) if indices is None else len(indices)
    out = np.empty((n_rows, X.shape[1]), dtype=np.float32)
    for start in range(0, n_rows, chunk_size):
        stop = min(start + chunk_size, n_rows)
        rows = X[start:stop] if indices is None else X[indices[start:stop]]
        out[start:stop] = transform(rows, mean, scale)
    return out


def load_cicids_policy(
    policy_path: Path,
    *,
    dimension: int = CICIDS_FEATURE_DIM,
) -> tuple[FeaturePolicy, dict[str, Any], dict[str, str]]:
    """Load and validate a CIC-IDS-2017 scalar policy with dual SHA-256 fingerprints."""
    raw = Path(policy_path).read_bytes()
    record = json.loads(raw.decode("utf-8"))
    if record.get("dataset") != "cicids2017":
        raise ValueError("Policy dataset must be 'cicids2017'")
    if record.get("problem_space_validated") is not False:
        raise ValueError("Scalar feature-space policy must set problem_space_validated=false")
    if record.get("feature_dim") != dimension:
        raise ValueError(f"Policy feature_dim {record.get('feature_dim')} != {dimension}")
    policy = FeaturePolicy(record, dimension)
    canonical = json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8")
    hashes = {
        "policy_sha256": hashlib.sha256(canonical).hexdigest(),
        "policy_file_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return policy, record, hashes


def load_cicids_cohort(
    data_dir: Path,
    mean: np.ndarray,
    scale: np.ndarray,
    *,
    split: str = "test",
    cohort_size: int = 1000,
    seed: int = SEED,
) -> CicidsCohort:
    """Sample a deterministic stratified evaluation cohort from CIC-IDS-2017."""
    if split not in {"val", "test"}:
        raise ValueError("split must be 'val' or 'test'")
    dataset = load_cicids2017(split, root=data_dir, mmap_mode="r")
    cap = min(int(cohort_size), len(dataset.y))
    indices = sample_indices(dataset.y, cap, seed)
    X_raw = np.asarray(dataset.X[indices], dtype=np.float32)
    X_scaled = transform(X_raw, mean, scale)
    y = np.asarray(dataset.y[indices], dtype=np.int64)
    return CicidsCohort(
        X_raw=X_raw,
        X_scaled=X_scaled,
        y=y,
        split=split,
        split_indices=indices,
        indices_sha256=index_hash(indices),
    )


def build_cicids_report(
    *,
    stage: str,
    title: str,
    manifest_path: Path,
    manifest: dict[str, Any],
    device: str,
    wall_time_seconds: float,
    payload: dict[str, Any],
    policy_hashes: dict[str, str] | None = None,
    policy_record: dict[str, Any] | None = None,
    seed: int = SEED,
) -> dict[str, Any]:
    """Build a schema-v1 Phase 2 CIC-IDS-2017 JSON report with full provenance."""
    return {
        "schema_version": 1,
        "protocol_id": CICIDS_PROTOCOL_ID,
        "dataset": "cicids2017",
        "phase": 2,
        "stage": stage,
        "title": title,
        "generated_at": datetime.now(UTC).isoformat(),
        "seed": int(seed),
        "split_strategy": manifest.get("split_strategy"),
        "manifest_sha256": sha256_file(manifest_path),
        "preprocessing": CICIDS_PREPROCESSING,
        "problem_space_validated": False,
        "coupled_rate_features_enforced": False,
        "advisory": ALERT_ADVISORY,
        "policy": (
            {
                **policy_hashes,
                "status": policy_record["status"],
                "feature_count": len(policy_record["features"]),
                "problem_space_validated": False,
                "note": policy_record.get("rate_coupling_note"),
            }
            if policy_hashes and policy_record
            else None
        ),
        "runtime": runtime_provenance(device, wall_time_seconds=wall_time_seconds),
        **payload,
    }

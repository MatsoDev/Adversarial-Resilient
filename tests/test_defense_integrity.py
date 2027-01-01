"""Shared defense-bundle integrity helpers and loader tamper regressions."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from src.defenses.integrity import artifact_entry, verify_artifacts


def _bundle_with_artifact(root: Path, name: str = "weights.bin", payload: bytes = b"payload"):
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(payload)
    return artifact_entry(root, name)


def test_artifact_entry_and_verify_artifacts_round_trip(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    entry = _bundle_with_artifact(root, "weights.bin", b"hello")
    assert entry["file"] == "weights.bin"
    assert entry["size_bytes"] == 5
    assert len(entry["sha256"]) == 64

    paths = verify_artifacts(root, {"weights": entry}, {"weights": "weights.bin"})
    assert paths == {"weights": (root / "weights.bin").resolve()}


def test_verify_artifacts_rejects_malformed_and_tampered_manifests(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    entry = _bundle_with_artifact(root)

    with pytest.raises(ValueError, match="invalid artifact manifest"):
        verify_artifacts(root, None, {"weights": "weights.bin"})
    with pytest.raises(ValueError, match="invalid artifact entry"):
        verify_artifacts(
            root, {"weights": {**entry, "file": "other.bin"}}, {"weights": "weights.bin"}
        )
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_artifacts(
            root, {"weights": {**entry, "sha256": "0" * 64}}, {"weights": "weights.bin"}
        )
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_artifacts(root, {"weights": {**entry, "sha256": None}}, {"weights": "weights.bin"})

    (root / "weights.bin").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_artifacts(root, {"weights": entry}, {"weights": "weights.bin"})

    (root / "weights.bin").unlink()
    with pytest.raises(ValueError, match="missing artifact weights.bin"):
        verify_artifacts(root, {"weights": entry}, {"weights": "weights.bin"})


def test_verify_artifacts_rejects_symlink_escape_and_oversized_artifact(
    tmp_path: Path,
) -> None:
    root = tmp_path / "bundle"
    root.mkdir()
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    (root / "weights.bin").symlink_to(outside)
    entry = {
        "file": "weights.bin",
        "size_bytes": 7,
        "sha256": artifact_entry(tmp_path, "outside.bin")["sha256"],
    }
    with pytest.raises(ValueError, match="missing artifact weights.bin"):
        verify_artifacts(root, {"weights": entry}, {"weights": "weights.bin"})

    root2 = tmp_path / "bundle2"
    oversized = _bundle_with_artifact(root2, "weights.bin", b"12345")
    with pytest.raises(ValueError, match="oversized artifact weights.bin"):
        verify_artifacts(root2, {"weights": oversized}, {"weights": "weights.bin"}, max_bytes=4)


def test_shared_helper_preserves_manifest_entries_and_weights_only_safety(
    tmp_path: Path,
) -> None:
    """Artifacts are regular root-contained files; NumPy reads stay pickle-free."""
    root = tmp_path / "bundle"
    root.mkdir()
    arr = root / "scaler.npz"
    np.savez(arr, mean=np.array([1.0]), scale=np.array([2.0]))
    entry = artifact_entry(root, "scaler.npz")
    paths = verify_artifacts(root, {"scaler": entry}, {"scaler": "scaler.npz"})
    with np.load(paths["scaler"], allow_pickle=False) as scaler:
        np.testing.assert_array_equal(scaler["mean"], np.array([1.0]))
        np.testing.assert_array_equal(scaler["scale"], np.array([2.0]))

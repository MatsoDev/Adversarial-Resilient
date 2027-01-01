"""Shared SHA-256 artifact manifest helpers for defense bundles.

Centralizes canonical-filename, path-containment, size-cap, and digest checks
so every Sprint 9+ bundle loader enforces the same fail-closed contract.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.data.preprocessing import sha256_file

DEFAULT_MAX_MANIFEST_BYTES = 2 * 1024 * 1024
DEFAULT_MAX_ARTIFACT_BYTES = 128 * 1024 * 1024


def _reject_nonfinite(token: str) -> None:
    raise ValueError(f"Nonfinite JSON constant: {token}")


def load_bundle_manifest(
    root: Path,
    filename: str = "bundle.json",
    *,
    label: str = "bundle",
    max_bytes: int = DEFAULT_MAX_MANIFEST_BYTES,
) -> dict[str, Any]:
    """Load a bundle JSON manifest with symlink-safe containment and size cap."""
    root_resolved = Path(root).resolve()
    manifest_path = (root_resolved / filename).resolve()
    if not manifest_path.is_relative_to(root_resolved):
        raise ValueError(f"{label} verification failed: manifest escapes root")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {label} manifest: {manifest_path}")
    if manifest_path.stat().st_size > max_bytes:
        raise ValueError(f"{label} verification failed: oversized manifest {filename}")
    record = json.loads(manifest_path.read_text(encoding="utf-8"), parse_constant=_reject_nonfinite)
    if not isinstance(record, dict):
        raise ValueError(f"{label} verification failed: manifest must be a JSON object")
    return record


def artifact_entry(root: Path, filename: str) -> dict[str, Any]:
    """Build the ``file`` / ``size_bytes`` / ``sha256`` manifest entry for one artifact."""
    path = Path(root) / filename
    return {
        "file": filename,
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def verify_artifacts(
    root: Path,
    artifacts: Any,
    filenames: Mapping[str, str],
    *,
    label: str = "bundle",
    max_bytes: int | None = DEFAULT_MAX_ARTIFACT_BYTES,
) -> dict[str, Path]:
    """Verify manifest entries and return resolved artifact paths.

    Enforces canonical filenames from ``filenames`` (never trusting arbitrary
    manifest paths), root containment after symlink resolution, regular-file
    presence, an optional size cap, and exact SHA-256 digest match.
    """
    root_resolved = Path(root).resolve()
    if not isinstance(artifacts, Mapping):
        raise ValueError(f"{label} verification failed: invalid artifact manifest")
    resolved: dict[str, Path] = {}
    for key, filename in filenames.items():
        entry = artifacts.get(key)
        if not isinstance(entry, Mapping) or entry.get("file") != filename:
            raise ValueError(
                f"{label} verification failed: invalid artifact entry for {key} ({filename})"
            )
        target = (root_resolved / filename).resolve()
        if not target.is_relative_to(root_resolved) or not target.is_file():
            raise ValueError(f"{label} verification failed: missing artifact {filename}")
        if max_bytes is not None and target.stat().st_size > max_bytes:
            raise ValueError(f"{label} verification failed: oversized artifact {filename}")
        expected = entry.get("sha256")
        if not isinstance(expected, str) or sha256_file(target) != expected:
            raise ValueError(f"{label} verification failed: SHA-256 mismatch for {filename}")
        resolved[key] = target
    return resolved

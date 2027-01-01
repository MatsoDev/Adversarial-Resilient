"""Shared SHA-256 artifact manifest helpers for defense bundles.

Centralizes canonical-filename, path-containment, size-cap, and digest checks
so every Sprint 9+ bundle loader enforces the same fail-closed contract.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.data.preprocessing import sha256_file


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
    max_bytes: int | None = None,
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

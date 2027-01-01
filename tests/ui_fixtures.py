"""Shared Node runner for dashboard JavaScript tests (not a test module)."""

from __future__ import annotations

import shutil
import subprocess

import pytest
from src.config import ROOT


def run_node(script: str, *args: str, stdin: str | None = None) -> None:
    """Run a Node script from the repository root and fail on stderr errors."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Optional Node runtime unavailable")
    result = subprocess.run(
        [node, "-e", script, *args],
        cwd=ROOT,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr

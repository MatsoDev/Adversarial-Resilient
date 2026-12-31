"""Unit tests for scripts/setup_environment.py."""

from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from scripts import setup_environment


def _fake_venv_python(root: Path) -> Path:
    python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text("", encoding="utf-8")
    return python


def test_parse_pinned_requirements_real_repo_files():
    pins = setup_environment.parse_pinned_requirements(
        setup_environment.ROOT,
        setup_environment.REQUIREMENT_FILES,
    )
    assert pins["numpy"] == "1.26.4"
    assert pins["pytest"] == "9.1.1"
    assert pins["bandit"] == "1.9.4"
    assert pins["torch"] == "2.14.1+cpu"
    assert pins["torchvision"] == "0.29.1+cpu"
    assert all(not name.startswith("-") for name in pins)
    assert all("#" not in ver and ";" not in ver for ver in pins.values())


def test_parse_pinned_requirements_synthetic_edge_cases(tmp_path: Path):
    req = tmp_path / "req.txt"
    req.write_text(
        "\n".join(
            [
                "# full line comment",
                "   ",
                "-r base.txt",
                "-rrequirements.txt",
                "--index-url https://download.pytorch.org/whl/cpu",
                "--extra-index-url https://pypi.org/simple",
                "alpha==1.0.0  # inline comment",
                "beta[extra1,extra2]==2.3.4; python_version < '3.12' # marker + comment",
                "gamma >= 1.0  # unpinned",
                "delta; sys_platform == 'linux'",
                "  epsilon == 0.9.1  ",
                "zeta[cli] == 3.0.0+cpu",
                "==1.2.3",
                "emptyver==",
            ]
        ),
        encoding="utf-8",
    )
    pins = setup_environment.parse_pinned_requirements(tmp_path, ("req.txt",))
    assert pins == {
        "alpha": "1.0.0",
        "beta": "2.3.4",
        "epsilon": "0.9.1",
        "zeta": "3.0.0+cpu",
    }


def test_main_rejects_unsupported_python_version(monkeypatch, capsys):
    monkeypatch.setattr(sys, "version_info", (3, 10, 12, "final", 0))
    with pytest.raises(SystemExit) as exc:
        setup_environment.main(["--check-only"])
    assert exc.value.code == 2
    assert "Use Python 3.11 or 3.12" in capsys.readouterr().err


def test_main_check_only_missing_venv(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(setup_environment, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "version_info", (3, 11, 9, "final", 0))
    with pytest.raises(SystemExit) as exc:
        setup_environment.main(["--check-only"])
    assert exc.value.code == 2
    assert "Missing .venv" in capsys.readouterr().err


def test_main_check_only_happy_path(tmp_path: Path, monkeypatch, capsys):
    python = _fake_venv_python(tmp_path)
    for filename in setup_environment.REQUIREMENT_FILES:
        (tmp_path / filename).write_text("", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("pytest==1.2.3\n", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(cmd, check=False):
        assert check is True
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(setup_environment, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "version_info", (3, 11, 9, "final", 0))
    monkeypatch.setattr(setup_environment.subprocess, "run", fake_run)

    assert setup_environment.main(["--check-only"]) == 0
    assert len(calls) == 2
    assert calls[0][0] == str(python)
    assert calls[0][1] == "-c"
    assert json.loads(calls[0][3]) == {"pytest": "1.2.3"}
    assert calls[1] == [str(python), "-m", "pip", "check"]
    assert "Ready:" in capsys.readouterr().out


def test_main_install_path_creates_venv_and_installs(tmp_path: Path, monkeypatch):
    for filename in setup_environment.REQUIREMENT_FILES:
        (tmp_path / filename).write_text("", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text("ruff==0.6.9\n", encoding="utf-8")

    builder = MagicMock()
    calls: list[list[str]] = []

    def fake_run(cmd, check=False):
        assert check is True
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(setup_environment, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "version_info", (3, 12, 4, "final", 0))
    monkeypatch.setattr(setup_environment.venv, "EnvBuilder", MagicMock(return_value=builder))
    monkeypatch.setattr(setup_environment.subprocess, "run", fake_run)

    assert setup_environment.main([]) == 0
    builder.create.assert_called_once_with(tmp_path / ".venv")

    expected_py = str(
        tmp_path / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    assert calls[0] == [
        expected_py,
        "-m",
        "pip",
        "install",
        "-r",
        str(tmp_path / "requirements-dev.txt"),
    ]
    assert calls[1] == [
        expected_py,
        "-m",
        "pip",
        "install",
        "-r",
        str(tmp_path / "requirements-torch.txt"),
    ]
    assert calls[2][1] == "-c"
    assert json.loads(calls[2][3]) == {"ruff": "0.6.9"}
    assert calls[3] == [expected_py, "-m", "pip", "check"]


def test_verification_snippet_reports_mismatch_and_missing_package(tmp_path: Path, monkeypatch):
    _fake_venv_python(tmp_path)
    for filename in setup_environment.REQUIREMENT_FILES:
        (tmp_path / filename).write_text("", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text(
        "pytest==0.0.0\ndefinitely-not-installed-pkg-arsm==1.2.3\n",
        encoding="utf-8",
    )

    captured_code: list[str] = []
    real_run = subprocess.run

    def capture_run(cmd, check=False):
        if len(cmd) >= 3 and cmd[1] == "-c":
            captured_code.append(cmd[2])
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(setup_environment, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "version_info", (3, 11, 9, "final", 0))
    monkeypatch.setattr(setup_environment.subprocess, "run", capture_run)

    assert setup_environment.main(["--check-only"]) == 0
    assert len(captured_code) == 1
    snippet = captured_code[0]

    installed_pytest = importlib.metadata.version("pytest")
    bad_pins = {
        "pytest": "0.0.0",
        "definitely-not-installed-pkg-arsm": "1.2.3",
    }
    bad = real_run(
        [sys.executable, "-c", snippet, json.dumps(bad_pins)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 1
    assert "Traceback" not in bad.stderr
    assert f"pytest: expected 0.0.0, installed {installed_pytest}" in bad.stdout
    assert "definitely-not-installed-pkg-arsm: expected 1.2.3, not installed" in bad.stdout

    ok = real_run(
        [sys.executable, "-c", snippet, json.dumps({"pytest": installed_pytest})],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0
    assert "All direct requirements match the project pins." in ok.stdout

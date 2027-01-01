"""Static regression checks for security-sensitive repository configuration."""

from __future__ import annotations

import re
import shlex
import tomllib
from pathlib import Path

import uvicorn
import yaml
from api.main import create_app
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def test_torch_index_is_scoped_and_cpu_pinned():
    runtime = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    torch = (ROOT / "requirements-torch.txt").read_text(encoding="utf-8")
    assert "--index-url" not in runtime
    assert "--extra-index-url" not in runtime
    assert "--index-url https://download.pytorch.org/whl/cpu" in torch
    assert re.search(r"^torch==\S+\+cpu$", torch, re.MULTILINE)
    assert re.search(r"^torchvision==\S+\+cpu$", torch, re.MULTILINE)


def test_makefile_has_dashboard_entrypoint():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert re.search(
        r"^dashboard:\n\t\$\(PYTHON\) -m uvicorn api\.main:app --host 127\.0\.0\.1 --port 8501 --no-proxy-headers --no-server-header$",
        makefile,
        re.MULTILINE,
    )


def test_ci_e2e_uses_no_server_header_and_checks_readiness():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "--no-proxy-headers --no-server-header" in ci
    assert "Server failed to become ready on /health" in ci
    assert "cat /tmp/arsm-e2e.log" in ci


def test_makefile_setup_guards_python_version():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "(3, 11) <= sys.version_info[:2] <= (3, 12)" in makefile


def test_dashboard_entrypoint_preserves_socket_peer_for_prediction_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("PREDICTION_API_TOKEN", "x" * 32)
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    args = shlex.split(re.search(r"^dashboard:\n\t(.+)$", makefile, re.MULTILINE)[1])
    # Exercise Uvicorn's actual wrapper, not only FastAPI's TestClient:
    # Uvicorn otherwise trusts forwarded headers from loopback by default.
    config = uvicorn.Config(
        create_app(baseline_dir=tmp_path / "missing"),
        proxy_headers="--no-proxy-headers" not in args,
        forwarded_allow_ips="127.0.0.1",
    )
    config.load()
    with TestClient(config.loaded_app, client=("127.0.0.1", 45000)) as client:
        client.headers["Authorization"] = "Bearer " + "x" * 32
        for number in range(30):
            response = client.get(
                "/v1/baseline",
                headers={"X-Forwarded-For": f"192.0.2.{number}"},
            )
            assert response.status_code == 503  # Missing bundle still consumes a query.
        assert (
            client.get("/v1/baseline", headers={"X-Forwarded-For": "198.51.100.1"}).status_code
            == 429
        )


def test_pre_commit_hook_revisions_are_sha_pinned():
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    assert config["repos"]
    assert all(re.fullmatch(r"[0-9a-f]{40}", hook["rev"]) for hook in config["repos"])


def test_ci_actions_are_sha_pinned_and_security_job_runs():
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    uses = re.findall(r"uses:\s*(\S+)", text)
    assert uses
    assert all(re.search(r"@[0-9a-f]{40}$", action) for action in uses)
    assert "persist-credentials: false" in text
    assert "make security" in text
    workflow = yaml.safe_load(text)
    steps = workflow["jobs"]["security"]["steps"]
    setup = next(step for step in steps if step.get("uses", "").startswith("actions/setup-python@"))
    assert setup["with"]["cache-dependency-path"] == "requirements-security.txt"
    install = next(step["run"] for step in steps if step.get("name") == "Install security tooling")
    assert "python -m pip install -r requirements-security.txt" in install.splitlines()
    assert "requirements-dev.txt" not in install

    dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "-r requirements-security.txt" in dev.splitlines()
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "pip_audit -r requirements-dev.txt" in makefile


def test_ci_runs_the_coverage_target_and_pytest_cov_is_pinned():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert re.search(r"^coverage:", makefile, re.MULTILINE)
    assert "--cov=src" in makefile
    assert "--cov=api" in makefile

    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "make coverage" in ci
    assert "tests/test_sprint14_e2e_fixtures.py" in ci

    dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert re.search(r"^pytest-cov==\S+$", dev, re.MULTILINE)

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["tool"]["coverage"]["report"]["fail_under"] >= 85


def test_ci_lint_test_matrix_covers_supported_python_and_node_22():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    lint_test = workflow["jobs"]["lint-test"]
    assert lint_test["strategy"]["fail-fast"] is False
    assert lint_test["strategy"]["matrix"]["python-version"] == ["3.11", "3.12"]
    steps = lint_test["steps"]
    py_step = next(s for s in steps if s.get("uses", "").startswith("actions/setup-python@"))
    assert py_step["with"]["python-version"] == "${{ matrix.python-version }}"
    node_step = next(s for s in steps if s.get("uses", "").startswith("actions/setup-node@"))
    assert node_step["with"]["node-version"] == "22"


def test_ci_checks_pull_requests_and_main_pushes_without_duplicate_branch_runs():
    # BaseLoader preserves GitHub's YAML 1.2 "on" key (SafeLoader treats it as True).
    workflow = yaml.load(
        (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"),
        Loader=yaml.BaseLoader,
    )
    assert workflow["on"] == {"push": {"branches": ["main"]}, "pull_request": ""}
    assert workflow["concurrency"] == {
        "group": "${{ github.workflow }}-${{ github.ref }}",
        "cancel-in-progress": "true",
    }


def test_ci_runs_only_expected_jobs_with_read_only_permissions():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    assert set(workflow["jobs"]) == {"lint-test", "security", "e2e"}
    assert workflow["permissions"] == {"contents": "read"}

.PHONY: setup lint format format-check js-check js-test test coverage security check demo dashboard data data-smoke eda clean

PY ?= python
VENV ?= .venv
SMOKE_DIR ?= /tmp/adversarial-resilient-smoke

ifeq ($(OS),Windows_NT)
VENV_PY := $(VENV)/Scripts/python.exe
else
VENV_PY := $(VENV)/bin/python
endif

# Prefer the repo virtualenv when it exists; otherwise use $(PY).
PYTHON := $(if $(wildcard $(VENV_PY)),$(VENV_PY),$(PY))
TARGETS := src scripts tests api

setup:
	@$(PY) -c "import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] <= (3, 12) else f'Python 3.11 or 3.12 required, found {sys.version.split()[0]}')"
	$(PY) -m venv $(VENV)
	$(VENV_PY) -m pip install --upgrade pip
	$(VENV_PY) -m pip install -r requirements-dev.txt
	$(VENV_PY) -m pip install -r requirements-torch.txt
	$(VENV_PY) -m pre_commit install || echo "pre-commit hook install skipped"

# `lint` is the CI check: it validates formatting without rewriting files.
lint: format-check
	$(PYTHON) -m ruff check $(TARGETS)

format:
	$(PYTHON) -m ruff format $(TARGETS)

format-check:
	$(PYTHON) -m ruff format --check $(TARGETS)

js-check:
	@for file in dashboard/web/*.js; do node --check "$$file" || exit 1; done

js-test:
	node --test --experimental-test-coverage --test-coverage-lines=75 tests/js/*.test.mjs

test:
	$(PYTHON) -m pytest

# Same suite as `make test`, plus line/branch coverage (CI uses this).
coverage:
	$(PYTHON) -m pytest --cov=src --cov=api --cov=scripts \
		--cov-report=term-missing

# Dependency and static security checks (also run in CI).
# CVE-2026-137940 (Pillow==13.0.0 ImageMath DIV_I/MOD_I SIGFPE on mode-I TIFF)
# has no upstream fix (`Fix Versions: none`) and PIL/ImageMath is unreachable
# in API/dashboard paths. Remove `--ignore-vuln` once an upstream fix releases.
security:
	$(PYTHON) -m pip_audit -r requirements-dev.txt --progress-spinner off --ignore-vuln CVE-2026-137940
	$(PYTHON) -m bandit -q -r src scripts api -ll

check: lint test

demo:
	$(PYTHON) scripts/art_quickstart.py --fast

dashboard:
	$(PYTHON) -m uvicorn api.main:app --host 127.0.0.1 --port 8501 --no-proxy-headers --no-server-header

data:
	$(PYTHON) scripts/preprocess.py --dataset all

data-smoke:
	$(PYTHON) scripts/preprocess.py --dataset ember --max-samples 2000 \
		--output-dir $(SMOKE_DIR)/ember --force --jobs 1
	$(PYTHON) scripts/preprocess.py --dataset cicids2017 --max-samples 2000 \
		--output-dir $(SMOKE_DIR)/cicids2017 --force

eda:
	$(PYTHON) scripts/eda_datasets.py --dataset all

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache
	find . -path ./$(VENV) -prune -o -type d -name __pycache__ -prune -exec rm -rf {} +

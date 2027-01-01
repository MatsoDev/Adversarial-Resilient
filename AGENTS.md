# AGENTS.md — repository map

Adversarial-Resilient Security Models (ARSM): defensive ML research on EMBER2018 static malware detection (with CIC-IDS-2017 preprocessing/EDA retained) covering baselines, constrained feature-space adversarial attacks (FGSM/PGD/CW-L2), surrogate transfer evaluation, and multi-stage defenses (Sprints 9–12). Release **`v1.0.0 · Sprint 16`** (`dashboard/web/release.js`) is served by FastAPI at `/dashboard/` as a bilingual (EN/AR RTL) pure-HTML/CSS/SVG workbench under strict self-only CSP.

**Current research state:** M1 is **blocked** (`92.5778%` GPU / `92.18%` extended / `90.9467%` CPU operating-validation `< 93%`; official `200,000`-row EMBER2018 test split unopened). Phase 2 artifacts are `candidate_exploratory` (`baseline_frozen: false`). M4 is **`below_target`** (`91%`). Real black-box transfer is pending. `Alert ≠ Malware`, `unavailable != clean`, feature-space only. `POST /predict`, `POST /upload`, and `GET /v1/baseline` enforce `FrozenBaseline(..., require_frozen=True)` (HTTP `503`).

## Read first

1. [`README.md`](README.md) — overview, quick start, status.
2. [`docs/README.md`](docs/README.md) — documentation index (every surviving doc is linked here).
3. [`docs/development.md`](docs/development.md) — setup, verification, API/dashboard/Compose, `curl` checks, troubleshooting.
4. [`docs/how_to_reproduce.md`](docs/how_to_reproduce.md) — clean-checkout reproduction of tests, attacks, defenses, and latency benchmarks.
5. [`docs/configuration.md`](docs/configuration.md) — env vars, dataset resolution, Compose ports.
6. [`docs/testing.md`](docs/testing.md) — test layout, conventions, optional real-data checks.
7. [`docs/project-structure.md`](docs/project-structure.md) & [`docs/architecture.md`](docs/architecture.md) — directory layout, dependency direction, data flows.
8. [`docs/data/README.md`](docs/data/README.md) — dataset locations, preprocessing/EDA, loaders.
9. [`docs/DECISIONS.md`](docs/DECISIONS.md) — enduring ADRs.
10. [`docs/progress.md`](docs/progress.md) — milestone status and pending external actions.
11. [`docs/security/SECURITY_AUDIT.md`](docs/security/SECURITY_AUDIT.md) — active controls, resolved findings, open residuals.

## Commands (repo root)

```bash
make setup PY=python3.11          # create .venv, install pinned deps + CPU torch
make lint                         # ruff check + ruff format --check (mirrors CI)
make format                       # rewrite files with ruff format
make test                         # pytest (synthetic fixtures; no datasets needed)
make coverage                     # pytest + line/branch coverage (85% floor)
make check                        # lint + test
make security                     # pip-audit + bandit -ll
make js-check                     # node --check over dashboard/web/*.js
make js-test                      # Node helper tests with coverage
make docker-build docker-scan     # build + Trivy scan (fixed HIGH/CRITICAL)
make demo                         # scripts/art_quickstart.py --fast (MNIST)
make data / make data-smoke / make eda
make dashboard                    # FastAPI + HTML dashboard on 127.0.0.1:8501
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000
python -m scripts.generate_training_demo
python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py tests/test_results_docs_consistency.py -q
```

CI (`.github/workflows/ci.yml`) runs `make lint`, `make js-check`, `make js-test`, `make coverage` (Python 3.11/3.12), `make security`, Docker build + Trivy scan, and Node 22 headless Chromium E2E.

## Architectural & Security Rules

- **Dependency direction:** `api/`, `dashboard/`, `scripts/`, `tests/` may import `src/`; `src/` must never import them. `api/` and `dashboard/` do not import each other.
- **Paths & seeds:** `src/config.py` and `src/utils/seed.py`. **Shared sampling:** `src/models/sampling.py`.
- **Canonical placement:** reusable library code → `src/<concern>/`; runnable CLIs → `scripts/`; flat tests → `tests/test_<area>.py` (use `tmp_path`); docs → `docs/` (linked from `docs/README.md`).
- **UI & CSP (`dashboard/web/`):** Pure HTML/CSS/JS + pure-SVG empirical charts (plus one 2D `<canvas>` bar chart on `research.html`; no Canvas 3D, no WebGL, no `assets/` illustrations, no `visuals.css`, no external URLs/CDNs, no inline `<script>`/`<style>`/`style="..."`/`on*=`, no hard-coded hex/rgb/hsl outside `theme.css`). Every JS button has `type="button"`. Maintain ARIA labels, keyboard controls, and `prefers-reduced-motion`.
- **No legacy UI/extras:** Do not reintroduce Streamlit (`dashboard/app.py`), `requirements-legacy.txt`, `requirements-cleverhans.txt`, or `notebooks/`.
- **Docs integrity:** `tests/test_docs_links.py` enforces valid relative links and 100% reachability from `docs/README.md`. `tests/test_results_docs_consistency.py` guards measured tables in `docs/sprint{9,10,11,13}_report.md` and `docs/comparison_report_v1.md`.

## Hard Constraints

- **Python 3.11–3.12 only**; CPU-compatible defaults (torch/torchvision pinned in `requirements-torch.txt` with scoped index; never replace pinned CPU wheels).
- **Never commit** datasets, model weights/metadata, `.env`, or `mlruns/`.
- **Generated / measured files — never hand-edit:** `docs/results/*.json`, `docs/data/eda_report.md`, `docs/data/manifests/*.json`, `docs/figures/art_*.png`, `docs/figures/data_*.png`, `docs/figures/sprint*.png`, `docs/sprint8_reviewed_scalar_policy.json`, `docs/sprint5_size_probe_policy.json`.
- **Tests never write into `docs/`**; real-data tests skip unless `RUN_REAL_DATA_TESTS=1`.
- **Style:** ruff (`line-length = 100`), `ruff format`, logging instead of print in library code.
- **Safety:** defensive research only — public feature datasets only, no live malware ([`docs/threat_model_v1.0.md`](docs/threat_model_v1.0.md)).
- **Runtime quirks:** `mlflow==3.19.0` requires `MLFLOW_ALLOW_FILE_STORE=true` for local `mlruns/`; native Uvicorn does not load `.env` automatically; keep `--no-proxy-headers` and loopback binds (`127.0.0.1`) unless behind TLS + auth + rate limiting; `PREDICTION_API_TOKEN` (`≥ 32` chars) + frozen `models/sprint4/baseline_v1` required for prediction.
- **Git:** Conventional Commits; follow [`CONTRIBUTING.md`](CONTRIBUTING.md).

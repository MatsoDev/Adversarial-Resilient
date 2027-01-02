# AGENTS.md — repository map

Adversarial-Resilient Security Models (ARSM): defensive ML research on EMBER2018 static malware detection (with CIC-IDS-2017 preprocessing/EDA retained) covering baselines, constrained feature-space adversarial attacks (FGSM/PGD/CW-L2), surrogate transfer evaluation, and multi-stage defenses (Sprints 9–12). FastAPI serves read-only `/v1/*` research artifacts, `/detect`, and token-gated frozen-model prediction endpoints (the former `/dashboard/` UI has been removed).

**Current research state:** Two-domain Colab Pro GPU reset complete on `feat/colab-two-domain-reset` (prior EMBER-only Phase 2 archived at `git tag archive/ember-only-v1`). **Phase 1 (`EMBER2018`):** `LightGBM` passed M1 (`94.6711%` op-val → **`96.8565%` single-shot official `200,000`-row test**); PyTorch neural candidates stayed `< 93%` (`91.2178%` GPU / `92.18%` extended / `90.9467%` CPU), so FastAPI `POST /predict`, `POST /upload`, and `GET /v1/baseline` still enforce `FrozenBaseline(..., require_frozen=True)` (HTTP `503`). Converged `TabularCNN` surrogate (`86.7733%`), `n=1,000 × 3` seeds attacks + CleverHans `4.0.0` cross-check, and regenerated `adversarial_ember_v1` (`n=1,000`) are banked in `docs/results/phase1_ember_gpu/`. **Phase 2 (`CIC-IDS-2017`):** Full deduplicated `77`-dim suite across `stratified`, `chronological_per_file`, and `day_holdout` (unseen Fri-PM drop to `48.27%–67.59%`), Madry AT, 3-family ensemble/transfer, distillation check (rejected), sanitizer/detector/BPDA, and fail-closed 8-config `DefensePipeline` ablation are banked in `docs/results/phase2_cicids_gpu/`. `Alert ≠ Malware/Attack`, `unavailable != clean`, `problem_space_validated: false`.

## Read first

1. [`README.md`](README.md) — overview, quick start, status.
2. [`docs/README.md`](docs/README.md) — documentation index (every surviving doc is linked here).
3. [`docs/development.md`](docs/development.md) — setup, verification, API serving, `curl` checks, troubleshooting.
4. [`docs/how_to_reproduce.md`](docs/how_to_reproduce.md) — clean-checkout reproduction of tests, attacks, defenses, and latency benchmarks.
5. [`docs/configuration.md`](docs/configuration.md) — env vars and dataset resolution.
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
make demo                         # scripts/art_quickstart.py --fast (MNIST)
make data / make data-smoke / make eda
make serve                        # FastAPI API on 127.0.0.1:8000
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-server-header
python -m scripts.generate_training_demo
python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py tests/test_results_docs_consistency.py -q
```

CI (`.github/workflows/ci.yml`) runs `make lint`, Sprint 14 regression fixtures, `make coverage` (Python 3.11/3.12), and `make security`.

## Architectural & Security Rules

- **Dependency direction:** `api/`, `scripts/`, `tests/` may import `src/`; `src/` must never import them.
- **Paths & seeds:** `src/config.py` and `src/utils/seed.py`. **Shared sampling:** `src/models/sampling.py`.
- **Canonical placement:** reusable library code → `src/<concern>/`; runnable CLIs → `scripts/`; flat tests → `tests/test_<area>.py` (use `tmp_path`); docs → `docs/` (linked from `docs/README.md`).
- **No legacy UI/extras:** The former `dashboard/` UI, Streamlit (`dashboard/app.py`), `requirements-legacy.txt`, `requirements-cleverhans.txt`, `notebooks/`, and container/Compose configuration (`Dockerfile`, `docker-compose.yml`) are removed/excluded.
- **Docs integrity:** `tests/test_docs_links.py` enforces valid relative links and 100% reachability from `docs/README.md`. `tests/test_results_docs_consistency.py` guards measured tables in `docs/sprint8_phase1_report.md`, `docs/phase2_cicids_report.md`, `docs/sprint13_report.md`, and `docs/progress.md`.

## Hard Constraints

- **Python 3.11–3.12 only**; CPU-compatible defaults (torch/torchvision pinned in `requirements-torch.txt` with scoped index; never replace pinned CPU wheels).
- **Never commit** datasets, model weights/metadata, `.env`, or `mlruns/`.
- **Generated / measured files — never hand-edit:** `docs/results/*.json`, `docs/data/eda_report.md`, `docs/data/manifests/*.json`, `docs/figures/art_*.png`, `docs/figures/data_*.png`, `docs/figures/sprint*.png`, `docs/sprint8_reviewed_scalar_policy.json`, `docs/sprint5_size_probe_policy.json`.
- **Tests never write into `docs/`**; real-data tests skip unless `RUN_REAL_DATA_TESTS=1`.
- **Style:** ruff (`line-length = 100`), `ruff format`, logging instead of print in library code.
- **Safety:** defensive research only — public feature datasets only, no live malware ([`docs/threat_model_v1.0.md`](docs/threat_model_v1.0.md)).
- **Runtime quirks:** `mlflow==3.19.0` requires `MLFLOW_ALLOW_FILE_STORE=true` for local `mlruns/`; native Uvicorn does not load `.env` automatically; keep `--no-proxy-headers` and loopback binds (`127.0.0.1`) unless behind TLS + auth + rate limiting; `PREDICTION_API_TOKEN` (`≥ 32` chars) + frozen `models/sprint4/baseline_v1` required for prediction.
- **Git:** Conventional Commits; follow [`CONTRIBUTING.md`](CONTRIBUTING.md).

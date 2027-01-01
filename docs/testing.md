# Testing guide

How the test suite is organized and run. Commands match CI (`.github/workflows/ci.yml`). See [development](development.md) for setup and [configuration](configuration.md) for env vars.

## Quick Commands

```bash
make test                 # full pytest suite (synthetic fixtures; no datasets needed)
make coverage             # pytest + line/branch coverage (fail_under = 85%)
make lint                 # ruff check + ruff format --check
make js-check             # node --check over dashboard/web/*.js
make js-test              # Node helper tests with coverage (tests/js/*.test.mjs)
make security             # pip-audit + bandit -ll
make check                # lint + test
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000  # headless Chromium CDP (Node 22+)
```

Focused runs:
```bash
.venv/bin/python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py tests/test_results_docs_consistency.py -q
.venv/bin/python -m pytest tests/test_sprint14_e2e_fixtures.py -q
.venv/bin/python -m pytest tests/test_api_security.py tests/test_artifact_security.py tests/test_defense_integrity.py tests/test_manifest_security.py -q
```

## Key Test Groups (Flat `tests/test_<area>.py`)

- **Architecture, docs & hygiene:** `test_architecture.py` (dependency direction), `test_docs_links.py` (relative links + reachability from `docs/README.md`), `test_repository_hygiene.py` (ignore policy), `test_results_docs_consistency.py` (Sprint 9–13 JSON & Markdown table drift guards).
- **Data & preprocessing:** `test_data_ember.py`, `test_data_cicids.py`, `test_data_loader.py`, `test_preprocessing.py`, `test_preprocess_cli.py`, `test_eda_cli.py`, `test_data_resolution.py`, `test_manifest_security.py`.
- **Models, training & export:** `test_models.py`, `test_model_sampling.py`, `test_seed.py`, `test_config.py`, `test_binary_metrics.py`, `test_sprint3.py`, `test_sprint4.py`, `test_art_metrics.py`, `test_art_quickstart_smoke.py`.
- **Attacks & transfer:** `test_attacks.py` (3 optional CleverHans cases skip without `CLEVERHANS_TORCH_PATH`), `test_run_attacks_cli.py`, `test_transfer.py`.
- **Defenses & integrity:** `test_defense_integrity.py`, `test_sprint12_pipeline.py`, `test_sprint_cli_runners.py`, `test_sprint14_e2e_fixtures.py` (28 synthetic E2E fixtures).
- **API & security:** `test_api_security.py`, `test_artifact_security.py`, `test_prediction_streaming.py`, `test_security_config.py`, `test_web_security.py`.
- **Dashboard UI:** `test_html_dashboard.py`, `test_training_demo.py`, `test_journey.py`, `test_attacks_ui.py`, `test_transfer_ui.py`, `test_sprint4_ui.py`, `test_dashboard_presentation.py`, `test_dashboard_ux.py`, `tests/js/*.test.mjs`, `tests/e2e/verify_dashboard.mjs`.
- **Optional real-data checks (skipped unless `RUN_REAL_DATA_TESTS=1`):** `test_data_real_optional.py`, `test_sprint3_real.py`.

Shared helpers: `tests/data_fixtures.py`, `tests/ui_fixtures.py`, `tests/conftest.py` (Windows torch import-order guard).

## Conventions

1. **Dataset-free by default:** Use `tests/data_fixtures.py`; never depend on raw datasets or network downloads.
2. **Never write into `docs/`:** Use `tmp_path`, `output_dir`, and `--output-dir`.
3. **Controlled clocks for rate-limit tests:** Patch only the prediction module clock; never `sleep()` across windows.
4. **Docs contract:** Relative Markdown targets and reachability from `docs/README.md` are checked by `tests/test_docs_links.py` (anchors/external URLs/fenced code skipped).
5. **CI triggers:** Runs on every PR and on pushes to `main` (Python `3.11`/`3.12`, Node `20`, E2E on Node `22`). Docker job uses SHA-pinned Buildx + BuildKit cache (`push: false`) and digest-pinned Trivy (`--ignore-unfixed`).

## Optional Real-Data & CleverHans Runs

```bash
# Local datasets (requires EMBER2018 & CIC-IDS-2017 directories)
RUN_REAL_DATA_TESTS=1 .venv/bin/python -m pytest tests/test_data_real_optional.py tests/test_sprint3_real.py -q
.venv/bin/python scripts/preprocess.py --dataset all --verify-only

# Optional isolated torch-only CleverHans overlay
CLEVERHANS_TORCH_PATH="$PWD/data/external/cleverhans-torch" \
  .venv/bin/python -m pytest tests/test_attacks.py -k optional_cleverhans -q -rs
```

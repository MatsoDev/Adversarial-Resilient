# Configuration reference

Settings actually read by the application, scripts, and Docker Compose. Paths and seed defaults live in [`src/config.py`](../src/config.py). For setup see [development](development.md); for datasets see [data guide](data/README.md).

## Dataset Source Precedence

```text
CLI --source (or --ember-source / --cicids-source)
  > EMBER_DATA_DIR / CICIDS_DATA_DIR
  > data/raw/EMBER-Dataset or data/raw/CIC-IDS-Dataset
  > ~/Documents/EMBER-Dataset or ~/Documents/CIC-IDS-Dataset
```

## Environment Variables

| Variable | Required | Default | Read by | Purpose |
|---|---|---|---|---|
| `EMBER_DATA_DIR` | No | Precedence above | `src.config.resolve_ember_source()` | Raw EMBER2018 v2 directory |
| `CICIDS_DATA_DIR` | No | Precedence above | `src.config.resolve_cicids_source()` | Raw CIC-IDS-2017 directory (8 CSVs) |
| `API_ALLOWED_HOSTS` | No | `localhost,127.0.0.1,api,testserver` | `api/main.py` | Comma-separated `Host` allowlist (read at startup) |
| `API_DOCS_ENABLED` | No | `true` | `api/main.py` | `0/false/no/off` disables `/docs`, `/redoc`, `/openapi.json` |
| `PREDICTION_API_TOKEN` | Auth routes | Unset (`503`) | `api/prediction.py` | Bearer token (`≥ 32` non-whitespace chars) for `/v1/baseline`, `/predict`, `/detect`, `/upload`, `/history`, `/report` |
| `BIND_ADDR` | No | `127.0.0.1` | Docker Compose | Host bind interface (do not set `0.0.0.0` without TLS + auth) |
| `API_PORT` / `DASHBOARD_PORT` / `MLFLOW_PORT` | No | `8000` / `8501` / `5000` | Docker Compose | Host ports mapped to containers |
| `MLFLOW_ALLOW_FILE_STORE` | Local `mlruns/` | Set `true` by scripts/Compose | Demo, training, MLflow | Explicit opt-in for local file store (`mlflow==3.19.0`) |
| `RUN_REAL_DATA_TESTS` | No | Unset (skipped) | `tests/test_data_real_optional.py`, `test_sprint3_real.py` | Set `1` to enable 3 local-dataset tests |
| `CLEVERHANS_TORCH_PATH` | Optional tests | Unset | `tests/test_attacks.py` | Trusted directory for optional torch-only CleverHans cross-check |
| `CUBLAS_WORKSPACE_CONFIG` | Opt-in CUDA | `:4096:8` | `src/models/tuning.py` | CUDA determinism setting (not needed on CPU/serving/CI) |

Notes:
- HTML dashboard uses same-origin HTTP requests and ignores legacy `API_URL`.
- Native Uvicorn does **not** load `.env` automatically; export settings or pass `--env-file .env`. Keep `--no-proxy-headers` so `X-Forwarded-For` cannot spoof the per-socket-peer rate limiter (`30 req/60 s`).
- `.env` and `.env.*` are gitignored; copy [`.env.example`](../.env.example) once and never commit real tokens.

## Central Path Constants (`src/config.py`)

| Constant | Location |
|---|---|
| `ROOT` / `RAW_DIR` / `PROCESSED_DIR` | Repo root, `data/raw/`, `data/processed/` (gitignored) |
| `MODELS_DIR` / `FROZEN_BASELINE_DIR` / `SPRINT11_MODELS_DIR` | `models/`, `models/sprint4/baseline_v1/`, `models/sprint11/` (gitignored) |
| `BASELINE_RESULTS_DIR` / `ATTACK_RESULTS_DIR` | `docs/results/baselines/`, `docs/results/attacks/` (gitignored local outputs) |
| `PREDICTION_HISTORY_PATH` | `data/external/prediction_history.sqlite3` (POSIX `0o600`, `schema_migrations` v1) |
| `FIGURES_DIR` / `RESULTS_DIR` / `DATA_MANIFESTS_DIR` | `docs/figures/`, `docs/results/`, `docs/data/manifests/` |
| `SEED` | `42` (used by `src.utils.seed.set_seed()`) |

## Examples

```bash
# Disable OpenAPI docs on non-default port
API_DOCS_ENABLED=false .venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8001 --no-proxy-headers

# Run optional local-dataset tests
RUN_REAL_DATA_TESTS=1 .venv/bin/python -m pytest tests/test_data_real_optional.py tests/test_sprint3_real.py -q
```

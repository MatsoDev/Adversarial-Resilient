# Development guide

Run commands from the repository root. See [configuration](configuration.md) for environment variables and [testing](testing.md) for test conventions.

> **Security & Gate Baseline:** Best baseline candidates remain below the **93%** M1 freeze gate (**92.5778%** GPU / **92.18%** extended / **90.9467%** CPU operating-validation; official **200,000-row** EMBER2018 test split unopened). `POST /predict`, `POST /upload`, and `GET /v1/baseline` intentionally return HTTP **503** until a verified `models/sprint4/baseline_v1` bundle and `PREDICTION_API_TOKEN` (`≥ 32` non-whitespace chars) are provisioned. All services bind to loopback (`127.0.0.1`) by default and have no built-in login; never set `BIND_ADDR=0.0.0.0` without TLS, authentication, and distributed rate limiting.

## Prerequisites & Setup

- **OS / Python:** Linux or Windows; Python **3.11 or 3.12 only** (CPU `torch`/`torchvision` pins have no native macOS wheels on the configured index).
- **Disk:** ~3 GB for `.venv` + MNIST demo; full dataset storage estimates are in the [data guide](data/README.md).
- **Optional tools:** GNU Make, Node **20+** (`make js-check`, `make js-test`), Node **22+** (headless Chromium E2E), Docker Engine + Compose v2.

```bash
# Linux with Make (PY=python3.11 or PY=python3.12)
make setup PY=python3.11

# Windows or without Make (creates/reuses .venv, installs pinned deps + CPU torch)
python scripts/setup_environment.py          # add --check-only to verify without installing
```

Activate with `source .venv/bin/activate` (Linux) or `.\.venv\Scripts\Activate.ps1` (PowerShell), or invoke `.venv/bin/python` directly.

## Verification & Quality Checks

| Command | Purpose |
|---|---|
| `make lint` | Ruff lint + format check (mirrors CI) |
| `make format` | Rewrite files with `ruff format` |
| `make check` | `make lint` + `pytest` |
| `make coverage` | Pytest with line/branch coverage (`fail_under = 85%`) |
| `make js-check` | `node --check` over `dashboard/web/*.js` |
| `make js-test` | Node helper tests with coverage |
| `make security` | `pip-audit` (waives unfixed `pillow==13.0.0` `CVE-2026-137940`) + `bandit -ll` |
| `make docker-build docker-scan` | Build image + Trivy scan of fixed `HIGH`/`CRITICAL` |
| `node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000` | Headless Chromium CDP checks against a running server (Node 22+) |
| `make clean` | Delete `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `__pycache__` (keeps `mlruns/`) |

Without Make: `python -m ruff check src scripts tests api dashboard`, `python -m ruff format --check src scripts tests api dashboard`, `python -m pytest`. See [testing](testing.md) for focused runs and skip reasons.

## Run API & Dashboard (No Docker)

```bash
# Option A: port 8000 (Linux/Windows; keep --no-proxy-headers)
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers

# Option B: port 8501 (Make shortcut)
make dashboard
```

Open **`http://127.0.0.1:8000/dashboard/`** (confirm **`v1.0.0 · Sprint 16`**). Native Uvicorn does **not** load `.env` automatically; export env vars or pass `--env-file .env`. Optional MLflow UI (`mlflow==3.19.0` requires explicit opt-in for local file stores):

```bash
MLFLOW_ALLOW_FILE_STORE=true .venv/bin/python -m mlflow ui --host 127.0.0.1 --port 5000 --backend-store-uri ./mlruns
```

### Quick API Verification (`curl`)

```bash
# Unauthenticated liveness & read-only artifact routes
curl -sSf http://127.0.0.1:8000/health
curl -sSf http://127.0.0.1:8000/v1/status | python3 -m json.tool | head -n 30
curl -sSf http://127.0.0.1:8000/v1/runs | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/attacks | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/transfers | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/threat-context | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/defenses | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/latency | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/reports/final-threat-analysis | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/figures/sprint12_ablation | head -c 200; echo
```

Authenticated checks (export `PREDICTION_API_TOKEN` with `≥ 32` non-whitespace chars; never commit real tokens):

```bash
TOKEN="$PREDICTION_API_TOKEN"
# Frozen baseline status (expects HTTP 503 while M1 is blocked)
curl -i -H "Authorization: Bearer ${TOKEN}" http://127.0.0.1:8000/v1/baseline

# Synthetic 2,381-dim zero payload for smoke-testing /detect (NOT a real PE)
python3 -c '
import json
print(json.dumps({
    "representation": "scaled",
    "preprocessing_id": "18314d68ea1d7f587f54c67d482d7a80cea370e21d22fff541513d70b522181d",
    "feature_schema_sha256": "2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1",
    "rows": [[0.0] * 2381]
}))
' > /tmp/detect_smoke.json
curl -sS -X POST http://127.0.0.1:8000/detect \
  -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" \
  --data-binary @/tmp/detect_smoke.json

# Gated /predict and /upload (add "model_version": "baseline_v1"; expects HTTP 503 while M1 is blocked)
python3 -c '
import json
print(json.dumps({
    "model_version": "baseline_v1",
    "representation": "scaled",
    "preprocessing_id": "18314d68ea1d7f587f54c67d482d7a80cea370e21d22fff541513d70b522181d",
    "feature_schema_sha256": "2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1",
    "rows": [[0.0] * 2381]
}))
' > /tmp/predict_smoke.json
curl -i -X POST http://127.0.0.1:8000/predict -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" --data-binary @/tmp/predict_smoke.json
curl -i -X POST http://127.0.0.1:8000/upload  -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" --data-binary @/tmp/predict_smoke.json

# History (legacy vs paginated) & CSV/PDF export (invalid format -> 422)
curl -sS -H "Authorization: Bearer ${TOKEN}" http://127.0.0.1:8000/history
curl -sS -H "Authorization: Bearer ${TOKEN}" "http://127.0.0.1:8000/history?limit=10&offset=0"
curl -sS -H "Authorization: Bearer ${TOKEN}" "http://127.0.0.1:8000/report?format=csv" -o /tmp/prediction_history.csv
curl -sS -H "Authorization: Bearer ${TOKEN}" "http://127.0.0.1:8000/report?format=pdf" -o /tmp/prediction_report.pdf
rm -f /tmp/detect_smoke.json /tmp/predict_smoke.json
```

*Advisory invariant:* `"An adversarial alert does not prove malware."` Never interpret `detector_status: "unavailable"` or `detector_alert: null` as `"clean"` or `"safe"`. Local model bundles under `models/sprint9/`–`sprint11/` are verified on load by `src/defenses/integrity.py` (canonical filenames, symlink containment, size caps, SHA-256) and fail closed when absent or tampered.

## Run the Docker Compose Stack

```bash
cp .env.example .env                    # never commit or overwrite an existing .env
# Optionally set PREDICTION_API_TOKEN=<32+ random chars> in .env
docker compose up --build -d
docker compose ps
docker compose logs -f api mlflow
docker compose down                     # preserves named prediction-history volume
```

Published loopback endpoints (`${BIND_ADDR:-127.0.0.1}`, `no-new-privileges:true`, `cap_drop: ALL`, `pids_limit: 512`):
- **API & Dashboard:** `http://127.0.0.1:8000/dashboard/` (`./docs:ro`, `./models:ro`, `prediction-history` volume; no `./mlruns` mount).
- **MLflow:** `http://127.0.0.1:5000/health` (`MLFLOW_ALLOW_FILE_STORE=true`, `./mlruns`). Currently pinned at `v3.17.2@sha256:2cc40b320899...` until refreshed on a Docker-enabled host.

See [Compose configuration](configuration.md#env-and-docker) for ports and variables.

## Offline Tooling Demo, Training Trace & Data Pipeline

- **ART MNIST demo:** `make demo` (or `python scripts/art_quickstart.py --fast`) downloads ~60 MB MNIST and writes [JSON results](results/art_quickstart_results.json), [sample images](figures/art_samples.png), [accuracy curves](figures/art_accuracy_vs_eps.png), and local MLflow runs. For isolated checks run `python -m pytest tests/test_art_quickstart_smoke.py`; callers can pass `output_dir` to `run_demo()`. Current `eval_attack()` defines ASR over clean-correct rows (empty denominator → `null`); historical MNIST JSON retains overall adversarial error rate under the ASR label.
- **Training demo trace:** `python -m scripts.generate_training_demo` regenerates `docs/results/training_demo_trace.json` for `/dashboard/training-demo.html` (offline educational `TabularMLP` walkthrough, not the frozen baseline). Pass `--synthetic` for generated vectors or `--output <path>` for isolated runs.
- **Data pipeline:** See [data guide](data/README.md) for EMBER2018 / CIC-IDS-2017 preprocessing, source resolution, checksums, and EDA. Verify processed arrays with `python scripts/preprocess.py --dataset all --verify-only`.

## Troubleshooting

| Problem | Likely Cause / Resolution |
|---|---|
| Setup rejects Python version | Select Python 3.11 or 3.12 explicitly (`make setup PY=python3.11`). |
| Ruff, pytest, or MLflow imports fail | Use `.venv` and re-run `python scripts/setup_environment.py`. |
| Port `8000` in use | Pass `--port 8001` or set `API_PORT=8001` in `.env`. |
| `POST /predict`, `/upload`, or `GET /v1/baseline` returns `503` | Expected while M1 is blocked (`< 93%`), or token unset/`< 32` chars. Never bypass `FrozenBaseline(..., require_frozen=True)`. |
| `POST /detect` returns `200` with `detector_status: "unavailable"` | Local ignored `models/sprint11/` bundle absent or failed SHA-256 check; run `.venv/bin/python -m scripts.run_sprint11_defenses`. |
| `401 Unauthorized` | Missing/mismatched `Authorization: Bearer <token>`; native Uvicorn does not auto-load `.env`. |
| `400 Invalid Host header` | Host not in `API_ALLOWED_HOSTS`. |
| `408` / `413` / `415` / `422` / `429` | Body timeout (`15 s`), `> 2 MiB`, wrong `Content-Type`, bad JSON/bounds/hashes (`1–32 × 2,381` finite numbers), or `> 30 req/60 s`. Inspect `detail` and `Retry-After`. |
| `GET /report?format=xml` returns `422` | Only `format=csv` (default) and `format=pdf` are supported. |
| `docker compose up` fails on missing `.env` | Run `cp .env.example .env` first. |
| `docker build` / `make docker-scan` cannot connect to daemon | Start Docker daemon before scanning or refreshing the `mlflow` digest. |
| `pip-audit` flags `pillow==13.0.0` (`CVE-2026-137940`) | Upstream-unfixed (`Fix Versions: none`, unreachable in API paths); explicitly waived via `--ignore-vuln CVE-2026-137940` in `Makefile` until an upstream fix releases. |
| Windows clone fails with long paths | Run `git config --system core.longpaths true` from an elevated prompt, then clone again. |
| MNIST mirror returns 404 | Torchvision retries with its fallback mirror. |
| Preprocessing cannot find files or runs out of space | Check source resolution and disk estimates in the [data guide](data/README.md). |

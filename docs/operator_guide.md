# Operator Guide — Local & Docker Compose Deployment

**Scope:** Operating the **Adversarial-Resilient Security Models** FastAPI service, bilingual HTML/CSS/JS dashboard, standalone `/detect` check, gated prediction/audit routes, offline runners, and troubleshooting (reflecting M5 freeze `fee4ecc` plus post-Sprint-14 commits `7f26982` and `c54ceb4`).

> **Security & Gate Baseline**
> - **M1 freeze gate enforced:** Best candidates remain below `93%` (`92.5778%` GPU / `90.9467%` CPU; official EMBER2018 `200,000`-row test split unopened). `POST /predict`, `POST /upload`, and `GET /v1/baseline` **intentionally return HTTP `503`** until a verified `models/sprint4/baseline_v1` bundle is provisioned.
> - **Loopback only by default:** The artifact routes, dashboard, and MLflow have **no built-in login**. Never set `BIND_ADDR=0.0.0.0` without an external TLS reverse proxy, multi-user authentication, and distributed rate limiting.
> - **Never commit secrets or data:** Keep `.env`, `PREDICTION_API_TOKEN`, datasets, model weights, and `mlruns/` out of Git.

---

## 1. Prerequisites

- **OS:** Linux or Windows (Python `3.11` or `3.12` only; CI runs both).
- **Disk:** ~3 GB for `.venv` + MNIST tooling demo; ~10 GB raw + ~7.6 GB processed if running full EMBER2018 locally.
- **Optional:** GNU Make, Node `22+` (for `make js-check`, `make js-test`, and headless Chromium E2E), Docker Engine + Compose v2 (for containerized stack).
- **Legacy Streamlit note (commit `c54ceb4`):** The primary UI is plain HTML/CSS/JS served by FastAPI. The archived Streamlit reference (`dashboard/app.py`) lives separately in `requirements-legacy.txt` and is **not** installed by default.

---

## 2. Clean Local Startup (No Docker)

```bash
# 1. Create virtual environment and install pinned CPU dependencies
make setup PY=python3.11
# (On Windows or without Make: python scripts/setup_environment.py)

# 2. Optional: export a local research bearer token (>= 32 non-whitespace chars)
export PREDICTION_API_TOKEN="REPLACE_WITH_32_PLUS_CHAR_RANDOM_TOKEN"

# 3. Start API + HTML dashboard on loopback (strictly keep --no-proxy-headers)
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open **`http://127.0.0.1:8000/dashboard/`** (note: `dashboard/web/release.js` reads `v0.8.0 · Sprint 08` pending Sprint 16 release tagging). Native Uvicorn does **not** load `.env` automatically; export environment variables or pass `--env-file .env`.

Optional local MLflow UI (requires explicit file-store opt-in on `mlflow==3.19.0`):

```bash
MLFLOW_ALLOW_FILE_STORE=true .venv/bin/python -m mlflow ui --host 127.0.0.1 --port 5000 --backend-store-uri ./mlruns
```

---

## 3. Docker Compose Startup

```bash
# 1. Copy the template once (never commit .env; never overwrite an existing .env)
cp .env.example .env

# 2. Optionally add PREDICTION_API_TOKEN=<32+ random chars> to .env

# 3. Build and launch api, dashboard, and mlflow on loopback
docker compose up --build -d

# 4. Inspect status and logs
docker compose ps
docker compose logs -f api dashboard mlflow

# 5. Stop cleanly (preserves named prediction-history volume)
docker compose down
```

### Default Published Loopback Endpoints

| Service | Default URL | Notes |
|---|---|---|
| `api` | `http://127.0.0.1:8000/health` | Same FastAPI app; mounts `./docs:ro`, `./models:ro`, `prediction-history` volume (no `./mlruns` mount) |
| `dashboard` | `http://127.0.0.1:8501/dashboard/` | Same FastAPI app; mounts `./dashboard:ro`, `./docs:ro`, `./models:ro`, `prediction-history` volume |
| `mlflow` | `http://127.0.0.1:5000/health` | `MLFLOW_ALLOW_FILE_STORE=true`; mounts `./mlruns`. Currently pinned at `v3.17.2@sha256:2cc40b320899...` until refreshed on a running Docker daemon |

Hardening flags active on all three Compose services: `no-new-privileges:true`, `cap_drop: ALL`, `pids_limit: 512`, and `${BIND_ADDR:-127.0.0.1}` host binding.

---

## 4. Environment Variables Summary

Full reference: [`docs/configuration.md`](configuration.md). Key runtime variables:

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `EMBER_DATA_DIR` / `CICIDS_DATA_DIR` | No | CLI > env > `data/raw/*` > `~/Documents/*` | Raw dataset directories (read in place) |
| `PREDICTION_API_TOKEN` | For auth routes | Unset (`503`) | Bearer token (`≥ 32` non-whitespace chars) for `/v1/baseline`, `/predict`, `/upload`, `/detect`, `/history`, `/report` |
| `API_ALLOWED_HOSTS` | No | `localhost,127.0.0.1,api,testserver` | `Host` header allowlist |
| `API_DOCS_ENABLED` | No | `true` | Set `false` to hide `/docs`, `/redoc`, `/openapi.json` |
| `BIND_ADDR` | No | `127.0.0.1` | Compose host bind interface |
| `API_PORT` / `DASHBOARD_PORT` / `MLFLOW_PORT` | No | `8000` / `8501` / `5000` | Compose host ports |
| `MLFLOW_ALLOW_FILE_STORE` | For local `mlruns/` | `true` in scripts/Compose | Explicit opt-in for local MLflow file store |
| `RUN_REAL_DATA_TESTS` | No | Unset (skipped) | Set `1` to enable 3 local-dataset pytest checks |

---

## 5. Copy-Pasteable API Verification (`curl`)

### 5.1 Unauthenticated Liveness & Read-Only Artifact Routes

```bash
# Liveness
curl -sSf http://127.0.0.1:8000/health

# Live research-maturity flags
curl -sSf http://127.0.0.1:8000/v1/status | python3 -m json.tool | head -n 30

# Recorded Phase 1 runs, attacks, transfers, and threat context
curl -sSf http://127.0.0.1:8000/v1/runs | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/attacks | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/transfers | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/threat-context | head -c 400; echo

# Phase 2 defense reports & Sprint 13 TorchScript CPU latency benchmark
curl -sSf http://127.0.0.1:8000/v1/defenses | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/latency | head -c 400; echo

# Allowlisted Markdown report & base64 figure JSON
curl -sSf http://127.0.0.1:8000/v1/reports/final-threat-analysis | head -c 400; echo
curl -sSf http://127.0.0.1:8000/v1/figures/sprint12_ablation | head -c 200; echo
```

### 5.2 Authenticated Routes (Use Local Placeholder Token)

Set `TOKEN="$PREDICTION_API_TOKEN"` first. Never commit or paste real tokens.

```bash
# Check frozen baseline status (expects HTTP 503 while M1 is blocked)
curl -i -H "Authorization: Bearer ${TOKEN}" http://127.0.0.1:8000/v1/baseline

# Build a synthetic 2,381-dim zero payload for smoke-testing /detect (NOT a real PE!)
python3 -c '
import json
print(json.dumps({
    "representation": "scaled",
    "preprocessing_id": "18314d68ea1d7f587f54c67d482d7a80cea370e21d22fff541513d70b522181d",
    "feature_schema_sha256": "2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1",
    "rows": [[0.0] * 2381]
}))
' > /tmp/detect_smoke.json

# Standalone sanitizer + detector check (does NOT bypass M1 gate;
# returns HTTP 200 detector_status="unavailable", detector_alert=null if models/sprint11/ is absent)
curl -sS -X POST http://127.0.0.1:8000/detect \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  --data-binary @/tmp/detect_smoke.json

# Gated /predict and /upload (same shape + "model_version": "baseline_v1";
# expects HTTP 503 while models/sprint4/baseline_v1 is absent/unqualified)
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
curl -i -X POST http://127.0.0.1:8000/predict \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  --data-binary @/tmp/predict_smoke.json
curl -i -X POST http://127.0.0.1:8000/upload \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  --data-binary @/tmp/predict_smoke.json

# Audit history: legacy shape (no params) vs paginated/filtered (unavailable != clean)
curl -sS -H "Authorization: Bearer ${TOKEN}" http://127.0.0.1:8000/history
curl -sS -H "Authorization: Bearer ${TOKEN}" "http://127.0.0.1:8000/history?limit=10&offset=0"

# Export history reports (CSV default vs pure-Python stdlib %PDF-1.4; invalid format -> 422)
curl -sS -H "Authorization: Bearer ${TOKEN}" "http://127.0.0.1:8000/report?format=csv" -o /tmp/prediction_history.csv
curl -sS -H "Authorization: Bearer ${TOKEN}" "http://127.0.0.1:8000/report?format=pdf" -o /tmp/prediction_report.pdf
rm -f /tmp/detect_smoke.json /tmp/predict_smoke.json
```

*Advisory reminder:* `"An adversarial alert does not prove malware."` Never interpret `detector_status: "unavailable"` or `detector_alert: null` as `"clean"` or `"safe"`.

---

## 6. Dashboard Navigation & Integrity Notes

| Page | Path | Purpose |
|---|---|---|
| Overview / Journey | `/dashboard/` | Bilingual EN/AR (RTL) Phase 1 walkthrough, case catalogue (`50020`, `1614`), training demo link |
| Training Demo | `/dashboard/training-demo.html` | Offline educational before/during/after `TabularMLP` trace (`/v1/training-demo`) |
| Attack Explorer | `/dashboard/attacks.html` | 21 exploratory configs, CleverHans check, curves, norms, filters |
| Transfer & Realism | `/dashboard/transfer.html` | Surrogate transfer metrics, 4-layer realism gap, ATLAS/OWASP mappings |
| Defenses & Latency | `/dashboard/defenses.html` | 5-stage pipeline, 8-config ablation, adaptive vs. replay toggle, detector ROC, CPU TorchScript latency |
| Research & Controls | `/dashboard/research.html` | Datasets/models/reports viewer, gated `/predict`/`/upload`, standalone `/detect`, `/history` filters, CSV/PDF export |

Local model bundles under `models/sprint9/`, `models/sprint10/`, and `models/sprint11/` are verified automatically on load by **`src/defenses/integrity.py`** (commit `7f26982`: canonical filenames, symlink-resolved containment, size caps, and SHA-256 verification). Tampered or missing bundles fail closed (`Unavailable` per row in `DefensePipeline`; `detector_status: "unavailable"` on `POST /detect`).

---

## 7. Verification & Quality Commands

```bash
make lint                                                                  # ruff check + format --check
make js-check && make js-test                                              # JS syntax + unit tests
.venv/bin/python -m pytest tests/test_sprint14_e2e_fixtures.py -q          # 28 deterministic E2E fixtures
.venv/bin/python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py tests/test_results_docs_consistency.py -q
make coverage                                                              # full suite + line/branch coverage
make security                                                              # pip-audit + bandit (Pillow CVE-2026-137940 unfixed upstream)
```

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `POST /predict`, `/upload`, or `GET /v1/baseline` returns `503` | Token unset/short (`< 32` chars) **or** M1 baseline bundle missing/unqualified (`< 93%`) | Expected while M1 is blocked! For token setup, export `PREDICTION_API_TOKEN` (≥ 32 chars). Never bypass `FrozenBaseline(..., require_frozen=True)`. |
| `POST /detect` returns HTTP `200` with `detector_status: "unavailable"` | Local ignored `models/sprint11/` bundle absent or failed SHA-256 check | Run `.venv/bin/python -m scripts.run_sprint11_defenses` (requires processed EMBER `train` array) or inspect bundle integrity logs. |
| `401 Unauthorized` | Missing/mismatched `Authorization: Bearer <token>` | Verify exported token; remember native Uvicorn does not auto-load `.env`. |
| `400 Invalid Host header` | Host not in `API_ALLOWED_HOSTS` | Use `localhost`/`127.0.0.1` or explicitly configure `API_ALLOWED_HOSTS`. |
| `408` / `413` / `415` / `422` / `429` | Streaming timeout (`15 s`), body `> 2 MiB`, wrong `Content-Type`, bad JSON/bounds/hashes, or `> 30 req/60 s` | Inspect `detail` message and `Retry-After` header; ensure `rows` are `1–32 × 2,381` finite numbers. |
| `GET /report?format=xml` returns `422` | Unsupported export format | Only `format=csv` (default) and `format=pdf` are supported. |
| `docker compose up` fails on missing `.env` | `.env` intentionally uncommitted | Run `cp .env.example .env` first. |
| `docker build` / `make docker-scan` cannot connect to daemon | Docker Desktop / daemon stopped | Start Docker daemon before running `make docker-build docker-scan` and refreshing the `mlflow` digest. |
| `pip-audit` exits `1` on `pillow==13.0.0` | Upstream-unfixed `CVE-2026-137940` (`Fix Versions: none`) | Known unreachable advisory; do not add `--ignore-vuln`. Track upstream Pillow release notes. |
| Port `8000` already in use | Existing process bound to `8000` | Pass `--port 8001` or set `API_PORT=8001` in `.env`. |

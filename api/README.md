# api/ — FastAPI Service

Serves read-only research artifacts, standalone adversarial detection (`/detect`), and token-gated frozen-model feature inference (`/predict`, `/upload`, `/history`, `/report`). Training, attack generation, and defense fitting run offline only.

## Run Locally

```bash
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload --no-proxy-headers --no-server-header
```

Open <http://127.0.0.1:8000/docs> for OpenAPI documentation. Native Uvicorn does **not** load `.env` automatically; export variables or pass `--env-file .env`. See [configuration](../docs/configuration.md) and [development & curl checks](../docs/development.md#quick-api-verification-curl).

## Endpoints

| Method | Path | Auth | Contract |
|---|---|---|---|
| `GET` | `/health` | No | `{"status":"ok"}` (liveness only) |
| `GET` | `/` | No | Service message JSON; see `/health` and `/docs` |
| `GET` | `/v1/datasets/{name}` | No | Manifest/EDA summary, SHA-256, `local_verification: "not_checked"` |
| `GET` | `/v1/runs` | No | Validated baseline comparison runs (`4 MiB` aggregate cap) |
| `GET` | `/v1/status` | No | Live artifact-driven research-maturity flags |
| `GET` | `/v1/attacks` | No | Validated attack reports (read-only; never executes attacks) |
| `GET` | `/v1/transfers` | No | Bounded transfer-bearing subset of validated reports |
| `GET` | `/v1/threat-context` | No | Version-pinned reviewed mappings & 4-layer realism status |
| `GET` | `/v1/defenses` | No | Legacy schema-v1 defense reports (`docs/results/defense_sprint*.json`; `pending` after reset) |
| `GET` | `/v1/phase2-cicids` | No | Banked Phase 2 `CIC-IDS-2017` GPU suite index (`env` + all splits/stages, `4 MiB` cap) |
| `GET` | `/v1/phase2-cicids/{split}/{stage}` | No | Allowlisted Phase 2 `CIC-IDS-2017` JSON stage (`404` unknown, `503` missing/invalid) |
| `GET` | `/v1/latency` | No | Sprint 13 TorchScript parity & CPU latency benchmark (`503` if missing) |
| `GET` | `/v1/demo` | No | MNIST tooling demo JSON (historical overall error rate under ASR key) |
| `GET` | `/v1/training-demo` | No | Offline educational `TabularMLP` trace (`503` if missing/invalid) |
| `GET` | `/v1/reports/{id}` | No | `schema_version`, `id`, UTF-8 Markdown `content` |
| `GET` | `/v1/figures/{id}` | No | `schema_version`, `id`, `png_base64` JSON |
| `GET` | `/v1/baseline` | Bearer | Frozen model identity & test metrics (`503` while M1 blocked) |
| `POST` | `/predict` | Bearer | Bounded feature inference (`503` while M1 blocked) |
| `POST` | `/detect` | Bearer | Standalone sanitizer + detector (`detector_status: "unavailable"` if bundle absent) |
| `POST` | `/upload` | Bearer | Bounded feature inference persisted to local SQLite (`503` while M1 blocked) |
| `GET` | `/history` | Bearer | Up to 100 saved batches; optional `limit`, `offset`, `model_version`, `detector_flag` |
| `GET` | `/report` | Bearer | `?format=csv` (default, formula-neutralized) or `?format=pdf` (stdlib `%PDF-1.4`); else `422` |

OpenAPI (`/docs`, `/redoc`, `/openapi.json`) is enabled unless `API_DOCS_ENABLED=false`; `/openapi.json` keeps `Cache-Control: no-store` and `default-src 'none'` CSP.

## Allowlisted Artifact IDs

Defined in [`src/evaluation/artifacts.py`](../src/evaluation/artifacts.py) (unknown IDs → `404`, invalid/missing → `503`):
- **Datasets (2):** `ember2018`, `cicids2017`
- **Reports (14):** `ember2018`, `cicids2017`, `adversarial-ember`, `eda`, `threat-model`, `feasibility`, `phase1`, `phase2-protocol`, `phase2-cicids`, `colab-workflow`, `sprint13`, `final-threat-analysis`, `ember-literature`, `cicids-literature`
- **Figures (16):** `art_accuracy_vs_eps`, `data_cicids_class_counts`, `data_cicids_per_file`, `data_cicids_hist_flow_duration`, `data_cicids_hist_flow_bytes`, `data_cicids_hist_flow_packets`, `phase1_ember_models`, `phase1_ember_attacks_n1000`, `phase2_cicids_splits_baselines`, `phase2_cicids_at_robustness`, `phase2_cicids_transfer_heatmap`, `phase2_cicids_distillation`, `phase2_cicids_detector_auc`, `phase2_cicids_ablation_labels`, `phase2_cicids_ablation_fpr`, `phase2_cicids_replay_vs_adaptive`
- **Phase 2 `CIC-IDS-2017` splits/stages (16 pairs):** `stratified`, `chronological_per_file`, `pilot256` (`baselines`, `at`, `ensemble_distill`, `sanitizer_detector`, `ablation_and_latency`); `day_holdout` (`baselines`)

Reads accept contained regular files only (`O_NOFOLLOW`/`O_NONBLOCK`/`S_ISREG`), max `2 MiB` per file, `4 MiB` aggregate response budget for list endpoints, strict finite JSON parsing, and mtime-keyed caching.

## Authenticated Routes & Prediction Contract

All 6 token-protected routes require `Authorization: Bearer <token>` matching `PREDICTION_API_TOKEN` (`≥ 32` non-whitespace chars; missing/short → `503`).

### `POST /predict` & `POST /upload`
Case-insensitive `Content-Type: application/json`, extra fields forbidden:
- `model_version`: `"baseline_v1"`
- `representation`: `"raw"` (`|x| ≤ 1e30`) or `"scaled"` (`|x| ≤ 1e6`)
- `preprocessing_id`: 64-hex lowercase matching metadata `preprocessing_sha256`
- `feature_schema_sha256`: 64-hex lowercase matching metadata
- `rows`: `1–32` lists of `2,381` finite numbers (no strings/booleans)

`POST /predict` returns `score_type: "temperature_calibrated_probability"`, `threshold: 0.5`, `latency_ms`, and per-row `{label, score}`. `POST /upload` also persists metadata/scores (never tokens or feature arrays) to `data/external/prediction_history.sqlite3` (POSIX `0o600`, max `100` batches, `schema_migrations` v1). Both enforce `FrozenBaseline(..., require_frozen=True)` and return **`503`** while M1 remains blocked (`< 93%`, 200k test unopened). See [EMBER feature layout](../docs/data/ember_feature_layout.md).

### `POST /detect`
Reuses bearer auth, rate limit, `Content-Type`, and `2 MiB` / `15 s` limits (`model_version` optional). Does **not** bypass the M1 gate. Returns `sanitizer_version`, `sanitizer_summary`, `detector_version`, `detector_status`, `detector_score`, `detector_threshold`, `detector_alert`, `detections`, `latency_ms`, and `advisory: "An adversarial alert does not prove malware."`. Missing/invalid `models/sprint11/` bundles return HTTP `200` with `detector_status: "unavailable"`, `detector_score: null`, `detector_threshold: null`, `detector_alert: null`, and empty `detections` (`unavailable != clean`).

### Prediction Errors

| Status | Cause |
|---|---|
| `401` | Missing/mismatched bearer token (`WWW-Authenticate: Bearer`) |
| `408` | Streaming body timeout (`15 s`) |
| `413` | Streamed body `> 2 MiB` |
| `415` | Wrong/missing `Content-Type` |
| `422` | Invalid JSON/fields/bounds/hashes or unsupported `/report?format` |
| `429` | `> 30 req/60 s` per socket peer (`1,024`-peer LRU, dynamic `Retry-After`) |
| `503` | Token unset/invalid or frozen bundle missing/unqualified |

## Security & Tests

- Default `API_ALLOWED_HOSTS`: `localhost,127.0.0.1,api,testserver`. No CORS grant, conditional HSTS, suppressed `Server` header, generic `500` JSON.
- Loopback-first deployment only; shared exposure requires TLS, multi-user auth, and distributed rate limiting. See [SECURITY_AUDIT.md](../docs/security/SECURITY_AUDIT.md).
- Regression suites: `tests/test_api_security.py`, `test_artifact_security.py`, `test_prediction_streaming.py`, `test_sprint4.py`, `test_sprint14_e2e_fixtures.py`, `test_training_demo.py`.

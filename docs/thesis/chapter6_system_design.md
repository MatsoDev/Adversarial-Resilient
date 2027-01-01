# Chapter 6 — System Design, Hardening, Verification & Latency

**Owner:** CS (Computer Science, 2 members) · **Milestone:** M6 Draft (reflecting M5 freeze `fee4ecc` + post-Sprint-14 commits `7f26982` & `c54ceb4`)

---

## 6.1 Architectural Overview & Dependency Rules

The repository implements a strict one-way dependency architecture verified automatically by `tests/test_architecture.py` ([`docs/architecture.md`](../architecture.md)):

```mermaid
flowchart TB
    Browser["Plain HTML/CSS/JS Dashboard<br/>(EN/AR, strict CSP, no inline JS/CSS)"] -->|"Same-origin HTTP"| API["FastAPI Service (api/)<br/>main.py · artifacts.py · prediction.py"]
    API -->|"HTTP/JSON only (no cross-import)"| Core["Reusable Library (src/)<br/>data · models · attacks · defenses · evaluation · utils"]
    Scripts["Offline CLI Runners (scripts/)<br/>preprocess · tune · attack · defense · benchmark"] --> Core
    API --> Store["Read-Only Artifacts & Models<br/>docs/results/ · models/ (:ro in Compose)"]
    API --> SQLite["SQLite Audit History<br/>data/external/prediction_history.sqlite3 (0o600)"]
    Scripts --> MLflow["Optional Local MLflow (mlruns/)<br/>MLFLOW_ALLOW_FILE_STORE=true"]
```

- `api/`, `dashboard/`, `scripts/`, and `tests/` may import `src/`; **`src/` never imports them**.
- `api/` and `dashboard/` never import each other (same-origin HTTP only).
- **Offline execution boundary:** No HTTP endpoint triggers model training, attack crafting, arbitrary path loading, or live PE execution.

## 6.2 FastAPI Service & Fail-Closed Endpoints

All endpoints in [`api/README.md`](../../api/README.md) enforce allowlisted IDs, `Host` header validation (`localhost,127.0.0.1,api,testserver`), `--no-proxy-headers`, restrictive API CSP, `Cache-Control: no-store` on HTML/JSON/`/openapi.json`, and generic path-free error JSON.

| Group | Endpoints | Auth / Key Safety Contract |
|---|---|---|
| Liveness & UI | `GET /health`, `GET /dashboard/*` | Unauthenticated; `Cache-Control: public, max-age=3600` strictly on HTTP 200 non-HTML static assets |
| Read-only artifacts | `GET /v1/datasets/{name}`, `/v1/runs`, `/v1/status`, `/v1/attacks`, `/v1/transfers`, `/v1/threat-context`, `/v1/defenses`, `/v1/latency`, `/v1/demo`, `/v1/training-demo`, `/v1/reports/{id}`, `/v1/figures/{id}` | Allowlisted IDs only; `2 MiB` per-file cap, `4 MiB` aggregate listing cap, finite-JSON parsing, POSIX `O_NOFOLLOW`/`O_NONBLOCK`/`S_ISREG` checks |
| Gated prediction & audit | `GET /v1/baseline`, `POST /predict`, `POST /upload`, `GET /history`, `GET /report?format=csv\|pdf` | `PREDICTION_API_TOKEN` (`≥ 32` chars, constant-time `hmac.compare_digest`), `30 req/60 s` per-socket-peer LRU (`1,024` peers), `2 MiB` / `15 s` streaming limits, `1–32 × 2,381` finite numbers (`raw ≤ 1e30`, `scaled ≤ 1e6`). **HTTP `503` while M1 is blocked.** |
| Standalone detection | `POST /detect` | Same bearer token, rate budget, and streaming limits. Does **not** load `FrozenBaseline`. When `models/sprint11/` is absent/invalid, returns HTTP `200` with **`detector_status: "unavailable"`, `detector_alert: null`** (never `"clean"` or `false`) plus `"An adversarial alert does not prove malware."` |

## 6.3 Defense-Bundle Integrity & Provenance Hardening (Post-Sprint-14 `7f26982`)

Post-Sprint-14 commit `7f26982` addressed three subtle operational correctness risks across `src/defenses/`:

1. **Centralized manifest verification (`src/defenses/integrity.py`):** All Sprint 9–11 bundle loaders (`adversarial_training.py`, `distillation.py`, `ensemble.py`, `sanitizer.py`, `detector.py`) share `artifact_entry()` and `verify_artifacts()`, enforcing canonical expected filenames (never trusting manifest-supplied paths), symlink-resolved root containment, regular-file presence, optional size caps, and exact SHA-256 verification.
2. **Per-row `Unavailable` error cardinality (`src/defenses/pipeline.py`):** When `DefensePipeline` rejects an invalid batch, it now preserves **one `Unavailable` result per input row** instead of collapsing multi-row batches into a single error record.
3. **Dual policy fingerprint provenance (`src/defenses/protocol.py` + `tests/test_results_docs_consistency.py`):** Runners emit both canonical JSON `policy_sha256` (`8809e9affad9...`) and raw byte `policy_file_sha256` (`75be2639d85a...`). Automated test `tests/test_results_docs_consistency.py` cross-checks both historical conventions and headline Sprint 9–12 report values directly against committed JSON artifacts.

## 6.4 Persistence, Migrations & Zero-Dependency Exports (Sprint 13)

- **SQLite `schema_migrations` (`src/evaluation/prediction_history.py`):** Idempotent schema versioning (`SCHEMA_VERSION = 1`) preserving legacy database rows, capped at `100` batches (newest first), parameterized SQL only, storing zero bearer tokens and zero raw `2,381`-dim feature arrays. On POSIX, new files are created `0o600` (owner-only), symlinks are rejected, and existing permissive modes are tightened fail-closed.
- **Backward-compatible `/history` filtering & pagination:** Calling `GET /history` with no query params preserves the legacy shape `{"batches": [...]}`. Supplying `limit` (`1–100`), `offset` (`≥ 0`), `model_version`, or `detector_flag` returns `{batches, total, limit, offset}` where SQL `NULL` / absent `detector_flag` never matches `false` (`unavailable != clean`).
- **Stdlib `%PDF-1.4` & CSV export (`src/evaluation/pdf_report.py`):** Zero third-party PDF dependencies. Generates paginated `%PDF-1.4` binaries with exact `xref` byte offsets, ASCII sanitization, control-character neutralization, and escaped string literals (`\\`, `\(`, `\)`). Both `?format=csv` (with `_csv_safe` formula neutralization) and `?format=pdf` share `history_report_rows()`, guaranteeing verbatim row agreement; invalid formats return HTTP `422`.

## 6.5 Bilingual Plain HTML/CSS/JS Dashboard

`dashboard/web/` serves an accessible, framework-free UI in **English and Egyptian Arabic (RTL)** (`locale.js`), covering the Phase 1 journey (`index.html`), educational training demo (`training-demo.html`), attack explorer (`attacks.html`), transfer & realism view (`transfer.html`), defense pipeline/ablation/latency view (`defenses.html`), and research/upload/history/detect view (`research.html`).
- **Strict CSP:** `script-src 'self'`, zero inline scripts/styles, `frame-ancestors 'none'`, HTML escaping (`esc()`), DOM-only Markdown rendering restricting links to `https://github.com`, and `?v=<hash>` cache-busting on local static assets.
- **Legacy isolation (commit `c54ceb4`):** The archived Streamlit reference (`dashboard/app.py`) was separated out of runtime `requirements.txt` into `requirements-legacy.txt` (`streamlit==1.66.1`), alongside dead CSS/code cleanup and shared test fixtures (`tests/data_fixtures.py`, `tests/ui_fixtures.py`).
- **UI release note:** `dashboard/web/release.js` publishes **`v1.0.0 · Sprint 16`** (`Final Release`) across every dashboard page.

![Dashboard overview in Arabic RTL](../figures/dashboard/overview-arabic-rtl.png)

![Dashboard attack comparison view](../figures/dashboard/attack-comparison.png)

![Dashboard transfer and realism view](../figures/dashboard/transfer-realism.png)

## 6.6 TorchScript Parity & Measured CPU Latency (Sprint 13)

Exported via `src/models/export.py` (`scripts/benchmark_inference.py`, `warmup=10`, `iterations=50`, `seed=42`, synthetic `float32` tensors, forward pass only) on `Linux-7.0.0-48-generic-x86_64-with-glibc2.43`, Python `3.11.16`, PyTorch `2.14.1+cpu`, `6` threads, NumPy `1.26.4` ([`sprint13_inference_latency.json`](../results/sprint13_inference_latency.json), [`sprint13_report.md`](../sprint13_report.md)):

| Bundle (`evidence_stage`) | Max `\|Δ logit\|` / `\|Δ prob\|` | Batch | Eager p50 / p95 / p99 (ms) | TorchScript p50 / p95 / p99 (ms) | TS Throughput (rows/s) |
|---|---|---:|---|---|---:|
| `cpu_candidate_v1` (`candidate_exploratory`) | **`0.0` / `0.0`** (pass) | `1` | `1.1914` / `1.3512` / `1.3832` | **`1.0000`** / `1.0241` / `1.1026` | `995.00` |
| `cpu_candidate_v1` (`candidate_exploratory`) | `0.0` / `0.0` (pass) | `8` | `1.6553` / `1.8261` / `1.9809` | `1.7100` / `1.8345` / `1.8720` | `4,690.16` |
| `cpu_candidate_v1` (`candidate_exploratory`) | `0.0` / `0.0` (pass) | `32` | `2.0808` / `2.1159` / `2.1822` | `2.1350` / `2.4979` / `2.9419` | `14,759.25` |
| `hardened_v1` (`candidate_exploratory`) | **`0.0` / `0.0`** (pass) | `1` | `1.1117` / `1.1889` / `1.2078` | **`0.9755`** / `0.9831` / `1.0070` | `1,024.02` |
| `hardened_v1` (`candidate_exploratory`) | `0.0` / `0.0` (pass) | `8` | `1.6680` / `1.6978` / `1.9584` | `1.7074` / `1.8911` / `1.9212` | `4,640.56` |
| `hardened_v1` (`candidate_exploratory`) | `0.0` / `0.0` (pass) | `32` | `2.0960` / `2.1253` / `2.1336` | `1.9733` / `2.1514` / `2.3172` | `15,996.53` |

- **ONNX export:** Explicitly reported as **`skipped_missing_dependency`** (`onnx` is not installed in the pinned CPU serving environment; no unpinned dependency was added).
- **Deprecation note:** PyTorch `2.14.1+cpu` emits a `FutureWarning` on `torch.jit.trace` recommending future migration to `torch.export`/`torch.compile`.
- **Pipeline overhead (Sprint 12):** Full 5-stage `full_stacked_nodae` runs in **`1.038 ms/sample`** CPU (`full_stacked_dae`: `1.105 ms/sample`). Forward-pass latency excludes HTTP, JSON parsing, scaling, and disk I/O.

## 6.7 Docker Compose Hardening & CI Pipeline (Sprint 14 / M5)

### Container Hardening (`docker-compose.yml`)
- **Three services:** `api` (port `8000`), `dashboard` (port `8501`, same hardened FastAPI app), and `mlflow` (port `5000`, `MLFLOW_ALLOW_FILE_STORE=true`).
- **Loopback default:** `${BIND_ADDR:-127.0.0.1}` on every published port; `no-new-privileges:true`, `cap_drop: ALL`, `pids_limit: 512`, and service healthchecks.
- **Read-only mounts:** Sprint 14 replaced `./models/sprint4` with **`./models:/app/models:ro`** on both `api` and `dashboard` alongside `./docs:/app/docs:ro` and `./dashboard:/app/dashboard:ro` (on `dashboard`); `./mlruns` is mounted strictly on `mlflow`.
- **Image digest pin caveat:** `mlflow` remains pinned at `ghcr.io/mlflow/mlflow:v3.17.2@sha256:2cc40b3208991940d824d04f339833a0b69507569012aa5ec545690608602fc0` while Python requirements specify `mlflow==3.19.0`, because the local Docker daemon was stopped during Sprint 14 (digest intentionally not guessed).

### GitHub Actions CI (`.github/workflows/ci.yml`)
SHA-pinned Actions with `permissions: contents: read` and 4 jobs:
1. **`lint-test` (Python 3.11 & 3.12, Node 22):** `make lint`, `make js-check`, `make js-test`, **Sprint 14 deterministic regression gate** (`tests/test_sprint14_e2e_fixtures.py` — **28** synthetic fixtures `FIX-01`..`FIX-28`), and `make coverage`.
2. **`security` (Python 3.11):** `pip-audit` + `bandit` (`make security`).
3. **`docker`:** Image build + Trivy scan for fixed `HIGH`/`CRITICAL` findings (`make docker-scan`).
4. **`e2e` (Python 3.11, Node 22):** Headless Chromium CDP verification (`tests/e2e/verify_dashboard.mjs`).

### Sprint 14 Feature-Freeze Verification Summary (`sprint14_report.md`)

| Check | Result at M5 Freeze |
|---|---|
| `make lint` | Exit `0` (`122 files already formatted`, `All checks passed!`) |
| `make js-check` / `make js-test` | Exit `0` (`15/15` JS tests; `88.90%` line / `71.84%` branch / `87.72%` funcs) |
| **`make coverage`** | Exit `0` — **`868 passed, 6 skipped, 0 failed`** (`98.39s`), **`90.52%`** total line+branch coverage (`fail_under = 85.0%`) |
| Headless Chromium E2E | Exit `0` — `ALL HEADLESS CHROMIUM E2E CHECKS PASSED` |
| Bandit (`-ll`) | Exit `0` (`0` medium/high findings) |
| `pip-audit` | Exit `1` — **1 upstream-unfixed advisory:** `pillow==13.0.0` (`CVE-2026-137940`, `Fix Versions: none`; unreachable in API paths; kept unmasked for transparency) |
| `docker build` / `docker scan` | **SKIPPED locally** (Docker CLI `29.10.2` installed, daemon stopped) |

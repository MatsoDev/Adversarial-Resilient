# Sprint 13 Report — Backend Hardening, PDF Export, TorchScript Benchmark & Dashboard Polish

**Date:** 2027-01-01 · **Release:** `v0.13.0` · **Branch:** `sprint13/backend-dashboard-export`
**Provenance:** `candidate_exploratory` (`baseline_frozen: false`). **M1 remains blocked at 92.5778% GPU / 90.9467% CPU < 93%; official test remains unopened.**

## Summary of deliverables

1. **Pure-Python stdlib PDF 1.4 export (`src/evaluation/pdf_report.py`):** Zero third-party dependencies. Generates valid paginated `%PDF-1.4` binaries with exact `xref` byte offsets, `trailer`/`startxref`/`%%EOF`, ASCII printable sanitization, control-character neutralization, and escaped PDF string literals (`\\`, `\(`, `\)`). Includes release ID, sprint, provenance notice, dataset/preprocessing/schema/policy SHA-256 hashes, batch summary, and per-prediction rows matching CSV output verbatim via shared `history_report_rows()`.
2. **SQLite `schema_migrations` & hardened `/history` pagination/filtering (`src/evaluation/prediction_history.py`, `api/prediction.py`):**
   - Added idempotent `schema_migrations` table (`SCHEMA_VERSION = 1`) preserving all existing rows in legacy databases and maintaining POSIX `0o600` owner-only permissions.
   - Added `PredictionHistory.query(limit, offset, model_version, detector_flag)` returning `(page, total)` while keeping `list()` intact. Absent/`None` `detector_flag` never matches `False` (`unavailable != clean`).
   - `GET /history` with **no query parameters** preserves the exact legacy response shape `{"batches": [...]}` (backward compatible). Passing any of `limit` (1–100), `offset` (>=0), `model_version`, or `detector_flag` returns `{batches, total, limit, offset}`.
3. **Report format selector (`GET /report?format=csv|pdf`):** Defaults to `format=csv` (`text/csv`, `prediction-history.csv`). `?format=pdf` returns `application/pdf` with `Content-Disposition: attachment; filename="prediction_report.pdf"`. Invalid formats return HTTP `422`.
4. **TorchScript export & real CPU latency benchmark (`src/models/export.py`, `scripts/benchmark_inference.py`, `GET /v1/latency`):**
   - Exports local `cpu_candidate_v1` and `hardened_v1` bundles to ignored `models/sprint13/` via `torch.jit.trace` (loading with `require_frozen=False` strictly for offline benchmarking; the M1 93% freeze gate remains enforced on `/predict` and `/upload`).
   - Committed compact benchmark report: [`results/sprint13_inference_latency.json`](results/sprint13_inference_latency.json).
   - Exposed read-only `GET /v1/latency` and registered `"sprint13"` in `ArtifactStore.REPORTS`.
   - ONNX export status: **`skipped_missing_dependency`** (`onnx` is not installed in the pinned CPU serving environment; no unpinned dependency was added).
5. **Dashboard polish (`dashboard/web/`):**
   - Added CSV + PDF export buttons, history filtering/pagination controls, and an interactive standalone `/detect` panel (explicitly displaying `detector_status: "unavailable"` / `detector_alert: null`, never `"clean"`, plus the `"An adversarial alert does not prove malware."` advisory) on `research.html`.
   - Added the measured CPU inference latency table on `defenses.html` backed by `GET /v1/latency`.
   - Added bilingual EN/AR entries in `locale.js` with exact round-trip preservation.
   - Strict CSP preserved (`self`-only assets, zero inline scripts/styles, HTML escaping on all dynamic text).

## TorchScript parity & real CPU latency measurements

Measured on CPU (`Linux-7.0.0-48-generic-x86_64-with-glibc2.43`, Python `3.11.16`, PyTorch `2.14.1+cpu`, `6` threads, NumPy `1.26.4`), `warmup=10`, `iterations=50`, `seed=42`, synthetic `float32` tensors (`2,381` features, forward pass only):

| Bundle (`evidence_stage`) | Artifact SHA-256 (prefix) | Max `\|Δ logit\|` / `\|Δ prob\|` | Batch | Eager p50 / p95 / p99 (ms) | TorchScript p50 / p95 / p99 (ms) | TS throughput (rows/s) |
|---|---|---|---:|---|---|---:|
| `cpu_candidate_v1` (`candidate_exploratory`) | `fb96033daa7e…` | `0.0` / `0.0` (pass) | 1 | `1.1914` / `1.3512` / `1.3832` | `1.0000` / `1.0241` / `1.1026` | `995.00` |
| `cpu_candidate_v1` (`candidate_exploratory`) | `fb96033daa7e…` | `0.0` / `0.0` (pass) | 8 | `1.6553` / `1.8261` / `1.9809` | `1.7100` / `1.8345` / `1.8720` | `4690.16` |
| `cpu_candidate_v1` (`candidate_exploratory`) | `fb96033daa7e…` | `0.0` / `0.0` (pass) | 32 | `2.0808` / `2.1159` / `2.1822` | `2.1350` / `2.4979` / `2.9419` | `14759.25` |
| `hardened_v1` (`candidate_exploratory`) | `b1a716f4ad94…` | `0.0` / `0.0` (pass) | 1 | `1.1117` / `1.1889` / `1.2078` | `0.9755` / `0.9831` / `1.0070` | `1024.02` |
| `hardened_v1` (`candidate_exploratory`) | `b1a716f4ad94…` | `0.0` / `0.0` (pass) | 8 | `1.6680` / `1.6978` / `1.9584` | `1.7074` / `1.8911` / `1.9212` | `4640.56` |
| `hardened_v1` (`candidate_exploratory`) | `b1a716f4ad94…` | `0.0` / `0.0` (pass) | 32 | `2.0960` / `2.1253` / `2.1336` | `1.9733` / `2.1514` / `2.3172` | `15996.53` |

## Caveats and follow-ups

- PyTorch `2.14.1+cpu` emits a deprecation `FutureWarning` for `torch.jit.trace`/`save`/`load` recommending `torch.export`/`torch.compile` in future migrations.
- Forward-pass benchmarks exclude JSON parsing, HTTP serialization, feature scaling, and disk I/O.
- `docker-compose.yml` and `.github/workflows/ci.yml` were intentionally untouched (reserved for Sprint 14).
- Neither `cpu_candidate_v1` nor `hardened_v1` meets the M1 93% freeze gate; `/predict` and `/upload` remain gated on `FrozenBaseline(..., require_frozen=True)`.

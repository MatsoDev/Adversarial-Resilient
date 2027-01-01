# api/ — FastAPI service

Serves recorded research artifacts, the HTML dashboard and gated frozen-feature
inference and numeric feature batch uploads. Training, executable scanning and
attack evaluation run offline.

## Run locally

From the repository root with the [environment](../docs/development.md) active:

```bash
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload --no-proxy-headers
```

Open <http://localhost:8000/dashboard/>. Native uvicorn does not load `.env`
unless you pass `--env-file .env`; alternatively export variables before startup.
The [configuration reference](../docs/configuration.md) covers settings/ports.
Success means `/health` returns `{"status":"ok"}` and the dashboard loads recorded
results. These responses were checked with a temporary loopback uvicorn process
in the documentation audit; a fresh install and browser interaction were not rerun.

## Endpoints

All successful responses below are JSON except static assets, generated docs,
and `/report` CSV (`text/csv`). Artifact IDs are literal identifiers, not
filesystem paths.

| Method | Path | Contract |
|---|---|---|
| `GET` | `/health` | `{"status":"ok"}`; liveness only, not model/data readiness |
| `GET` | `/` | Retained `{"message":"Adversarial-Resilient API placeholder (Sprint 1). See /health."}`; use `/dashboard/` for UI |
| `GET` | `/dashboard/` | HTML dashboard and local CSS/JS/image assets |
| `GET` | `/v1/datasets/{name}` | Recorded manifest/EDA, hashes/timestamps, `local_verification: "not_checked"` |
| `GET` | `/v1/runs` | Validated Sprint 3 comparison runs and availability/truncation counts |
| `GET` | `/v1/status` | Live artifact-driven research-maturity flags and summary strip text |
| `GET` | `/v1/attacks` | Validated completed attack experiments; pending state without reports; never executes attacks |
| `GET` | `/v1/defenses` | Validated Phase 2 defense reports (`docs/results/defense_sprint*.json`); pending state when empty |
| `GET` | `/v1/latency` | Committed Sprint 13 TorchScript parity and CPU inference latency benchmark report (`candidate_exploratory`); 503 when missing/invalid |
| `GET` | `/v1/transfers` | Same bounded envelope, filtered to validated transfer-bearing reports; pending without measurements |
| `GET` | `/v1/threat-context` | Version-pinned SS-C reviewed mappings, four realism statuses and optional/domain/lab status; problem-space validity remains unestablished |
| `GET` | `/v1/demo` | MNIST report, `dataset: "MNIST"`, `purpose: "tooling_demo"` |
| `GET` | `/v1/training-demo` | Offline educational TabularMLP before/during/after trace; 503 when missing/invalid |
| `GET` | `/v1/reports/{id}` | `schema_version`, `id`, UTF-8 Markdown `content` (not rendered HTML) |
| `GET` | `/v1/figures/{id}` | `schema_version`, `id`, `png_base64` (JSON, not an image response) |
| `GET` | `/v1/baseline` | Token-protected frozen identity and test metrics; 503 until provisioned |
| `POST` | `/predict` | Token-protected bounded feature inference; contract below |
| `POST` | `/detect` | Token-protected standalone sanitizer + adversarial detector check; returns `detector_status: "unavailable"` and `detector_alert: null` when bundles are absent/invalid (never `"clean"` or `false`) |
| `POST` | `/upload` | Token-protected bounded feature inference that also persists batch results in local SQLite |
| `GET` | `/history` | Token-protected listing of up to 100 saved prediction batches (newest first). With no query params returns exact `{"batches": [...]}`; with optional `limit` (1–100), `offset` (>=0), `model_version`, or `detector_flag` returns `{batches, total, limit, offset}` |
| `GET` | `/report` | Token-protected download of saved prediction history; defaults to `?format=csv` (`text/csv`, `prediction-history.csv`). `?format=pdf` returns a pure-Python stdlib `%PDF-1.4` binary (`application/pdf`, `prediction_report.pdf`); invalid formats return 422 |

Generated Swagger UI (`/docs`), ReDoc (`/redoc`) and `/openapi.json` are enabled
unless `API_DOCS_ENABLED=false`. OpenAPI declares the `HTTPBearer` security
scheme for the token-protected routes and separate request/response schemas for
`POST /predict` and `POST /upload` (`PredictionInput` and response models).
Artifact routes still return dynamic dictionaries in some cases. `/openapi.json`
retains `Cache-Control: no-store` and the strict API CSP.

### Read-only artifact contracts

No authentication, request bodies or supported query/filter/pagination options
on artifact routes. Unknown IDs return 404; known missing/invalid artifacts
return 503. `/v1/runs` and `/v1/attacks` instead exclude invalid inputs and count them.

Allowlisted IDs are defined in
[`src/evaluation/artifacts.py`](../src/evaluation/artifacts.py):

- Datasets: `ember2018`, `cicids2017`.
- Reports: `ember2018`, `cicids2017`, `eda`, `threat-model`, `feasibility`,
  `sprint1`, `sprint2`, `sprint4`, `sprint6`, `sprint6-mappings`, `phase1`,
  `phase2-protocol`, `sprint9`, `sprint10`, `sprint11`, `sprint12`, `sprint13`,
  `sprint14`, `comparison-v1`, `final-threat-analysis`, `ember-literature`,
  `cicids-literature`.
- Figures: `art_accuracy_vs_eps`, `art_samples`, `data_ember_appeared_by_label`,
  `data_ember_feature_groups`, `data_ember_label_counts`, `data_cicids_class_counts`,
  `data_cicids_feature_histograms`, `data_cicids_inf_nan`, `data_cicids_per_file`,
  `sprint7_accuracy_vs_eps`, `sprint7_perturbation_norms`, `sprint9_adv_training`,
  `sprint10_m3_comparison`, `sprint11_detector_roc`, `sprint12_ablation`,
  `sprint12_adaptive_vs_nonadaptive`.

`/v1/datasets/{name}` returns `schema_version: 1`, `dataset`, `manifest`,
`manifest_sha256`, `eda`, `eda_generated_at`, `local_verification` and an
`availability_note`. The digest is computed from the same manifest bytes used for
the response. No local arrays are loaded or checked.

`/v1/runs` returns `schema_version: 1`, `runs` (list), `unavailable_batches`
(integer) and `truncated` (boolean). It reads local `docs/results/baselines/*.json`
and the committed `docs/results/baseline_reference.json`, deduplicating run IDs.
A fresh checkout therefore has recorded results without training. Local batches
are selected by descending filename; at most 100 input batches are considered,
including the reference if capacity permits. The serialized response budget is
4 MiB; `truncated: true` signals either limit, not just batch count. Batches are
kept indivisible. Runs are validation-only, not Sprint 4 test/freeze results.
The [Sprint 3 contract](../docs/sprint3_contract.md) explains comparison identity,
score/threshold semantics and provenance; `RunSummary`/`Metrics` in the source
define validation requirements.

#### Attack listing

`GET /v1/attacks` takes no parameters and returns HTTP 200 for both completed
and empty/pending listings:

| Field | Type / meaning |
|---|---|
| `schema_version` | Integer `1` |
| `experiments` | List of validated completed report objects; empty when none are available |
| `status` | String `"completed"` when the list is nonempty, otherwise `"pending"` |
| `pending_reason` | String included in both states; general prerequisite guidance, not a live model-readiness check |
| `unavailable_reports` | Integer count of invalid/unavailable reports encountered before a limit stops reading |
| `truncated` | Boolean; the local-file count or aggregate byte budget prevented a complete listing |

The committed `docs/results/attack_reference.json` is considered first, followed
by up to 100 local `docs/results/attacks/*.json` files in descending filename order.
Reports with the same `(compatibility_id, generated_at)` are deduplicated.
Each file is capped at 2 MiB; reports are kept whole within a conservative
4 MiB aggregate response budget. An invalid or absent reference does not invent
a result: an empty accepted listing is `pending`, not an ASR of zero.

Each experiment contains:

- `schema_version: 1`, `status: "completed"`, string `compatibility_id` and
  `generated_at`. The compatibility digest binds the exact `identity` dictionary.
- `identity`: dataset/model/status, manifest/model/schema/preprocessing/policy
  and row-index digests, split, cohort, row count, seed, representation and threshold.
- `experiment_stage`: `"frozen_baseline"` or `"development_candidate_not_frozen"`
  for current runner output. Older frozen reports may omit it. Candidate reports
  retain a nonblank `candidate_reason` and operating-validation labels.
- `constraint` and `baseline_qualification`: policy/review status and recorded
  validation/test qualification. A completed experiment is not proof of M1.
- `results`: a list of ART configurations. Each has `attack`, `norm`, `parameters`,
  `projection`, library/version, paired `metrics`, `cross_check`, and optional
  deliberately selected `examples` (up to three). Missing cross-checks are
  `"not_run"` with a reason, not zero-valued measurements.

Metric counts/types and report validation are documented in
[the evaluation reference](../src/evaluation/README.md); projection and case
limitations are in [Sprint 5](../docs/sprint5.md). No model or arrays are loaded
by this route, and neither filters nor HTTP attack execution are supported.

Sprint 6 preserves schema v1. Optional `identity.transfer_source` binds distinct
source/target weights, preprocessing, temperatures, thresholds, training seeds/
partitions and zero target feedback during crafting. Each row's `transfer`
contains source/target paired metrics, directional outcomes, conditional-transfer
counts, transferred-matrix digest and measured cases with both models'
decisions. New white-box rows also include directional `outcomes`; old reports
without these counts remain valid, not retrospectively inferred from cases.
See [the full extension contract](../docs/sprint6.md#transfer-contract).
`/v1/transfers` filters **after** the shared bounded listing, so truncation may
hide local transfer reports; it is not a complete historical index.
`/v1/threat-context` is curated `sprint8-reviewed-v1`, not runtime model readiness.

Read-only client example, with the API running:

```python
import json
from urllib.request import urlopen

with urlopen("http://127.0.0.1:8000/v1/attacks", timeout=10) as response:
    listing = json.load(response)
print(f"{listing['status']}: {len(listing['experiments'])} experiment(s)")
```

The reference-only listing printed `completed: 1 experiment(s)` in the
documentation HTTP smoke; local reports can increase the count.

#### MNIST evidence

`GET /v1/demo` wraps the recorded JSON in `result`. Its historical
`attack_success_rate` values are **overall adversarial error rates**, not the
current demo's clean-correct conditional ASR. The evidence has not been
regenerated. See [the demo guide](../docs/development.md#run-the-art-demo);
do not compare these fields directly with Sprint 5 conditional ASR.

#### Training demo trace

`GET /v1/training-demo` serves the validated, committed
`docs/results/training_demo_trace.json` used by `/dashboard/training-demo.html`.
The schema v1 trace records one held-out probe before training, a short CPU
`TabularMLP` training loop, the same probe after training and input × gradient
attribution, plus provenance (real EMBER2018 records or clearly marked
synthetic vectors). It is an offline educational walkthrough only, not the
frozen M1 baseline; see [the training demo guide](../docs/development.md#training-demo-trace)
to regenerate it. Missing or nonfinite/invalid traces return 503. The route is
read-only and unauthenticated like the other artifact routes.

Reads accept contained regular files only, up to 2 MiB each; malformed or
nonfinite JSON (including numeric overflow) is unavailable. Do not give
untrusted writers access to artifact directories; limits do not make hostile
concurrent filesystem mutation safe.

```bash
curl --fail-with-body http://127.0.0.1:8000/health
curl --fail-with-body http://127.0.0.1:8000/v1/runs
curl --fail-with-body http://127.0.0.1:8000/v1/reports/sprint4
```

These requests should return HTTP 200 with the documented JSON fields. The
documentation smoke checked all three routes; health returned `{"status":"ok"}`
and the reference-only run listing contained four Sprint 3 runs.

## Feature prediction

Sprint 7 adds three routes under the existing prediction bearer token and
request budget:

- `POST /upload` accepts the same JSON envelope and limits as `/predict`.
  Successful predictions return a batch record and store it in local SQLite.
- `GET /history` returns up to 100 saved batches, newest first, with predictions
  in input order. The batch ID and one-based row position identify each result.
- `GET /report` downloads the same records as CSV, one row per prediction.

History persists across native app restarts in
`data/external/prediction_history.sqlite3`. Compose shares a named volume
between its two API processes for the same history. The database stores timestamps,
model/schema/preprocessing identities and prediction results. The token and
feature arrays are excluded. History is shared by holders of the local bearer
token. Detector status is unavailable. New classifications require a verified
frozen bundle.

On POSIX, new history files are created with owner-only permissions, and the
app removes group and other permissions from existing files before opening
them. Run both Compose instances under the same account. On Windows, limit
access through the history directory's ACL.

First follow [Sprint 4 provisioning and freeze gates](../docs/sprint4.md#feature-inference).
All five token-protected routes (`GET /v1/baseline`, `POST /predict`,
`POST /upload`, `GET /history`, and `GET /report`) require the exact header
`Authorization: Bearer <token>` matching `PREDICTION_API_TOKEN` (at least 32
characters; whitespace tokens are rejected). Without a valid configured token
they return 503, even before checking credentials.

`GET /v1/baseline` returns `model_version`, `status`, `dataset`, `feature_count`,
`feature_schema_sha256`, `preprocessing_sha256`, `preprocessing`, `test_metrics`,
`test_operating_point`, `manifest_sha256` and `generated_at` from the verified
bundle. Note the mapping: metadata **`preprocessing_sha256`** becomes request
**`preprocessing_id`**.

`POST /predict` and `POST /upload` use separate route handlers with OpenAPI
`HTTPBearer` security and explicit request/response models; JSON and Pydantic
parsing run in a threadpool. Both require case-insensitive
`Content-Type: application/json` (an optional charset/parameter is accepted) and
exactly these fields; extra fields are rejected:

| Field | Required value/validation |
|---|---|
| `model_version` | `"baseline_v1"` |
| `representation` | `"raw"` or `"scaled"` |
| `preprocessing_id` | 64-character identity matching metadata's `preprocessing_sha256` |
| `feature_schema_sha256` | 64-character identity matching metadata |
| `rows` | 1–32 lists, each exactly 2381 finite numbers in the bundle's EMBER v2 order; no strings or booleans |

`raw` is already-vectorized EMBER features, **not** executable bytes. Inclusive
absolute bound: `1e30`. The server applies the bundle's signed-log1p and scaler.
`scaled` means that exact transform was already applied (inclusive absolute
bound `1e6`); the server does not transform again. Sprint 2 loader
`standardize=True` and Sprint 3 scalers are **not** equivalent to Sprint 4 scaling.
See [the feature layout](../docs/data/ember_feature_layout.md).

A successful `POST /predict` response has `model_version`,
`score_type: "temperature_calibrated_probability"`, `threshold: 0.5`,
`preprocessing_id`, `feature_schema_sha256`, `latency_ms`, and one
`{"label": <0 or 1>, "score": <number>}` per input row in the same order.
A successful `POST /upload` response persists the batch and returns `batch_id`,
`recorded_at`, `representation`, `model_version`, `preprocessing_id`,
`feature_schema_sha256`, `threshold`, `detector_status: null`, and
`predictions` (the same ordered list of `{"label": <0 or 1>, "score": <number>}`
entries; `GET /report` renders `detector_status` as `"unavailable"` in CSV).
Label 1 means malicious (`score >= 0.5`), label 0 benign. This default threshold
is **not** the validation-selected 95%-TPR operating threshold. Scores are not a
file-safety guarantee or adversarial verdict.

Example using a real locally held feature vector, only after provisioning.
This client was syntax-checked but **not executed against a real frozen bundle**
in the documentation pass. Success means one calibrated prediction in input
order, with the matching identities; the example does not create a model:

```python
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from src.data import load_ember

base = "http://127.0.0.1:8000"
headers = {"Authorization": "Bearer " + os.environ["PREDICTION_API_TOKEN"]}
with urlopen(Request(base + "/v1/baseline", headers=headers), timeout=30) as response:
    identity = json.load(response)
# Replace this path with your processed EMBER directory; no download is performed.
data = load_ember("val", root=Path("data/processed/sprint4-ember"), mmap_mode="r")
payload = {
    "model_version": identity["model_version"],
    "representation": "raw",
    "preprocessing_id": identity["preprocessing_sha256"],
    "feature_schema_sha256": identity["feature_schema_sha256"],
    "rows": data.X[:1].tolist(),
}
request = Request(base + "/predict", data=json.dumps(payload).encode(),
                  headers={**headers, "Content-Type": "application/json"}, method="POST")
with urlopen(request, timeout=30) as response:
    print(json.load(response))
```

### Prediction errors

Errors are JSON `{"detail":"..."}`. Authorization/budget checks precede
body/model checks; a valid token's invalid or unavailable-model requests also
consume budget. Unknown paths return 404 and unsupported methods return 405.

| Status | Cause / action |
|---|---|
| 401 | Missing/wrong bearer header; `WWW-Authenticate: Bearer` is returned |
| 408 | Request body did not finish streaming within 15 seconds |
| 413 | Streamed body exceeds 2 MiB (not dependent on Content-Length) |
| 415 | Missing/wrong content type |
| 422 | Invalid JSON/fields, row shape/types/bounds or mismatched identities |
| 429 | More than 30 authenticated requests per 60-second socket-peer window; dynamic `Retry-After` with remaining window seconds |
| 503 | Token unset/short/whitespace, or frozen bundle missing/invalid/unqualified |

Budget includes metadata, is per router/process, and remembers at most 1024
peers (oldest evicted). Forwarded IP headers are not used by the limiter;
processes/restarts have independent state. Do not treat it as a distributed or
multi-user abuse-control service. Model loading is lazy and cached after
success; restart each serving process after provisioning/replacing a bundle.

## Adversarial detection (`POST /detect`)

Token-protected standalone sanitizer + adversarial detector check reusing the exact
same bearer auth (`PREDICTION_API_TOKEN`), shared 30 req / 60 s per-peer rate budget,
`Content-Type: application/json` enforcement, and 2 MiB / 15 s streaming limits as
`POST /predict`. It accepts `representation` (`"raw"` or `"scaled"`),
`preprocessing_id` (64-hex SHA-256), `feature_schema_sha256` (64-hex SHA-256),
optional `model_version`, and `rows` (1–32 finite 2,381-dim vectors). It does
**not** load or bypass `FrozenBaseline(..., require_frozen=True)`.

Returns `sanitizer_version`, `sanitizer_summary`, `detector_version`,
`detector_status`, `detector_score`, `detector_threshold`, `detector_alert`,
`detections` (per-row `{score, alert}`), `latency_ms`, and
`advisory: "An adversarial alert does not prove malware."`. When the local
`models/sprint11/` sanitizer/detector bundle is missing or invalid, `/detect`
returns HTTP 200 with `detector_status: "unavailable"`, `detector_score: null`,
`detector_threshold: null`, `detector_alert: null`, and empty `detections` —
never `"clean"` or `false`, and never leaking filesystem paths.

## Security, Docker and tests

Host validation defaults to `localhost,127.0.0.1,api,testserver`; unapproved
hosts return 400. Responses carry no-sniff, frame-denial, no-referrer and related
headers; non-doc responses and `/openapi.json` are `no-store` with restrictive
CSP. Dashboard HTML has a separate self-only CSP and rewrites local CSS/JS and
`assets/` image references with `?v=<hash>` content versioning. Only HTTP `200`
non-HTML static assets under `/dashboard/` receive
`Cache-Control: public, max-age=3600`; HTML pages, 404s, JSON API/prediction
routes and `/openapi.json` remain `no-store`. HSTS applies to HTTPS schemes
only. Unhandled errors are logged server-side and return generic 500 JSON, not
exception details.

The dashboard/research artifact routes and MLflow have no login. Keep services
on loopback; shared exposure requires TLS, external authorization and resource
controls. Hiding OpenAPI is not access control. Consult the dated
[security audit](../docs/security/SECURITY_AUDIT.md) for assessment scope/gaps.

Compose's `api` and `dashboard` services both run this app, on container ports
8000 and 8501 respectively, with reports/bundles mounted read-only, non-root
execution and dropped capabilities (the unused `./mlruns` mount is dropped from
`api`; only `mlflow` mounts `./mlruns`). See [Docker operations](../docs/development.md#run-the-docker-stack).

Regression suites: `tests/test_api_security.py`,
`test_artifact_security.py`, `test_sprint3.py`, `test_sprint4.py`,
`test_prediction_streaming.py`, `test_training_demo.py` and `test_html_dashboard.py`.
See [testing](../docs/testing.md) and [architecture](../docs/architecture.md).

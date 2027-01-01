# Testing guide

How the test suite is organized and how to run it. Setup and environment
prerequisites live in [`development.md`](development.md); commands are the same
locally and in CI.

## Quick commands

From the repository root, with the virtual environment active (or use
`.venv/bin/python` / `.venv\Scripts\python.exe` directly):

```bash
make test                 # full suite; synthetic fixtures, no datasets needed
make coverage             # same suite + line/branch coverage report
make lint                 # ruff check + ruff format --check
make js-check             # node --check over dashboard/web/*.js
make js-test              # Node helper tests with coverage (Node optional)
make security             # dependency audit + static security scan
make check                # lint + test (run before pushing)

python -m pytest -q
python -m pytest tests/test_data_loader.py -q          # one file
python -m pytest tests/test_api_security.py::test_health_returns_ok_and_root_identifies_service -q
python -m pytest -k "loader or preprocess" -q          # name/keyword filter
python -m pytest --cov=src --cov=api --cov=dashboard --cov=scripts \
  --cov-report=term-missing
```

The default suite does not download MNIST or read the raw EMBER/CICIDS
datasets. Three optional real-data checks are skipped unless
`RUN_REAL_DATA_TESTS=1` is set (see below).
Three CleverHans cross-check cases also skip without its optional torch backend.
Node-backed component cases skip without Node.js; they cover prediction, the
attack explorer, the journey, transfer rendering, presentation/UX copy and web
security helpers. Filesystem checks can also skip on unsupported platforms. Use
`-rs` to see skip reasons.

Success means no failures and no unexpected skips. The 2026-12-27 Linux baseline
was **682 passed, 6 skipped**, with Node v22 available, CleverHans absent and
real-data opt-ins unset; combined Python line/branch coverage was **87%**
(`make coverage`). Node helper tests are separate (`make js-test`).

## Test layout

| File | Covers |
|---|---|
| `tests/data_fixtures.py` | Synthetic EMBER JSONL, CICIDS CSV, bundle and PDF assertion builders (not a test module) |
| `tests/ui_fixtures.py` | Shared Node runner for dashboard JavaScript checks (not a test module) |
| `tests/test_architecture.py` | Static Python dependency direction between library, API and dashboard |
| `tests/test_repository_hygiene.py` | Git ignore semantics for secrets, runtime outputs, templates and committed evidence |
| `tests/test_model_sampling.py` | Shared deterministic selection, stratification, selected-only feature access and index-hash format |
| `tests/test_config.py` | `ensure_dirs()` creates every runtime directory idempotently |
| `tests/test_sprint4.py` | Disjoint selection/calibration/operating splits, temperature calibration, deterministic MLP/CNN search, freeze gates, bundle integrity, raw/scaled equivalence, prediction auth/limits/errors |
| `tests/test_binary_metrics.py` | Hand-computed metrics, decision margins, undefined single-class metrics, tied scores, highest-threshold TPR selection and invalid inputs |
| `tests/test_prediction_streaming.py` | Real ASGI request chunks, exact body-cap boundary, early overflow rejection with absent or misleading Content-Length |
| `tests/test_data_resolution.py` | Dataset resolution precedence: CLI > env > repo-local > `~/Documents` |
| `tests/test_seed.py` | `set_seed()` determinism for stdlib, numpy, torch, and `PYTHONHASHSEED` |
| `tests/test_preprocessing.py` | Scaler statistics, standardisation, stratified/time splits, hashing, atomic writes, manifest verification |
| `tests/test_api_security.py` | Health/root responses, security headers on success/error responses, Host validation, HSTS, docs switch, env flags |
| `tests/test_dashboard_security.py` | `API_URL` scheme/credential validation, IPv6 handling, same-origin redirects, bounded JSON responses |
| `tests/test_dashboard_app.py` | Legacy Streamlit behavior with AppTest navigation/error checks; skips without optional `requirements-legacy.txt` |
| `tests/test_dashboard_entrypoint.py` | Real legacy Streamlit process and script-health check; skips without optional `requirements-legacy.txt` |
| `tests/test_html_dashboard.py` | Primary HTML/assets delivery and separate CSP |
| `tests/test_training_demo.py` | Training demo feature labels, deterministic synthetic trace, `/v1/training-demo` validation/missing/nonfinite routes, page assets/CSP/tokens and committed trace |
| `tests/test_dashboard_presentation.py` | Static navigation/CSP/assets, light palette contrast, bilingual copy round-trips and prediction states; Node checks skip without Node |
| `tests/test_dashboard_ux.py` | Static accessibility/responsive/print/loading/offline states plus Node-backed language, transfer, attack and prediction checks |
| `tests/test_web_security.py` | HTML escaping, CSV formula neutralization, URL allowlist and dashboard security regressions; Node checks skip without Node |
| `tests/test_sprint4_ui.py` | Prediction JavaScript component with a minimal DOM; skips if Node is absent |
| `tests/test_attacks.py` | Synthetic configuration, policy projection, paired metrics, report validation, frozen/candidate harness and artifact listing; three optional CleverHans cases |
| `tests/test_run_attacks_cli.py` | CLI defaults, ordered attack grids, candidate/backend flag forwarding, parser and failure exits; experiment execution is stubbed, not a real attack run |
| `tests/test_attacks_ui.py` | Node-backed snapshot/norm filters, curve coordinates and escaping; no browser |
| `tests/test_transfer.py` | Source-only crafting, inference-only target scoring, compatible bundles/cohorts, candidate/test gates, directional counts, malformed transfer reports, HTTP and generated summary |
| `tests/test_transfer_ui.py` | Node-backed bilingual transfer rendering, source/target journey cases, missing/malformed/offline states, escaping and static HTTP/CSP |
| `tests/test_journey.py` | Measured case selection/validation, recorded reference delivery, bilingual rendering, release identity and Node-backed journey controls |
| `tests/test_sprint3.py` | Synthetic baseline training, CLI, artifact/provenance contracts, MLflow and legacy model views |
| `tests/test_artifact_security.py` | Aggregate response, nonfinite JSON and special-file handling |
| `tests/test_sprint3_real.py` | Opt-in processed EMBER counts/schema/labels and sampled finite/features checks |
| `tests/test_manifest_security.py` | Manifest path containment, NUL/absolute/`..` rejection, symlink escapes, malformed records |
| `tests/test_defense_integrity.py` | Shared defense-bundle artifact entries, hash verification, symlink containment, size caps and pickle-free loads |
| `tests/test_results_docs_consistency.py` | Committed Sprint 9–13 JSON schema/policy provenance and report-doc headline drift guards |
| `tests/test_security_config.py` | Torch index scoping, Docker/CI pins, loopback ports, capability drops, coverage gate |
| `tests/test_art_quickstart_smoke.py` | Synthetic end-to-end ART demo, including JSON/figure outputs under `tmp_path` |
| `tests/test_art_metrics.py` | Attack metric contract (accuracy/ASR/L2/Linf) and deterministic synthetic MNIST loader |
| `tests/test_models.py` | BaselineMLP/SmallCNN output-shape contracts |
| `tests/test_data_ember.py` | EMBER parsing/validation, vectorizer layout, time split, dedup, manifest, subset guard, tamper detection, parallel vectorisation |
| `tests/test_data_cicids.py` | Label canonicalisation, duplicate column handling, cleaning/dedup, drop-threshold guard, stratified split, scaler, manifest, subset guard |
| `tests/test_preprocess_cli.py` | `scripts/preprocess.py` subset/verify/force/`--dataset all` flows, manifest publishing, `--no-scale` |
| `tests/test_eda_cli.py` | EDA CLI end-to-end JSON/report/figure generation, sampling, and argument validation |
| `tests/test_data_loader.py` | Loader API, standardisation, shape/scaler validation, missing-artifact errors |
| `tests/test_data_real_optional.py` | Local dataset availability only; skipped by default |
| `tests/test_docs_links.py` | Relative links in root docs, GitHub templates, docs and component READMEs; all docs pages reachable from the index; checker regressions |

The suite is flat: add new tests as `tests/test_<area>.py` rather than creating
nested test packages.

## Test conventions

- **Dataset-free by default.** Build synthetic inputs with
  `tests/data_fixtures.py`; never make the default suite depend on
  `~/Documents`, `data/processed/`, or a network download.
- **Never write into `docs/`.** Pass pytest's `tmp_path` to `run_demo()` and
  `--output-dir` to the preprocessing/EDA CLIs. The smoke test and CLI tests
  use this pattern so committed demo artifacts are not overwritten.
- **Deterministic and isolated.** Pass explicit seeds, avoid order-dependent
  assertions, and keep test output inside `tmp_path`.
- **Budget tests use a controlled clock.** Replace only the prediction module's
  clock, not the process-wide clock used by async I/O. Assert the 30th/31st
  request and the exact 60-second reset; never sleep to cross a rate window.
- **Optional real data.** Mark checks with
  `pytest.mark.skipif(os.environ.get("RUN_REAL_DATA_TESTS") != "1", ...)`;
  tests run only when the user opts in and has the datasets locally.
- **Docs are part of the contract.** When you add or move a Markdown file,
  update its links; `tests/test_docs_links.py` checks relative file targets,
  including links with code-formatted labels, and reachability from the index.
  It skips fenced/inline code examples and does not validate heading anchors,
  external URLs or reference-style links. It is a lightweight inline-link check,
  not a full Markdown parser. No Markdown linter,
  static-site generator or generated API-doc build is configured. FastAPI's
  runtime `/openapi.json` is the machine-readable route/request-schema reference.

## Optional real-data checks

On Windows, `tests/conftest.py`
initializes torch before collection to avoid native DLL import-order errors.
The [Sprint 3 report](sprint3_report.md) records the complete executed results.

The two raw-availability checks require the resolved EMBER and CIC-IDS-2017 directories (see
[`configuration.md`](configuration.md)) and only check that the expected files
exist:

```bash
RUN_REAL_DATA_TESTS=1 python -m pytest tests/test_data_real_optional.py -q
```

The EMBER check expects `train_features_0.jsonl` and `test_features.jsonl`;
the CICIDS check expects exactly eight CSVs. They do not run preprocessing or
train a model. Full pipeline verification is separate and requires the processed
artifacts from a previous full run:

```bash
python scripts/preprocess.py --dataset all --verify-only
```

The third opt-in test inspects the default processed EMBER directory's full-run
counts, labels, schema, sample byte histograms and temporal split relationship:

```bash
RUN_REAL_DATA_TESTS=1 python -m pytest tests/test_sprint3_real.py -q
```

It skips if no processed manifest exists, even after opt-in. It does not train
or evaluate a detector, re-hash every artifact, or assert standardized mean/variance.
None of these opt-in tests replaces full preprocessing/manifest verification.
The real-data commands in this section were not rerun for the documentation pass.
Availability success means the two source checks pass. Processed verification
must exit 0 with no reported artifact errors; the processed-EMBER test must
execute rather than skip to establish that particular check.

## Optional CleverHans checks

Install the separate torch-only overlay using [Sprint 5](sprint5.md#attack-adapters),
not the legacy TensorFlow requirements. From an activated environment on Linux:

```bash
CLEVERHANS_TORCH_PATH="$PWD/data/external/cleverhans-torch" \
  python -m pytest tests/test_attacks.py -k optional_cleverhans -q -rs
```

The path is trusted executable Python code. In PowerShell set
`$env:CLEVERHANS_TORCH_PATH = (Resolve-Path data/external/cleverhans-torch).Path`
before running the same pytest selection. Success means three cases execute
without skips or failures. This backend was absent in the documentation pass,
so only the expected three-case skip path was observed. No optional installation
is needed to view the committed cross-check results.

## Adding tests

1. Put synthetic input construction in `tests/data_fixtures.py` when it can be
   reused.
2. For a pipeline change, assert both the returned manifest and the written
   artifacts (shapes, dtypes, row counts, and `verify_manifest_artifacts()`).
3. For a CLI change, call `main([...])` and assert the exit code plus the
   expected files, using `tmp_path`.
4. For docs changes, link new pages from the
   [documentation index](README.md) and run
   `python -m pytest tests/test_docs_links.py -q`.
5. Run `make check` before committing; `make lint` includes the formatting
   check that CI enforces.

## CI and expected results

[`../.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs a lint/test job
(`make lint`, `make js-check`, `make js-test`, and `make coverage` on Python 3.11
with Node 20), a security job (`make security`), a Docker job (`docker build` and
`make docker-scan`), and a separate E2E job (Python 3.11, Node 22) that starts a
local uvicorn server and runs `node tests/e2e/verify_dashboard.mjs`. The local
equivalents are `make check`, `make js-check js-test`, `make coverage`,
`make security`, `make docker-build`, and `make docker-scan`; the browser
verifier is optional locally. Coverage is reported as a diagnostic; there is no
arbitrary global threshold.

The security job installs the pinned tools in `requirements-security.txt`.
`make security` still audits `requirements-dev.txt` and its included
requirements, then runs Bandit over the application and scripts.

CI runs on every pull request and on pushes to `main`. Feature branches need an
open PR for hosted checks; their pushes do not launch a second, duplicate run.
New updates cancel older runs for the same PR/ref. Integration pushes to `main`
remain independently checked.

The Docker job uses SHA-pinned official Docker Buildx/build actions and the
GitHub Actions layer cache (`adversarial-resilient` scope). It loads the image
as `adversarial-resilient:dev` for the existing Trivy scan; it does not push an
image or deploy. Cache reuse follows GitHub's branch/PR isolation rules and is
not guaranteed on a first run, after eviction, or after dependency changes.
The local `make docker-build` command is unchanged.

A healthy default run passes with optional-dependency/data skips as described above. Warnings
from third-party packages (for example matplotlib/pyparsing deprecations) are
not test failures. `make security` must report no known vulnerabilities and no
medium/high Bandit findings.

## Focused correctness and integration checks

These file-based groups overlap; the repository does not currently have separate
unit/integration markers. From the repository root:

```bash
# Repository boundaries, navigation and ignore policy (no datasets/services)
.venv/bin/python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py -q
# Fast metrics and manifest unit tests
.venv/bin/python -m pytest tests/test_binary_metrics.py tests/test_manifest_security.py -q
# Synthetic training -> bundle verification -> HTTP inference, plus ASGI streaming
.venv/bin/python -m pytest tests/test_sprint4.py tests/test_prediction_streaming.py -q
# HTML delivery and JavaScript component behavior (Node required for the latter)
.venv/bin/python -m pytest tests/test_sprint4_ui.py tests/test_html_dashboard.py -q
# Offline attack/case contracts and explorer/journey components
.venv/bin/python -m pytest tests/test_attacks.py tests/test_attacks_ui.py tests/test_journey.py -q -rs
```

All groups must have no failures, with only the documented optional skips.
Check every shipped JavaScript file with:

```bash
make js-check
```

Success means `node --check` exits 0 for each `dashboard/web/*.js` file without
output.

The prediction integration tests load actual CPU torch checkpoints, assert known
temperature-calibrated probabilities and labels (including equality at 0.5), and
exercise the maximum 32-row batch. Invalid-input cases are independently named
so one failure cannot hide later cases behind an exhausted query budget.
Manifest tests distinguish the general optional-hash contract from mandatory
SHA-256 verification at Sprint 4 training, held-out test and inference boundaries.

The Node component cases use pure helpers or minimal DOMs; `make js-test` runs
the helper tests under `tests/js/`. Browser-level coverage is a separate,
zero-dependency headless Chromium CDP verifier: `tests/e2e/verify_dashboard.mjs`
(Node 22+; requires a Chromium/Chrome binary or `CHROME_PATH`) checks the four
navigation routes at desktop/tablet/mobile widths, Arabic catalogue search and
CLDR plurals, attacks print/zoom handling, rendered Methodology Markdown and
runtime exceptions. Pass `--screenshots=<dir>` to save captures; CI runs it in
the E2E job against a local uvicorn server. No separate type checker is
configured. Ruff, pytest coverage, Bandit, dependency auditing and the Docker
build remain the existing quality gates.

The architecture check inspects static absolute imports, including deferred and
type-checking imports; it does not police dynamic imports or filesystem access.
The ignore-policy test uses an isolated temporary Git repository and skips when
Git is absent. Both run as part of the existing pytest/CI suite, with no new tools.

See [the test-hardening report](testing_hardening_report.md) for measured baseline,
regression reproductions, verification results and remaining gaps.

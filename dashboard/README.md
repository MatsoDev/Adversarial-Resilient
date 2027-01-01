# dashboard/ — HTML research dashboard

Sprint 5 adds `/dashboard/attacks.html`: a read-only completed-experiment
explorer with exact cohort selection, norm/attack filters, accuracy-change and
attack-effect curves, ASR counts and ART/CleverHans provenance. Missing measured
reports stay pending. See [Sprint 5](../docs/sprint5.md) for prerequisites and
commands.

## Current UI: HTML / CSS / JavaScript

FastAPI serves the primary dashboard at **/dashboard/**. Research overview
(`index.html`, `journey.js`) shows a research-flow diagram, a guided replay and
a searchable catalogue. `attacks.html` shows attack comparisons with an
accuracy-change effect chart by default, `transfer.html` shows threat context and
transfer evidence, and `research.html` shows models, data and gated prediction.
The overview also links a separate `training-demo.html` before/after training
walkthrough (`training-demo.js`, `training-demo.css`): stage two keeps the full
recorded curves visible while highlighting the playback epoch, and stage three
pairs top-feature attributions with diverging bars. The four navigation pages
and the training demo use the shared English/Arabic controls (injected by
`locale.js`), light theme and release label from `release.js`. The UI reads
`/v1/*` on the same origin:

- `common.js` — shared HTML escaping (`esc`), CSV formula neutralization
  (`csvCell` / `formatCsv` / `downloadCsv`), timeout/abort-aware `fetchJson`
  (`credentials: 'omit'`, `redirect: 'error'`), empty-state helper, and live
  `/v1/status` synchronization into the maturity strip.
- `markdown.js` — safe, dependency-free DOM-only Markdown renderer (no
  `innerHTML`, no raw HTML passthrough, HTTPS allowlisted GitHub links only)
  powering the **Formatted view** / **Raw Markdown** toggle on Methodology.
- `GET /v1/status` — artifact-driven research maturity endpoint feeding the
  shared status strip on all pages (falling back to the static SSR strip if
  unavailable).
- `GET /v1/training-demo` — validated offline educational trace from
  `docs/results/training_demo_trace.json`, powering the three-stage before,
  during and after training demo. It is not the frozen baseline; see
  [development](../docs/development.md#training-demo-trace) to regenerate it.

From the repository root with the environment active:

```bash
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open <http://localhost:8000/dashboard/>. Success means the release label is
**v1.0.0 · Sprint 16**. Expand **Recorded case catalogue** to find
and replay a case from the selected experiment. See the
[journey guide](../docs/ai_journey.md) for filter and link behavior.
`make dashboard` or the Compose dashboard service uses
<http://localhost:8501/dashboard/>.

No frontend build or third-party CDN is needed. CSS/JavaScript are local files;
the UI has a separate restrictive self-only CSP, with JSON API headers retained.
Non-HTML static assets under `/dashboard/` (`.css`, `.js`, `.png`, `.webp`)
returning HTTP `200` are served with `Cache-Control: public, max-age=3600`;
404 responses, HTML pages, `/openapi.json`, and all JSON/API and prediction
endpoints remain `Cache-Control: no-store`.
All model numbers come from recorded artifacts, with explicit validation/subset
labels. Readable cards, grouped charts, dataset pages and model error matrices
present summary metrics, while detailed metadata, methodology source documents
and authenticated prediction payloads remain in expandable `<pre>` blocks.

The shared light-only design system uses tokens in `theme.css` (neutral paper/pale-gray palette, deep-blue interaction accent, hairline rules, one local system sans stack with mono identifiers and a separate Arabic sans stack, near-square radius, no shadows, spacing and evidence-status styles) and layout/components in `styles.css`; page sheets contain route-specific rules only.
Every page starts with a static skip link and a focusable `main#main-content`;
the sidebar becomes a stacked top navigation at `960px` and narrower, with
two-column navigation and Models/data view menus at `760px` and below. The overview includes an **On this page** table of contents.
Loading, empty, offline and prediction-gate states announce through live regions
with `aria-busy`; buttons are disabled only while their request is in flight, and
wide tables/charts remain keyboard-scrollable regions with exact-data tables and
descriptive `aria-label` attributes emitted in markup.
Print styles hide navigation, controls and decorative illustrations, reveal all
guided-story stages, temporarily open collapsed `<details>` disclosures inside
`main` during printing, and wrap wide tables inside the page. English/Arabic
switching persists in `localStorage` (`arsm-language`) and updates document
`lang`/`dir`, titles and translatable attributes without changing API option
values.

### Illustration assets

Local decorative WebP illustrations live in `web/assets/`. They are transparent
derivatives converted with Pillow from the reviewed generated PNGs, with excess
transparent margins trimmed, explicit `width`/`height` attributes, empty `alt`
text and `aria-hidden="true"`. The overview hero loads eagerly; the remaining
illustrations load lazily with async decoding. `visuals.css` supplies shared
sizing using `theme.css` tokens and hides illustrations in print.

| Production file (`web/assets/`) | Source file | Size (px) | Placement and purpose |
|---|---|---|---|
| `hero-feature-space-resilience.webp` | `hero-feature-space-resilience.png` | 1168×752 | Research overview `.journey-hero`; primary feature-space and decision-boundary hero |
| `illustration-resilience-shield.webp` | `illustration-resilience-shield.png` | 512×479 | Research overview `.objective-panel`; small supporting visual for the evaluation objective |
| `illustration-train-detector.webp` | `illustration-train-detector.png` | 512×304 | Research overview primer step 01 “Train a detector” |
| `illustration-test-model-decisions.webp` | `illustration-test-model-decisions.png` | 512×512 | Research overview primer step 02 “Test model decisions” |
| `illustration-planned-defense-lattice.webp` | `illustration-planned-defense-lattice.png` | 512×512 | Research overview primer step 03 “Evaluate defenses” (future work) |
| `illustration-attack-comparison.webp` | `illustration-attack-comparison.png` | 512×495 | `attacks.html` page-heading spot |
| `illustration-threat-context-transfer.webp` | `illustration-threat-context-transfer.png` | 512×451 | `transfer.html` page-heading spot |
| `illustration-models-data-provenance.webp` | `illustration-models-data-provenance.png` | 467×512 | `research.html` page-heading spot |
| `illustration-empty-pending-evidence-tray.webp` | `illustration-empty-pending-evidence-tray.png` | 864×607 | Inline empty/pending states in `attacks.js`, `transfer.js`, `journey.js` and `app.js` |
| `illustration-gated-feature-prediction.webp` | `illustration-gated-feature-prediction.png` | 512×468 | `research.html` Feature prediction section beside the gated notice |

The optional faint grid pattern, symbol-only brandmark proposal and social
preview were not added to the active UI: the pattern is too faint to add value,
the brandmark remains an owner-review proposal, and the social preview has no
non-breaking absolute Open Graph URL placement. No remote images, fonts or build
step are used.

Recorded comparison runs come from local ignored `docs/results/baselines/` and
the committed `docs/results/baseline_reference.json`; a fresh checkout therefore
shows the reference without datasets or weights. Invalid batches are excluded
and reported by the API. Refresh results re-fetches reports without restarting.
The UI does not load NumPy arrays, joblib models or torch checkpoints.
The sidebar brand logo (`arsm-logo.png`) is a `256×256` local PNG.

## Feature prediction

The research page includes a **Feature prediction**
panel. Load the frozen identity with a local research token, then paste ordered
raw or explicitly bundle-preprocessed EMBER feature rows or select a JSON file
(use **Clear file** to revert to pasted rows).
Successful file submissions save batch results in local API history. Use
**Load batch history** or **Export history CSV** to retrieve those results.
Prediction is unavailable until a qualifying local frozen bundle and token are
provisioned; recorded Sprint 3 results do not provision a model. See
[Sprint 4 setup](../docs/sprint4.md#feature-inference) and the
[API contract](../api/README.md#feature-prediction) for limits and interpretation.

![Feature prediction panel with requirements expanded, showing the gated status, token field, frozen model identity control, no frozen model loaded and feature-row input](../docs/figures/dashboard/prediction-gate.png)

## Development and checks

Edit the HTML/CSS/JS files under `web/` directly; there is no build step.
Do not open the HTML as a `file:` URL or serve it without the API: requests use
absolute same-origin `/v1/*` and `/predict` paths. `API_URL` does not change them.
Serve at `/dashboard/` (including the trailing slash for relative assets).

```bash
python -m pytest tests/test_html_dashboard.py tests/test_sprint4_ui.py tests/test_attacks_ui.py tests/test_journey.py tests/test_transfer_ui.py tests/test_training_demo.py tests/test_dashboard_presentation.py tests/test_dashboard_ux.py tests/test_dashboard_security.py tests/test_web_security.py -q
make js-check
make js-test
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000
```

Success means pytest has no failures, syntax checks exit 0 without output,
and `make js-test` (`node --test --experimental-test-coverage tests/js/*.test.mjs`)
passes with coverage reported across shared helpers and page modules.
`tests/e2e/verify_dashboard.mjs` is a zero-dependency headless Chromium CDP
verifier (Node 22+); pass `--screenshots=<dir>` to save desktop/tablet/mobile
English, Arabic RTL, zoomed attack chart, and rendered Methodology captures.
The Node.js component tests use JavaScript helpers and minimal DOMs. Node.js
is optional for tests and the FastAPI UI can run without it. See the
[testing guide](../docs/testing.md) for skip reasons and verification scope.

Sprint 6 adds `/dashboard/transfer.html` and `transfer.js`: one-snapshot
white-box/transfer table, attacker/source/target provenance, four distinct
realism layers and proposed versioned mappings. Unmeasured transfer is pending,
never relabelled white-box evidence. The same language switch applies; recorded
transfer cases join the journey only when they contain actual individual evidence.
Run `tests/test_transfer_ui.py` and `node --check dashboard/web/transfer.js`.

![Threat context and transfer page showing pending transfer results, the four realism requirements and proposed threat mappings](../docs/figures/dashboard/transfer-realism.png)

See [Sprint 6 research evidence](../docs/sprint6_report.md) and the earlier
[academic presentation review](../docs/dashboard_presentation.md) for historical
context, and the [light-mode review](../docs/light_dashboard_review.md)
for the current design, glossary and browser checks. `tests/test_dashboard_presentation.py`
covers local assets, consistent navigation, Arabic copy and prediction states;
`tests/test_dashboard_ux.py` adds static accessibility, responsive/print state,
loading/offline behavior and new Arabic copy round-trip checks.

## Human verification checklist

Automated checks (pytest, Node unit/coverage tests, and headless Chromium CDP)
do not replace the following manual reviews. Keep items unchecked until a human
actually verifies them:

- [ ] **Native Arabic supervisor review:** terminology accuracy, formal tone, bidi ordering, and technical English term isolation on all dashboard pages, including the training demo.
- [ ] **Screen-reader walkthrough (NVDA / VoiceOver):** skip link, navigation landmarks, walkthrough `tablist`/`tabpanel` announcements, live regions, and chart table fallbacks.
- [ ] **Physical mobile & cross-browser check (Safari iOS / Firefox Android):** touch target sizing, horizontal scroll regions, language toggle contrast, and RTL table scrolling.
- [ ] **Printed PDF pagination:** print preview of `index.html` and `attacks.html` confirming auto-expanded `<details>`, hidden decorative illustrations, and wrapped wide tables.
- [ ] **Projector readability check:** verify contrast, type legibility, and dashed/dotted SVG chart series patterns under classroom ambient lighting.

**Unverified live states (pending local artifacts/authorization):**
- Live feature prediction flow with a verified frozen bundle (`models/sprint4/baseline_v1`) and local `PREDICTION_API_TOKEN`.
- Scalar-policy transfer and defense comparison evidence is recorded on the `candidate_exploratory` basis; verify each view against its committed report before reuse.

The Streamlit implementation below is **archived / deprecated reference only**;
it is no longer the default dashboard entry point, and the primary HTML UI
(`dashboard/web/`) now has full parity including the MLP learning curve, EDA
figures, and MNIST `art_samples`. `dashboard/app.py` and `dashboard/client.py`
remain in the repository as historical reference. Its Streamlit dependency is
isolated in `requirements-legacy.txt`; the legacy Python tests skip unless
those optional packages are installed.

## Legacy Streamlit interface (archived / reference only)

Sprint 3 provides a sidebar with Overview, Datasets, Models, MNIST demo and
Methodology pages. Dataset cards include class charts, split counts, feature
statistics and source provenance. Models compares one compatible experiment
batch at a time with validation metrics, confusion matrices and MLP learning
curves. Refresh results re-fetches the API without restarting the services.

All displayed values come from HTTP artifact routes. If neither a valid local
comparison nor a committed reference is available, the UI shows a training
instruction. Missing/invalid artifacts and an offline
API produce retryable errors. MNIST figures are explicitly separated from
malware results. See the [contract](../docs/sprint3_contract.md) for details.

Start the API in one terminal first:

```bash
python -m uvicorn api.main:app --reload --port 8000 --no-proxy-headers
```

Then install the optional legacy dependencies once and run the dashboard in a
second terminal:

```bash
python -m pip install -r requirements-legacy.txt
python -m streamlit run dashboard/app.py
```

Both commands block, so keep both terminals open. Run the dashboard from the
repository root so the `dashboard` package is importable. The app listens on
<http://localhost:8501>. `make dashboard` does **not** start Streamlit; it starts
the primary FastAPI/HTML UI on the same port, so choose one. This Streamlit UI
is deprecated; use the primary dashboard at `/dashboard/` instead. Streamlit
reads `API_URL` from the environment (default `http://localhost:8000`) and
displays it as a read-only caption in the sidebar (it cannot be edited in the
sidebar). Restart with a new environment to change it. If the
API is not running, the button reports the configured endpoint without echoing
the underlying exception details.
Success means Streamlit opens its navigation and can load recorded API results.
The existing real-process regression test ran in pytest; an interactive legacy
browser session was not repeated for this documentation pass.

`dashboard/client.py` validates `API_URL` before any request: it must be an
absolute `http`/`https` URL with a host and no credentials, query string,
fragment, backslashes, or control characters. Redirects may not leave the
configured origin. Health responses must be `application/json`, a JSON object,
and at most 64 KiB (other JSON artifact responses are capped at 4 MiB). Compose binds the
published dashboard port to `127.0.0.1` by default and mounts the app source
read-only, but now runs FastAPI rather than Streamlit. Research views have no login, so do not expose them without
a TLS reverse proxy and authentication. See
[`../docs/security/SECURITY_AUDIT.md`](../docs/security/SECURITY_AUDIT.md).

Configuration details are in [`../docs/configuration.md`](../docs/configuration.md);
setup, troubleshooting, and the full service walkthrough are in
[`../docs/development.md`](../docs/development.md). The implemented dashboard and
component boundaries are described in [`../docs/architecture.md`](../docs/architecture.md).

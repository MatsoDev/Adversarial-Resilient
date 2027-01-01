# dashboard/ — Pure HTML / CSS / SVG Research Dashboard

FastAPI serves the primary bilingual (English / Arabic RTL) dashboard at **`/dashboard/`** (trailing slash required for relative assets). There is no frontend build step, no third-party CDN/webfont, no Canvas 3D/WebGL, no static illustration assets, and no legacy Streamlit interface.

## Startup

```bash
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
# or: make dashboard  (http://localhost:8501/dashboard/)
```

Open <http://localhost:8000/dashboard/> and confirm release badge **`v1.0.0 · Sprint 16`** (`web/release.js`). Do **not** open HTML files over `file://`; requests use same-origin `/v1/*`, `/predict`, `/detect`, `/upload`, `/history`, and `/report` paths and ignore legacy `API_URL`.

## Routes & Modules (`dashboard/web/`)

| Route | Script | Purpose |
|---|---|---|
| `/dashboard/` (`index.html`) | `journey.js` | Research overview, maturity strip, recorded case catalogue, score-shift ruler |
| `/dashboard/training-demo.html` | `training-demo.js` | Offline educational before/during/after `TabularMLP` trace (`/v1/training-demo`, not M1 baseline) |
| `/dashboard/attacks.html` | `attacks.js` | Attack explorer, accuracy-change / ASR heatmaps, perturbation norm bars, ART cross-checks |
| `/dashboard/transfer.html` | `transfer.js` | Surrogate transfer report (`transfer_reference.json`), knowledge-boundary diagram, 4-layer realism gap, threat mappings |
| `/dashboard/defenses.html` | `defenses.js` | 5-stage `DefensePipeline` view, 8-config ablation, adaptive vs. replay toggle, detector ROC, TorchScript CPU latency |
| `/dashboard/research.html` | `app.js`, `prediction.js` | Models/EDA/reports viewer (16 living reports), gated `/predict`/`/upload`, standalone `/detect`, `/history` filters, CSV/PDF export |

Shared modules:
- **`viz-engine.js` & `viz.css`:** Pure-SVG empirical chart builders (Pareto scatter, dumbbell gap, hatched horizontal bars, multi-series timelines, threshold rulers) styled strictly via `theme.css` tokens (`research.html` also keeps one 2D `<canvas>` grouped bar chart for historical model metrics).
- **`theme.css` & `styles.css`:** Light-only (`color-scheme: light`) editorial token contract and logical CSS layout (see [DESIGN.md](../DESIGN.md)).
- **`common.js`:** `esc()` escaping, CSV formula neutralization, timeout/abort-aware `fetchJson` (`credentials: 'omit'`, `redirect: 'error'`), and live `/v1/status` strip sync.
- **`markdown.js`:** Dependency-free DOM-only Markdown renderer (no `innerHTML`, `https://github.com` anchors only).
- **`locale.js`:** English (LTR) / Modern Standard Arabic (RTL) switcher (`localStorage` key `arsm-language`), keeping technical identifiers and API option values untranslated.
- **`arsm-logo.png`:** Local brand logo (`256×256` PNG).

## Security, Caching & Gate Semantics

- **Strict self-only CSP:** `script-src 'self'`, no inline scripts/styles/handlers, no external origins.
- **Caching:** `?v=<hash>` versioning on local CSS/JS. `Cache-Control: public, max-age=3600` applies only to HTTP `200` non-HTML static assets; HTML, `404`, `/openapi.json`, and JSON API routes stay `no-store`.
- **Gate & verdict invariants:** `POST /predict`, `POST /upload`, and `GET /v1/baseline` return HTTP `503` while M1 is blocked (`< 93%`, 200k test unopened). `POST /detect` fails closed to `detector_status: "unavailable"` (`unavailable != clean`). Detector alerts never prove malware (`Alert ≠ Malware`).

## Previews

![Research overview showing the EMBER feature-space flow, maturity status, and recorded highlights](../docs/figures/dashboard/research-overview.png)

![Attack comparison showing cohort statistics and accuracy-change heatmap across epsilon values](../docs/figures/dashboard/attack-comparison.png)

![Defense evaluation showing Sprint 12 Pareto trade-off frontier across clean accuracy and adaptive L-infinity robustness](../docs/figures/dashboard/defense-evaluation.png)

![Arabic RTL overview showing right-to-left layout and isolated technical English identifiers](../docs/figures/dashboard/overview-arabic-rtl.png)

## Accessibility, Print & Verification

- Skip link to `<main id="main-content">`, `type="button"` on JS buttons, `>= 40px` interactive targets, `:focus-visible` outlines, live regions with `aria-busy`, keyboard-scrollable charts/tables with exact-data fallbacks.
- Full support for `prefers-reduced-motion`, `prefers-contrast: more`, `forced-colors: active`, and `@media print` (auto-expands `<details>`, reveals story/demo stages, hides navigation/controls).

```bash
make js-check && make js-test
.venv/bin/python -m pytest tests/test_html_dashboard.py tests/test_sprint4_ui.py tests/test_attacks_ui.py tests/test_journey.py tests/test_transfer_ui.py tests/test_training_demo.py tests/test_dashboard_presentation.py tests/test_dashboard_ux.py tests/test_web_security.py -q
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000
```

Manual checks (not replaced by automation): native Arabic terminology review, screen-reader walkthrough, physical mobile RTL check, printed PDF pagination, and projector readability.

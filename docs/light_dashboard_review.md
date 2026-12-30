# Light-mode academic dashboard review

Date: 2026-11-19; updated 2026-12-27. Scope: the primary HTML/CSS/JavaScript
dashboard, not the legacy Streamlit app. This is a presentation update; it does
not complete a research milestone or change the API, prediction authorization,
model freeze gate, data, measurements, or experimental status.

## Inventory and design

The interface comprises the recorded-case overview, attack comparison,
threat/transfer, and models/data routes; the overview also links a separate
`training-demo.html` before/after training demo. Models/data contains five
views: overview, model performance, dataset explorer, methodology, and the
separate MNIST tooling demonstration. Copy is in HTML, JavaScript renderers and
`dashboard/web/locale.js`; recorded JSON and source documents retain their
original language. Comparison charts use Canvas and SVG, not a chart library.

The earlier dark presentation had several rhetorical headings, repetitive
panels, small supporting text and chart series identified primarily by color.
The current presentation uses a restrained research-report identity: neutral
paper and pale gray canvas, off-white surfaces, dark ink text, a deep-blue
interaction accent, hairline rules, numbered sections and near-square corners
without shadows. Titles, body prose, labels, controls, tables and captions
share one local system sans stack; identifiers and code use a local mono stack,
with a separate Arabic sans stack. Status indicators combine a label, border
style and glyph in addition to color. The ten local WebP illustrations in
`web/assets/` remain in use, styled as restrained figure plates, marked
decorative (`alt=""`, `aria-hidden="true"`), lazy-loaded below the fold and
hidden in print by `visuals.css`. Colors, spacing and type tokens live in
`theme.css`; `styles.css` holds shared layout and component rules, page sheets
contain only route-specific rules, and no hard-coded colors appear outside
`theme.css`. No remote fonts, assets or dependencies were added. The stack
uses local system fonts for Latin and Arabic, a 1200px content maximum, 16px
base text and 1.7/1.8 Latin/Arabic body line height.

The shared layout keeps the sidebar on wide screens and collapses it to a
stacked top navigation below a compact header at 960px and narrower. At 760px
and narrower, the navigation links and Models/data view switcher become
two-column menus so all routes remain reachable at 320px width. All five HTML
routes contain a static skip link to a focusable `main#main-content`; controls
have visible `:focus-visible` outlines and at least 2.5rem (40px) target
height. Forms use labelled
fields with help text and button rows, and result updates use existing live
regions with `aria-busy` while requests are in flight. Wide tables and charts
are keyboard-focusable scroll regions with captions, column scopes, visible
scroll hints at narrow widths and exact-data tables beside charts.

The overview defines adversarial examples and distinguishes a recorded
feature-space case from a live experiment, with an **On this page** table of
contents linking its major sections. A five-stage research-flow diagram shows
the path from EMBER feature records through detectors, feature-space attacks,
transfer/realism and planned defenses, marking each stage as measured,
pending or planned. A project-reference status strip states
that results are exploratory and limited to feature space, real transfer is
pending, the frozen benchmark is not yet accepted, and defenses are planned.
It describes the **current reference evidence**, not a live approval or the
status of a newly selected report. Selected experiment qualification and
constraint-review status remain data-driven and separately displayed. If the
reference evidence changes, maintainers must update the status strip and the
underlying research documentation together.

Attack filters and the detailed results table use native disclosures. The
filter group has a visible legend, associated labels and an explicit reset
action whose enabled state follows the selected filters; result updates
announce through the existing live region. The attack comparison defaults to an
accuracy-change effect-size chart (clean minus attacked, in percentage points),
with optional zoomed-accuracy, ASR and perturbation-norm views; the full-scale
0–100% accuracy view has been removed. Chart series have line patterns or bar
hatching in addition to color. The MNIST figure has an accompanying table,
an unavailable-figure fallback and a warning that historical Sprint 1
`attack_success_rate` fields represent overall adversarial error, not the
conditional ASR used in current experiments. This clarification comes from
[the development guide](development.md#run-the-art-demo), not a recalculation of
measured evidence.

Empty, loading and offline states use plain-language copy and the local
pending-evidence illustration where appropriate. Shared helpers in `common.js`
centralize escaping, percentage formatting, timed same-origin requests, busy
state, CSV export and the empty-state figure across page scripts. Request
failures clear stale content rather than showing cached scores, and the
prediction controls keep the submit action disabled until a verified frozen
baseline loads. Print styles hide navigation, controls, toolbars and
decorative illustrations, reveal all guided-story stages and let wide tables
wrap inside the page.

## Arabic terminology

The Arabic overview below shows the shared language switch, right-to-left
navigation and the documented mix of Arabic prose with untranslated technical
terms. It is an automated headless Chromium capture, not a substitute for
native review.

![Arabic overview in right-to-left layout showing the language switch, mirrored sidebar and untranslated technical terms](figures/dashboard/overview-arabic-rtl.png)

The UI uses Western numerals and keeps identifiers, JSON and hashes in their
source form. Scientific and security terms whose Arabic coinages are unfamiliar
or ambiguous stay in English, without inline Arabic glosses: `white-box`,
`black-box`, `transfer`, `surrogate`, `cohort`, `norm`, `perturbation`,
`frozen benchmark`, `freeze gate`, `frozen baseline`, `frozen model`,
`feature space`, `adversarial example`, `adversarial attack` and `ASR`. Arabic
carries the sentence structure and plain-language explanation around those
terms.

The earlier `term (Arabic gloss)` pattern was removed. Repeating the English
term and an Arabic gloss doubled every phrase, broke sentence flow, and made
literal coinages such as “فضاء الخصائص” harder rather than easier to read. The
interface now uses one form per term; a reader unfamiliar with a term relies on
the surrounding Arabic explanation or a separate glossary.

Transparent Arabic phrases remain translated:

| English | Arabic |
|---|---|
| Malware detector | كاشف البرمجيات الضارة |
| Exploratory / pending / planned | استكشافي / قيد الانتظار / مخطّط |
| Model / accuracy / validation | النموذج / الدقة / التحقق |

The mixed-language strings are kept in one directional run per term so bidi
ordering cannot reverse the words within a multi-word phrase such as
`feature space`. Narrow columns can still wrap at a space or hyphen. New copy
added in the 2026-12 pass (page table of contents, navigation landmark, loading
and CSV-export messages, unavailable MNIST figure, evaluated-rows and CW-L2
heading) is covered by formal-Arabic round-trip tests; the 2026-12-27 slimming
pass removed obsolete keys for retired copy while keeping the remaining pairs
covered. Remaining English tokens in an Arabic scan are technical identifiers,
model names, hashes or terms from the approved list above.

This wording and the final Arabic prose **have not been approved by a native
Arabic reviewer or supervisor**. Human review remains necessary.

## Local verification

- `make lint` passed (`ruff format --check` and `ruff check`); `make js-check`
  passed `node --check` for all ten scripts in `dashboard/web/`, and
  `make js-test` passed the Node helper tests.
- `make test` passed with **682 passed, 6 skipped** (optional real-data tests
  remain skipped by design). Focused UI tests include
  `tests/test_dashboard_ux.py` and `tests/test_dashboard_presentation.py`, which
  cover static skip-link and landmark structure, labelled controls, button
  types, local illustration assets, light palette contrast, loading/empty/
  offline state handling, reduced-motion and print rules, and Arabic copy
  round-trips.
- Headless Chromium against the local FastAPI service at `127.0.0.1:8000`
  exercised the four navigation routes at **1440×900, 768×1024 and 390×844 CSS
  px** (12 route/viewport states). Checks covered document-level horizontal
  overflow, tablet primer column widths, active language-switch hover colors,
  Arabic/RTL catalogue search with CLDR plural counts, attack zoom plus
  `beforeprint`/`afterprint` detail handling, methodology rendered-Markdown and
  source toggling, and runtime exceptions: no issues. Screenshots are in
  `/tmp/opencode/after2/`, outside the repository.
- Computed token contrast examples: primary text on page **15.61:1**, primary
  on surface **16.94:1**, secondary on surface **10.37:1**, muted text on
  surface **7.73:1**, links on surface **8.39:1**, visited links on surface
  **8.74:1**, warning **7.02:1**, error **7.31:1**, information **8.30:1**,
  control border on surface **4.20:1** (non-text 3:1 minimum), and chart series
  against surface from **6.69:1 to 8.98:1**. Automated token tests cover the
  documented foreground/background combinations; actual projection and all
  rendered combinations require separate assessment.

## Outstanding checks and projector procedure

No physical mobile device, real projector, Firefox/Safari, screen reader,
complete keyboard walkthrough, actual browser zoom or native Arabic review was
available for this work. Headless Chromium emulation and synthetic browser-only
empty/offline states are not substitutes for those checks or for assistive
technology testing. Automated accessibility checks do not establish compliance
or cover every dynamic state.

Before the presentation, display the actual overview, chart, table and warning
states in the real room with the intended ambient lighting. Check readability
from the back row, repeat with grayscale and a color-vision simulator, and
adjust contrast or weight if needed. Keep screenshots or a PDF of the key views
as a presentation fallback. Do not report this projector check as completed
until the team actually performs it.

# DESIGN.md — ARSM Visual Design System

> Source of truth: [dashboard/web/theme.css](dashboard/web/theme.css),
> [dashboard/web/styles.css](dashboard/web/styles.css), and
> [dashboard/web/visuals.css](dashboard/web/visuals.css).
> Every UI color, spacing step, font stack, and radius in `dashboard/web/` must
> consume tokens from `theme.css`. Do not hard-code colors outside `theme.css`.

## 1. Visual Theme & Atmosphere

ARSM's primary HTML dashboard adopts a **quiet, light, editorial research-lab**
aesthetic—closer to a peer-reviewed technical report or laboratory notebook than
a SaaS console or cybersecurity SOC screen.

- **Paper over glass:** Pale neutral paper (`--bg-page`), warm off-white reading
  surfaces (`--bg-surface`), dark ink (`--text-primary`), and crisp 1px hairline
  rules (`--border-subtle`, `--border-strong`) with **no drop shadows**.
- **Calm hierarchy:** Generous breathing room, constrained prose measure
  (`--measure`), numbered tables, and near-square corners (`--radius-sm: 6px`).
- **Restrained color:** Terracotta editorial accent (`--link`) is reserved for interaction,
  current-route state, and keyboard focus. Semantic colors only encode evidence
  or system status—never decoration.
- **No dark-first / neon / SOC styling:** The earlier dark theme documented in
  [docs/dashboard_presentation.md](docs/dashboard_presentation.md) is retired
  and superseded by [docs/light_dashboard_review.md](docs/light_dashboard_review.md).
  There is no theme toggle and no dark-mode token set; keep the UI light-only
  (`color-scheme: light`) unless a task explicitly re-scopes it.
- **Honest scientific tone:** Present recorded metrics, exploratory limits,
  pending transfer work, and planned defenses distinctly. Never dress up
  unmeasured or exploratory evidence to look finalized.

## 2. Color Palette & Semantic Roles

All values below are verbatim from [dashboard/web/theme.css](dashboard/web/theme.css).
Contrast ratios noted below are recorded in [docs/light_dashboard_review.md](docs/light_dashboard_review.md).

### Neutral Canvas & Ink

| Token | Value | Role |
|---|---|---|
| `--bg-page` | `#f0eee6` | Warm stone/oat page background canvas (`--text-primary` contrast: 15.87:1) |
| `--bg-surface` | `#faf9f5` | Warm ivory reading surfaces, rail, header, tables, panels, inputs |
| `--bg-subtle` | `#e7e4da` | Soft oat table headers, code blocks, pills, active nav fill, hover fills |
| `--text-primary` | `#141413` | Headings, body copy, strong labels (17.50:1 on surface) |
| `--text-secondary` | `#3d3c37` | Supporting prose, nav links, labels (10.49:1 on surface) |
| `--text-muted` | `#525049` | Breadcrumbs, eyebrows, captions, footer (7.66:1 on surface) |

### Terracotta Editorial Interaction Accent

| Token | Value | Role |
|---|---|---|
| `--link` | `#8f3f26` | Links, primary action fill, active nav text (6.86:1 on surface) |
| `--link-hover` | `#6e2e1b` | Hover state for links and `.primary-action` |
| `--link-visited` | `#5c3b52` | Visited inline links (9.05:1 on surface) |
| `--on-accent` | `#faf9f5` | Text on `--link` / `--link-hover` and chart hatch gaps |
| `--focus` | `#8f3f26` | `:focus-visible` outline color |
| `--selection-bg` | `#f0dfd4` | Text selection background (`::selection`) |

### Warm Hairline Rules

| Token | Value | Role |
|---|---|---|
| `--border-strong` | `#767268` | Controls, `.evidence-status`, dashed empty states (4.55:1 on surface) |
| `--border-subtle` | `#d8d4c8` | Structural dividers, panels, tables, header/rail hairlines |

### Evidence & System Semantics

Pair every semantic tint with a text label, border style, and glyph—never color alone.

| Token Pair | Foreground | Background | Role |
|---|---|---|---|
| Success (`--success-fg` / `--success-bg`) | `#1d4f33` | `#e4ede3` | Online status, `.best` badge, `.matrix .good` (7.90:1) |
| Warning (`--warning-fg` / `--warning-bg`) | `#654300` | `#f3e7ca` | `.evidence-status.exploratory`, `#notice`, `.warn` (7.25:1) |
| Error (`--error-fg` / `--error-bg`) | `#822220` | `#f4e1de` | `.error`, offline status, `.matrix .bad` (7.58:1) |
| Info (`--info-fg` / `--info-bg`) | `#1d4358` | `#e6ecee` | `.callout` (8.82:1) |

### Chart Series (Monochrome-Distinct)

Series tokens remain 6.86:1–9.15:1 against `--bg-surface`:

| Token | Value | Usage |
|---|---|---|
| `--chart-1` | `#204a6b` | Primary series (`.legend i.solid`) |
| `--chart-2` | `#8f3f26` | Secondary series (`.legend i.hatched`, 45° repeating stripe) |
| `--chart-3` | `#24573e` | Tertiary series (`.legend i.dotted`, 90° repeating dash) |
| `--chart-4` | `#663452` | Additional series |
| `--chart-5` | `#5b4c00` | Additional series |
| `--chart-mark` | `#faf9f5` | Chart point/mark cutout against filled bars or lines |

## 3. Evidence-State & Non-Color Encoding Rules

Evidence maturity and chart series **must never rely on color alone**.

| Class | Border | Indicator (`::before`) | Palette | Meaning |
|---|---|---|---|---|
| `.evidence-status` | `1px solid` | filled square (`.38rem`) | `--border-strong` / `--bg-subtle` / `--text-primary` | Recorded/measured baseline qualification |
| `.evidence-status.measured` | `1px solid` | filled dot (`.38rem`) | `--success-fg` / `--success-bg` / `--success-fg` | Verified measured dataset/validation evidence |
| `.evidence-status.exploratory` | `1px solid` | filled square (`.38rem`) | `--warning-fg` / `--warning-bg` / `--warning-fg` | Exploratory result (e.g., 128-row subset, feature space only) |
| `.evidence-status.pending` | `1px dashed` | hollow ring (`.38rem`) | `--border-strong` / `--bg-surface` / `--text-secondary` | Unmeasured / awaiting inputs or authorization |
| `.evidence-status.planned` | `1px dotted` | hollow square (`.38rem`) | `--border-strong` / `--bg-surface` / `--text-secondary` | Future-sprint scope (e.g., defenses) |

Additional non-color encodings in [dashboard/web/styles.css](dashboard/web/styles.css):

- **Status dot** (`.status::before`): filled circle + text label for `.online` / `.offline`.
- **Charts & legends** (`.legend i`): combine hue with pattern (`solid`, `hatched`, `dotted`).
  Canvas/SVG attack curves must retain dash patterns or bar hatching so series remain
  distinguishable in grayscale and print.
- **Exact-data fallbacks:** Pair charts with accessible exact-data tables and keyboard-scrollable
  `.table-wrap` / `.chart-scroll` / `.attack-chart-scroll` regions.

## 4. Typography & Zero-Download Policy

No external webfonts, CDNs, or frontend build steps are permitted. The dashboard runs
under a self-only CSP ([dashboard/README.md](dashboard/README.md)).

### Font Stacks (Local System Fonts Only)

```css
--font-sans: system-ui, -apple-system, "Segoe UI", "Helvetica Neue", "Liberation Sans", Arial,
  "Noto Sans Arabic", Tahoma, sans-serif;
--font-serif: Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua",
  "Liberation Serif", "DejaVu Serif", serif;
--font-mono: "SFMono-Regular", Consolas, "Liberation Mono", "DejaVu Sans Mono", ui-monospace,
  monospace;
--font-arabic-sans: "Noto Sans Arabic", "Segoe UI", Tahoma, Arial, sans-serif;
--font-arabic-serif: "Noto Naskh Arabic", "Amiri", "Traditional Arabic", "Geeza Pro",
  var(--font-arabic-sans);
```

- Use `--font-serif` (`--font-arabic-serif` in Arabic) for `h1` and `h2` display headings.
- Use `--font-sans` for `h3`, prose, labels, tables, captions, and UI controls.
- Use `--font-mono` for hashes, JSON, `<pre>`, `<code>`, `.provenance dd`, and `.chart-readout`.
- Disable ligatures (`font-variant-ligatures: none`) in `code`, `pre`, and `textarea`.
- Enable `font-variant-numeric: tabular-nums lining-nums` on `body` and `tabular-nums` on
  `table`, `.stat strong`, `.split-row strong`, and `.matrix strong` so metrics align vertically.

### Type Scale & Reading Measure (Root `16px`)

| Token | Value | Typical Use |
|---|---|---|
| `--text-2xs` | `.72rem` | Pills, table headers, `.stat-label`, table counter prefix |
| `--text-xs` | `.78rem` | `.research-status`, `.evidence-status`, breadcrumbs, meta, footer |
| `--text-sm` | `.85rem` | Nav items, buttons, inputs, tables, `.scope-note`, `.empty-state` |
| `--text-md` | `.95rem` | Lead paragraphs, `.callout`, `caption`, `.markdown-body` |
| `--text-base` | `1rem` | Body copy (`line-height: 1.7` Latin, `1.8` Arabic) |
| `--text-lg` | `1.12rem` | Sub-section emphasis |
| `--text-xl` | `1.35rem` | `h3` (`line-height: 1.3`, `letter-spacing: -.01em`) |
| `--text-2xl` | `1.65rem` | `h2` (`--font-serif`, `font-weight: 600`, `line-height: 1.24`, `letter-spacing: -.015em`) |
| `--text-3xl` | `clamp(2rem, 3.4vw, 2.6rem)` | `h1` (`--font-serif`, `font-weight: 600`, `line-height: 1.14`, `letter-spacing: -.02em`) |
| `--leading-ui` | `1.45` | Compact UI strips and labels |
| `--measure` | `68ch` | Default body `p` and `.markdown-body` lists |
| `--measure-narrow` | `58ch` | `.page-heading p` lead copy |

## 5. Bilingual EN/AR & Logical CSS Rules

Language switching (`locale.js`) persists in `localStorage` under `arsm-language` and
updates `<html lang dir>` between English (`en`, `ltr`) and formal Modern Standard Arabic
(`ar`, `rtl`).

- **Logical properties only:** Always use `margin-inline-*`, `padding-inline-*`,
  `border-inline-*`, `inset-inline-*`, `margin-block-*`, `padding-block-*`,
  `border-block-*`, and `text-align: start` / `end`. Avoid physical `left`/`right`
  for layout offsets, borders, or alignment (exception: `pre` and `code` intentionally
  force `direction: ltr; text-align: left;`).
- **Arabic overrides (`html[lang="ar"]`):**
  - Body switches to `--font-arabic-sans` with `line-height: 1.8`.
  - Headings (`h1`, `h2`) switch to `--font-arabic-serif` with `line-height: 1.4`; `h3` uses `line-height: 1.4`.
  - Reset `letter-spacing: normal` and `text-transform: none` on headings, labels,
    eyebrows, `th`, pills, tags, captions, legends, and counters (Arabic glyphs must
    never be letter-spaced or uppercased).
  - Table caption counter switches from `"Table " counter(table) " · "` to
    `"جدول " counter(table) " · "`.
- **Bidirectional isolation:** `code`, `bdi`, `[dir="ltr"]`, and `[data-release]` set
  `unicode-bidi: isolate`. Keep `.language-switch` and `.chart-scroll` in `direction: ltr`
  so toggles and plots stay geometrically stable.
- **Mixed-language terminology:** Keep Western numerals and untranslated technical terms
  (`white-box`, `black-box`, `transfer`, `surrogate`, `cohort`, `norm`, `perturbation`,
  `frozen benchmark`, `freeze gate`, `frozen baseline`, `frozen model`, `feature space`,
  `adversarial example`, `adversarial attack`, `ASR`) in English without parenthetical
  Arabic glosses. Never translate API option values, JSON keys, or hashes.

## 6. Layout, Navigation & Key Components

### Spacing Scale & Breakpoints

```css
--space-1: .25rem;   --space-2: .5rem;    --space-3: .75rem;   --space-4: 1rem;
--space-5: 1.25rem;  --space-6: 1.5rem;   --space-8: 2rem;     --space-10: 2.5rem;
--space-12: 3rem;    --space-16: 4rem;    --rail-width: 14rem; --radius-sm: 6px;
```

- **Document frame:** `.content` caps at `max-width: 1200px`, centered with
  `padding: var(--space-6) var(--space-8) var(--space-12)`.
- **Left navigation rail (`aside`):** Fixed `width: var(--rail-width)` (`14rem`) on
  desktop with `border-inline-end: 1px solid var(--border-subtle)`; `main` offsets by
  `margin-inline-start: var(--rail-width)`.
  - `<= 1000px`: `.grid` collapses to a single column.
  - `<= 960px`: `aside` becomes a stacked top navigation bar (`main { margin: 0 }`).
  - `<= 760px`: nav links and `.views-nav` become 2-column grids; `.breadcrumb` hides;
    `.scroll-hint` becomes visible; `.stats` wraps to 2 columns.
  - `<= 420px`: `.stats` stacks to 1 column.

### Core Components

- **Skip link & landmark:** Every route starts with `.skip-link` (off-screen until focused)
  targeting a focusable `<main id="main-content">`.
- **Header & toolbar:** `header` uses `min-height: 3.25rem` with `.breadcrumb`, `.release-pill`,
  and `.language-switch` (active button uses `--text-primary` background / `--bg-surface` ink).
- **`.research-status` strip:** Project-wide evidence qualification bar directly below the
  header, fed by `GET /v1/status` with SSR fallback.
- **Interactive controls:** `button`, `select`, `input`, `textarea`, `summary`, and nav links
  use `min-height: 2.5rem` (40px at 16px root) and `--radius-sm: 6px`. Primary CTA uses
  `.primary-action` (`--link` fill, `--on-accent` text).
- **Focus indicator:** `:focus-visible` draws a `2px solid var(--focus)` outline with
  `outline-offset: 2px` (`4px` under `prefers-contrast: more`).
- **Panels, stats & tables:** Hairline-bordered `.panel`, `.stats` strip, `.callout`,
  `.scope-note`, `.empty-state` (dashed border), `.table-wrap` with auto-numbered `caption`,
  and `.matrix` 2×2 confusion matrices.
- **Decorative illustrations:** Local WebP assets in `dashboard/web/assets/` styled via
  [dashboard/web/visuals.css](dashboard/web/visuals.css) as hairline figure plates with
  `alt=""`, `aria-hidden="true"`, explicit dimensions, and `display: none` in print.

## 7. Accessibility, Contrast & Print

- **`prefers-reduced-motion: reduce`:** Forces `scroll-behavior: auto`, collapses all
  animation/transition durations to `.01ms`, and stops the `.loading::before` spinner.
- **`prefers-contrast: more`:** Promotes `--border-subtle` to `--border-strong`, raises
  panel/control borders to `2px`, thickens link underlines to `.12em`, and widens
  `:focus-visible` outlines to `4px`.
- **`forced-colors: active`:** Applies `1px solid CanvasText` borders to panels, nav items,
  badges, and tables; highlights active nav/tab buttons with `2px solid Highlight`; preserves
  button/pill readability with `forced-color-adjust: auto`.
- **`@media print`:** Hides `aside`, `header`, `.toolbar`, controls, `.skip-link`,
  `.language-switch`, `#notice`, `.scroll-hint`, `.td-controls-panel`, and `.illustration`.
  Sets `#ffffff` background, `11pt` body text, `max-width: none` content, reveals hidden
  `.guided-story [data-stage]` and `.td-stage` steps, removes overflow clipping, wraps wide
  tables (`overflow-wrap: anywhere`), and prevents splits inside figures, panels, and table rows.
- **Live regions & states:** Loading/empty/offline/gate updates announce via live regions with
  `aria-busy`; disable buttons only while a request is in flight (or when gated).

## 8. Do's & Don'ts for Future UI Edits

### Do

- Consume existing CSS custom properties from [dashboard/web/theme.css](dashboard/web/theme.css)
  for every color, spacing step, font, and radius.
- Put shared layout/components in `styles.css`, illustration rules in `visuals.css`, and
  route-specific tweaks in that route's CSS file only.
- Pair every status badge and chart series with a non-color cue (label, glyph, border style,
  dash pattern, or hatch).
- Write logical CSS properties and verify both `en` (LTR) and `ar` (RTL) layouts.
- Keep all CSS, JS, fonts, and images local and self-hosted with zero build step.

### Don't

- Hard-code hex/rgb colors outside `theme.css` or reintroduce the retired dark/neon theme.
- Add drop shadows, glassmorphism, decorative gradients, or pill-shaped cards that break the
  editorial hairline register.
- Download Google Fonts, CDNs, icon libraries, or npm runtime bundles.
- Use `letter-spacing` or `text-transform: uppercase` in Arabic or inside shared rules that
  leak into `html[lang="ar"]`.
- Hide exploratory/pending caveats, alter API option values during translation, or bypass
  the prediction freeze gate / `PREDICTION_API_TOKEN`.

## 9. Agent Prompt Guide

Paste this into future UI tasks targeting `dashboard/web/`:

```text
Follow DESIGN.md and dashboard/web/theme.css strictly. Keep the light editorial
research-lab aesthetic (hairline borders, no shadows, near-square 6px radius,
local system fonts only, zero external CDNs/webfonts). Use only theme.css tokens—
never hard-code colors. Pair every status/chart color with non-color cues
(border style + glyph + label or dash/hatch pattern). Use logical CSS properties
(inline/block) and preserve html[lang="ar"] RTL overrides, tabular-nums,
:focus-visible, reduced-motion, high-contrast, forced-colors, and print rules.
Keep edits scoped to the requested route and run make js-check, make js-test,
and relevant pytest UI checks.
```

## 10. Verification Checklist

Run the checks matching your change from the repository root:

- **JS syntax & helper tests** (any `dashboard/web/*.js` edit):
  `make js-check && make js-test`
- **Docs & link integrity** (any `*.md` edit, including this file):
  `python -m pytest tests/test_docs_links.py tests/test_repository_hygiene.py -q`
- **UI, presentation, security & RTL checks** (HTML/CSS/JS changes):
  `python -m pytest tests/test_html_dashboard.py tests/test_dashboard_presentation.py tests/test_dashboard_ux.py tests/test_dashboard_security.py tests/test_web_security.py -q`
- **Browser visual & responsive E2E** (layout/CSS/route changes, Node 22+ with API running):
  `node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000`
- **Manual checks (not replaced by automation):** native Arabic review, screen-reader
  walkthrough, physical mobile RTL check, printed PDF pagination, and projector readability.

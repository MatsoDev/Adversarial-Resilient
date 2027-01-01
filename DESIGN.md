# DESIGN.md — ARSM Visual Design System

> Source of truth: [dashboard/web/theme.css](dashboard/web/theme.css), [dashboard/web/styles.css](dashboard/web/styles.css), and [dashboard/web/viz.css](dashboard/web/viz.css).
> Every color, spacing step, font stack, and radius in `dashboard/web/` must consume `theme.css` tokens. Do not hard-code hex/rgb/hsl values outside `theme.css`.

## 1. Visual Register

ARSM's dashboard uses a **quiet, light, editorial research-lab** aesthetic (`color-scheme: light`, no dark theme, no drop shadows, no decorative gradients, no glassmorphism):
- Pale warm paper canvas (`--bg-page`), ivory reading surfaces (`--bg-surface`), crisp `1px` hairlines (`--border-subtle`, `--border-strong`), and near-square corners (`--radius-sm: 6px`).
- Terracotta editorial accent (`--link`) reserved for links, primary CTAs, active route state, and keyboard focus. Semantic tints encode evidence or system status only.
- Honest scientific tone: measured, exploratory, pending, and planned states remain visually distinct.

## 2. Token Contract (`dashboard/web/theme.css`)

| Group | Tokens | Role |
|---|---|---|
| Canvas & Ink | `--bg-page` (`#f0eee6`), `--bg-surface` (`#faf9f5`), `--bg-subtle` (`#e7e4da`), `--text-primary` (`#141413`), `--text-secondary` (`#3d3c37`), `--text-muted` (`#525049`) | Paper background, reading panels, headers/pills, ink hierarchy |
| Interaction | `--link` (`#8f3f26`), `--link-hover` (`#6e2e1b`), `--link-visited` (`#5c3b52`), `--on-accent` (`#faf9f5`), `--focus` (`#8f3f26`), `--selection-bg` (`#f0dfd4`) | Links, primary actions, `:focus-visible`, selection |
| Hairlines | `--border-strong` (`#767268`), `--border-subtle` (`#d8d4c8`) | Controls/dashed empty states, structural dividers |
| Semantics | `--success-fg`/`--success-bg` (`#1d4f33`/`#e4ede3`), `--warning-fg`/`--warning-bg` (`#654300`/`#f3e7ca`), `--error-fg`/`--error-bg` (`#822220`/`#f4e1de`), `--info-fg`/`--info-bg` (`#1d4358`/`#e6ecee`) | Paired always with text label, border style, and glyph |
| Chart Series | `--chart-1` (`#204a6b`), `--chart-2` (`#8f3f26`), `--chart-3` (`#24573e`), `--chart-4` (`#663452`), `--chart-5` (`#5b4c00`), `--chart-mark` (`#faf9f5`) | Monochrome-distinct series paired with solid/hatched/dotted patterns |

### Evidence-State Non-Color Encodings

| Class | Border | Indicator (`::before`) | Meaning |
|---|---|---|---|
| `.evidence-status` | `1px solid` | filled square | Recorded/measured baseline qualification |
| `.evidence-status.measured` | `1px solid` | filled dot | Verified measured dataset/validation evidence |
| `.evidence-status.exploratory` | `1px solid` | filled square | Exploratory / `candidate_exploratory` result |
| `.evidence-status.pending` | `1px dashed` | hollow ring | Unmeasured / awaiting inputs or authorization |
| `.evidence-status.planned` | `1px dotted` | hollow square | Future-sprint scope |

## 3. Pure-SVG Empirical Visualization Layer

All empirical visualizations live in [dashboard/web/viz-engine.js](dashboard/web/viz-engine.js) and [dashboard/web/viz.css](dashboard/web/viz.css):
- **Pure-SVG charts (+ one 2D `<canvas>` bar chart):** Pareto scatters, adaptive-vs-replay dumbbell gaps, hatched horizontal bars, multi-series timelines, and score-shift threshold rulers (`research.html` retains one 2D `<canvas>` grouped bar chart for historical model metrics). Zero Canvas 3D, zero WebGL, zero decorative illustrations, and zero `assets/` clip art.
- **Tokens:** `viz-engine.js` and `viz.css` consume `theme.css` custom properties via CSS classes (no duplicated palette fallback objects); `app.js` reads tokens via `getComputedStyle` for the 2D `<canvas>` chart.
- **Non-color & fallback contract:** Distinct dash/hatch/marker patterns for grayscale and print legibility, paired with accessible exact-data `<details>` tables and keyboard-scrollable containers (`.table-wrap`, `.chart-scroll`, `.attack-chart-scroll`).

## 4. Typography & Zero-Download Policy

No external webfonts, CDNs, or frontend build steps (strict self-only CSP):
- `--font-serif` / `--font-arabic-serif` for `h1` and `h2`.
- `--font-sans` / `--font-arabic-sans` for `h3`, prose, tables, labels, and controls.
- `--font-mono` (ligatures disabled) for hashes, JSON, `<code>`, `<pre>`, `.provenance dd`, and `.chart-readout`.
- `tabular-nums` on `body`, tables, `.stat strong`, `.split-row strong`, and `.matrix strong`.
- Type scale: `--text-2xs` (`.72rem`) through `--text-3xl` (`clamp(2rem, 3.4vw, 2.6rem)`), measure `--measure: 68ch` / `--measure-narrow: 58ch`.

## 5. Bilingual EN/AR & Logical CSS

Language switching (`locale.js`, key `arsm-language` in `localStorage`) toggles `<html lang dir>` between English (`en`, `ltr`) and formal Modern Standard Arabic (`ar`, `rtl`):
- **Logical CSS properties only:** `margin-inline-*`, `padding-inline-*`, `border-inline-*`, `inset-inline-*`, `text-align: start`/`end` (`pre`/`code` intentionally stay `direction: ltr; text-align: left`).
- **Arabic rules (`html[lang="ar"]`):** Switch to Arabic font stacks, relax body line-height (`1.8`) and heading line-height (`1.4`), reset `letter-spacing: normal` and `text-transform: none`, and switch table caption counter to `"جدول " counter(table) " · "`.
- **Bidirectional isolation:** `code`, `bdi`, `[dir="ltr"]`, `[data-release]` use `unicode-bidi: isolate`. Keep `.language-switch` and `.chart-scroll` LTR.
- **Technical terms:** Keep Western numerals and untranslated technical terms (`white-box`, `black-box`, `transfer`, `surrogate`, `cohort`, `norm`, `perturbation`, `frozen benchmark`, `freeze gate`, `frozen baseline`, `frozen model`, `feature space`, `adversarial example`, `adversarial attack`, `ASR`) in English without parenthetical Arabic glosses. Never translate API option values, JSON keys, or hashes.

## 6. Layout, Accessibility & Print

- **Frame:** Fixed `--rail-width: 14rem` left rail (`border-inline-end`), `.content` capped at `1200px`, single-column `.grid` at `<= 1000px`, stacked top nav at `<= 960px`, 2-column nav/stats at `<= 760px`, 1-column stats at `<= 420px`.
- **Controls & landmarks:** `.skip-link` to `<main id="main-content">`, `type="button"` on every JS button, `min-height: 2.5rem` controls, `2px solid var(--focus)` `:focus-visible` outline (`4px` under `prefers-contrast: more`), live regions with `aria-busy`.
- **Media queries:**
  - `prefers-reduced-motion: reduce` — collapses animation/transition durations to `.01ms`, disables scroll smoothing and spinner animation.
  - `prefers-contrast: more` — promotes `--border-subtle` to `--border-strong`, `2px` borders, thicker underlines, `4px` focus outline.
  - `forced-colors: active` — explicit `CanvasText` / `Highlight` system borders.
  - `@media print` — hides rail/header/controls/skip-link/notices, sets white background and `11pt` body, auto-reveals story/demo stages and `<details>`, wraps wide tables, prevents splits inside panels/figures/rows.

## 7. Verification

```bash
make js-check && make js-test
.venv/bin/python -m pytest tests/test_html_dashboard.py tests/test_dashboard_presentation.py tests/test_dashboard_ux.py tests/test_web_security.py -q
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000
```

Manual checks (not replaced by automation): native Arabic terminology review, screen-reader walkthrough, physical mobile RTL check, printed PDF pagination, and projector legibility.

# Adversarial-Resilient Security Models

Defensive machine learning research on static malware detection (EMBER2018) with preprocessing, baseline modeling, constrained feature-space evasion attacks, surrogate transfer evaluation, and multi-stage adversarial defenses. A FastAPI service exposes read-only artifact routes and serves a bilingual (English / Arabic RTL) HTML/CSS/pure-SVG research dashboard under strict self-only CSP.

[Quick start](#quick-start) · [Dashboard](#dashboard) · [Status](#research-status) · [Documentation](docs/README.md)

## Quick start

**Local (Python 3.11 or 3.12, no datasets or weights required):**

```bash
git clone https://github.com/MatsoDev/Adversarial-Resilient.git
cd Adversarial-Resilient
make setup PY=python3.11
make dashboard
```

Open <http://localhost:8501/dashboard/> and confirm release badge **v1.0.0 · Sprint 16**. Alternatively run the API and dashboard on port `8000` with `.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`, or launch the Compose `api` service (`cp .env.example .env && docker compose up --build api`). See [development](docs/development.md) and [clean-checkout reproduction](docs/how_to_reproduce.md) for Windows, offline training/defense runners, and verification commands.

## Dashboard

![Research overview showing the EMBER feature-space flow, maturity status, and recorded highlights](docs/figures/dashboard/research-overview.png)

![Attack comparison showing cohort statistics and accuracy-change heatmap across epsilon values](docs/figures/dashboard/attack-comparison.png)

![Defense evaluation showing Sprint 12 Pareto trade-off frontier across clean accuracy and adaptive L-infinity robustness](docs/figures/dashboard/defense-evaluation.png)

![Arabic RTL overview showing right-to-left layout and isolated technical English identifiers](docs/figures/dashboard/overview-arabic-rtl.png)

The dashboard includes **Research Overview** (`/dashboard/`), **Training Demo** (`/dashboard/training-demo.html`), **Attack Explorer** (`/dashboard/attacks.html`), **Transfer & Realism** (`/dashboard/transfer.html`), **Defenses & Latency** (`/dashboard/defenses.html`), and **Research & Controls** (`/dashboard/research.html`). Charts use pure SVG (plus one 2D `<canvas>` grouped bar chart on `research.html`) with non-color patterns and exact-data table fallbacks.

## Research status (`v1.0.0 · Sprint 16`)

| Gate / Area | Status | Notes |
|---|---|---|
| M1 · Frozen baseline (`≥ 93%`) | **Blocked** | Best candidates: **92.5778%** GPU / **92.18%** extended / **90.9467%** CPU operating-validation. Official **200,000-row** EMBER2018 test split remains **unopened**. `POST /predict`, `POST /upload`, and `GET /v1/baseline` return HTTP `503`. |
| Phase 2 defenses (Sprints 9–12) | `candidate_exploratory` | `baseline_frozen: false`; M4 checkpoint is **`below_target`** (`90.625%` policy / `65.23%` `full_stacked_nodae` BPDA vs. `91%`). Distillation dropped; 4-epoch DAE disabled on default path. |
| Transfer & realism | Partial / pending | Scalar-policy surrogate transfer recorded on `candidate_exploratory` basis; real black-box transfer and problem-space PE validity remain pending/unestablished. |
| Verdict invariants | Enforced | `Alert ≠ Malware`; `unavailable != clean`; feature-space attacks only. |

See [progress](docs/progress.md), [Comparison Report v1](docs/comparison_report_v1.md), [Phase 1 report](docs/sprint8_phase1_report.md), and [threat model v1.0](docs/threat_model_v1.0.md).

## Verification

Run `make check` (`ruff` + `pytest`), `make js-check js-test` for dashboard changes, and `make security` (`pip-audit` + `bandit -ll`). See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md).

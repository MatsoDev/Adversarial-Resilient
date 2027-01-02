# Adversarial-Resilient Security Models

Defensive machine learning research on static malware detection (EMBER2018) with preprocessing, baseline modeling, constrained feature-space evasion attacks, surrogate transfer evaluation, and multi-stage adversarial defenses. A FastAPI service exposes read-only artifact routes and token-gated prediction/detection endpoints.

[Quick start](#quick-start) · [Status](docs/progress.md) · [Documentation](docs/README.md)

## Quick start

**Local (Python 3.11 or 3.12, no datasets or weights required):**

```bash
git clone https://github.com/MatsoDev/Adversarial-Resilient.git
cd Adversarial-Resilient
make setup PY=python3.11
make serve
```

The API listens on <http://127.0.0.1:8000> (OpenAPI docs at <http://127.0.0.1:8000/docs>; liveness at `/health`). See [development](docs/development.md) and [clean-checkout reproduction](docs/how_to_reproduce.md) for Windows, offline training/defense runners, and verification commands.

> **Note:** The previous HTML/CSS/JS dashboard UI has been removed (`dashboard/`, `DESIGN.md`, and `docs/figures/dashboard/`); the ARSM logo is retained at [arsm-logo.png](docs/figures/arsm-logo.png).

## Research status (`v1.0.0 · Sprint 16`)

| Gate / Area | Status | Notes |
|---|---|---|
| M1 · Frozen baseline (`≥ 93%`) | **Blocked** | Best candidates: **92.5778%** GPU / **92.18%** extended / **90.9467%** CPU operating-validation. Official **200,000-row** EMBER2018 test split remains **unopened**. `POST /predict`, `POST /upload`, and `GET /v1/baseline` return HTTP `503`. |
| Phase 2 defenses (Sprints 9–12) | `candidate_exploratory` | `baseline_frozen: false`; M4 checkpoint is **`below_target`** (`90.625%` policy / `65.23%` `full_stacked_nodae` BPDA vs. `91%`). Distillation dropped; 4-epoch DAE disabled on default path. |
| Transfer & realism | Partial / pending | Scalar-policy surrogate transfer recorded on `candidate_exploratory` basis; real black-box transfer and problem-space PE validity remain pending/unestablished. |
| Verdict invariants | Enforced | `Alert ≠ Malware`; `unavailable != clean`; feature-space attacks only. |

See [progress](docs/progress.md), [Phase 1 EMBER2018 report](docs/sprint8_phase1_report.md), [Phase 2 CIC-IDS-2017 report](docs/phase2_cicids_report.md), [Colab Pro workflow](docs/colab_workflow.md), and [threat model v1.0](docs/threat_model_v1.0.md).

## Verification

Run `make check` (`ruff` + `pytest`) and `make security` (`pip-audit` + `bandit -ll`). See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY_AUDIT.md](docs/security/SECURITY_AUDIT.md).

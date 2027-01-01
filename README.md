# Adversarial-Resilient Security Models

Defensive machine learning research on malware and network-intrusion detection.
It includes preprocessing and baseline training for the public EMBER2018 and
CIC-IDS-2017 feature datasets. Its FastAPI dashboard replays recorded EMBER
experiments in English and Arabic.

[Dashboard preview](#dashboard) · [Documentation](docs/README.md) · [Project status](docs/progress.md)

## Quick start

On Linux with Git, GNU Make, and Python 3.11 or 3.12, run:

```bash
git clone https://github.com/MatsoDev/Adversarial-Resilient.git
cd Adversarial-Resilient
make setup PY=python3.11
make dashboard
```

Use `PY=python3.12` if that is your installed version. Open
<http://localhost:8501/dashboard/> and look for **v1.0.0 · Sprint 16**.
Recorded results are included in the checkout and require no datasets,
model weights, or token. For Windows, Docker, and platform requirements,
see the [development guide](docs/development.md).

## Dashboard

![Research overview showing the research flow from EMBER feature records to planned defenses](docs/figures/dashboard/research-overview.png)

![Attack comparison showing cohort statistics and the default accuracy-change-versus-epsilon effect chart](docs/figures/dashboard/attack-comparison.png)

The attack comparison defaults to an accuracy-change heatmap matrix (with
baseline and tie indicators), alongside an ASR heatmap and grouped bar charts
for mean L2, L0, and L∞ perturbation norms.

Follow the [Phase 1 walkthrough](docs/sprint8_demo.md) to replay cases and export the cohort CSV.
The overview also links a **Before & after training demo**
(`/dashboard/training-demo.html`) that replays a recorded CPU `TabularMLP` trace
and the same held-out input before and after training.

![Before and after training demo showing the same held-out EMBER probe predicted malicious before training and benign after training, with input × gradient attribution bars](docs/figures/dashboard/training-demo-after.png)

Run `make check` and, for browser UI changes, `make js-check js-test` before
contributing. See the [contribution guide](CONTRIBUTING.md)
and [threat model](docs/threat_model_v1.0.md) for the project workflow and scope.

## Research status

Phase 1 results cover exploratory feature-space experiments. The best
baseline achieved **92.5778%** operating-validation accuracy, below the
**93%** freeze gate, and the official test remains unopened. Live prediction
requires a verified frozen model and a token. Scalar-policy transfer
measurements and Sprint 9–12 defense evaluations are recorded on a
`candidate_exploratory` basis; technical Security review covers scalar
feature-space bounds only. See [project status](docs/progress.md) and the
[Phase 1 report](docs/sprint8_phase1_report.md).

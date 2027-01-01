# Progress tracker

**Last updated:** 2027-01-01 · **Current sprint:** Sprint 8 Phase 1 closure (M2 candidate/exploratory artifacts complete; M1 blocked).

| Milestone | Status |
|---|---|
| M0 · Foundations | Complete. [Sprint 1 report](sprint1_report.md) |
| M1 · Frozen baseline | Blocked. Candidates reached **92.5778%** GPU / **90.9467%** CPU operating-validation accuracy, both below the **93%** freeze gate. The official test remains unopened. [Training follow-up](sprint6_report.md#baseline-training-follow-up--2026-11-21) |
| M2 · Phase 1 report and adversarial dataset | Candidate/exploratory artifacts complete. Report, demo, case catalogue, CSV, scalar policy review, threat model v1.0, [transfer evaluation](results/transfer_reference.json) (P1-03), and [versioned adversarial dataset + plots](data_cards/adversarial_ember_v1.md) (P1-04) are available on `candidate_exploratory` basis. Independent human reproduction and supervisor presentation remain pending. [Phase 1 acceptance items](sprint8_phase1_report.md#demo-and-review) |
| M3–M7 · Phase 2 | Planned. [Milestone schedule](project_plan.md#milestone-summary) |

## Sprint evidence

| Sprint | Outcome |
|---|---|
| 1 · Foundations | Pinned environment, threat model draft, and MNIST tooling demo. [Report](sprint1_report.md) |
| 2 · Data | EMBER2018 v2 and CIC-IDS-2017 preprocessing, manifests, and EDA. Optional CIC-MalMem and NSL-KDD were skipped. [Report](sprint2_report.md) |
| 3 · Baselines | Recorded development-subset validation and dashboard MVP. [Report](sprint3_report.md) |
| 4 · Tuning | CPU/GPU measurements, calibration, and authenticated prediction gate. [Report](sprint4_report.md) |
| 5 · Exploratory evaluation | 21 recorded EMBER configurations with CleverHans cross-checks and 57 recorded case summaries. Frozen-benchmark acceptance remains pending. [Report](sprint5_report.md) |
| 6 · Transfer and realism | Offline transfer infrastructure and bilingual evidence views. [Report](sprint6_report.md) · [Presentation reviews](README.md#maintenance-records) |
| 7 · Recorded cases | Searchable catalogue, shareable replay links, authenticated upload and history, and recovered cohort confusion matrices and L0 distributions. L2/L∞ distributions remain unavailable. [Case card](data_cards/sprint7_recorded_cases.md) · [Cohort analysis](results/sprint7_cohort_analysis.md) |
| 8 · Phase 1 review | Report, walkthrough, threat model v1.0, reviewed 18-feature scalar policy, `candidate_exploratory` transfer measurements (`cpu_surrogate_v1` CNN → `cpu_candidate_v1` MLP), versioned 256-row adversarial dataset manifest/card/plots, and Phase 2 workshop draft. [Report](sprint8_phase1_report.md) · [Transfer](results/transfer_reference.json) · [Dataset card](data_cards/adversarial_ember_v1.md) · [Walkthrough](sprint8_demo.md) · [Workshop](sprint8_defense_workshop.md) |

## Recent updates

- **2027-01-01:** Completed Sprint 8 P1-03, P1-04, and P1-06 on `candidate_exploratory` basis (`M1` remains blocked at **92.5778%** GPU / **90.9467%** CPU < **93%**; official test unopened): trained a 1-epoch `TabularCNN` surrogate (`73.6178%` operating-val accuracy) with identical seed/partitions/scaler, recorded validated [transfer measurements](results/transfer_reference.json) (`0/89` source flips, `0/119` transferred target flips vs. `1/119` target white-box flip at `ε = 0.1`), added reusable `src/attacks/dataset.py` + `scripts/generate_adversarial_dataset.py` producing verified local `.npz` arrays, [manifest](data/manifests/adversarial_ember_v1.json), [data card](data_cards/adversarial_ember_v1.md), and real [accuracy](figures/sprint7_accuracy_vs_eps.png) / [norm](figures/sprint7_perturbation_norms.png) plots. Independent human reproduction and supervisor presentation remain pending.
- **2026-12-30:** Added the committed offline before/after [training demo trace](results/training_demo_trace.json) served via `/v1/training-demo`, adopted the warm editorial palette documented in [DESIGN.md](../DESIGN.md), and completed a cleanup/review pass (centralized `src.config.SEED` defaults and `ensure_dirs()`, numerically stable chunked variance in `compute_scaler_stats`, and documentation sync). M1 baseline freezing, official test evaluation, real transfer measurements, and technical Security review remain pending.

## How to update this file

Update the date and milestone row when project status changes. Link to the
report, PR, or run that supports the change. Record schedule changes in the
[project plan](project_plan.md) and rationale in the [decisions log](DECISIONS.md).
Dated maintenance evidence is linked from the [docs index](README.md#maintenance-records).

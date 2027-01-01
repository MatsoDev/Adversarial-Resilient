# Graduation Thesis Draft — Adversarial-Resilient Security Models

**Institution:** Pharos University in Alexandria · **Academic Year:** 2026–2027
**Team:** 9 members — AI Engineer (AI, 1), Data Scientist / Second ML Engineer (DS, 1), Computer Science (CS, 2), Security (SS, 5: SS-A Malware 2, SS-B Network 2, SS-C Threat Analysis & Documentation Lead 1)
**Milestone:** M6 — Sprint 15 Thesis Draft (`candidate_exploratory`, post-M5 Feature Freeze at `c54ceb4`)
**Active Release Context:** Final release identifier **`v1.0.0 · Sprint 16`** (`dashboard/web/release.js`), built on Sprint 14 Feature Freeze (`fee4ecc`), post-Sprint-14 integrity/provenance hardening (`7f26982`), dead-code/legacy-Streamlit isolation (`c54ceb4`), and Sprint 15 thesis/demo integration (`88a82c0`). See [`sprint16_handover.md`](../sprint16_handover.md) and [`model_cards/`](../model_cards/baseline_candidate.md).

> **Research Integrity & Gate Notice (Applies to All Chapters)**
>
> - **M1 Freeze Gate Status:** **Blocked.** No baseline model achieved the predeclared **93.0000%** operating-validation accuracy gate. Best historical full-data GPU candidate (`owner-baseline-run-01`, GTX 1660 SUPER): **92.5778%** (`0.97093` ROC-AUC). Best local CPU candidate (`cpu_candidate_v1`, NLL-selected Trial 1): **90.9467%** (`0.97102` ROC-AUC; Trial 3 reached **92.7067%** selection accuracy but lost NLL selection). The official **200,000-row EMBER2018 test split remains unopened** (`test_evaluated: false`). `FrozenBaseline(..., require_frozen=True)` stays strictly enforced on `POST /predict` and `POST /upload` (HTTP `503`).
> - **Phase 2 Evidence Stage:** All Sprint 9–14 defense evaluations are **`candidate_exploratory`** (`baseline_frozen: false`) executed under locked protocol [`phase2-ember2018-val256-v1`](../phase2_evaluation_protocol.md).
> - **M4 Robustness Checkpoint (91% Target):** **`below_target`**. On the primary 18-feature scalar policy (`PGD-10`, `ε=0.10`), best adaptive accuracy is **90.625%** (`232/256`, displayed rounded as `90.62%` in Sprint 12 summary tables; `−0.38 pp` below 91%). On diagnostic unconstrained `L∞` PGD-10 / BPDA (`ε=0.10`, all 2,381 features), best accuracies are **68.75%** (`full_stacked_dae`, at unacceptable **52.17%** clean benign FPR), **67.19%** (`ensemble_only`), and **65.23%** (`full_stacked_nodae`, recommended reference stack).
> - **Feature-Space vs. Problem-Space Gap:** Every attack and defense measurement in this thesis operates in static **EMBER2018 v2 feature space**. Coupled structural consistency, executable PE realizability, and preserved runtime behavior are **`not_established`**.
> - **Pending External Human Actions:** Independent human reproduction of the Phase 1 walkthrough, **live backup demo video recording**, **2 full live dress rehearsals with Q&A**, and **supervisor review / defense sign-off** remain **PENDING** (never completed by automated tooling).

---

## Abstract

Static machine-learning malware detectors achieve strong clean-data performance on benchmark corpora, yet remain vulnerable to small, adversarial input perturbations. This graduation thesis presents the design, implementation, empirical evaluation, and security hardening of **Adversarial-Resilient Security Models**, an end-to-end defensive research platform targeting static Windows Portable Executable (PE) classification on **EMBER2018 v2** (`1,000,000` records, `2,381` features, time-based split). Across two semesters and fifteen sprints, we constructed a clean-room, SHA-256-manifested data pipeline; evaluated classical and neural baselines while enforcing a strict, unopened-test **93%** freeze gate; built reproducible **ART** and **CleverHans** white-box (`FGSM`, `PGD`, `CW-L2`) and black-box surrogate transfer (`TabularCNN → TabularMLP`) harnesses under an SS-A/SS-C reviewed 18-feature scalar policy; versioned a 256-row exploratory adversarial dataset; and implemented five Phase 2 defenses under a locked adaptive evaluation protocol (`phase2-ember2018-val256-v1`).

Measured results demonstrate sharp, honest trade-offs rather than inflated claims. On diagnostic unconstrained `L∞` `PGD-10` (`ε=0.10`), Madry-style adversarial training (`hardened_v1`) lifted robust accuracy from **5.47%** (`cpu_candidate_v1` baseline) to **63.28%** (**+57.81 pp**), and our recommended fail-closed stacked pipeline (`full_stacked_nodae`: no-DAE sanitizer + standalone residual detector + `hardened_v1` + 3-family majority vote) achieved **65.23%** adaptive `BPDA-PGD-10`, **75.00%** raw-logit `CW-L2`, and **100.00%** detection of dense perturbations at **1.56%** clean detector FPR (`1.038 ms/sample` CPU), while accepting a **17.39%** clean benign FPR (**−10.55 pp** clean accuracy drop vs. baseline). Conversely, rigorous adaptive testing exposed three critical failure modes: **defensive distillation (`T=20→1`)** shrank median input gradients **11.4×** yet collapsed to **4.30%** adaptive `PGD-10` (worse than the undefended baseline); a **4-epoch bottleneck denoising autoencoder (DAE)** raised clean benign FPR to **33.70%–52.17%**; and our **global residual detector** exhibited a near-chance blind spot (**AUC `0.50–0.52`**) against sparse 18-feature scalar-policy perturbations. The system is delivered as a hardened FastAPI service, bilingual (EN/AR) plain HTML/CSS/JS dashboard with strict CSP, SQLite audit history (`schema_migrations`, POSIX `0o600`), stdlib `%PDF-1.4` and formula-safe CSV exports, Docker Compose deployment with read-only mounts, and CI verification (**868 passed, 6 skipped**, **90.52%** combined line+branch coverage at Sprint 14 M5 freeze).

---

## Chapter Index

| Chapter | Title | Owner | Primary Evidence Anchors |
|---|---|---|---|
| [Chapter 1](chapter1_introduction.md) | Introduction, Motivation, Scope & Team Roles | SS-C | [`project_plan.md`](../project_plan.md), [`sprint1_report.md`](../sprint1_report.md), [`progress.md`](../progress.md) |
| [Chapter 2](chapter2_background.md) | Background & Related Work | SS-A / SS-B | [`reading_list.md`](../reading_list.md), [`literature/`](../literature/README.md), [`sprint6_mappings.md`](../sprint6_mappings.md) |
| [Chapter 3](chapter3_methodology_datasets.md) | Methodology, Datasets & Locked Evaluation Protocol | DS | [`ember2018.md`](../data_cards/ember2018.md), [`sprint2_report.md`](../sprint2_report.md), [`phase2_evaluation_protocol.md`](../phase2_evaluation_protocol.md), [`sprint8_reviewed_scalar_policy.json`](../sprint8_reviewed_scalar_policy.json) |
| [Chapter 4](chapter4_attacks_phase1.md) | Phase 1 Baselines, Attacks, Transfer & Dataset | AI | [`sprint3_report.md`](../sprint3_report.md), [`sprint4_report.md`](../sprint4_report.md), [`sprint5_report.md`](../sprint5_report.md), [`sprint6_report.md`](../sprint6_report.md), [`sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`adversarial_ember_v1.md`](../data_cards/adversarial_ember_v1.md) |
| [Chapter 5](chapter5_defenses_phase2.md) | Phase 2 Defenses, Adaptive Testing & Ablation Study | AI + DS | [`sprint9_report.md`](../sprint9_report.md), [`sprint10_report.md`](../sprint10_report.md), [`sprint11_report.md`](../sprint11_report.md), [`comparison_report_v1.md`](../comparison_report_v1.md), [`sprint12_report.md`](../sprint12_report.md) |
| [Chapter 6](chapter6_system_design.md) | System Design, Hardening, Verification & Latency | CS | [`architecture.md`](../architecture.md), [`sprint13_report.md`](../sprint13_report.md), [`sprint14_report.md`](../sprint14_report.md), [`sprint13_inference_latency.json`](../results/sprint13_inference_latency.json), [`api/README.md`](../../api/README.md) |
| [Chapter 7](chapter7_threat_analysis_ethics.md) | Threat Analysis, Limitations, Supply-Chain Risks & Ethics | SS-C | [`threat_model_v1.0.md`](../threat_model_v1.0.md), [`final_threat_analysis.md`](../security/final_threat_analysis.md), [`SECURITY_AUDIT.md`](../security/SECURITY_AUDIT.md) |
| [Chapter 8](chapter8_conclusion.md) | Conclusion, Lessons Learned & Future Work | All | [`comparison_report_v1.md`](../comparison_report_v1.md), [`final_threat_analysis.md`](../security/final_threat_analysis.md), [`sprint14_report.md`](../sprint14_report.md) |

## Companion Sprint 15 Deliverables

- **Presentation Deck Outline (~20 slides):** [`../presentation/slides_outline.md`](../presentation/slides_outline.md)
- **10-Minute Live Demo Script + Offline Fallback:** [`../presentation/demo_script_10min.md`](../presentation/demo_script_10min.md)
- **Operator Guide (Local & Docker Compose):** [`../operator_guide.md`](../operator_guide.md)
- **Milestone M6 / Sprint 15 Report:** [`../sprint15_report.md`](../sprint15_report.md)
- **Documentation Index:** [`../README.md`](../README.md)

## Editorial & Reproducibility Conventions

1. **Verbatim measured figures:** All metrics are taken directly from committed JSON outputs under `docs/results/` and sprint reports under `docs/`. Where a Markdown summary rounded a value differently from raw JSON (e.g., `0.90625` → `90.625%` vs. `90.62%` via Python round-half-to-even), both representations are noted explicitly.
2. **Generated artifacts:** Plots under `docs/figures/` and JSON files under `docs/results/` are regenerated offline by repository scripts; they are never hand-edited.
3. **Consistency verification:** Post-Sprint-14 commit `7f26982` introduced `tests/test_results_docs_consistency.py` to mechanically cross-check headline committed JSON values, policy digests (`policy_sha256` canonical vs. `policy_file_sha256` raw), and sprint report tables.

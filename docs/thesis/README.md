# Graduation Thesis Draft — Adversarial-Resilient Security Models

**Institution:** Pharos University in Alexandria · **Academic Year:** 2026–2027
**Team:** 9 members — AI Engineer (AI, 1), Data Scientist / Second ML Engineer (DS, 1), Computer Science (CS, 2), Security (SS, 5: SS-A Malware 2, SS-B Network 2, SS-C Threat Analysis & Documentation Lead 1)
**Current state:** Two-domain Colab Pro GPU reset complete on branch `feat/colab-two-domain-reset` (prior single-domain EMBER-only Phase 2 archived at Git tag `archive/ember-only-v1`).

> **Research Integrity & Gate Notice (Applies to All Chapters)**
>
> - **Phase 1 (`EMBER2018`):** **`LightGBM` passed M1** (`94.6711%` op-val → **`96.8565%` single-shot official `200,000`-row test**, `F1 0.9685`, `ROC-AUC 0.99355`, `FPR 3.00%`). Differentiable PyTorch neural candidates stayed `< 93%` (`91.2178%` GPU / `92.18%` extended / `90.9467%` CPU), so FastAPI `POST /predict`, `POST /upload`, and `GET /v1/baseline` keep `FrozenBaseline(..., require_frozen=True)` returning **HTTP `503`**.
> - **Phase 2 (`CIC-IDS-2017`):** Full deduplicated `77`-dim suite banked across `stratified`, `chronological_per_file`, and `day_holdout` (unseen Fri-PM collapses to **`48.27%–67.59%`**).
> - **Realism & Safety Invariants:** `problem_space_validated: false`, `coupled_rate_features_enforced: false`, `Alert ≠ Malware/Attack`, `unavailable != clean`.
> - **Pending External Human Actions:** Backup demo video recording, 2 live dress rehearsals with Q&A, and supervisor review/sign-off.

---

## Abstract

Static machine-learning malware detectors and flow-based network intrusion detection systems (NIDS) achieve high benchmark accuracy yet remain vulnerable to adversarial evasion and temporal distribution shift. This thesis presents **Adversarial-Resilient Security Models (ARSM)**, a reproducible, fail-closed defensive ML platform evaluated across **two complementary security domains** using Google Colab Pro Tesla T4 runs and a tested CPU-compatible engineering core:

1. **Domain 1 — Static PE malware (`EMBER2018 v2`, `2,381` features):** Under a strict chronological split and single-shot official `200,000`-row test gate, **`LightGBM`** achieved **`94.6711%` operating-validation → `96.8565%` test accuracy** (`ROC-AUC 0.99355`, `FPR 3.00%`), whereas PyTorch `TabularMLP` candidates overfit after epoch 1 (`91.2178%` max GPU op-val) and intentionally stayed unfrozen (HTTP `503`). A converged `TabularCNN` surrogate (`86.7733%` op-val, `+13.15 pp` over the retired 1-epoch `73.62%` CPU run), `13/13` isolated `CleverHans 4.0.0` cross-checks, `n=1,000 × 3`-seed attacks (`0.04%–0.33%` WB ASR; `0.00%–0.07%` transfer ASR), and a regenerated `adversarial_ember_v1` manifest (`n=1,000`) characterize constrained sparse scalar evasion.
2. **Domain 2 — Network intrusion detection (`CIC-IDS-2017`, `77` deduplicated features):** Comparing `stratified`, `chronological_per_file`, and `day_holdout` (Fri-PM DDoS + PortScan unseen) empirically confirms temporal leakage: in-distribution accuracy exceeds `99.4%`, while unseen-day accuracy drops to **`48.27%–67.59%`** (`LightGBM F1=0.0037`). Full-data Madry adversarial training (`10` epochs, `n=1,000 × 3` seeds) lifts `stratified` unconstrained `L∞ PGD-10 ε=0.2` from **`60.07%` → `67.23%`** (`+7.16 pp`), cross-family transfer drops to `3.90%–16.20%` vs. `87.20%` WB on `TabularCNN`, **defensive distillation (`T=20 → 1`) collapses under adaptive `CW-L2` (`15.80%` / `28.70%`) and is rejected**, a standalone pickle-free detector catches dense/transfer/BPDA attacks at **`0.9916–1.0000` AUC** while exposing a sparse policy blind spot (`0.5002–0.5043` AUC on `policy_cw_l2`), and the fail-closed 8-config `DefensePipeline` routes `933/1,000` dense-attacked flows to `Suspicious` (`Alert ≠ Malware/Attack`).

---

## Chapter Index

| Chapter | Title | Owner | Primary Evidence Anchors |
|---|---|---|---|
| [Chapter 1](chapter1_introduction.md) | Introduction, Motivation, Scope & Team Roles | SS-C | [`progress.md`](../progress.md) |
| [Chapter 2](chapter2_background.md) | Background & Related Work | SS-A / SS-B | [`literature/`](../literature/README.md), [`final_threat_analysis.md`](../security/final_threat_analysis.md) |
| [Chapter 3](chapter3_methodology_datasets.md) | Methodology, Datasets & Locked Evaluation Protocol | DS | [`ember2018.md`](../data_cards/ember2018.md), [`cicids2017.md`](../data_cards/cicids2017.md) |
| [Chapter 4](chapter4_attacks_phase1.md) | Phase 1 Baselines, Attacks, Transfer & Dataset (`EMBER2018`) | AI | [`sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`adversarial_ember_v1.md`](../data_cards/adversarial_ember_v1.md), [`baseline_candidate.md`](../model_cards/baseline_candidate.md) |
| [Chapter 5](chapter5_defenses_phase2.md) | Phase 2 Defenses, Adaptive Testing & Ablation (`CIC-IDS-2017`) | AI + DS | [`phase2_cicids_report.md`](../phase2_cicids_report.md), [`hardened_pipeline_v1.md`](../model_cards/hardened_pipeline_v1.md) |
| [Chapter 6](chapter6_system_design.md) | System Design, Hardening, Verification & Latency | CS | [`architecture.md`](../architecture.md), [`sprint13_report.md`](../sprint13_report.md), [`api/README.md`](../../api/README.md) |
| [Chapter 7](chapter7_threat_analysis_ethics.md) | Threat Analysis, Limitations, Supply-Chain Risks & Ethics | SS-C | [`threat_model_v1.0.md`](../threat_model_v1.0.md), [`final_threat_analysis.md`](../security/final_threat_analysis.md), [`SECURITY_AUDIT.md`](../security/SECURITY_AUDIT.md) |
| [Chapter 8](chapter8_conclusion.md) | Conclusion, Lessons Learned & Future Work | All | [`phase2_cicids_report.md`](../phase2_cicids_report.md), [`final_threat_analysis.md`](../security/final_threat_analysis.md), [`progress.md`](../progress.md) |

## Companion Deliverables

- **Presentation Deck Outline:** [`../presentation/slides_outline.md`](../presentation/slides_outline.md)
- **10-Minute Walkthrough + Offline Fallback:** [`../presentation/demo_script_10min.md`](../presentation/demo_script_10min.md)
- **Defense Q&A Guide:** [`../presentation/defense_qa_guide.md`](../presentation/defense_qa_guide.md)
- **Development Guide:** [`../development.md`](../development.md) · **Reproduction:** [`../how_to_reproduce.md`](../how_to_reproduce.md)
- **Documentation Index:** [`../README.md`](../README.md)

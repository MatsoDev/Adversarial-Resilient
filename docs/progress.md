# Progress tracker

**Last updated:** 2027-01-01 · **Release:** `v1.0.0 · Sprint 16` (`dashboard/web/release.js` versions software/docs independently of model qualification).

> **Gate & Caveat Summary**
> - **M1 Freeze Gate (`≥93%`):** **BLOCKED** (`92.5778%` unarchived owner-host GPU / `92.18%` [extended](results/sprint4_extended_10epochs.json) / `91.4311%` [committed GPU](results/sprint4_regularized_gpu10.json) / `90.9467%` [CPU](results/sprint4_m1_attempt.json) operating-validation). Official `200,000`-row EMBER2018 test split remains **unopened** (`test_evaluated: false`). `POST /predict`, `POST /upload`, and `GET /v1/baseline` enforce `FrozenBaseline(..., require_frozen=True)` (HTTP `503`).
> - **Phase 2 Evidence Stage:** All Sprint 9–14 evaluations are **`candidate_exploratory`** (`baseline_frozen: false`).
> - **M4 Robustness Checkpoint (`91%`):** **`below_target`** (`90.625%` best 18-feature scalar policy; `68.75%` `full_stacked_dae` / `67.19%` `ensemble_only` / `65.23%` `full_stacked_nodae` on diagnostic `BPDA-PGD-10`). Reference stack is `full_stacked_nodae`; defensive distillation is **dropped**; 4-epoch DAE is **disabled** on the default classification path.
> - **Evaluation limits:** Feature-space attacks only (not problem-space PE-verified); real black-box transfer remains **pending**; `Alert ≠ Malware`; `unavailable != clean`.

## Milestones

| Milestone | Status | Primary evidence |
|---|---|---|
| M0 · Foundations | Complete | [MNIST demo JSON](results/art_quickstart_results.json) |
| M1 · Frozen baseline | **Blocked** (`< 93%`) | [Baseline reference](results/baseline_reference.json) · [M1 attempt](results/sprint4_m1_attempt.json) · [Model card](model_cards/baseline_candidate.md) |
| M2 · Phase 1 & adversarial dataset | Complete (`candidate_exploratory`) | [Phase 1 report](sprint8_phase1_report.md) · [Adversarial EMBER card](data_cards/adversarial_ember_v1.md) · [Transfer reference](results/transfer_reference.json) |
| M3 · Ensemble & distillation | Complete (`candidate_exploratory`) | [Sprint 10 report](sprint10_report.md) · [JSON](results/defense_sprint10_m3.json) |
| M4 · Full pipeline & ablation | Complete (**`below_target`** vs `91%`) | [Comparison Report v1](comparison_report_v1.md) · [JSON](results/defense_sprint12_comparison_v1.json) |
| M5 · Feature freeze & threat analysis | Complete | [Final threat analysis](security/final_threat_analysis.md) · [Sprint 13 report](sprint13_report.md) |
| M6 · Thesis, slides & demo | Complete (drafts) | [Thesis](thesis/README.md) · [Slides outline](presentation/slides_outline.md) · [Demo script](presentation/demo_script_10min.md) |
| M7 · Final polish & handover (`v1.0.0`) | Repo deliverables complete; human/host items pending | [How to reproduce](how_to_reproduce.md) · [Model cards](model_cards/hardened_pipeline_v1.md) · [Q&A guide](presentation/defense_qa_guide.md) |

## Sprint 9–16 Deliverable Summary

| Sprint | Key artifacts & measured highlights |
|---|---|
| 9 · Adversarial training | Locked [Phase 2 protocol](phase2_evaluation_protocol.md) (`src/defenses/protocol.py`), Madry AT `hardened_v1` (`25k` rows, `linf_box`): diagnostic PGD-10 (`ε=0.10`) **5.47% → 63.28%** (clean **91.41% → 81.64%**, FPR **6.52% → 17.39%**). [Report](sprint9_report.md) · [Policy](figures/sprint9_policy_protocol.png) · [L∞ stress](figures/sprint9_linf_stress.png) |
| 10 · Ensemble & distillation | 3-family ensemble (`hardened_mlp` + `tabular_cnn` + `hist_gbdt`, **28.91%** clean disagreement; `hist_gbdt` **89.81%** full op-val) and defensive distillation (`T=1.0` teacher → `T=20.0` soft targets, **4.30%** adaptive PGD-10 → **dropped**). [Report](sprint10_report.md) · [Models](figures/sprint10_model_families.png) · [Transfer](figures/sprint10_transfer_heatmap.png) · [Distillation](figures/sprint10_distillation.png) |
| 11 · Sanitizer & detector | `InputSanitizer` (`clip`+`iqr_clamp`+`squeeze`+optional `DAE`) and pickle-free `AdversarialDetector` (`52` stats, `POST /detect`): dense seen/transfer/BPDA **AUC 1.0000 / TPR 100.00%** at **1.56%** FPR; sparse 18-feature policy **AUC 0.50–0.52** (blind spot). [Report](sprint11_report.md) · [Clean accuracy](figures/sprint11_sanitizer_clean_accuracy.png) · [BPDA](figures/sprint11_bpda_robustness.png) |
| 12 · Integrated pipeline & M4 | Fail-closed 5-stage `DefensePipeline`, 8-config ablation (`49.12s` CPU, zero retraining), adaptive vs replay toggle. `full_stacked_nodae`: **80.86%** clean / **17.39%** FPR / **65.23%** BPDA-PGD-10 / **75.00%** logit CW-L2. [Comparison Report v1](comparison_report_v1.md) · [Accuracy](figures/sprint12_ablation_accuracy.png) · [FPR](figures/sprint12_ablation_fpr.png) · [Replay vs. adaptive](figures/sprint12_replay_vs_adaptive.png) · [Adaptive gap](figures/sprint12_adaptive_gap.png) · [CNN transfer](figures/sprint12_cnn_transfer.png) |
| 13 · Backend & export | Pure-Python `%PDF-1.4` + CSV `/report`, SQLite `schema_migrations` (`v1`, `0o600`), `/history` pagination/filters, TorchScript export (`max \|Δ logit\| = 0.0`, ONNX `skipped_missing_dependency`), `GET /v1/latency`. [Report](sprint13_report.md) · [JSON](results/sprint13_inference_latency.json) |
| 14 · Security & CI freeze | Loopback-bound Uvicorn serving, 28 deterministic E2E fixtures (`tests/test_sprint14_e2e_fixtures.py`), `src/defenses/integrity.py`, [Final threat analysis](security/final_threat_analysis.md). Optional CIC-IDS-2017 / PCAP network-IDS defense pipeline deferred out of scope. |
| 15 · Thesis & presentation | [8-chapter thesis draft](thesis/README.md), [20-slide deck outline](presentation/slides_outline.md), [10-minute demo script](presentation/demo_script_10min.md), operator commands folded into [development.md](development.md). |
| 16 · Release `v1.0.0` | `dashboard/web/release.js` synced to `v1.0.0 · Sprint 16`, [baseline](model_cards/baseline_candidate.md) & [hardened pipeline](model_cards/hardened_pipeline_v1.md) model cards, [how_to_reproduce.md](how_to_reproduce.md), [defense Q&A guide](presentation/defense_qa_guide.md), and pure-SVG empirical dashboard workbench. |

## Pending External Human & Deployment Actions

1. **2 live dress rehearsals with Q&A** — follow [defense Q&A guide](presentation/defense_qa_guide.md); log timing and slide fixes.
2. **Backup demo video recording** — record offline MP4 of [demo script](presentation/demo_script_10min.md) labeled with commit hash (never commit to Git).
3. **Independent Phase 1 reproduction** — second team member executes [how_to_reproduce.md](how_to_reproduce.md) on a clean checkout.
4. **Final supervisor review & sign-off** — review [thesis](thesis/README.md) and slide deck before tagging `v1.0.0`.
5. **Non-loopback deployment prerequisites** — TLS reverse proxy, multi-user auth, distributed rate limiting, and upgrading `Pillow` (removing the scoped `--ignore-vuln CVE-2026-137940` waiver in `Makefile`) once an upstream fix lands.

## Maintenance

Update this file when milestone status changes; link the supporting report or JSON artifact. Record enduring architectural/research choices in [DECISIONS.md](DECISIONS.md).

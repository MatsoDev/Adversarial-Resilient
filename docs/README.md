# Documentation Index

| Task | Guides |
|---|---|
| Start & run locally | [Quick start](../README.md#quick-start) · [Development & ops](development.md) · [How to reproduce](how_to_reproduce.md) · [Configuration](configuration.md) |
| Architecture & conventions | [Architecture](architecture.md) · [Project structure](project-structure.md) · [Testing](testing.md) · [Design system](../DESIGN.md) · [Contributing](../CONTRIBUTING.md) · [Agent map](../AGENTS.md) |
| Current status & decisions | [Progress](progress.md) · [Decisions (ADRs)](DECISIONS.md) · [Security audit](security/SECURITY_AUDIT.md) |
| Data & background | [Data guide](data/README.md) · [EMBER feature layout](data/ember_feature_layout.md) · [EDA report](data/eda_report.md) · [Literature notes](literature/README.md) |
| Threat model & scope | [Threat model v1.0](threat_model_v1.0.md) · [Final threat analysis](security/final_threat_analysis.md) · [Feature feasibility](feature_feasibility.md) · [Reviewed scalar policy](sprint8_reviewed_scalar_policy.json) |
| Thesis & defense presentation | [8-chapter thesis](thesis/README.md) · [Slides outline](presentation/slides_outline.md) · [10-min demo script](presentation/demo_script_10min.md) · [Defense Q&A guide](presentation/defense_qa_guide.md) |

## Component References

[API](../api/README.md) · [Dashboard](../dashboard/README.md) ·
[Data](../src/data/README.md) · [Models](../src/models/README.md) ·
[Attacks](../src/attacks/README.md) · [Evaluation](../src/evaluation/README.md) ·
[Defenses](../src/defenses/README.md)

## Data Cards, Model Cards & Manifests

- **Data cards:** [EMBER2018](data_cards/ember2018.md) · [CIC-IDS-2017](data_cards/cicids2017.md) · [Adversarial EMBER v1](data_cards/adversarial_ember_v1.md) · [Manifests](data/manifests/)
- **Model cards:** [Baseline candidates](model_cards/baseline_candidate.md) · [Hardened pipeline v1](model_cards/hardened_pipeline_v1.md)

## Empirical Reports & Evidence

| Phase / Sprint | Report & measured artifacts |
|---|---|
| Phase 1 (M0–M2) | [Phase 1 report](sprint8_phase1_report.md) · [MNIST JSON](results/art_quickstart_results.json) · [Baseline reference](results/baseline_reference.json) · [Attack reference](results/attack_reference.json) · [Transfer reference](results/transfer_reference.json) |
| Protocol | [Phase 2 evaluation protocol](phase2_evaluation_protocol.md) |
| Sprint 9 · Adversarial training | [Sprint 9 report](sprint9_report.md) · [JSON](results/defense_sprint9_hardened_v1.json) · [Policy protocol](figures/sprint9_policy_protocol.png) · [L∞ stress](figures/sprint9_linf_stress.png) |
| Sprint 10 · Ensemble & distillation | [Sprint 10 report](sprint10_report.md) · [JSON](results/defense_sprint10_m3.json) · [Model families](figures/sprint10_model_families.png) · [Transfer heatmap](figures/sprint10_transfer_heatmap.png) · [Distillation](figures/sprint10_distillation.png) |
| Sprint 11 · Sanitizer & detector | [Sprint 11 report](sprint11_report.md) · [JSON](results/defense_sprint11_sanitizer_detector.json) · [Clean accuracy](figures/sprint11_sanitizer_clean_accuracy.png) · [BPDA robustness](figures/sprint11_bpda_robustness.png) |
| Sprint 12 · Integrated pipeline (M4) | [Comparison Report v1](comparison_report_v1.md) · [JSON](results/defense_sprint12_comparison_v1.json) · [Ablation accuracy](figures/sprint12_ablation_accuracy.png) · [Ablation FPR](figures/sprint12_ablation_fpr.png) · [Replay vs. adaptive](figures/sprint12_replay_vs_adaptive.png) · [Adaptive gap](figures/sprint12_adaptive_gap.png) · [CNN transfer](figures/sprint12_cnn_transfer.png) |
| Sprint 13 · Backend & export | [Sprint 13 report](sprint13_report.md) · [Latency JSON](results/sprint13_inference_latency.json) |

See [project structure](project-structure.md#generated-vs-maintained) for rules on generated vs. maintained files.

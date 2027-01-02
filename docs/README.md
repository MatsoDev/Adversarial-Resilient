# Documentation Index

| Task | Guides |
|---|---|
| Start & run locally | [Quick start](../README.md#quick-start) · [Development & ops](development.md) · [Colab Pro workflow](colab_workflow.md) · [How to reproduce](how_to_reproduce.md) · [Configuration](configuration.md) |
| Architecture & conventions | [Architecture](architecture.md) · [Project structure](project-structure.md) · [Testing](testing.md) · [Contributing](../CONTRIBUTING.md) · [Agent map](../AGENTS.md) |
| Current status & decisions | [Progress](progress.md) · [Decisions (ADRs)](DECISIONS.md) · [Security audit](security/SECURITY_AUDIT.md) |
| Data & background | [Data guide](data/README.md) · [EMBER feature layout](data/ember_feature_layout.md) · [EDA report](data/eda_report.md) · [Literature notes](literature/README.md) |
| Threat model & scope | [Threat model v1.0](threat_model_v1.0.md) · [Final threat analysis](security/final_threat_analysis.md) · [Feature feasibility](feature_feasibility.md) · [EMBER scalar policy](sprint8_reviewed_scalar_policy.json) · [CIC-IDS-2017 scalar policy](cicids2017_scalar_policy.json) |
| Thesis & defense presentation | [8-chapter thesis](thesis/README.md) · [Slides outline](presentation/slides_outline.md) · [10-min demo script](presentation/demo_script_10min.md) · [Defense Q&A guide](presentation/defense_qa_guide.md) |

## Component References

[API](../api/README.md) · [Data](../src/data/README.md) · [Models](../src/models/README.md) ·
[Attacks](../src/attacks/README.md) · [Evaluation](../src/evaluation/README.md) ·
[Defenses](../src/defenses/README.md)

## Data Cards, Model Cards & Manifests

- **Data cards:** [EMBER2018](data_cards/ember2018.md) · [CIC-IDS-2017](data_cards/cicids2017.md) · [Adversarial EMBER v1](data_cards/adversarial_ember_v1.md) · [Manifests](data/manifests/)
- **Model cards:** [Baseline candidates](model_cards/baseline_candidate.md) · [Hardened pipeline v1](model_cards/hardened_pipeline_v1.md)

## Empirical Reports & Evidence

| Phase / Domain | Report & measured artifacts |
|---|---|
| Quickstart (M0) | [MNIST JSON](results/art_quickstart_results.json) · [Curve](figures/art_accuracy_vs_eps.png) |
| Phase 1 · `EMBER2018` (Colab Pro GPU) | [Phase 1 report](sprint8_phase1_report.md) · [GPU JSONs](results/phase1_ember_gpu/) · [Adversarial manifest](data/manifests/adversarial_ember_v1_gpu.json) · [Models PNG](figures/phase1_ember_models.png) · [Attacks PNG](figures/phase1_ember_attacks_n1000.png) · [CPU baseline ref](results/baseline_reference.json) · [CPU attack ref](results/attack_reference.json) · [CPU transfer ref](results/transfer_reference.json) |
| Phase 2 · Protocol | [Phase 2 evaluation protocol](phase2_evaluation_protocol.md) · [CIC-IDS-2017 policy](cicids2017_scalar_policy.json) |
| Phase 2 · `CIC-IDS-2017` (Colab Pro GPU) | [Phase 2 report](phase2_cicids_report.md) · [GPU JSONs](results/phase2_cicids_gpu/) · [3-split baselines](figures/phase2_cicids_splits_baselines.png) · [AT robustness](figures/phase2_cicids_at_robustness.png) · [Transfer heatmap](figures/phase2_cicids_transfer_heatmap.png) · [Distillation](figures/phase2_cicids_distillation.png) · [Detector AUC](figures/phase2_cicids_detector_auc.png) · [Pipeline labels](figures/phase2_cicids_ablation_labels.png) · [Clean FPR](figures/phase2_cicids_ablation_fpr.png) · [Replay vs. adaptive](figures/phase2_cicids_replay_vs_adaptive.png) |
| Backend & export (Sprint 13) | [Sprint 13 report](sprint13_report.md) · [Latency JSON](results/sprint13_inference_latency.json) |

Retired legacy EMBER-only Phase 2 reports and figures (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`, `defense_sprint*.json`, `figures/sprint*.png`) remain recoverable under Git tag `archive/ember-only-v1`.

See [project structure](project-structure.md#generated-vs-maintained) for rules on generated vs. maintained files.

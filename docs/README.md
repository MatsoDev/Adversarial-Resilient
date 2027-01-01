# Documentation

| I want to… | Start here |
|---|---|
| Run the dashboard | [Quick start](../README.md#quick-start) · [Update an existing checkout](team_handoff.md) |
| Explore the results | [Phase 1 walkthrough](sprint8_demo.md) · [Dashboard guide](ai_journey.md) |
| Set up, configure, or test the project | [Development](development.md) · [Configuration](configuration.md) · [Testing](testing.md) |
| Find code or contribute | [Project structure](project-structure.md) · [Architecture](architecture.md) · [Contributing](../CONTRIBUTING.md) · [Agent instructions](../AGENTS.md) |
| Prepare data or train a model | [Data guide](data/README.md) · [Sprint 3 baselines](sprint3.md) · [Sprint 4 tuning and prediction](sprint4.md) |
| Check milestones or planned work | [Progress](progress.md) · [Project plan](project_plan.md) · [Versioned HTML plan](plans/README.md) |

## Component references

[API](../api/README.md) · [Dashboard](../dashboard/README.md) ·
[Data](../src/data/README.md) · [Models](../src/models/README.md) ·
[Attacks](../src/attacks/README.md) · [Evaluation](../src/evaluation/README.md) ·
[Defenses](../src/defenses/README.md)

## Research record

| Sprint | Evidence and protocols |
|---|---|
| 1 · Foundations | [Report](sprint1_report.md) · [PR snapshot](PR_sprint1.md) · [MNIST reference results](results/art_quickstart_results.json) |
| 2 · Data | [Report](sprint2_report.md) · [EDA report](data/eda_report.md) · [Manifests](data/manifests/) · [EMBER card](data_cards/ember2018.md) · [CICIDS card](data_cards/cicids2017.md) |
| 3 · Baselines | [Report](sprint3_report.md) · [API contract](sprint3_contract.md) · [Baseline reference](results/baseline_reference.json) |
| 4 · Tuning | [Report and freeze-gate results](sprint4_report.md) |
| 5 · Exploratory evaluation | [Protocol](sprint5.md) · [Report](sprint5_report.md) · [Recorded experiment](results/attack_reference.json) |
| 6 · Transfer and realism | [Protocol](sprint6.md) · [Report and baseline follow-up](sprint6_report.md) · [Proposed mappings](sprint6_mappings.md) · [Comparison table](results/sprint6_comparison.md) |
| 7 · Recorded cases | [Case catalogue provenance](data_cards/sprint7_recorded_cases.md) · [Cohort analysis](results/sprint7_cohort_analysis.md) |
| 8 · Phase 1 review | [Performance report](sprint8_phase1_report.md) · [Transfer reference](results/transfer_reference.json) · [Adversarial dataset manifest](data/manifests/adversarial_ember_v1.json) · [Adversarial EMBER card](data_cards/adversarial_ember_v1.md) · [Defense workshop draft](sprint8_defense_workshop.md) |
| 9 · Adversarial training | [Locked Phase 2 protocol](phase2_evaluation_protocol.md) · [Report](sprint9_report.md) · [Defense JSON](results/defense_sprint9_hardened_v1.json) · [Figure](figures/sprint9_adv_training.png) |
| 10 · M3 Ensemble & distillation | [Report](sprint10_report.md) · [Defense JSON](results/defense_sprint10_m3.json) · [Figure](figures/sprint10_m3_comparison.png) |
| 11 · Sanitization & detector | [Report](sprint11_report.md) · [Defense JSON](results/defense_sprint11_sanitizer_detector.json) · [Figure](figures/sprint11_detector_roc.png) |
| 12 · M4 Pipeline & ablation | [Comparison Report v1](comparison_report_v1.md) · [Report](sprint12_report.md) · [Defense JSON](results/defense_sprint12_comparison_v1.json) · [Ablation fig](figures/sprint12_ablation.png) · [Adaptive gap fig](figures/sprint12_adaptive_vs_nonadaptive.png) |
| 13 · Backend & export polish | [Report](sprint13_report.md) · [Latency JSON](results/sprint13_inference_latency.json) |
| 14 · M5 Feature freeze | [Report](sprint14_report.md) · [Final threat analysis](security/final_threat_analysis.md) |
| 15 · M6 Thesis, slides & demo | [Report](sprint15_report.md) · [8-chapter thesis](thesis/README.md) · [Slides outline (~20)](presentation/slides_outline.md) · [10-min demo script](presentation/demo_script_10min.md) · [Operator guide](operator_guide.md) |
| 16 · M7 Final release & handover | [Handover checklist](sprint16_handover.md) · [Baseline model card](model_cards/baseline_candidate.md) · [Hardened pipeline model card](model_cards/hardened_pipeline_v1.md) · [How to reproduce](how_to_reproduce.md) · [Defense rehearsal & Q&A guide](presentation/defense_qa_guide.md) |

Use the [threat model v1.0](threat_model_v1.0.md) (superseding the historical
[Sprint 1 draft v0.1](threat_model_v0.1.md)),
[feature feasibility review](feature_feasibility.md), and
[reviewed scalar policy](sprint8_reviewed_scalar_policy.json)
for research scope. See the [reading list](reading_list.md) and [literature notes](literature/README.md)
for background.

## Maintenance records

- [Decisions](DECISIONS.md) and [application security audit](security/SECURITY_AUDIT.md)
- [Visual design system](../DESIGN.md), [bilingual presentation review](dashboard_presentation.md), and [light-mode review](light_dashboard_review.md)
- [Documentation audit](documentation_audit.md), [repository audit](repository_audit.md),
  [test hardening report](testing_hardening_report.md), and [CI efficiency audit](efficiency_audit.md)

Use the [project structure guide](project-structure.md#generated-vs-maintained)
for the rules on generated artifacts and recorded evidence.

# src/defenses — hardening methods and Phase 2 protocol (Sprint 9+)

Implements the locked Phase 2 evaluation protocol, Sprint 9 adversarial training (`hardened_v1`), and Sprint 10 diverse ensemble + defensive distillation (Milestone M3).

## Current modules

- `protocol.py` (Sprint 9, reused by Sprints 10–12) — locked 256-row operating-validation cohort loader (`allow_pickle=False`), `assert_no_cohort_leakage()`, unified clean/robust metric evaluation (`accuracy`, `precision`, `recall`, `f1`, `false_positive_rate`, confusion matrix, conditional ASR, directional outcomes, L0/L2/L∞ norms), diagnostic L∞ stress checks, and schema-v1 defense report builder.
- `adversarial_training.py` (Sprint 9) — Madry-style on-the-fly batched PGD (`pgd_batch`), `AdversarialTrainingConfig`, `AdversarialTrainer` (`fit()` / `defend()` / `save_bundle()`), and hash-verified `load_hardened_bundle()`.
- `ensemble.py` (Sprint 10) — diverse 3-model ensemble (`hardened_mlp` + `tabular_cnn` + `hist_gbdt`), explicit separation of hard majority votes (`vote_fraction`) from continuous probabilities, 3×3 intra-ensemble transferability evaluation (`n/a_non_differentiable` for tree sources), and hash-verified local bundle persistence.
- `distillation.py` (Sprint 10) — Papernot-style teacher → student `TabularMLP` defensive distillation (`T=20.0 → T=1.0`), hash-verified bundle save/load, input-gradient L2 norm diagnostics (`measure_gradient_stats`), and unconstrained logit-space CW-L2 probing (`run_logit_cw_l2_probe`).

## Planned

- `sanitization.py`, `detector.py` (Sprint 11)
- Integrated stacked pipeline (Sprint 12)

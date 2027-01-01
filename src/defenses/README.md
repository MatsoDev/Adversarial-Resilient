# src/defenses — hardening methods and Phase 2 protocol (Sprint 9+)

Implements the locked Phase 2 evaluation protocol and Sprint 9 adversarial training (`hardened_v1`).

## Current modules

- `protocol.py` (Sprint 9, reused by Sprints 10–12) — locked 256-row operating-validation cohort loader (`allow_pickle=False`), `assert_no_cohort_leakage()`, unified clean/robust metric evaluation (`accuracy`, `precision`, `recall`, `f1`, `false_positive_rate`, confusion matrix, conditional ASR, directional outcomes, L0/L2/L∞ norms), diagnostic L∞ stress checks, and schema-v1 defense report builder.
- `adversarial_training.py` (Sprint 9) — Madry-style on-the-fly batched PGD (`pgd_batch`), `AdversarialTrainingConfig`, `AdversarialTrainer` (`fit()` / `defend()` / `save_bundle()`), and hash-verified `load_hardened_bundle()`.

## Planned

- `ensemble.py`, `distillation.py` (Sprint 10)
- `sanitization.py`, `detector.py` (Sprint 11)

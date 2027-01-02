# src/defenses — hardening methods and Phase 2 protocol (Sprint 9+)

Implements the locked Phase 2 evaluation protocol, Sprint 9 adversarial training (`hardened_v1`), Sprint 10 diverse ensemble + defensive distillation (Milestone M3), Sprint 11 input sanitization + standalone adversarial detection, and Sprint 12 integrated `DefensePipeline` (Milestone M4).

## Current modules

- `protocol.py` (Sprint 9, reused by Sprints 10–12) — locked 256-row operating-validation cohort loader (`allow_pickle=False`), `assert_no_cohort_leakage()`, reviewed-policy loader and canonical/raw fingerprint helpers (`load_reviewed_policy`, `policy_fingerprints`), unified clean/robust metric evaluation (`accuracy`, `precision`, `recall`, `f1`, `false_positive_rate`, confusion matrix, conditional ASR, directional outcomes, L0/L2/L∞ norms), diagnostic L∞ stress checks, and schema-v1 defense report builder.
- `integrity.py` (shared bundle verification) — canonical artifact entries plus fail-closed manifest/containment/size-cap/SHA-256 verification used by Sprint 9–11 saved bundles.
- `adversarial_training.py` (Sprint 9) — Madry-style on-the-fly batched PGD (`pgd_batch`), `AdversarialTrainingConfig`, `AdversarialTrainer` (`fit()` / `defend()` / `save_bundle()`), and hash-verified `load_hardened_bundle()`.
- `ensemble.py` (Sprint 10) — diverse 3-model ensemble (`hardened_mlp` + `tabular_cnn` + `hist_gbdt`), explicit separation of hard majority votes (`vote_fraction`) from continuous probabilities, 3×3 intra-ensemble transferability evaluation (`n/a_non_differentiable` for tree sources), and hash-verified local bundle persistence.
- `distillation.py` (Sprint 10) — defensive distillation (teacher trained at `T=1.0` BCE-with-logits; soft probability targets extracted at `T=20.0` for student training; evaluated at `T=1.0`), hash-verified bundle save/load, input-gradient L2 norm diagnostics (`measure_gradient_stats`), and unconstrained logit-space CW-L2 probing (`run_logit_cw_l2_probe`).
- `sanitizer.py` (Sprint 11) — composable, versioned `InputSanitizer` (`clip`, `iqr_clamp`, `zscore_clamp`, `squeeze`, optional PyTorch `DenoisingAutoencoder`), BPDA straight-through wrapper (`sanitize_tensor_bpda`), shift summary stats, and SHA-256 JSON + NPZ (`allow_pickle=False`) + optional `.pt` (`weights_only=True`) persistence.
- `detector.py` (Sprint 11) — pickle-free `AdversarialDetector` (PyTorch `DetectorMLP`, `weights_only=True`) trained on sanitizer residual/bound-violation stats (plus optional classifier-assisted offline ablation), train-calibrated ~5% FPR threshold, ROC-AUC/TPR/FPR evaluator, and explicit advisory (`"An adversarial alert does not prove malware."`).
- `pipeline.py` (Sprint 12) — composable `DefensePipeline` executing `Sanitizer -> Detector -> Classifier -> Ensemble vote -> Result engine` with per-stage `StageStatus` timing/versions, fail-closed `status="error"` / `final_label="Unavailable"` propagation (never defaulting unavailable/errored stages to clean), and separate `classifier_verdict` / `ensemble_vote` / `detector_alert` / `final_label` (`Malware` / `Benign` / `Suspicious` / `Unavailable`).

## Status (v1.0.0 · Sprint 16)

- Integrated into `api/prediction.py` (`POST /detect`), TorchScript latency benchmarking (Sprint 13), and the two-domain CIC-IDS-2017 Phase 2 suite (`scripts/run_cicids_phase2.py`, `src/defenses/cicids_protocol.py`). See [`docs/phase2_cicids_report.md`](../../docs/phase2_cicids_report.md) and [`docs/progress.md`](../../docs/progress.md). Legacy EMBER Phase 2 reports are archived under Git tag `archive/ember-only-v1`.

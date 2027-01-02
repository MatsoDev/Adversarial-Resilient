# Phase 2 Locked Evaluation Protocol (Legacy `EMBER2018` Archive Reference)

> **Two-domain reset note:** Active Phase 2 evaluation now runs on `CIC-IDS-2017` (`77` features across `stratified`, `chronological_per_file`, and `day_holdout`; [`phase2_cicids_report.md`](phase2_cicids_report.md), `scripts/run_cicids_phase2.py`). Prior `EMBER2018` Phase 2 JSON reports (`defense_sprint*.json`) are preserved at Git tag `archive/ember-only-v1`.

**Legacy Protocol ID:** `phase2-ember2018-val256-v1` · **Locked in:** Sprint 9 · **Evidence stage:** `candidate_exploratory` (PyTorch EMBER baseline remained `< 93%`; `LightGBM` later passed M1 at `96.8565%` single-shot official 200k test).

This document locks the Phase 2 defense evaluation protocol so every defense from Sprint 9 through Sprint 12 (adversarial training, ensemble, defensive distillation, input sanitization, detection, and stacked pipeline) is measured on identical footing.

## The Five Locked Rules

1. **Same cohort, same budgets, same policy.** Every defense is evaluated on the exact 256-row EMBER2018 operating-validation cohort defined in [`docs/data/manifests/adversarial_ember_v1.json`](data/manifests/adversarial_ember_v1.json) (`seed: 42`, `split: "val"`, `cohort: "operating_validation"`, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`), using identical `ε ∈ {0.01, 0.05, 0.1}` in signed-log1p standardized coordinates and the reviewed 18-feature scalar policy [`docs/sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json). Every defended model reuses the exact scaler (`scaler.npz`) and feature order (`features.json`) from `models/sprint4/cpu_candidate_v1/`.
2. **Adaptive re-attacks against each defended model.** Replaying saved Phase 1 perturbations measures *transfer robustness against old inputs*, not true robustness. Every defended model must also be freshly attacked using white-box gradients (or pipeline-aware adaptive attacks in later sprints). Reports strictly distinguish `replayed_phase1` rows from `adaptive_policy` and `held_out_cw_l2` rows.
3. **Held-out attack validation.** Defenses trained adversarially on FGSM/PGD (`L∞`) must be evaluated on held-out `CW-L2` (`L2`, post-projected under the same scalar policy). When available, transfer/black-box results are reported separately and never conflated with white-box results.
4. **Clean accuracy and false positives alongside robustness.** A defense that degrades clean detection or raises benign false positives is not a win. Every evaluation reports clean accuracy, precision, recall, F1, confusion matrix, and false-positive rate (FPR) alongside attacked accuracy, conditional ASR (clean-correct rows made incorrect / clean-correct rows across both classes), directional outcomes (malware evasion and false-positive induction), and exact L0/L2/L∞ perturbation norms.
5. **Per-defense ablation compatibility.** Every defense sprint emits a compact JSON report under `docs/results/defense_sprint<N>_*.json` matching schema v1 validated by `src/evaluation/defense_results.py` and built via `src/defenses/protocol.py`, so Sprints 9–12 compare directly with zero ad-hoc conversions.

## Data Leakage Guard

The committed Phase 1 adversarial dataset (`data/adversarial/ember2018_candidate_v1/`) was generated exclusively on the **256-row operating-validation cohort** (`split: "val"`). Because that cohort is the locked Phase 2 evaluation set:

- It is **never** passed into adversarial training, distillation, ensemble fitting, or detector threshold tuning.
- `src/defenses/protocol.py` provides `assert_no_cohort_leakage(train_indices, locked_indices)` which raises `ValueError` on any index overlap.
- In Sprint 9, adversarial training mixes clean training rows from `data/processed/ember2018/train_X.npy` with **on-the-fly batched PGD** crafted solely on those training rows. When a separate **train-split** precomputed adversarial dataset is provided in future work, `AdversarialTrainer.fit(..., precomputed_adv=...)` accepts it directly.

## Supplementary Stress Check Scope

Under the reviewed 18-feature scalar policy with `ε ≤ 0.1`, the baseline `cpu_candidate_v1` `TabularMLP` already exhibits very few flips (`1/234` at `ε = 0.1`). To measure whether adversarial training genuinely alters robustness to L∞ perturbations rather than only reporting saturated policy metrics, Sprint 9–12 reports also include a **clearly separated** `stress_checks` block running unconstrained standardized-coordinate FGSM and PGD-10 across all 2,381 features at `ε ∈ {0.01, 0.05, 0.1}`.

> **Scope note:** Unconstrained L∞ stress checks are diagnostic feature-space probes only. They are **not** problem-space PE attacks, do **not** replace the 18-feature policy protocol, and are always displayed separately from policy-constrained metrics.

## Shared Code & Validation Contract

| Concern | Module |
|---|---|
| Protocol constants, locked cohort loader, leakage guard, policy fingerprints, evaluation helpers, report builder | `src/defenses/protocol.py` |
| Shared defense-bundle artifact manifest, containment, size-cap and SHA-256 verification | `src/defenses/integrity.py` |
| Schema v1 defense report validator | `src/evaluation/defense_results.py` |
| Bounded read-only listing | `ArtifactStore.defenses()` in `src/evaluation/artifacts.py` |
| HTTP endpoint | `GET /v1/defenses` in `api/artifacts.py` |
| Dashboard view | `/dashboard/defenses.html` |

## Policy Fingerprint Provenance

Two SHA-256 digests identify the reviewed policy file [`sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json):

- `policy_sha256` is the **canonical JSON digest** (`json.dumps(record, sort_keys=True, allow_nan=False)`), matching `FeaturePolicy.digest` and the adversarial dataset manifest (`8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77`).
- `policy_file_sha256` is the **raw file digest** over the exact bytes on disk (`75be2639d85a4c06a0f80fd99332414092075330432cdf7e74a959b92a38128e`).

Current Sprint 9–12 runners use `load_reviewed_policy()` and emit `policy_sha256` (canonical) plus `policy_file_sha256` (raw). Committed historical Sprint 9/10 reports recorded the canonical digest under `policy_sha256`; committed Sprint 11/12 reports recorded the raw file digest under `policy_sha256` and are preserved unchanged as measured evidence. `tests/test_results_docs_consistency.py` validates both historical conventions, the policy-file hashes, and the headline report-doc values against committed JSON.

## Reproducibility Constraints

- CPU-compatible defaults; deterministic seed `42` via `src/utils/seed.py`.
- All NumPy archive reads explicitly pass `allow_pickle=False`.
- Model weights and `.npz` bundles remain in gitignored `models/sprint<N>/` directories. Only compact validated JSON reports, PNG figures, docs, source, and tests are committed.

# Comparison Report v1 — Milestone M4 (Candidate / Exploratory)

**Status:** `candidate_exploratory` (`baseline_frozen: false`) · **Protocol:** `phase2-ember2018-val256-v1`
**Cohort:** 256 EMBER2018 operating-validation rows (`seed=42`, `cohort_indices_sha256`: `44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`; 92 benign / 164 malicious; official test unopened).
**Evidence JSON:** [`results/defense_sprint12_comparison_v1.json`](results/defense_sprint12_comparison_v1.json)
**Figures:** [`figures/sprint12_ablation_accuracy.png`](figures/sprint12_ablation_accuracy.png) · [`figures/sprint12_ablation_fpr.png`](figures/sprint12_ablation_fpr.png) · [`figures/sprint12_replay_vs_adaptive.png`](figures/sprint12_replay_vs_adaptive.png) · [`figures/sprint12_adaptive_gap.png`](figures/sprint12_adaptive_gap.png) · [`figures/sprint12_cnn_transfer.png`](figures/sprint12_cnn_transfer.png)

> **Gate status:** M1 remains blocked at **92.5778%** unarchived owner-host GPU run (**92.18%** committed extended / **91.4311%** committed GPU / **90.9467%** CPU) full operating-validation accuracy (< **93%** freeze gate). All results below reuse saved Sprint 4–11 candidate/exploratory bundles read-only (no retraining, **49.12s** CPU evaluation runtime). Feature-space attacks are **not** problem-space PE-verified.
>
> **Protocol note (Gate A2):** In the committed `defense_sprint12_comparison_v1.json`, `_masked_policy_pgd` applied continuous 18-feature box clamping without calling `FeaturePolicy.project()` (omitting `integer`, `nondecreasing`, and `max_increase` bounds), inflating `cpu_candidate_v1` perturbations (`L0 = 4.70 → 15.43`, `L2 = 0.19 → 0.39`) and shifting `undefended_baseline` from `91.02%` (replayed Phase 1) to `90.625%` (`checkpoint_m4.primary_policy_met: false`). `scripts/run_sprint12_ablation.py` now calls `FeaturePolicy.project()` every iteration for future runs. Also note the logit `CW-L2` probe uses `c=10.0` here (vs. `c=1.0` in Sprint 10).

---

## 1. Executive Summary

Sprint 12 assembles the complete fail-closed defense pipeline in [`src/defenses/pipeline.py`](../src/defenses/pipeline.py):

`Sanitizer -> Detector -> Classifier -> Ensemble vote -> Result engine`

Evaluated across **8 configurations** (the 7 core ablation rows plus explicit separation of `full_stacked_nodae` vs `full_stacked_dae`) against both **non-adaptive replayed** and **fresh adaptive** attacks (FGSM, PGD-10, 18-feature scalar policy PGD-10, raw-logit CW-L2, CNN transfer, and straight-through BPDA-PGD-10):

- **Before attack → After attack → After defense (diagnostic L∞ PGD-10, `ε=0.10`):**
  - Undefended baseline (`cpu_candidate_v1`): **91.41%** clean → **5.47%** attacked (`6.52%` benign clean FPR)
  - Recommended stacked pipeline (`full_stacked_nodae`): **80.86%** clean → **65.23%** BPDA-PGD-10 (**+59.77 pp** vs attacked baseline) / **75.00%** logit CW-L2, preserving `hardened_v1`'s **17.39%** clean benign FPR while surfacing **100.00%** of dense PGD-10 perturbations via standalone `detector_v1` at **1.56%** clean detector FPR.
  - Full `+DAE` stacked pipeline (`full_stacked_dae`): **73.83%** clean → **68.75%** BPDA-PGD-10 (**+63.28 pp**), **but raises benign clean FPR to 52.17% (+45.65 pp)** — unacceptable for production deployment without retraining the autoencoder.
- **Primary 18-feature scalar policy (`docs/sprint8_reviewed_scalar_policy.json`, PGD-10 `ε=0.10`):**
  - Best adaptive accuracy is **90.62%** (`undefended_baseline` and `detector_only`, `-0.38 pp` below the 91% target); `full_stacked_nodae` achieves **80.47%**.
- **Defenses that did *not* hold up under adaptive testing:**
  - **Defensive distillation (`T=20 → 1`)** collapses to **4.30%** adaptive PGD-10, **5.08%** FGSM, and **6.25%** logit CW-L2 (worse than the undefended baseline).
  - **No-DAE sanitizer alone (`clip+iqr_clamp+squeeze`)** preserves clean FPR (**6.52%**) with only `-2.34 pp` clean drop (`89.06%`), yet collapses to **7.42%** under BPDA-PGD-10.
  - **Sparse 18-feature policy attacks** remain a blind spot for the residual-based detector (**AUC 0.5058 / TPR 2.34%** against `hardened_v1` policy PGD-10).

---

## 2. Before Attack / After Attack / After Defense

| Stage | Configuration | Clean Acc | Clean Benign FPR | Policy PGD-10 (adapt.) | Diag. L∞ PGD-10 / BPDA (adapt.) | CW-L2 Logit Probe | Detector TPR / FPR (dense PGD-10) |
|---|---|---:|---:|---:|---:|---:|---:|
| Before attack | `undefended_baseline` | 91.41% | 6.52% | — | — | — | — |
| After attack (no defense) | `undefended_baseline` | 91.41% | 6.52% | 90.62% | 5.47% | 8.98% | — |
| After defense (single) | `adv_trained_only` (`hardened_v1`) | 81.64% | 17.39% | 80.86% | 63.28% | 73.83% | — |
| After defense (single) | `ensemble_only` (`3-family vote`) | 81.64% | 18.48% | 81.64% | 67.19% | 75.78% | — |
| After defense (stacked, recommended) | `full_stacked_nodae` | 80.86% | 17.39% | 80.47% | 65.23% (BPDA) | 75.00% | 100.00% / 1.56% |
| After defense (stacked, `+DAE`) | `full_stacked_dae` | 73.83% | 52.17% | 73.83% | 68.75% (BPDA) | 71.88% | 100.00% / 1.56% |

---

## 3. Complete 8-Configuration Ablation Matrix & Contribution Deltas

All deltas (`Δ`) are computed relative to `undefended_baseline` on the identical 256-row locked cohort.

| # | Configuration | Clean Acc (Δ) | Benign FPR (Δ) | Non-Adapt. Policy PGD-10 | Adapt. Policy PGD-10 (Δ) | Non-Adapt. L∞ PGD-10 | Adapt. L∞ / BPDA (Δ) | Adapt. FGSM `ε=0.10` | Adapt. CW-L2 Logit | CNN Transfer PGD-10 | Detector TPR / FPR | Pipeline ms/sample |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `undefended_baseline` | 91.41% (+0.00 pp) | 6.52% (+0.00 pp) | 91.02% | 90.62% (+0.00 pp) | 5.47% | 5.47% (+0.00 pp) | 7.03% | 8.98% | 87.50% | — | 0.117 |
| 2 | `adv_trained_only` | 81.64% (−9.77 pp) | 17.39% (+10.87 pp) | 81.25% | 80.86% (−9.77 pp) | 72.27% | 63.28% (+57.81 pp) | 65.23% | 73.83% | 79.69% | — | 0.101 |
| 3 | `distilled_only` | 84.38% (−7.03 pp) | 13.04% (+6.52 pp) | 83.98% | 81.64% (−8.98 pp) | 14.06% | 4.30% (−1.17 pp) | 5.08% | 6.25% | 79.69% | — | 0.104 |
| 4 | `ensemble_only` | 81.64% (−9.77 pp) | 18.48% (+11.96 pp) | 81.64% | 81.64% (−8.98 pp) | 68.75% | 67.19% (+61.72 pp) | 69.14% | 75.78% | 71.88% | — | 0.391 |
| 5 | `sanitizer_only_nodae` | 89.06% (−2.34 pp) | 6.52% (+0.00 pp) | 88.67% | 86.33% (−4.30 pp) | 8.59% | 7.42% BPDA (+1.95 pp) | 10.16% | 10.55% | 84.77% | — | 0.180 |
| 6 | `detector_only` | 91.41% (+0.00 pp) | 6.52% (+0.00 pp) | 91.02% | 90.62% (+0.00 pp) | 5.47% | 5.47% (+0.00 pp) | 7.03% | 8.98% | 87.50% | 100.00% / 1.56% | 0.707 |
| 7 | `full_stacked_nodae` | 80.86% (−10.55 pp) | 17.39% (+10.87 pp) | 80.86% | 80.47% (−10.16 pp) | 69.53% | 65.23% BPDA (+59.77 pp) | 68.75% | 75.00% | 70.31% | 100.00% / 1.56% | 1.038 |
| 8 | `full_stacked_dae` | 73.83% (−17.58 pp) | 52.17% (+45.65 pp) | 73.83% | 73.83% (−16.80 pp) | 69.53% | 68.75% BPDA (+63.28 pp) | 68.75% | 71.88% | 68.36% | 100.00% / 1.56% | 1.105 |

*Notes:*
- `ensemble_only`, `full_stacked_nodae`, and `full_stacked_dae` include non-differentiable `hist_gbdt`; their adaptive white-box attacks optimize gradients against the differentiable `hardened_v1` member (plus straight-through BPDA through the sanitizer where enabled), supplemented by `tabular_cnn` transfer attacks.
- In `detector_only` and `full_stacked_nodae`, `detector_v1` extracts residual features from the full 4-stage sanitizer it was trained on, while the classifier/ensemble consumes raw (`detector_only`) or no-DAE sanitized (`full_stacked_nodae`) inputs.

![Accuracy across the eight defense configurations](figures/sprint12_ablation_accuracy.png)

![False alarms on benign files](figures/sprint12_ablation_fpr.png)

---

## 4. Adaptive vs Non-Adaptive Gap & Detector Coverage

Replaying baseline-crafted perturbations overstates robustness for differentiable models:

| Configuration | Non-Adapt. L∞ PGD-10 | Adaptive L∞ / BPDA | Replay − Adaptive Gap | Key Takeaway |
|---|---:|---:|---:|---|
| `undefended_baseline` | 5.47% | 5.47% | +0.00 pp | Same source model |
| `adv_trained_only` | 72.27% | 63.28% | **+8.98 pp** | Fresh gradients drop hardened accuracy ~9 pp |
| `distilled_only` | 14.06% | 4.30% | **+9.77 pp** | Distillation gives zero true adaptive resilience |
| `ensemble_only` | 68.75% | 67.19% | +1.56 pp | Diverse non-diff tree + CNN narrow proxy gap |
| `sanitizer_only_nodae` | 8.59% | 7.42% (BPDA) | +1.17 pp | No-DAE sanitization alone is bypassed by BPDA |
| `full_stacked_nodae` | 69.53% | 65.23% (BPDA) | +4.30 pp | Hardened + ensemble carry robustness; low FPR |
| `full_stacked_dae` | 69.53% | 68.75% (BPDA) | +0.78 pp | Marginal +3.52 pp BPDA gain vs +34.78 pp FPR cost |

![Replayed vs. adaptive attacks](figures/sprint12_replay_vs_adaptive.png)

![Robustness overstated by non-adaptive evaluation](figures/sprint12_adaptive_gap.png)

![Accuracy under cross-family transfer attack](figures/sprint12_cnn_transfer.png)

### Standalone Detector (`detector_v1`) Evaluation Against Hardened Attacks

| Attack | Category | ROC-AUC | TPR | Clean FPR |
|---|---|---:|---:|---:|
| BPDA-PGD-10 (no-DAE, hardened) | Adaptive sanitizer-aware | 1.0000 | 100.00% | 1.56% |
| BPDA-PGD-10 (+DAE, hardened) | Adaptive sanitizer-aware | 1.0000 | 100.00% | 1.56% |
| CW-L2 logit-margin (hardened) | Unseen attack family | 0.9076 | 82.03% | 1.56% |
| 18-feat policy PGD-10 (hardened) | Sparse policy-constrained | 0.5058 | 2.34% | 1.56% |

> **Advisory invariant:** *"An adversarial alert does not prove malware."* Detector alerts never mutate `classifier_verdict` to `Malware`; benign-classified rows triggering an alert surface `final_label="Suspicious"`.

---

## 5. Confusion Matrices & Pipeline Verdict Distribution (`n=256`)

Format: `[[TN, FP], [FN, TP]]` (`92` benign, `164` malicious).

| Configuration | Clean CM | Adaptive L∞ / BPDA CM | Clean Pipeline Labels (`B / M / S / U`) | Attacked Pipeline Labels (`B / M / S / U`) |
|---|---|---|---|---|
| `undefended_baseline` | `[[86, 6], [16, 148]]` | `[[12, 80], [162, 2]]` | `102 / 154 / 0 / 0` | `174 / 82 / 0 / 0` |
| `adv_trained_only` | `[[76, 16], [31, 133]]` | `[[57, 35], [59, 105]]` | `107 / 149 / 0 / 0` | `116 / 140 / 0 / 0` |
| `distilled_only` | `[[80, 12], [28, 136]]` | `[[8, 84], [161, 3]]` | `108 / 148 / 0 / 0` | `169 / 87 / 0 / 0` |
| `ensemble_only` | `[[75, 17], [30, 134]]` | `[[56, 36], [48, 116]]` | `105 / 151 / 0 / 0` | `104 / 152 / 0 / 0` |
| `sanitizer_only_nodae` | `[[86, 6], [22, 142]]` | `[[14, 78], [159, 5]]` | `108 / 148 / 0 / 0` | `173 / 83 / 0 / 0` |
| `detector_only` | `[[86, 6], [16, 148]]` | `[[12, 80], [162, 2]]` | `100 / 154 / 2 / 0` | `0 / 82 / 174 / 0` |
| `full_stacked_nodae` | `[[76, 16], [33, 131]]` | `[[53, 39], [50, 114]]` | `107 / 147 / 2 / 0` | `0 / 153 / 103 / 0` |
| `full_stacked_dae` | `[[44, 48], [19, 145]]` | `[[39, 53], [27, 137]]` | `62 / 193 / 1 / 0` | `0 / 190 / 66 / 0` |

*Legend:* `B` = Benign, `M` = Malware, `S` = Suspicious (benign-classified + detector alert), `U` = Unavailable (fail-closed error). On attacked inputs, `detector_only`, `full_stacked_nodae`, and `full_stacked_dae` leave **0** adversarial samples silently labeled `Benign`.

---

## 6. Milestone M4 Checkpoint Assessment (91% Target)

From the Milestone M4 plan target: *"Target: ~91%+ under attack (report the real number; if below target, iterate within Sprint 13). Checkpoint (end of Week 8): if robust accuracy is far below target, narrow the scope (one domain, fewer defenses done well) rather than adding more."*

| Check | Target | Best Measured | Config | Status |
|---|---:|---:|---|---|
| Primary 18-feature scalar policy (adaptive PGD-10, `ε=0.10`) | 91.00% | **90.62%** | `undefended_baseline` / `detector_only` | **Below target (−0.38 pp)** |
| Diagnostic unconstrained L∞ PGD-10 / BPDA (`ε=0.10`) | 91.00% | **68.75%** (`+DAE`, 52.17% FPR) / **67.19%** (`ensemble_only`) / **65.23%** (`full_stacked_nodae`) | `full_stacked_dae` / `ensemble_only` / `full_stacked_nodae` | **Below target (−22.25 pp to −25.77 pp)** |

### Scope Decision & Recommendation for Sprint 13

1. **Narrow scope to single-domain EMBER2018 hardening** — do not expand to CIC-IDS-2017 defenses while diagnostic L∞ robustness remains far below 91%.
2. **Adopt `full_stacked_nodae`** (no-DAE sanitizer + standalone `detector_v1` + `hardened_v1` + 3-family majority vote) as the reference Phase 2 architecture: **80.86%** clean, **17.39%** clean FPR, **65.23%** BPDA-PGD-10, **75.00%** logit CW-L2, and **100.00%** dense-attack detection (**1.56%** detector FPR).
3. **Drop defensive distillation** from the defense stack (no true adaptive robustness; `-1.17 pp` vs baseline under adaptive PGD-10).
4. **Do not enable the 4-epoch DAE on the default classification path** (`52.17%` benign clean FPR in `full_stacked_dae`); keep it strictly behind an experimental flag or retrain with stronger regularization/epochs before re-evaluating.
5. **Re-state the M1 gate explicitly:** `FrozenBaseline(..., require_frozen=True)` stays enforced on `/predict` and `/upload`; all Sprint 12 outputs remain `candidate_exploratory`.

---

## 7. M4 Deliverable Summary & Policy Provenance

*(Folded from the retired Sprint 12 summary report.)*

- **Composable, fail-closed `DefensePipeline` (`src/defenses/pipeline.py`):** Ordered stages `sanitizer -> detector -> classifier -> ensemble -> result_engine`, recording per-stage `StageStatus` (`ok`, `disabled`, `unavailable`, `error`), `duration_ms`, and component versions. Missing/errored enabled stages fail closed to `final_label="Unavailable"` (never `Benign`), separating `classifier_verdict`, discrete `ensemble_vote`, `detector_alert`, and `final_label` with advisory `"An adversarial alert does not prove malware."`.
- **Best balanced stacked pipeline (`full_stacked_nodae`):** **80.86%** clean, **17.39%** clean FPR, **65.23%** adaptive BPDA-PGD-10, **75.00%** logit CW-L2, **100.00%** dense PGD-10 detection (**1.56%** detector FPR), **1.038 ms/sample** CPU.
- **Full `+DAE` tradeoff (`full_stacked_dae`):** **68.75%** BPDA-PGD-10 (+3.52 pp vs no-DAE), **52.17%** benign clean FPR (**+45.65 pp** vs baseline).
- **Policy SHA-256 provenance:** Sprint 11/12 JSON records raw file bytes (`policy_file_sha256` prefix `75be2639d85a`); Sprint 9/10 JSON recorded canonical sorted-key JSON digest (`policy_sha256` prefix `8809e9affad9`) over the identical [`sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json).
- **Re-run & tests:** `scripts/run_sprint12_ablation.py` (49.12s CPU, zero retraining, cohort SHA `44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`); validator in `src/evaluation/defense_results.py`; tests in `tests/test_sprint12_pipeline.py` and `tests/js/dashboard.test.mjs`.

# Sprint 10 Report — Milestone M3: Diverse 3-Model Ensemble & Defensive Distillation

**Evidence stage:** `candidate_exploratory` (`baseline_frozen: false`).
**M1 gate status:** Blocked at **92.5778%** historical GPU / **90.9467%** local CPU operating-validation accuracy (< **93%** freeze gate). The official EMBER2018 test split remains unopened.
**Protocol ID:** [`phase2-ember2018-val256-v1`](phase2_evaluation_protocol.md) · **Committed JSON:** [`docs/results/defense_sprint10_m3.json`](results/defense_sprint10_m3.json) · **Figures:** [`sprint10_model_families.png`](figures/sprint10_model_families.png) · [`sprint10_transfer_heatmap.png`](figures/sprint10_transfer_heatmap.png) · [`sprint10_distillation.png`](figures/sprint10_distillation.png).

## Summary of Deliverables

1. **Diverse 3-Model Ensemble (`src/defenses/ensemble.py`):** Combines three distinct model families trained on distinct stratified EMBER2018 `train` subsets (strictly excluding the locked 256-row operating-validation cohort):
   - Member 1 (`hardened_mlp`): reused read-only from Sprint 9 `models/sprint9/hardened_v1/` (`seed=42`, `weights_sha256: 350bc90de7b4704fcdd9f4e1cb89ad320bee35c65331a3b8a18a64e05278045c`).
   - Member 2 (`tabular_cnn`): `TabularCNN` 1D-CNN (`25,000` train rows, `4` epochs, `seed=101`, `34.85s` CPU, `weights_sha256: 6cef07d7b2e0307c0992b7909cd9923172954791d1b08d49e2362fe46414a5bf`).
   - Member 3 (`hist_gbdt`): scikit-learn `HistGradientBoostingClassifier` (`25,000` train rows, `150` trees, `seed=202`, `96.86s` CPU, non-differentiable, `model_sha256: 5f5dde7985b1660162feb3d0ca533d9880a6d03e4e8659426773a875b6d6ca32`).
   - Explicitly separates discrete majority votes (`vote_fraction`: `0`, `1/3`, `2/3`, `1`) from continuous member probabilities.
2. **3×3 Intra-Ensemble Transferability Evaluation:** Measures both primary 18-feature scalar policy (`PGD-10`, `ε=0.10`) and diagnostic unconstrained `linf_box` (`FGSM` and `PGD-10`, `ε=0.10`) transfer across all three members. Non-differentiable `hist_gbdt` is explicitly marked `n/a_non_differentiable` as a white-box source and evaluated as a black-box transfer target only.
3. **Defensive Distillation (`src/defenses/distillation.py`):** Teacher → student `TabularMLP` (`25,000` train rows, `5` epochs each, `seed=42`, teacher trained at `T=1.0` BCE-with-logits, soft targets extracted at `T=20.0`, evaluated at `T=1.0`, `99.05s` CPU: teacher `49.92s`, student `49.13s`), with hash-verified local bundles, input-gradient L2 norm diagnostics, ART policy-constrained `CW-L2` (`i=15, bs=3`), unconstrained logit-margin `CW-L2` probes (`c=1.0` here; note Sprint 12 uses `c=10.0`), and temperature-rescaled `T=20` stress checks.
4. **One-Command Pipeline, Validator, API & Dashboard:** `scripts/run_sprint10_defenses.py` (`461.16s` total CPU runtime), optional Sprint 10 schema validation in torch-free `src/evaluation/defense_results.py`, numeric sprint sorting in `ArtifactStore.defenses()`, `sprint10` / Sprint 10 figure IDs (`sprint10_model_families`, `sprint10_transfer_heatmap`, `sprint10_distillation`) registration in `src/evaluation/artifacts.py`, and CSP-safe bilingual M3 sections in `/dashboard/defenses.html`.
5. **Local Ignored Bundles (`models/sprint10/`):** `tabular_cnn/`, `hist_gbdt/` (hash-verified local `joblib` only, never committed), `distilled_teacher/`, `distilled_student/`, and `ensemble_3/ensemble.json`, ready for Sprint 12 reuse.

## Model-Family Comparison (`n = 256` Locked Cohort + Full `22,500`-Row Op-Val)

| Model | Architecture | Full op-val acc (n=22,500) | Cohort clean acc (n=256) | F1 | Benign FPR | Confusion `[[TN,FP],[FN,TP]]` |
|---|---|---:|---:|---:|---:|---|
| `cpu_candidate_v1` (baseline) | `mlp` | **90.95%** | **91.41%** | 93.08% | **6.52%** | `[[86, 6], [16, 148]]` |
| `hardened_v1` (Sprint 9 AT) | `mlp_madry_at` | 84.96% | 81.64% | 84.98% | 17.39% | `[[76, 16], [31, 133]]` |
| `tabular_cnn` (Member 2) | `cnn_1d` | 70.04% | 69.14% | 75.99% | 43.48% | `[[52, 40], [39, 125]]` |
| `hist_gbdt` (Member 3) | `hist_gbdt` | **89.81%** | **87.89%** | 90.03% | **7.61%** | `[[85, 7], [24, 140]]` |
| `ensemble_3_hard` (majority 2/3) | `ensemble_3_majority_vote` | 85.84% | 81.64% | 85.08% | 18.48% | `[[75, 17], [30, 134]]` |
| `ensemble_3_soft` (mean prob) | `ensemble_3_probability_mean` | 85.74% | 81.25% | 84.62% | 17.39% | `[[76, 16], [32, 132]]` |
| `distilled_teacher` (`T=20→1`) | `mlp` | 86.48% | 85.16% | 87.66% | 9.78% | `[[83, 9], [29, 135]]` |
| `distilled_student` (`T=20→1`) | `mlp_distilled` | 86.11% | 84.38% | 87.18% | 13.04% | `[[80, 12], [28, 136]]` |

**Honest ensemble finding:** Clean disagreement among the three ensemble members is **28.91%** (`unanimous_0 = 64`, `split_1_of_3 = 41`, `split_2_of_3 = 33`, `unanimous_3 = 118`), confirming genuine architectural diversity. However, because `tabular_cnn` (`69.14%` cohort, `43.48%` FPR) is much weaker cleanly than `hist_gbdt` (`87.89%` cohort, `7.61%` FPR), the unweighted 3-member ensemble (`81.64%` hard / `81.25%` soft) does **not** beat its strongest single member (`hist_gbdt`). Sprint 12 should explore weighted voting or stronger CNN training rather than assuming unweighted majority beats individual models.

**Votes vs. probabilities:** `ensemble_3_hard` outputs discrete `{0, 1}` majority votes and `vote_fraction ∈ {0, 1/3, 2/3, 1}` — explicitly **not** calibrated probabilities. `ensemble_3_soft` outputs the unweighted mean of heterogeneous member probabilities (also uncalibrated across model families).

## Primary Locked Protocol: Adaptive Scalar-Policy Attacks & Held-Out CW-L2

All rows enforce [`docs/sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json) (`policy_sha256: 8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77`). Replayed Phase 1 rows for all 8 models are recorded separately inside [`defense_sprint10_m3.json`](results/defense_sprint10_m3.json).

| Model | Attack | Budget / params | Robust acc | Conditional ASR | Mean L0 / L2 / L∞ |
|---|---|---|---:|---:|---|
| `tabular_cnn` | FGSM | ε=0.01 / 0.05 / 0.10 | 69.14% / 69.14% / 68.75% | 0.00% / 0.00% / 0.56% (1/177) | L2: 0.0194 / 0.0916 / 0.1761 |
| `tabular_cnn` | PGD-10 | ε=0.01 / 0.05 / 0.10 | 69.14% / 69.14% / 68.75% | 0.00% / 0.00% / 0.56% (1/177) | L2: 0.0194 / 0.0916 / 0.1782 |
| `tabular_cnn` | CW-L2 | i=15, bs=3 | 69.14% | 0.00% (0/177) | 0.06 / 0.0000 / 0.0000 |
| `distilled_teacher` | FGSM | ε=0.01 / 0.05 / 0.10 | 85.16% / 85.16% / 85.16% | 0.00% (0/218) | L2: 0.0190 / 0.0936 / 0.1794 |
| `distilled_teacher` | PGD-10 | ε=0.01 / 0.05 / 0.10 | 85.16% / 85.16% / 85.16% | 0.00% (0/218) | L2: 0.0190 / 0.0938 / 0.1815 |
| `distilled_teacher` | CW-L2 | i=15, bs=3 | 85.16% | 0.00% (0/218) | 0.42 / 0.0015 / 0.0010 |
| `distilled_student` | FGSM | ε=0.01 / 0.05 / 0.10 | 84.38% / 83.98% / 83.98% | 0.00% / 0.46% / 0.46% (1/216) | L2: 0.0189 / 0.0929 / 0.1791 |
| `distilled_student` | PGD-10 | ε=0.01 / 0.05 / 0.10 | 84.38% / 83.98% / 83.98% | 0.00% / 0.46% / 0.46% (1/216) | L2: 0.0189 / 0.0934 / 0.1816 |
| `distilled_student` | CW-L2 | i=15, bs=3 | 84.38% | 0.00% (0/216) | 0.38 / 0.0010 / 0.0007 |

*(Pre-projection ART CW-L2 log rates before scalar-policy clipping were `1.56%` on `tabular_cnn`, `8.98%` on `distilled_teacher`, and `9.38%` on `distilled_student` — confirming the reviewed 18-feature scalar policy drives projected flips to `0`.)*

## 3×3 Intra-Ensemble Transferability Matrix

**Diagnostic unconstrained `linf_box` PGD-10 (`ε = 0.10`, all 2,381 features — not PE-verified):**

| Source \ Target | `hardened_mlp` | `tabular_cnn` | `hist_gbdt` |
|---|---|---|---|
| `hardened_mlp` | **22.49% ASR** (63.3% acc, WB) | 5.65% ASR (65.2% acc, TR) | 19.11% ASR (71.5% acc, TR) |
| `tabular_cnn` | 2.39% ASR (79.7% acc, TR) | **92.09% ASR** (5.5% acc, WB) | 13.33% ASR (76.2% acc, TR) |
| `hist_gbdt` | `n/a_non_differentiable` | `n/a_non_differentiable` | `n/a_non_differentiable` |

- Under diagnostic unconstrained **FGSM (`ε = 0.10`)**: `hardened_mlp` → `(20.10% WB, 7.34% TR, 18.67% TR)`; `tabular_cnn` → `(2.39% TR, 92.09% WB, 13.33% TR)`; `hist_gbdt` row `n/a_non_differentiable`.
- Under primary **18-feature scalar policy PGD-10 (`ε = 0.10`)**: `hardened_mlp` → `(0.48% WB, 0.00% TR, 0.00% TR)`; `tabular_cnn` → `(0.48% TR, 0.56% WB, 0.00% TR)`; **zero** flips transfer to `hist_gbdt` (`87.9%` acc).
- **Key finding:** Cross-architecture transfer (`2.39%–19.11% ASR`) is markedly lower than same-architecture white-box attack (`92.09%` on `tabular_cnn`). Notice also that `hardened_mlp` transfers more strongly to `hist_gbdt` (`19.11%`) than `tabular_cnn` (`13.33%`), consistent with adversarially trained models having smoother, more semantically aligned input gradients.

## Diagnostic Unconstrained L∞ Stress Check (`ε = 0.05, 0.10`)

> **Scope warning:** Unconstrained standardized probes perturb all 2,381 features without PE-feasibility constraints and are strictly separated from the primary policy table.

| Model | FGSM ε=0.05 | FGSM ε=0.10 | PGD-10 ε=0.05 | PGD-10 ε=0.10 |
|---|---:|---:|---:|---:|
| `cpu_candidate_v1` | 52.73% (42.31% ASR) | 7.03% (92.31% ASR) | 32.03% (64.96% ASR) | 5.47% (94.02% ASR) |
| `hardened_v1` (Sprint 9) | **72.27%** (11.48% ASR) | **65.23%** (20.10% ASR) | **70.31%** (13.88% ASR) | **63.28%** (22.49% ASR) |
| `tabular_cnn` | 31.64% (54.24% ASR) | 5.47% (92.09% ASR) | 31.25% (54.80% ASR) | 5.47% (92.09% ASR) |
| `distilled_teacher` | 21.48% (74.77% ASR) | 3.12% (96.33% ASR) | 20.31% (76.15% ASR) | 2.73% (96.79% ASR) |
| `distilled_student` | 23.44% (72.22% ASR) | 5.08% (93.98% ASR) | 21.88% (74.07% ASR) | 4.30% (94.91% ASR) |

## Defensive Distillation Gradient-Masking & CW-L2 Analysis (`T = 20.0 → 1.0`)

- **Soft target distribution (`T = 20.0`):** `mean = 0.5002`, `std = 0.0704`, `min = 0.3314`, `max = 0.6925` (`mean_abs_distance_from_half = 0.0662`).
- **Input-gradient L2 norm statistics (clean cohort):**

| Model / eval T | Mean `||∇x||₂` | Median `||∇x||₂` | `< 1e-6` | `< 1e-10` |
|---|---:|---:|---:|---:|
| `cpu_candidate_v1` (`T=1`) | 0.301192 | **0.060839** | 0.0% | 0.0% |
| `distilled_teacher` (`T=1`) | 0.593036 | 0.009910 | 0.0% | 0.0% |
| `distilled_student` (`T=1`) | 0.630648 | **0.005324** | 0.0% | 0.0% |
| `distilled_student` (`T=20`) | 0.058681 | 0.036065 | 0.0% | 0.0% |

- **Unconstrained logit-margin CW-L2 probe (`steps=40, lr=0.02, c=1.0, max_linf=0.10`):**
  - `cpu_candidate_v1`: **63.67%** acc (**30.34% ASR**, `71/234`, mean `L2 = 0.9970`, `Linf = 0.0884`).
  - `distilled_teacher`: **50.78%** acc (**40.37% ASR**, `88/218`, mean `L2 = 1.0506`, `Linf = 0.0784`).
  - `distilled_student`: **40.62%** acc (**51.85% ASR**, `112/216`, mean `L2 = 0.9804`, `Linf = 0.0739`).
- **Temperature-rescaled `T = 20` student stress check (`ε = 0.10`):** FGSM **5.08%** (`93.98% ASR`, `203/216`), PGD-10 **4.30%** (`94.91% ASR`, `205/216`).
- **Interpretation:** Although median gradient norms on `distilled_student` shrink **11.4×** relative to `cpu_candidate_v1` at `T=1` (with `0.0%` exactly under `1e-6`, so sign-based PGD still finds direction), **defensive distillation provides no genuine robustness improvement over baseline or Sprint 9 adversarial training**: it falls to **4.30%** under unconstrained PGD-10 and **40.62%** under raw logit-margin CW-L2 (**worse** than `cpu_candidate_v1` at `63.67%` and far behind `hardened_v1` at `63.28%` PGD-10). This matches Carlini & Wagner (2017): defensive distillation should **not** be relied upon as a standalone robustness defense.

![Clean performance and robustness by model family](figures/sprint10_model_families.png)

![Attack transfer within the ensemble](figures/sprint10_transfer_heatmap.png)

![Attack success against distilled models](figures/sprint10_distillation.png)

## Milestone M3 Assessment & Next Steps (Sprints 11–12)

- **Sprint 9 Madry AT (`hardened_v1`)** remains the **only** defense with strong white-box L∞ resilience (**63.28%** unconstrained PGD-10 vs `5.47%` baseline).
- **`hist_gbdt`** offers the best clean-accuracy/FPR tradeoff among new models (**87.89%** cohort / **89.81%** full op-val, **7.61%** FPR) plus natural gradient-free diversity.
- **Defensive distillation (`T=20→1`)** recovers clean accuracy relative to `hardened_v1` (`84.38%` vs `81.64%`), yet collapses under both unconstrained PGD-10 (`4.30%`) and logit-space CW-L2 (`40.62%`).
- **Sprint 11:** Add input sanitization and adversarial example detector (`src/defenses/sanitization.py`, `src/defenses/detector.py`) evaluated on the same locked cohort.
- **Sprint 12:** Evaluate weighted ensembles combining `hardened_v1` + `hist_gbdt` (+ sanitizer/detector) rather than unweighted averaging with the weaker `tabular_cnn`.

## Reproduction

```bash
.venv/bin/python -m scripts.run_sprint10_defenses
```

Runtime breakdown (`seed=42`, 1 CPU thread for torch determinism): `TabularCNN` `34.85s`, `HistGBDT` `96.86s`, `DefensiveDistiller` `99.05s` (teacher `49.92s`, student `49.13s`), full pipeline end-to-end **`461.16s`**.

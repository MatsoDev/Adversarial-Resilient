# Chapter 5 — Phase 2 Defenses, Adaptive Testing & Ablation Study

**Owner:** AI (AI Engineer) + DS (Data Scientist / Second ML Engineer) · **Milestone:** M6 Draft (`candidate_exploratory`)

All experiments in this chapter execute on CPU under locked protocol [`phase2-ember2018-val256-v1`](../phase2_evaluation_protocol.md) (`n=256` operating-validation cohort, `92` benign / `164` malicious, `seed=42`, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`). Every candidate defense reuses `cpu_candidate_v1`'s exact `scaler.npz` and `features.json`, with `assert_no_cohort_leakage()` guaranteeing the evaluation cohort was never touched during training or calibration. **M1 remains blocked (`92.5778%` GPU / `90.9467%` CPU < `93%`); official test remains unopened.**

---

## 5.1 Madry-Style Adversarial Training (`hardened_v1`, Sprint 9)

Implemented in `src/defenses/adversarial_training.py` and executed via `scripts/run_defense_pipeline.py` (`192.17s` total CPU runtime, `127.45s` training; [`sprint9_report.md`](../sprint9_report.md), [`defense_sprint9_hardened_v1.json`](../results/defense_sprint9_hardened_v1.json)):

- **Training setup:** `25,000` stratified EMBER2018 `train` rows (`train_indices_sha256: a40a1c21c8ed1fe426a5d3040bea50529e98eff0c76a9609b81067af4888e510`), `5` epochs, `batch_size=256`, `clean_ratio=0.5`, `pgd_steps=5`, `random_start=true`, `eps_schedule=[0.01, 0.03, 0.05, 0.075, 0.1]`, `constraint_mode="linf_box"`, `lr=3e-4`, `weight_decay=0.02`, `hidden=[1024, 512, 128]`, `dropout=0.3`.
- **Clean performance trade-off:**
  - Full operating-val (`n=22,500`): `cpu_candidate_v1` **`90.9467%`** → `hardened_v1` **`84.9556%`** (`−5.99 pp`).
  - Locked cohort (`n=256`): clean accuracy **`91.41%` → `81.64%`** (`−9.77 pp`), F1 **`93.08%` → `84.98%`**, benign FPR **`6.52%` → `17.39%`** (`+10.87 pp`).
- **Primary 18-feature scalar policy:** Both baseline and `hardened_v1` record `≤ 1` flipped sample across all replayed, adaptive, and held-out `CW-L2` policy runs (`ASR ≤ 0.48%`).
- **Diagnostic unconstrained `L∞` stress check (`2,381` features):**

| Model | FGSM `ε=0.01` | FGSM `ε=0.05` | FGSM `ε=0.10` | PGD-10 `ε=0.01` | PGD-10 `ε=0.05` | PGD-10 `ε=0.10` |
|---|---:|---:|---:|---:|---:|---:|
| `cpu_candidate_v1` | `82.42%` | `52.73%` | **`7.03%`** (`92.31%` ASR) | `82.03%` | `32.03%` | **`5.47%`** (`94.02%` ASR) |
| `hardened_v1` (Madry AT) | `78.91%` | `72.27%` | **`65.23%`** (`20.10%` ASR) | `78.91%` | `70.31%` | **`63.28%`** (`22.49%` ASR) |

Madry adversarial training lifted unconstrained `PGD-10` (`ε=0.10`) robust accuracy by **`+57.81 pp`** (`5.47% → 63.28%`), cutting conditional ASR from `94.02%` to `22.49%`. Because it was trained from scratch on `25,000` rows (vs. `510,000` baseline rows), its `−9.77 pp` clean / `+10.87 pp` FPR cost meant it could not be deployed blindly without examining ensembles and complementary defenses.

![Baseline vs. adversarially trained detector](../figures/sprint9_policy_protocol.png)

![Accuracy under unconstrained L∞ attacks](../figures/sprint9_linf_stress.png)

## 5.2 Diverse 3-Model Ensemble & 3×3 Transfer Matrix (Sprint 10 / M3)

Implemented in `src/defenses/ensemble.py` (`scripts/run_sprint10_defenses.py`, `461.16s` total CPU; [`sprint10_report.md`](../sprint10_report.md), [`defense_sprint10_m3.json`](../results/defense_sprint10_m3.json)):

| Model | Architecture | Train Rows / Budget | Full Op-Val (`n=22,500`) | Cohort Clean (`n=256`) | F1 | Benign FPR |
|---|---|---|---:|---:|---:|---:|
| `hardened_mlp` (M1) | `TabularMLP` (Madry AT) | Reused S9 (`25k`, `5` ep) | `84.96%` | `81.64%` | `84.98%` | `17.39%` |
| `tabular_cnn` (M2) | `TabularCNN` 1D-CNN | `25k`, `4` ep, `seed=101` (`34.85s`) | `70.04%` | `69.14%` | `75.99%` | `43.48%` |
| **`hist_gbdt` (M3)** | `HistGradientBoostingClassifier` | `25k`, `150` trees, `seed=202` (`96.86s`, non-diff) | **`89.81%`** | **`87.89%`** | **`90.03%`** | **`7.61%`** |
| `ensemble_3_hard` | Majority vote (`2/3`) | — | `85.84%` | `81.64%` | `85.08%` | `18.48%` |
| `ensemble_3_soft` | Mean probability | — | `85.74%` | `81.25%` | `84.62%` | `17.39%` |

- **Genuine diversity, unweighted drag:** Clean disagreement across the three members is **`28.91%`** (`unanimous_0 = 64`, `split_1_of_3 = 41`, `split_2_of_3 = 33`, `unanimous_3 = 118`). However, the weak `tabular_cnn` (`69.14%` cohort, `43.48%` FPR) prevented the unweighted vote from beating `hist_gbdt` (`87.89%` cohort, `7.61%` FPR) on clean data.
- **Votes ≠ probabilities:** `ensemble_3_hard` outputs discrete `{0, 1}` votes and `vote_fraction ∈ {0, 1/3, 2/3, 1}`, never misrepresented as calibrated probabilities.

### 3×3 Intra-Ensemble Transfer Matrix (`linf_box` PGD-10, `ε = 0.10`, Diagnostic)

| Source \ Target | `hardened_mlp` | `tabular_cnn` | `hist_gbdt` |
|---|---|---|---|
| `hardened_mlp` | **22.49% ASR** (`63.3%` acc, WB) | `5.65%` ASR (`65.2%` acc, TR) | `19.11%` ASR (`71.5%` acc, TR) |
| `tabular_cnn` | `2.39%` ASR (`79.7%` acc, TR) | **92.09% ASR** (`5.5%` acc, WB) | `13.33%` ASR (`76.2%` acc, TR) |
| `hist_gbdt` | `n/a_non_differentiable` | `n/a_non_differentiable` | `n/a_non_differentiable` |

Cross-architecture transfer (`2.39%–19.11%` ASR) is dramatically weaker than same-model white-box optimization (`92.09%` on `tabular_cnn`). Interestingly, `hardened_mlp` transferred more strongly to `hist_gbdt` (`19.11%`) than `tabular_cnn` (`13.33%`), consistent with adversarially trained models having smoother, better-aligned gradients. Under the primary 18-feature scalar policy (`PGD-10`, `ε=0.10`), **zero** perturbations transferred to `hist_gbdt`.

## 5.3 Defensive Distillation Collapse & `11.4×` Gradient Shrinkage (Sprint 10 / M3)

Papernot-style distillation (`src/defenses/distillation.py`, `T = 20.0 → 1.0`, `25,000` train rows, `5` epochs teacher `49.92s` + `5` epochs student `49.13s`) recovered modest clean accuracy over `hardened_v1` (**`84.38%`** student cohort, `13.04%` FPR), yet failed decisively under adaptive evaluation:

| Model / Eval Temperature | Mean `\|\|∇x\|\|₂` | Median `\|\|∇x\|\|₂` | `< 1e-6` | PGD-10 (`ε=0.10`) | FGSM (`ε=0.10`) | Unconstrained CW-L2 (`steps=40`) |
|---|---:|---:|---:|---:|---:|---:|
| `cpu_candidate_v1` (`T=1`) | `0.301192` | **`0.060839`** | `0.0%` | `5.47%` | `7.03%` | **`63.67%`** (`30.34%` ASR) |
| `distilled_teacher` (`T=1`) | `0.593036` | `0.009910` | `0.0%` | `2.73%` | `3.12%` | `50.78%` (`40.37%` ASR) |
| `distilled_student` (`T=1`) | `0.630648` | **`0.005324`** | `0.0%` | **`4.30%`** | **`5.08%`** | **`40.62%`** (`51.85%` ASR) |
| `distilled_student` (`T=20`) | `0.058681` | `0.036065` | `0.0%` | `4.30%` | `5.08%` | — |

At `T=1`, the student's **median input-gradient L2 norm shrank `11.4×`** (`0.060839 → 0.005324`). Because `0.0%` of gradients fell strictly below `1e-6`, sign-based `PGD-10` still recovered exact ascent directions and dropped accuracy to **`4.30%`**—worse than the undefended baseline (`5.47%`). Under raw logit-margin `CW-L2`, the student collapsed to **`40.62%`** (`6.25%` in Sprint 12's CW-L2 probe). **Recommendation:** *drop defensive distillation from the defense stack.*

![Clean performance and robustness by model family](../figures/sprint10_model_families.png)

![Attack transfer within the ensemble](../figures/sprint10_transfer_heatmap.png)

![Attack success against distilled models](../figures/sprint10_distillation.png)

## 5.4 Input Sanitization & Standalone Residual Detector (Sprint 11)

Both components live in `src/defenses/` using pickle-free serialization (`allow_pickle=False`, `weights_only=True`; `scripts/run_sprint11_defenses.py`, `50.89s` total CPU; [`sprint11_report.md`](../sprint11_report.md), [`defense_sprint11_sanitizer_detector.json`](../results/defense_sprint11_sanitizer_detector.json)).

### Composable `InputSanitizer` (`clip` + `iqr_clamp` + `squeeze` + optional `DAE`)
Fitted strictly on **`12,000`** clean stratified `train` rows (`7.09s` CPU):
1. `clip`: per-feature `[0.5%, 99.5%]` percentile bounds.
2. `iqr_clamp`: per-feature IQR fence (`factor = 3.0`, fallback for zero-IQR columns).
3. `squeeze`: uniform step quantization (`step = 0.05`).
4. `dae` (optional): bottleneck `DenoisingAutoencoder` (`2381 → 128 → 64 → 128 → 2381`, Gaussian noise `std=0.08`, `4` epochs).

| Pipeline | Clean Acc | F1 | Benign FPR | Adaptive BPDA-PGD-10 (`ε=0.10`) | Clean Mean L2 Shift |
|---|---:|---:|---:|---:|---:|
| `cpu_candidate_v1` (raw) | `91.41%` | `0.9308` | `6.52%` | `5.47%` (raw PGD-10) | `0.00` |
| `cpu_candidate_v1` + **no-DAE** | **`89.06%`** | `0.9103` | **`6.52%`** | **`7.42%`** (`91.67%` ASR) | `14.47` |
| `cpu_candidate_v1` + **full (+DAE)** | `73.44%` | `0.7888` | **`33.70%`** | `50.00%` (`31.91%` ASR) | **`35.35`** |
| `hardened_v1` + **no-DAE** | `78.52%` | `0.8232` | `20.65%` | — | `14.47` |
| `hardened_v1` + **full (+DAE)** | `72.27%` | `0.7842` | **`39.13%`** | `69.14%` (`4.32%` ASR) | **`35.35`** |

*Takeaway:* No-DAE sanitization preserves benign FPR (`6.52%`) with only a `−2.34 pp` clean drop, yet collapses to **`7.42%`** under straight-through `BPDA-PGD-10`. The 4-epoch bottleneck DAE resists BPDA only by inducing massive global reconstruction drift (`L2 mean = 35.35`), destroying clean FPR (`33.70%–39.13%`).

### Pickle-Free Standalone `AdversarialDetector` (`detector_v1`)
A lightweight `DetectorMLP` (`52` residual/bound/stage-delta stats → `64 → 32 → 1`) in `sanitizer_only` mode with **zero** dependency on classifier weights—allowing token-protected `POST /detect` to run independently of the M1 freeze gate. Trained on `1,800` clean + `1,800` `linf_box` FGSM/PGD-5 rows (`3.90s`), calibrated on `450 + 450` held-out `train` rows targeting `5%` FPR (`threshold = 0.0013`, `calibration_fpr = 5.11%`), achieving **`1.56%` clean FPR** on the locked 256-row operating-validation cohort.

| Attack Category | Example | Full (+DAE) AUC / TPR | No-DAE AUC / TPR | +Classifier Ablation AUC / TPR |
|---|---|---:|---:|---:|
| Seen dense `L∞` | `linf_fgsm_eps0p05/0p10`, `linf_pgd10_eps0p05/0p10` | **`1.0000 / 100.00%`** | `1.0000 / 100.00%` | `1.0000 / 100.00%` |
| Unseen transfer | `unseen_cnn_transfer_fgsm/pgd10_eps0p10` | **`1.0000 / 100.00%`** | `1.0000 / 100.00%` | `1.0000 / 100.00%` |
| Adaptive BPDA | `adaptive_bpda_pgd10_*` (3 pipelines) | **`1.0000 / 100.00%`** | `1.0000 / 100.00%` | `1.0000 / 100.00%` |
| Unseen `CW-L2` | `unseen_cw_l2_logit_margin` (`steps=40`) | **`0.9550 / 91.41%`** | **`0.9571 / 91.41%`** | `0.9457 / 91.41%` |
| **Sparse 18-feat policy** | `policy_fgsm_eps0p1` | **`0.5112 / 1.95%`** | `0.5118 / 2.34%` | `0.5110 / 4.69%` |
| **Sparse 18-feat policy** | `policy_pgd_eps0p1_i10` | **`0.5153 / 1.56%`** | `0.5109 / 2.34%` | `0.5089 / 4.30%` |
| **Sparse 18-feat policy** | `policy_cw_l2_i20_bs3` | **`0.4998 / 1.56%`** | `0.4993 / 2.34%` | `0.4991 / 3.91%` |

**Honest Blind Spot:** Global residual aggregation over `2,381` dimensions is near-chance (**AUC `0.50–0.52`**) against sparse 18-feature scalar-policy perturbations. Adding classifier prediction squeezing (`|p_raw − p_san|`) lifted TPR only to `3.91%–4.69%`. Note also that **no detector-aware adaptive adversary** jointly minimizing classifier loss and detector score was tested.

![Clean accuracy with input sanitization](../figures/sprint11_sanitizer_clean_accuracy.png)

![Robust accuracy under sanitizer-aware BPDA](../figures/sprint11_bpda_robustness.png)

## 5.5 Full 5-Stage Pipeline & 8-Config Ablation (Sprint 12 / M4)

Sprint 12 integrated `Sanitizer → Detector → Classifier → Ensemble vote → Result engine` in `src/defenses/pipeline.py` (fail-closed: errors return `final_label="Unavailable"`; advisory invariant: *"An adversarial alert does not prove malware."* — benign-classified rows triggering an alert surface `final_label="Suspicious"` without mutating `classifier_verdict` to `Malware`).

Reusing saved Sprint 4–11 bundles read-only (**zero retraining**, **`49.12s`** CPU; [`comparison_report_v1.md`](../comparison_report_v1.md), [`defense_sprint12_comparison_v1.json`](../results/defense_sprint12_comparison_v1.json)):

| # | Configuration | Clean Acc (Δ) | Benign FPR (Δ) | Adapt. Policy PGD-10 (Δ) | Non-Adapt. L∞ PGD-10 | Adapt. L∞ / BPDA (Δ) | Adapt. FGSM `ε=0.10` | Adapt. CW-L2 Logit | CNN Transfer PGD-10 | Detector TPR / FPR | Pipeline ms/sample |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `undefended_baseline` | `91.41%` (`+0.00 pp`) | `6.52%` (`+0.00 pp`) | **`90.62%`** (`+0.00 pp`) | `5.47%` | `5.47%` (`+0.00 pp`) | `7.03%` | `8.98%` | `87.50%` | — | `0.117` |
| 2 | `adv_trained_only` | `81.64%` (`−9.77 pp`) | `17.39%` (`+10.87 pp`) | `80.86%` (`−9.77 pp`) | `72.27%` | `63.28%` (`+57.81 pp`) | `65.23%` | `73.83%` | `79.69%` | — | `0.101` |
| 3 | `distilled_only` | `84.38%` (`−7.03 pp`) | `13.04%` (`+6.52 pp`) | `81.64%` (`−8.98 pp`) | `14.06%` | **`4.30%`** (`−1.17 pp`) | `5.08%` | `6.25%` | `79.69%` | — | `0.104` |
| 4 | `ensemble_only` | `81.64%` (`−9.77 pp`) | `18.48%` (`+11.96 pp`) | `81.64%` (`−8.98 pp`) | `68.75%` | **`67.19%`** (`+61.72 pp`) | `69.14%` | **`75.78%`** | `71.88%` | — | `0.391` |
| 5 | `sanitizer_only_nodae` | `89.06%` (`−2.34 pp`) | `6.52%` (`+0.00 pp`) | `86.33%` (`−4.30 pp`) | `8.59%` | `7.42%` BPDA (`+1.95 pp`) | `10.16%` | `10.55%` | `84.77%` | — | `0.180` |
| 6 | `detector_only` | `91.41%` (`+0.00 pp`) | `6.52%` (`+0.00 pp`) | **`90.62%`** (`+0.00 pp`) | `5.47%` | `5.47%` (`+0.00 pp`) | `7.03%` | `8.98%` | `87.50%` | `100.00% / 1.56%` | `0.707` |
| 7 | **`full_stacked_nodae`** | **`80.86%`** (`−10.55 pp`) | **`17.39%`** (`+10.87 pp`) | `80.47%` (`−10.16 pp`) | `69.53%` | **`65.23%`** BPDA (`+59.77 pp`) | `68.75%` | **`75.00%`** | `70.31%` | **`100.00% / 1.56%`** | `1.038` |
| 8 | `full_stacked_dae` | `73.83%` (`−17.58 pp`) | **`52.17%`** (`+45.65 pp`) | `73.83%` (`−16.80 pp`) | `69.53%` | `68.75%` BPDA (`+63.28 pp`) | `68.75%` | `71.88%` | `68.36%` | `100.00% / 1.56%` | `1.105` |

*Exact precision note:* Raw JSON `checkpoint_m4.primary_policy_best_acc` is `0.90625` (`232/256`, **`90.625%`**; displayed rounded to `90.62%` in Sprint 12 Markdown tables via Python round-half-to-even).

On attacked dense `PGD-10` / `BPDA` inputs, `detector_only`, `full_stacked_nodae`, and `full_stacked_dae` leave **`0`** adversarial rows silently labeled `Benign` (`full_stacked_nodae` pipeline label distribution `B / M / S / U`: clean `107 / 147 / 2 / 0`, attacked **`0 / 153 / 103 / 0`**).

![Accuracy across the eight defense configurations](../figures/sprint12_ablation_accuracy.png)

![False alarms on benign files](../figures/sprint12_ablation_fpr.png)

### Adaptive vs. Non-Adaptive Evaluation Gap

Replaying stale baseline-crafted perturbations overstated robustness most dramatically for `distilled_only` (`+9.77 pp` gap) and `adv_trained_only` (`+8.98 pp` gap), whereas diverse `ensemble_only` (`+1.56 pp`) and `full_stacked_nodae` (`+4.30 pp`) narrowed the gap considerably.

![Replayed vs. adaptive attacks](../figures/sprint12_replay_vs_adaptive.png)

![Robustness overstated by non-adaptive evaluation](../figures/sprint12_adaptive_gap.png)

![Accuracy under cross-family transfer attack](../figures/sprint12_cnn_transfer.png)

### Standalone Detector (`detector_v1`) Against Hardened Attacks
- `BPDA-PGD-10` (no-DAE, hardened): **AUC `1.0000` / TPR `100.00%`** (`1.56%` clean FPR).
- `BPDA-PGD-10` (+DAE, hardened): **AUC `1.0000` / TPR `100.00%`** (`1.56%` clean FPR).
- `CW-L2` logit-margin (hardened): **AUC `0.9076` / TPR `82.03%`** (`1.56%` clean FPR).
- `18-feat policy PGD-10` (hardened): **AUC `0.5058` / TPR `2.34%`** (`1.56%` clean FPR — sparse blind spot).

## 5.6 Milestone M4 Checkpoint Decision (`below_target`)

Against the project plan's **`91.00%`** robust-accuracy checkpoint target:

| Check | Target | Best Measured | Status |
|---|---:|---:|---|
| Primary 18-feature scalar policy (`PGD-10`, `ε=0.10`, adapt.) | `91.00%` | **`90.625%`** (`232/256`; `undefended_baseline` / `detector_only`) | **`below_target` (`−0.375 pp`)** |
| Diagnostic unconstrained `L∞` `PGD-10` / `BPDA` (`ε=0.10`) | `91.00%` | **`68.75%`** (`full_stacked_dae`, `52.17%` FPR) / **`67.19%`** (`ensemble_only`) / **`65.23%`** (`full_stacked_nodae`) | **`below_target` (`−22.25 pp` to `−25.77 pp`)** |

**Evidence-driven scope decision adopted after M4:**
1. **Stay single-domain on EMBER2018** — do not expand to CIC-IDS-2017 defenses.
2. **Adopt `full_stacked_nodae`** as the reference Phase 2 architecture (`80.86%` clean, `17.39%` FPR, `65.23%` BPDA-PGD-10, `75.00%` logit CW-L2, `100.00%` dense detection at `1.56%` FPR).
3. **Drop defensive distillation** (`4.30%` adaptive `PGD-10`, `11.4×` median gradient shrinkage).
4. **Keep the 4-epoch DAE disabled on the default classification path** (`52.17%` clean benign FPR in `full_stacked_dae`).
5. **Enforce the M1 freeze gate strictly** on `/predict` and `/upload`.

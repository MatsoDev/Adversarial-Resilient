# Phase 2 Report — CIC-IDS-2017 Network Intrusion Defense Suite

> **Two-domain Colab Pro GPU reset (Branch `feat/colab-two-domain-reset`).** Legacy single-domain EMBER2018 Phase 2 reports (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`) have been retired from `main` and preserved under Git tag `archive/ember-only-v1`.
>
> **Environment:** Google Colab Pro Tesla T4 (`CUDA 13.0`, Python `3.13.18`, PyTorch `2.14.1+cu130`, `numpy 2.4.6`, `lightgbm 4.6.0`), recorded in [`results/phase2_cicids_gpu/phase2_colab_env_smoke.json`](results/phase2_cicids_gpu/phase2_colab_env_smoke.json).
> **Realism invariants:** `problem_space_validated: false`, `coupled_rate_features_enforced: false`, `Alert ≠ Malware/Attack`, `unavailable != clean`. Arithmetic rate/summary relations (`Flow Bytes/s`, `Flow Packets/s`, `Fwd Packets/s`, `Subflow *`, means/stds/variances) are **not** coupled in [`cicids2017_scalar_policy.json`](cicids2017_scalar_policy.json) (26 mutable features verified against all `2,830,743` raw rows, `0` violations).

---

## 1. Three-Split Baseline Comparison

All models trained on the full cleaned, deduplicated (`float32` precision) `CIC-IDS-2017` dataset (`77` features; [`manifests/cicids2017_stratified.json`](data/manifests/cicids2017_stratified.json), [`manifests/cicids2017_chronological_per_file.json`](data/manifests/cicids2017_chronological_per_file.json), [`manifests/cicids2017_day_holdout.json`](data/manifests/cicids2017_day_holdout.json)).

| Split strategy | Model | Val acc | Test acc | Test F1 | ROC-AUC | Test FPR |
|---|---|---:|---:|---:|---:|---:|
| `stratified` (70/15/15) | `tabular_mlp` | 99.8388% | 99.8486% | 0.9955 | 0.99994 | 0.06% |
| `stratified` (70/15/15) | `tabular_cnn` | 99.7982% | 99.8139% | 0.9945 | 0.99988 | 0.08% |
| `stratified` (70/15/15) | `hist_gbdt` | 99.9071% | 99.9124% | 0.9974 | 0.99997 | 0.07% |
| `stratified` (70/15/15) | `lightgbm` | 99.9124% | 99.9263% | 0.9978 | 0.99997 | 0.06% |
| `chronological_per_file` | `tabular_mlp` | 99.9263% | 99.7867% | 0.9791 | 0.99893 | 0.02% |
| `chronological_per_file` | `tabular_cnn` | 99.4522% | 99.4309% | 0.9429 | 0.99366 | 0.08% |
| `chronological_per_file` | `hist_gbdt` | 99.5419% | 99.4920% | 0.9488 | 0.99973 | 0.02% |
| `chronological_per_file` | `lightgbm` | 99.5269% | 99.4872% | 0.9484 | 0.99878 | 0.03% |
| `day_holdout` (Fri-PM unseen) | `tabular_mlp` | 99.4108% | 67.5915% | 0.5458 | 0.96922 | 0.12% |
| `day_holdout` (Fri-PM unseen) | `tabular_cnn` | 99.3836% | 67.5846% | 0.5458 | 0.82604 | 0.16% |
| `day_holdout` (Fri-PM unseen) | `hist_gbdt` | 99.4993% | 67.4796% | 0.5428 | 0.75743 | 0.01% |
| `day_holdout` (Fri-PM unseen) | `lightgbm` | 99.4954% | 48.2700% | 0.0037 | 0.62777 | 0.01% |

**Key finding (Engelen et al., 2021 caveat confirmed empirically):** In-distribution accuracy exceeds `99.4%` on both `stratified` and `chronological_per_file` splits, but holding out entire capture days/attack families (`Friday-PM` DDoS + PortScan) causes severe recall collapse (`48.27%–67.59%` test accuracy), with `LightGBM` predicting almost exclusively benign (`F1=0.0037`).

![Baseline accuracy across three CIC-IDS-2017 split strategies](figures/phase2_cicids_splits_baselines.png)

---

## 2. Madry Adversarial Training (`n=1,000 × 3` seeds)

Trained on full `1,748,083` (`stratified`, `236.2s`) and `1,748,079` (`chronological_per_file`) train rows for `10` epochs (`pgd_steps=5`, epsilon schedule `0.05 → 0.20`). Sources: [`cicids_stratified/cicids_at.json`](results/phase2_cicids_gpu/cicids_stratified/cicids_at.json), [`cicids_chronological_per_file/cicids_at.json`](results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_at.json).

| Split | Model | Policy FGSM 0.2 | Policy PGD-20 0.2 | Policy CW-L2 | L∞ FGSM 0.2 | L∞ PGD-10 0.2 | L∞ PGD-10 0.5 | Unconstr. CW-L2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `stratified` | `mlp_clean` | 99.70% | 99.73% | 99.00% | 77.83% | 60.07% | 15.03% | 13.90% |
| `stratified` | `hardened_mlp` | 99.83% | 99.83% | 99.87% | 80.17% | 67.23% | 23.47% | 16.90% |
| `chronological_per_file` | `hardened_mlp` | 99.57% | 99.53% | 99.67% | 93.43% | 87.70% | 38.03% | 30.97% |

Madry AT improves **unconstrained** `L∞ PGD-10 ε=0.2` by `+7.16 pp` on `stratified` (`60.07% → 67.23%`) and `+8.44 pp` at `ε=0.5`, while policy-constrained attacks rarely cross the decision boundary (`≥ 99.0%` accuracy).

![Madry AT vs. clean MLP on CIC-IDS-2017](figures/phase2_cicids_at_robustness.png)

---

## 3. Diverse 3-Family Ensemble, Transfer & Defensive Distillation

Sources: [`cicids_stratified/cicids_ensemble_distill.json`](results/phase2_cicids_gpu/cicids_stratified/cicids_ensemble_distill.json), [`cicids_chronological_per_file/cicids_ensemble_distill.json`](results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_ensemble_distill.json).

- **Clean ensemble (`n=1,000`):** `stratified` `100.00%` (`0.0%` disagreement); `chronological_per_file` `99.80%` hard / `99.90%` soft (`0.3%` disagreement).
- **Cross-family transfer (`stratified`, unconstrained `PGD-10 ε=0.2` ASR):**
  - `hardened_mlp → {hardened_mlp: 33.10%, tabular_cnn: 7.90%, hist_gbdt: 16.20%}`
  - `tabular_cnn → {hardened_mlp: 3.90%, tabular_cnn: 87.20%, hist_gbdt: 15.50%}`
  - `hist_gbdt` source: `n/a_non_differentiable` (zero-gradient tree ensemble).
- **Defensive distillation (`T=20 → 1`):** Mean input gradient collapsed (`T=1`: `0.0000`, `T=20`: `0.0002`), yet adaptive attacks broke the student on both splits:
  - `stratified`: `PGD-10 (T=1)` `50.70%`, `PGD-10 (T=20 rescaled)` `50.70%`, **`CW-L2 logit-margin` `15.80%` (`84.17%` ASR)**.
  - `chronological_per_file`: `PGD-10 (T=1)` `53.80%`, `PGD-10 (T=20 rescaled)` `53.80%`, **`CW-L2 logit-margin` `28.70%` (`71.27%` ASR)**.
  - Distillation is therefore **rejected** as a standalone defense (gradient masking, not robustness).

![Cross-family transfer ASR heatmap](figures/phase2_cicids_transfer_heatmap.png)

![Defensive distillation collapse](figures/phase2_cicids_distillation.png)

---

## 4. Input Sanitizer, Standalone Pickle-Free Detector & BPDA

Sources: [`cicids_stratified/cicids_sanitizer_detector.json`](results/phase2_cicids_gpu/cicids_stratified/cicids_sanitizer_detector.json), [`cicids_chronological_per_file/cicids_sanitizer_detector.json`](results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_sanitizer_detector.json).

- **Clean accuracy impact (`hardened_mlp`, `n=1,000`):** `stratified` `100.00%` raw → `100.00%` no-DAE → `99.80%` full (`+DAE`, `0.12%` FPR); `chronological_per_file` `99.80%` raw → `99.70%` no-DAE → `99.30%` full (`0.32%` FPR).
- **Standalone detector (`sanitizer_only`, pickle-free):**
  - Clean FPR: `0.7%` (`stratified`), `3.6%` (`chronological_per_file`).
  - Dense `L∞` (`FGSM`/`PGD-10`), `CNN` transfer, and adaptive `BPDA`: **`0.9916–1.0000` ROC-AUC** (`98.9–100.0%` TPR).
  - Unseen `CW-L2` logit-margin: **`0.9106–0.9464` (`stratified`) / `0.8625–0.8659` (`chronological_per_file`)**.
  - **Honest blind spot — sparse policy edits:** `policy_cw_l2` `0.5043` / `0.5002` ROC-AUC (`0.9–4.0%` TPR); `policy_pgd10_eps0p2` `0.7423` full / `0.5145` no-DAE (`stratified`).

![Standalone detector ROC-AUC across attack types](figures/phase2_cicids_detector_auc.png)

---

## 5. Eight-Config Fail-Closed `DefensePipeline` Ablation & Latency

Sources: [`cicids_stratified/cicids_ablation_and_latency.json`](results/phase2_cicids_gpu/cicids_stratified/cicids_ablation_and_latency.json), [`cicids_chronological_per_file/cicids_ablation_and_latency.json`](results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_ablation_and_latency.json).

- **Fail-closed check (`missing detector`):** `PASS` on both splits (emits `status="error"` and `final_label="Unavailable"` — never silently emits `Benign`).
- **Stratified ablation (`n=1,000`):**

| Config | Clean acc | Clean FPR | Replay Policy | Adapt. Policy | Replay L∞ | Adapt. L∞ | Adapt. CW-L2 | BPDA | `aLinf` labels (`B/M/S/U`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `baseline_raw` | 100.00% | 0.00% | 99.70% | 99.70% | 59.20% | 59.20% | 13.70% | n/a | `740 / 260 / 0 / 0` |
| `hardened_only` | 100.00% | 0.00% | 100.00% | 100.00% | 82.70% | 66.90% | 16.80% | n/a | `799 / 201 / 0 / 0` |
| `sanitizer_only_nodae` | 100.00% | 0.00% | 99.60% | 99.60% | 72.00% | 72.00% | 94.50% | n/a | `824 / 176 / 0 / 0` |
| `sanitizer_only_dae` | 99.90% | 0.00% | 99.70% | 99.70% | 96.80% | 96.80% | 98.60% | n/a | `850 / 150 / 0 / 0` |
| `hardened_plus_san_nodae` | 100.00% | 0.00% | 100.00% | 100.00% | 86.70% | 77.50% | 97.30% | 77.40% | `823 / 177 / 0 / 0` |
| `hardened_plus_ensemble` | 100.00% | 0.00% | 100.00% | 100.00% | 88.00% | 84.20% | 83.90% | n/a | `972 / 28 / 0 / 0` |
| `full_stacked_nodae` | 99.40% | 0.72% | 94.40% | 97.40% | 17.00%\* | 17.00%\* | 33.60%\* | 17.00%\* | `0 / 67 / 933 / 0` |
| `full_stacked_dae` | 99.20% | 0.72% | 94.10% | 97.20% | 17.00%\* | 17.00%\* | 33.60%\* | 17.00%\* | `0 / 148 / 852 / 0` |

\*`full_stacked_*` scores `17.00%` (`5.20%` on `chronological_per_file`) when `"Suspicious"` detector alerts are naively collapsed to the `Attack` class, because the detector catches **852–933 / 1,000** (`948 / 1,000` chronological) dense-attacked flows — including perturbed benign flows! That directly illustrates **`Alert ≠ Malware/Attack`**: alerts must be triaged as `Suspicious`, not silently converted into `Malware`/`Attack` verdicts.

- **Inference latency (`chronological_per_file`, CPU TorchScript):**
  - `mlp_clean`: `parity_passed=True` (`max_diff=0.0`), batch-1 `p50` `0.1992 ms` eager → `0.1005 ms` TorchScript (`163,664 rows/s` batch-32).
  - `hardened_mlp`: `parity_passed=True` (`max_diff=0.0`), batch-1 `p50` `0.1933 ms` eager → `0.1009 ms` TorchScript (`155,652 rows/s` batch-32).
  - `onnx`: `skipped_missing_dependency`.

![DefensePipeline verdict separation](figures/phase2_cicids_ablation_labels.png)

![Clean benign FPR across DefensePipeline configs](figures/phase2_cicids_ablation_fpr.png)

![Non-adaptive replay vs. adaptive L∞ PGD-10](figures/phase2_cicids_replay_vs_adaptive.png)

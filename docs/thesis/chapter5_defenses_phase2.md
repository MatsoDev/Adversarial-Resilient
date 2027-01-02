# Chapter 5 — Phase 2 Defenses, Adaptive Testing & Ablation (`CIC-IDS-2017`)

**Owner:** AI (AI Engineer) + DS (Data Scientist / Second ML Engineer) · **Evidence stage:** `candidate_exploratory` (Google Colab Pro Tesla T4, `feat/colab-two-domain-reset`)

> **Two-Domain Reset Note:** The prior single-domain `EMBER2018` Phase 2 chapter (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`, `defense_sprint*.json`) is retired from `main` and preserved under Git tag `archive/ember-only-v1`. Full tabular outputs and environment records live in [`../phase2_cicids_report.md`](../phase2_cicids_report.md) and `docs/results/phase2_cicids_gpu/`.
>
> **Realism invariants:** `problem_space_validated: false`, `coupled_rate_features_enforced: false`, `Alert ≠ Malware/Attack`, `unavailable != clean`. Scalar policy [`../cicids2017_scalar_policy.json`](../cicids2017_scalar_policy.json) allows `26` mutable features (`0` violations across `2,830,743` raw rows) without recomputing coupled flow rates or summaries.

---

## 5.1 Three-Split Baseline Comparison & Temporal Leakage Confirmation

Trained on the full cleaned, `float32`-deduplicated `CIC-IDS-2017` corpus (`77` features; manifests [`cicids2017_stratified.json`](../data/manifests/cicids2017_stratified.json), [`cicids2017_chronological_per_file.json`](../data/manifests/cicids2017_chronological_per_file.json), [`cicids2017_day_holdout.json`](../data/manifests/cicids2017_day_holdout.json)):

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

Holding out `Friday-PM` (DDoS + PortScan) collapses test accuracy from `> 99.4%` to **`48.27%–67.59%`**, empirically confirming the Engelen et al. (2021) temporal-leakage critique.

![Baseline accuracy across three CIC-IDS-2017 split strategies](../figures/phase2_cicids_splits_baselines.png)

## 5.2 Madry Adversarial Training (`n=1,000 × 3` seeds)

Trained on full `1,748,083` (`stratified`, `236.2s`) and `1,748,079` (`chronological_per_file`) train rows for `10` epochs (`pgd_steps=5`, epsilon schedule `0.05 → 0.20`):

- `stratified` (`mlp_clean → hardened_mlp`): policy `FGSM 0.2` `99.70% → 99.83%`, `PGD-20 0.2` `99.73% → 99.83%`, `CW-L2` `99.00% → 99.87%`; unconstrained `L∞` `FGSM 0.2` `77.83% → 80.17%`, `PGD-10 0.2` **`60.07% → 67.23%` (`+7.16 pp`)**, `PGD-10 0.5` **`15.03% → 23.47%` (`+8.44 pp`)**, `CW-L2` `13.90% → 16.90%`.
- `chronological_per_file` (`hardened_mlp`): policy `99.53%–99.67%`; unconstrained `L∞` `FGSM 0.2` `93.43%`, `PGD-10 0.2` `87.70%`, `PGD-10 0.5` `38.03%`, `CW-L2` `30.97%`.

![Madry AT vs. clean MLP on CIC-IDS-2017](../figures/phase2_cicids_at_robustness.png)

## 5.3 Three-Family Ensemble, Transfer & Rejected Defensive Distillation

- **Clean ensemble (`n=1,000`):** `stratified` `100.00%` (`0.0%` disagreement); `chronological_per_file` `99.80%` hard / `99.90%` soft (`0.3%` disagreement).
- **Transfer matrix (`stratified`, unconstrained `PGD-10 ε=0.2` ASR):** `hardened_mlp → {hardened_mlp: 33.10%, tabular_cnn: 7.90%, hist_gbdt: 16.20%}`; `tabular_cnn → {hardened_mlp: 3.90%, tabular_cnn: 87.20%, hist_gbdt: 15.50%}`; `hist_gbdt`: `n/a_non_differentiable`.
- **Defensive distillation (`T=20 → 1`, rejected):** Mean input gradient norm collapsed (`T=1`: `0.0000`, `T=20`: `0.0002`), yet adaptive attacks broke the student on both splits (`PGD-10`: `50.70%` / `53.80%`; `CW-L2`: **`15.80%` / `28.70%`**).

![Cross-family transfer ASR heatmap](../figures/phase2_cicids_transfer_heatmap.png)

![Defensive distillation collapse](../figures/phase2_cicids_distillation.png)

## 5.4 Sanitizer, Standalone Pickle-Free Detector & BPDA

- **Clean accuracy impact (`hardened_mlp`, `n=1,000`):** `stratified` `100.00%` raw / no-DAE → `99.80%` full (`+DAE`, `0.12%` FPR); `chronological_per_file` `99.80% → 99.70% → 99.30%` (`0.32%` FPR).
- **Standalone detector (`sanitizer_only`, pickle-free):** Clean FPR `0.7%` (`stratified`) / `3.6%` (`chronological_per_file`). Dense `L∞`, `CNN` transfer, and adaptive `BPDA` achieve **`0.9916–1.0000` ROC-AUC** (`98.9–100.0%` TPR); unseen `CW-L2` reaches **`0.9106–0.9464`** (`stratified`) / **`0.8625–0.8659`** (`chronological_per_file`); sparse **`policy_cw_l2`** exposes a blind spot at **`0.5043` / `0.5002` ROC-AUC** (`0.9–4.0%` TPR).

![Standalone detector ROC-AUC across attack types](../figures/phase2_cicids_detector_auc.png)

## 5.5 Eight-Config Fail-Closed `DefensePipeline` Ablation & Latency

Both splits pass `fail_closed_missing_detector_passed: True` (missing detector emits `status="error"` and `final_label="Unavailable"`). On `stratified` `aLinf`, `full_stacked_nodae` routes **`933/1,000`** flows to `Suspicious` (`0/67/933/0`, `0.72%` clean FPR) and `full_stacked_dae` routes **`852/1,000`** (`0/148/852/0`), directly demonstrating **`Alert ≠ Malware/Attack`** (full table in [`../phase2_cicids_report.md`](../phase2_cicids_report.md)).

On `chronological_per_file` CPU TorchScript (`parity_passed=True`, `max_diff=0.0`, `onnx: skipped_missing_dependency`), `mlp_clean` runs in `0.1005 ms` batch-1 `p50` (`163,664 rows/s` b32) and `hardened_mlp` in `0.1009 ms` (`155,652 rows/s` b32).

![DefensePipeline verdict separation](../figures/phase2_cicids_ablation_labels.png)

![Clean benign FPR across DefensePipeline configs](../figures/phase2_cicids_ablation_fpr.png)

![Non-adaptive replay vs. adaptive L∞ PGD-10](../figures/phase2_cicids_replay_vs_adaptive.png)

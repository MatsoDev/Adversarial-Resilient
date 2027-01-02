# Final Defense Dress-Rehearsal Plan & Examiner Q&A Guide

**Companion deliverables:** [`slides_outline.md`](slides_outline.md) · [`demo_script_10min.md`](demo_script_10min.md) · [`../thesis/README.md`](../thesis/README.md) · [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md) · [`../phase2_cicids_report.md`](../phase2_cicids_report.md) · [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md)

> **⚠️ PENDING EXTERNAL HUMAN ACTIONS — NOT Completed**
> 1. **Dress Rehearsal 1** (full timed talk + live API walkthrough + Q&A) — **PENDING**
> 2. **Dress Rehearsal 2** (polished run-through + offline fallback drill) — **PENDING**
> 3. **Live backup demo video recording** — **PENDING**
> 4. **Supervisor review, proofreading & final sign-off** — **PENDING**

---

## 1. Timed Defense Agenda (30 Minutes)

| Block | Duration | Owner(s) | Focus |
|---|---:|---|---|
| Slides 1–5: Motivation, Threat Model & `EMBER2018` | `4:00` | SS-C, DS | Two-domain scope, ATLAS/OWASP alignment, 4-layer realism gap |
| Slides 6–8: Phase 1 M1 Gate, Attacks & Surrogate | `4:00` | AI | `LightGBM` `96.8565%` test vs. PyTorch `91.2178%` HTTP `503`, `CNN` `86.7733%`, `n=1,000 × 3` |
| Slides 9–14: Phase 2 `CIC-IDS-2017` Defenses | `6:00` | AI, DS | `day_holdout` drop, Madry AT, distillation rejection, detector blind spot, `Alert ≠ Attack` |
| Slides 15–16: System, Latency & Live API Walkthrough | `10:00` | CS, AI, SS-C | Execute [`demo_script_10min.md`](demo_script_10min.md) |
| Slides 17–19: Limitations & Future Work | `2:00` | SS-C | Realism gap, residual risks `R-01`–`R-07`, P1–P5 roadmap |
| Examiner Q&A | `4:00+` | All | Strictly grounded answers from banked JSONs |

---

## 2. Role-Assigned Examiner Q&A Bank

### AI Engineer (AI)
**Q1. Did `EMBER2018` pass the 93% M1 gate, and why does `/predict` still return HTTP `503`?**
- *Answer:* **`LightGBM` passed M1**: `94.6711%` operating-validation accuracy → **`96.8565%` on the single-shot official `200,000`-row test split** (`F1 0.9685`, `ROC-AUC 0.99355`, `FPR 3.00%`, `0.0728 ms/row`). However, `src/models/frozen.py` enforces `FrozenBaseline(..., require_frozen=True)` for differentiable PyTorch `baseline_v1` bundles, and our PyTorch `TabularMLP` candidates stayed `< 93%` (`91.2178%` GPU, `90.0533%` regularized, `90.9467%` CPU — overfitting after epoch 1 under temporal/base-rate shift). We refused to weaken the gate or force a neural freeze.
- *Source:* [`ember_m1_gbdt_test_once.json`](../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json), [`ember_m1_nn_gpu_v1.json`](../results/phase1_ember_gpu/ember_m1_nn_gpu_v1.json), [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md).

**Q2. Did improving the `TabularCNN` surrogate from 1 epoch (`73.62%`) to converged (`86.7733%`) increase EMBER transfer ASR?**
- *Answer:* Barely. Even after early-stopped convergence (`best_ep=15/23`, `ROC-AUC 0.93085`, `+13.15 pp` over retired 1-epoch CPU), `CNN → MLP` transfer ASR under the 18-feature scalar policy remained **`0.00%–0.07%`** across `3` seeds (`0/7`, `0/4`, `0/2` conditional). The tight sparse scalar policy—not just weak surrogate training—caps transferability.
- *Source:* [`ember_surrogate_cnn_gpu_v1.json`](../results/phase1_ember_gpu/ember_surrogate_cnn_gpu_v1.json), [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md).

**Q3. Why was defensive distillation (`T=20 → 1`) rejected on `CIC-IDS-2017`?**
- *Answer:* Textbook **gradient masking**. Mean input gradient norm collapsed (`T=1: 0.0000`, `T=20: 0.0002`), yet adaptive attacks broke the distilled student on both splits: `PGD-10` dropped to **`50.70%` (`stratified`) / `53.80%` (`chronological_per_file`)**, and adaptive `CW-L2` logit-margin collapsed to **`15.80%` (`84.17%` ASR) / `28.70%` (`71.27%` ASR)**.
- *Source:* [`../phase2_cicids_report.md`](../phase2_cicids_report.md), [`cicids_ensemble_distill.json`](../results/phase2_cicids_gpu/cicids_stratified/cicids_ensemble_distill.json).

### Data Scientist (DS)
**Q4. Why do `CIC-IDS-2017` papers often report `99.9%` accuracy when your `day_holdout` fell to `48.27%–67.59%`?**
- *Answer:* Random `stratified` splitting mixes flows from the same attack capture session across train and test (temporal leakage, Engelen et al., 2021). On `stratified` we get `99.81%–99.93%`, and on `chronological_per_file` `99.43%–99.79%`. When we hold out an entire unseen capture window (`Friday-PM`, DDoS + PortScan), accuracy collapses to **`67.5915%` (`tabular_mlp`), `67.5846%` (`tabular_cnn`), `67.4796%` (`hist_gbdt`), and `48.2700%` (`lightgbm`, `F1=0.0037`)**.
- *Source:* [`../phase2_cicids_report.md`](../phase2_cicids_report.md), [`cicids_baselines_day_holdout.json`](../results/phase2_cicids_gpu/cicids_day_holdout/cicids_baselines_day_holdout.json).

**Q5. Why does `full_stacked_nodae` score `17.00%` on `aLinf` in the ablation table if it is supposed to be hardened?**
- *Answer:* That `17.00%` (`5.20%` on `chronological_per_file`) occurs only when `"Suspicious"` detector alerts are naively collapsed to `Attack`. In reality, the standalone detector routes **`933/1,000` (`full_stacked_nodae`)** and **`852/1,000` (`full_stacked_dae`)** dense-attacked flows to **`Suspicious`** triage (`0` silent `Benign`!) — including perturbed benign flows. That empirically demonstrates **`Alert ≠ Malware/Attack`**.
- *Source:* [`cicids_ablation_and_latency.json`](../results/phase2_cicids_gpu/cicids_stratified/cicids_ablation_and_latency.json).

**Q6. What happened to the earlier EMBER-only Phase 2 reports (`sprint{9..12}`)?**
- *Answer:* They were retired cleanly from `main` after the `CIC-IDS-2017` Phase 2 suite succeeded, and remain permanently recoverable at Git tag `archive/ember-only-v1`.
- *Source:* [`../DECISIONS.md`](../DECISIONS.md) (`ADR-17`).

### Computer Science (CS)
**Q7. How does the system guarantee fail-closed behavior when a model or detector is missing?**
- *Answer:* `FrozenBaseline(..., require_frozen=True)` returns HTTP `503`; `src/defenses/integrity.py` validates symlink containment, size caps, and SHA-256 digests; `DefensePipeline` emits `status="error"` and `final_label="Unavailable"` on missing/errored stages (`fail_closed_missing_detector_passed: True` on both `CIC-IDS-2017` splits); and `POST /detect` returns `detector_status: "unavailable"`, `detector_alert: null` (never `"clean"`).
- *Source:* [`../architecture.md`](../architecture.md), [`../model_cards/hardened_pipeline_v1.md`](../model_cards/hardened_pipeline_v1.md).

**Q8. What is the CPU TorchScript speedup and parity?**
- *Answer:* On `CIC-IDS-2017` `chronological_per_file` (`max_diff=0.0`, `parity_passed=True`), `mlp_clean` drops from `0.1992 ms` eager to **`0.1005 ms`** TorchScript (`163,664 rows/s` batch-32), and `hardened_mlp` drops from `0.1933 ms` to **`0.1009 ms`** (`155,652 rows/s` batch-32). `onnx` is reported honestly as `skipped_missing_dependency`.
- *Source:* [`../phase2_cicids_report.md`](../phase2_cicids_report.md), [`../sprint13_report.md`](../sprint13_report.md).

### Security (SS-A / SS-B / SS-C)
**Q9. Why does the standalone detector catch dense `L∞` (`AUC 0.9916–1.0000`) yet miss sparse policy `CW-L2` (`AUC 0.5002–0.5043`)?**
- *Answer:* It monitors global sanitizer residual statistics across all `77` flow features (`sanitizer_only`, pickle-free). Dense `L∞` perturbations leave large global residuals (`98.9%–100.0%` TPR), while sparse policy-constrained edits barely move global residual statistics (`0.9%–4.0%` TPR). Sparse evasion requires targeted per-feature/invariant monitoring.
- *Source:* [`cicids_sanitizer_detector.json`](../results/phase2_cicids_gpu/cicids_stratified/cicids_sanitizer_detector.json), [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md).

**Q10. Are your perturbations valid evasive Windows executables or live PCAP packets?**
- *Answer:* **No — `problem_space_validated: false` on both domains**, and `coupled_rate_features_enforced: false` on `CIC-IDS-2017` (`Flow Bytes/s`, `Flow Packets/s`, `Subflow *`, means/stds are not recomputed jointly). Only Layer 1 scalar bounds are verified (`18` EMBER features; `26` CIC-IDS features with `0` violations across `2,830,743` raw rows).
- *Source:* [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md), [`../cicids2017_scalar_policy.json`](../cicids2017_scalar_policy.json).

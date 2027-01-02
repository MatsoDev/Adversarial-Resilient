# Model Card — Hardened Defense Pipeline (`CIC-IDS-2017` Phase 2 Stack)

**Card status:** `candidate_exploratory` (`baseline_frozen: false`)
**Domain:** Network intrusion detection (`CIC-IDS-2017`, `77` cleaned, deduplicated `float32` numeric features)
**Evidence sources:** [`docs/phase2_cicids_report.md`](../phase2_cicids_report.md) · [`docs/results/phase2_cicids_gpu/cicids_stratified/`](../results/phase2_cicids_gpu/cicids_stratified/cicids_ablation_and_latency.json) · [`docs/results/phase2_cicids_gpu/cicids_chronological_per_file/`](../results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_ablation_and_latency.json) · [`docs/data/manifests/cicids2017_stratified.json`](../data/manifests/cicids2017_stratified.json) · [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md)

> **Legacy Archive Notice:** The prior single-domain `EMBER2018` Phase 2 defense pipeline (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`, `defense_sprint*.json`) has been retired from `main` and preserved at Git tag `archive/ember-only-v1`.
>
> **Realism & Safety Invariants:** `problem_space_validated: false`, `coupled_rate_features_enforced: false`, `Alert ≠ Malware/Attack`, `unavailable != clean`. FastAPI `POST /predict`, `POST /upload`, and `GET /v1/baseline` remain **HTTP `503`** for `EMBER2018` until a qualifying differentiable PyTorch `baseline_v1` bundle (`≥ 93%`) exists (`LightGBM` passed M1 at `96.8565%` single-shot test; PyTorch `TabularMLP` stayed at `91.2178%`).

---

## 1. Pipeline Architecture & Components

Evaluated on Google Colab Pro Tesla T4 (`CUDA 13.0`, Python `3.13.18`, PyTorch `2.14.1+cu130`, `numpy 2.4.6`, `lightgbm 4.6.0`; [`phase2_colab_env_smoke.json`](../results/phase2_cicids_gpu/phase2_colab_env_smoke.json)) via `scripts/run_cicids_phase2.py`, reusing `src/defenses/`.

```text
Input x (77 float32 flow features)
  ├─► Sanitizer (clip + iqr_clamp + squeeze; optional DAE) ──► x_san
  ├─► Standalone Detector (sanitizer_only, pickle-free)     ──► alert (Alert ≠ Attack)
  └─► 3-Family Ensemble on x_san (majority vote / soft avg)
        ├── hardened_mlp  (Madry PGD AT, 10 epochs, full train split)
        ├── tabular_cnn   (1D-CNN, differentiable)
        └── hist_gbdt     (non-differentiable tree ensemble)
              └─► Result Engine (Benign / Attack / Suspicious / Unavailable, fail-closed)
```

- **Training splits (`77` features):** `stratified` (`1,748,083` train / `374,589` val / `374,590` test), `chronological_per_file` (`1,748,079 / 374,585 / 374,598`), and `day_holdout` (`1,664,900 / 411,399 / 420,963`, Fri-PM DDoS + PortScan unseen).
- **Scalar constraint policy:** [`docs/cicids2017_scalar_policy.json`](../cicids2017_scalar_policy.json) (`26` mutable features verified against all `2,830,743` raw rows with `0` violations; arithmetic rate/summary coupling explicitly **not** enforced).
- **Rejected defense:** **Defensive distillation (`T=20 → 1`)** collapsed mean input gradients (`T=1`: `0.0000`, `T=20`: `0.0002`) yet dropped to **`15.80%`** (`stratified`) / **`28.70%`** (`chronological_per_file`) under adaptive `CW-L2` logit-margin attacks and **`50.70%` / `53.80%`** under `PGD-10` → **dropped from stack**.
- **Ensemble diversity (`n=1,000`):** Clean accuracy `100.00%` (`0.0%` disagreement) on `stratified` and `99.80%` hard / `99.90%` soft (`0.3%` disagreement) on `chronological_per_file`. Unconstrained `PGD-10 ε=0.2` transfer ASR (`stratified`): `hardened_mlp → {hardened_mlp: 33.10%, tabular_cnn: 7.90%, hist_gbdt: 16.20%}`, `tabular_cnn → {hardened_mlp: 3.90%, tabular_cnn: 87.20%, hist_gbdt: 15.50%}`, `hist_gbdt`: `n/a_non_differentiable`.

---

## 2. Eight-Config Fail-Closed `DefensePipeline` Ablation (`stratified`, `n=1,000`)

Source: [`cicids_ablation_and_latency.json`](../results/phase2_cicids_gpu/cicids_stratified/cicids_ablation_and_latency.json). `fail_closed_missing_detector_passed: True` on both `stratified` and `chronological_per_file` (missing detector emits `status="error"` and `final_label="Unavailable"`, never `Benign`).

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

\*When detector alerts (`Suspicious`) are naively collapsed into `Attack`, `full_stacked_*` appears to score `17.00%` (`5.20%` on `chronological_per_file`), because `852–933 / 1,000` (`948 / 1,000` chronological) dense-attacked flows—including perturbed benign flows—are routed to `Suspicious` triage rather than silently labeled `Benign` or `Attack`. This enforces **`Alert ≠ Malware/Attack`**.

---

## 3. Standalone Detector & CPU Export Latency

- **Standalone detector (`sanitizer_only`, pickle-free):**
  - Clean FPR: `0.7%` (`stratified`), `3.6%` (`chronological_per_file`).
  - Dense `L∞` (`FGSM`/`PGD-10`), `CNN` transfer, and adaptive `BPDA`: **`0.9916–1.0000` ROC-AUC** (`98.9–100.0%` TPR).
  - Unseen `CW-L2` logit-margin: **`0.9106–0.9464` (`stratified`) / `0.8625–0.8659` (`chronological_per_file`)**.
  - **Sparse policy blind spot:** `policy_cw_l2` scores **`0.5043` / `0.5002` ROC-AUC** (`0.9–4.0%` TPR); `policy_pgd10_eps0p2` scores `0.7423` full / `0.5145` no-DAE (`stratified`).
- **TorchScript CPU latency (`chronological_per_file`, `parity_passed=True`, `max_diff=0.0`, `onnx: skipped_missing_dependency`):**
  - `mlp_clean`: batch-1 `p50` `0.1992 ms` eager → `0.1005 ms` TorchScript (`163,664 rows/s` batch-32).
  - `hardened_mlp`: batch-1 `p50` `0.1933 ms` eager → `0.1009 ms` TorchScript (`155,652 rows/s` batch-32).
  - Historical `EMBER2018` CPU TorchScript reference remains documented in [`sprint13_report.md`](../sprint13_report.md) (`sprint13_inference_latency.json`).

---

## 4. Intended Use, Prohibited Use & Known Limits

- **Intended use:** Academic benchmark of multi-layer tabular NIDS defenses, fail-closed `Benign/Attack/Suspicious/Unavailable` pipeline contracts, and adaptive evaluation methodology.
- **Prohibited use:** Operational inline IDS/IPS blocking, claiming PCAP/packet-level evasion resistance, or treating `detector_alert=true` as proof of malicious traffic.
- **Critical limits:**
  1. **Cross-day distribution collapse:** On `day_holdout` (Fri-PM DDoS + PortScan unseen), test accuracy drops from `> 99.4%` to **`48.27%–67.59%`** (`LightGBM` `F1=0.0037`), confirming Engelen et al. (2021).
  2. **Sparse policy blind spot:** Global residual detectors miss sparse policy-constrained edits (`AUC ~0.50`).
  3. **No coupled flow-rate validation:** `coupled_rate_features_enforced: false`, `problem_space_validated: false`.
  4. **Untested joint detector-evading attacks** (`L_clf − λ·score_det`) and query-only black-box attacks (`HSJ`/`ZOO`).
  5. **Ensemble vote fraction is not a calibrated probability.**

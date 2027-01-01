# Model Card — Hardened Defense Pipeline (`full_stacked_nodae` & Phase 2 Components)

**Release:** `v1.0.0 · Sprint 16` · **Card status:** `candidate_exploratory` (`baseline_frozen: false`)
**Primary domain:** Static Windows PE malware classification (EMBER2018 v2, `2,381` numeric features)
**Evidence sources:** [`docs/results/defense_sprint9_hardened_v1.json`](../results/defense_sprint9_hardened_v1.json) · [`docs/results/defense_sprint10_m3.json`](../results/defense_sprint10_m3.json) · [`docs/results/defense_sprint11_sanitizer_detector.json`](../results/defense_sprint11_sanitizer_detector.json) · [`docs/results/defense_sprint12_comparison_v1.json`](../results/defense_sprint12_comparison_v1.json) · [`docs/results/sprint13_inference_latency.json`](../results/sprint13_inference_latency.json) · [`docs/comparison_report_v1.md`](../comparison_report_v1.md) · [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md)

> **Honest Gate & Checkpoint Status**
> - **M1 Freeze Gate:** **Blocked** at **`92.5778%`** historical GPU / **`90.9467%`** local CPU (< **`93.0000%`**). Official **`200,000`-row EMBER2018 test split remains unopened**. `FrozenBaseline(..., require_frozen=True)` stays strictly enforced on `POST /predict` and `POST /upload` (HTTP `503`).
> - **M4 Robustness Checkpoint (`91%` Target):** **`below_target`**. Best primary 18-feature scalar-policy adaptive accuracy is **`90.625%`** (`undefended_baseline` / `detector_only`, `−0.38 pp` vs. `91%`). On diagnostic unconstrained `L∞` `BPDA-PGD-10` (`ε=0.10`, all `2,381` features), accuracies are **`68.75%`** (`full_stacked_dae`, at unacceptable **`52.17%`** benign clean FPR), **`67.19%`** (`ensemble_only`), and **`65.23%`** (`full_stacked_nodae`, recommended reference stack).
> - **Recommended production-research stack:** **`full_stacked_nodae`** (no-DAE sanitizer → standalone `detector_v1` sidecar → `hardened_v1` + 3-family majority vote → fail-closed result engine). **Defensive distillation is DROPPED** and **4-epoch DAE is DISABLED** on the default classification path.

---

## 1. Pipeline Architecture & Component Provenance

All Phase 2 components operate strictly on CPU under locked protocol [`phase2-ember2018-val256-v1`](../phase2_evaluation_protocol.md) (`n=256` operating-validation cohort, `92` benign / `164` malicious, `seed=42`, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`) and reuse `cpu_candidate_v1`'s exact `scaler.npz` and `features.json`.

**Policy fingerprints (`docs/sprint8_reviewed_scalar_policy.json`, 18 scalar features):**
- Canonical JSON (`policy_sha256`, S9/S10 & manifest): `8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77`
- Raw file bytes (`policy_file_sha256`, S11/S12): `75be2639d85a4c06a0f80fd99332414092075330432cdf7e74a959b92a38128e`

```text
Input x (2,381 float32)
  ├─► Sanitizer (no-DAE: clip [0.5,99.5] pct + iqr_clamp 3.0 + squeeze 0.05) ──► x_san
  ├─► Detector sidecar (detector_v1, 52 full-4-stage residual/bound stats)   ──► alert (Alert ≠ Malware)
  └─► 3-Family Ensemble on x_san (majority 2/3 vote; non-calibrated fraction)
        ├── hardened_mlp  (models/sprint9/hardened_v1, Madry PGD AT)
        ├── tabular_cnn   (models/sprint10/tabular_cnn, 1D-CNN)
        └── hist_gbdt     (models/sprint10/hist_gbdt, non-differentiable tree)
              └─► Result Engine (Benign / Malware / Suspicious / Unavailable, fail-closed)
```

### Component Inventory & SHA-256 Digests

| Component | Local Bundle Path (gitignored) | Training Data / Config | Key SHA-256 | Role / Status |
|---|---|---|---|---|
| `hardened_v1` | `models/sprint9/hardened_v1` | Madry PGD AT (`25,000` rows, `5` ep., `linf_box`, `eps=[0.01..0.1]`, `pgd_steps=5`, `clean_ratio=0.5`, `batch=256`, `lr=0.0003`, `wd=0.02`, `127.45s`) | weights: `350bc90de7b4704fcdd9f4e1cb89ad320bee35c65331a3b8a18a64e05278045c`; bundle: `93affe0f3814efd7b5e2f30f43911ca3a86378dde10f51b09b8e127a28d32851` | **Primary robust classifier** (in stack) |
| `tabular_cnn` | `models/sprint10/tabular_cnn` | 1D-CNN (`25,000` rows, `4` ep., `batch=256`, `lr=0.001`, `dropout=0.2`, `wd=0.01`, `seed=101`, `34.85s`) | weights: `6cef07d7b2e0307c0992b7909cd9923172954791d1b08d49e2362fe46414a5bf` | Ensemble Member 2 (differentiable) |
| `hist_gbdt` | `models/sprint10/hist_gbdt` | HistGBDT (`25,000` rows, `max_iter=150`, `max_leaf_nodes=31`, `lr=0.08`, `l2=1.0`, `seed=202`, `96.86s`) | model: `5f5dde7985b1660162feb3d0ca533d9880a6d03e4e8659426773a875b6d6ca32` | Ensemble Member 3 (non-diff.) |
| `sanitizer_v1` | `models/sprint11/sanitizer` | `clip [0.5, 99.5]` + `iqr_clamp (3.0)` + `squeeze (0.05)` + optional 4-ep. DAE (`hidden=128`, `bottleneck=64`, `noise_std=0.08`, `12,000` rows, `7.09s`) | (manifest verified via `src/defenses/integrity.py`) | **No-DAE active**; **DAE disabled** |
| `detector_v1` | `models/sprint11/detector` | Pickle-free `DetectorMLP`, `52` residual/bound stats (`sanitizer_only`), `1,800+1,800` train / `450+450` cal., `thr=0.00129623`, `target_fpr=0.05` (`cal_fpr=5.11%`, `cal_tpr=100.00%`) | (manifest verified via `src/defenses/integrity.py`) | **Sidecar alert only** (`Alert ≠ Malware`) |
| `distilled_student` | `models/sprint10/distilled_student` | Papernot distillation (`T=20 → 1`, `25,000` rows, `5` ep., `49.13s` student / `49.92s` teacher) | (archived Sprint 10 artifact) | **DROPPED** (gradient masking collapse) |
| `hardened_v1.torchscript.pt` | local export dir | `torch.jit.trace`, `max \|Δ logit\| = 0.0` (`16` samples) | `b1a716f4ad94154f187b04a9686724e4b31e976a7473d929fed5bf6606471697` (`12,176,318` B) | CPU export benchmarked |

**Ensemble diversity (`defense_sprint10_m3.json`):** `disagreement_rate = 28.91%` (`unanimous_0=64`, `split_1_of_3=41`, `split_2_of_3=33`, `unanimous_3=118`). Unconstrained `PGD-10` (`ε=0.10`) intra-ensemble transfer ASR: `hardened_mlp → hardened_mlp 22.49%`, `→ tabular_cnn 5.65%`, `→ hist_gbdt 19.11%`; `tabular_cnn → hardened_mlp 2.39%`, `→ tabular_cnn 92.09%`, `→ hist_gbdt 13.33%`; `hist_gbdt` source = `n/a_non_differentiable`.

**Individual full operating-validation (`n=22,500`) clean accuracies (S9/S10):** `cpu_candidate_v1` `90.9467%`, `hist_gbdt` `89.8133%`, `distilled_teacher` `86.4800%`, `distilled_student` `86.1067%`, `ensemble_3_hard` `85.8400%`, `ensemble_3_soft` `85.7422%`, `hardened_v1` `84.9556%`, `tabular_cnn` `70.0356%`.

---

## 2. Sprint 12 — Complete 8-Configuration Ablation (`n=256`, `defense_sprint12_comparison_v1.json`)

| # | Configuration | Clean Acc (Δ) | Benign FPR (Δ) | Adapt. Policy PGD-10 | Non-Adapt. L∞ PGD-10 | Adapt. L∞ / BPDA (Δ) | Adapt. FGSM `ε=0.10` | Adapt. CW-L2 Logit | Detector TPR / FPR | ms/sample |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `undefended_baseline` | `91.41%` (`+0.00 pp`) | `6.52%` (`+0.00 pp`) | `90.62%` | `5.47%` | `5.47%` (`+0.00 pp`) | `7.03%` | `8.98%` | — | `0.117` |
| 2 | `adv_trained_only` | `81.64%` (`−9.77 pp`) | `17.39%` (`+10.87 pp`) | `80.86%` | `72.27%` | `63.28%` (`+57.81 pp`) | `65.23%` | `73.83%` | — | `0.101` |
| 3 | `distilled_only` (**DROPPED**) | `84.38%` (`−7.03 pp`) | `13.04%` (`+6.52 pp`) | `81.64%` | `14.06%` | `4.30%` (`−1.17 pp`) | `5.08%` | `6.25%` | — | `0.104` |
| 4 | `ensemble_only` | `81.64%` (`−9.77 pp`) | `18.48%` (`+11.96 pp`) | `81.64%` | `68.75%` | `67.19%` (`+61.72 pp`) | `69.14%` | `75.78%` | — | `0.391` |
| 5 | `sanitizer_only_nodae` | `89.06%` (`−2.34 pp`) | `6.52%` (`+0.00 pp`) | `86.33%` | `8.59%` | `7.42%` BPDA (`+1.95 pp`) | `10.16%` | `10.55%` | — | `0.180` |
| 6 | `detector_only` | `91.41%` (`+0.00 pp`) | `6.52%` (`+0.00 pp`) | `90.62%` | `5.47%` | `5.47%` (`+0.00 pp`) | `7.03%` | `8.98%` | `100.00%` / `1.56%` | `0.707` |
| 7 | **`full_stacked_nodae` (REC.)** | **`80.86%`** (`−10.55 pp`) | **`17.39%`** (`+10.87 pp`) | **`80.47%`** | `69.53%` | **`65.23%` BPDA** (`+59.77 pp`) | **`68.75%`** | **`75.00%`** | **`100.00%` / `1.56%`** | **`1.038`** |
| 8 | `full_stacked_dae` (**OFF**) | `73.83%` (`−17.58 pp`) | `52.17%` (`+45.65 pp`) | `73.83%` | `69.53%` | `68.75%` BPDA (`+63.28 pp`) | `68.75%` | `71.88%` | `100.00%` / `1.56%` | `1.105` |

*Verdict separation:* Under dense `PGD-10`/`BPDA`, `detector_only`, `full_stacked_nodae`, and `full_stacked_dae` leave **0** adversarial samples silently labeled `Benign`; benign-classified rows triggering a detector alert surface `final_label="Suspicious"` without mutating `classifier_verdict` to `Malware`.

---

## 3. Standalone Detector & Rejected Defenses

### 3.1 `detector_v1` Detection Matrix (`clean FPR = 1.56%` across all runs)

| Attack | Source | ROC-AUC | TPR | Interpretation |
|---|---|---:|---:|---|
| Seen `FGSM`/`PGD-10` (`ε=0.05, 0.10`) | S11 | `1.0000` | `100.00%` | Strong on dense `L∞` shifts |
| Unseen `tabular_cnn` transfer `FGSM`/`PGD-10` (`ε=0.10`) | S11 | `1.0000` | `100.00%` | Transfers across architecture |
| Adaptive `BPDA-PGD-10` (no-DAE / +DAE, `hardened_v1`) | S12 | `1.0000` | `100.00%` | Still visible to full residual stats |
| Unseen `CW-L2` logit-margin (`baseline` / `hardened_v1`) | S11 / S12 | `0.9550` / `0.9076` | `91.41%` / `82.03%` | Strong generalization to L2 family |
| **Sparse 18-feat policy `FGSM` / `PGD-10` / `CW-L2`** | S11 / S12 | **`0.5112` / `0.5153` / `0.4998`** (`0.5058` S12) | **`1.95%` / `1.56%` / `1.56%`** (`2.34%` S12) | **BLIND SPOT (near chance)** |

### 3.2 Why Defensive Distillation Is DROPPED

- Median clean input-gradient L2 norm `||∇x||₂` shrinks **`11.4×`** at `T=1`: `cpu_candidate_v1` `0.060839` → `distilled_student` **`0.005324`** (`0.0%` `<1e-6`, so sign-based PGD still finds attack direction).
- At `T=20`, teacher soft targets compress around `0.5` (`mean=0.5002`, `std=0.0704`).
- Under fresh adaptive attacks, `distilled_student` performs **worse** than `undefended_baseline`: `4.30%` `PGD-10` (vs. `5.47%`), `5.08%` `FGSM` (vs. `7.03%`), `6.25%` Sprint 12 CW-L2 probe (and `40.62%` / `51.85%` ASR in S10 soft logit-margin probe vs. `63.67%` baseline).

### 3.3 Why 4-Epoch DAE Is DISABLED by Default

- The 4-epoch bottleneck DAE introduces massive clean reconstruction drift (`l2_shift_mean = 35.35`, `linf_shift_mean = 13.10` vs. no-DAE `l2_shift_mean = 14.47`, `linf_shift_mean = 9.56`).
- Clean benign FPR explodes from `6.52%` (`cpu_candidate_v1`) → **`33.70%`** (`+DAE`), `17.39%` (`hardened_v1`) → **`39.13%`** (`+DAE`), and **`52.17%`** in `full_stacked_dae` (`+34.78 pp` worse than `full_stacked_nodae` for only `+3.52 pp` BPDA gain).

---

## 4. TorchScript Export Latency (`hardened_v1`, `sprint13_inference_latency.json`)

Measured on `Linux-7.0.0-48-generic-x86_64-with-glibc2.43`, Python `3.11.16`, PyTorch `2.14.1+cpu` (`6` threads), `warmup=10`, `iterations=50`, forward pass only (`max |Δ logit| = 0.0`, `16` samples; `onnx`: `skipped_missing_dependency`):

| Runtime | Batch `1` p50 / p95 (ms) | Batch `8` p50 (ms) | Batch `32` p50 (ms) | Batch `32` Throughput (rows/s) |
|---|---:|---:|---:|---:|
| Eager PyTorch | `1.1117` / `1.1889` | `1.6680` | `2.0960` | `15281.87` |
| TorchScript (`trace`) | **`0.9755` / `0.9831`** | `1.7074` | `1.9733` | **`15996.53`** |

Full `full_stacked_nodae` end-to-end Python pipeline latency on the 256-row cohort (S12): **`1.038 ms/sample`** CPU.

---

## 5. Adaptive Evaluation Limits, Intended Use & Prohibited Use

- **Intended use:** Research reference for multi-layer static PE defense trade-offs, fail-closed `Benign/Malware/Suspicious/Unavailable` pipeline contracts, and read-only dashboard demonstrations.
- **Prohibited use:** Operational endpoint protection, live malware triage, claiming `91%` robustness or PE-verified evasion resistance, or treating `detector_alert=true` as proof of malware.
- **Critical adaptive/evaluation limits:**
  1. **Detector-evading joint attacks (`L_clf - λ·score_det`) were NOT evaluated** — `100%` dense detection reflects classifier-only BPDA.
  2. **Sparse 18-feature policy attacks evade `detector_v1`** (AUC `0.50–0.52`).
  3. **Non-differentiable `hist_gbdt`:** Adaptive white-box attacks against ensembles differentiate through `hardened_v1` + BPDA plus `tabular_cnn` transfer; query-only black-box attacks (`HSJ`, `ZOO`) were not run.
  4. **Ensemble vote fraction is not a calibrated probability.**
  5. **Feature-space only:** Coupled structural consistency, PE realizability, and runtime preservation are `not_established`.
  6. **Single domain:** No CIC-IDS-2017 / PCAP defense exists.

# Sprint 11 Report — Input Sanitizer & Standalone Adversarial Detector

> **Evidence stage:** `candidate_exploratory` (`baseline_frozen: false`).
> **M1 status:** Blocked at **92.5778%** GPU / **90.9467%** CPU operating-validation accuracy (< **93%** freeze gate). The official test set remains unopened. `FrozenBaseline(..., require_frozen=True)` stays strictly enforced on `POST /predict` and `POST /upload`.
> **Advisory:** **An adversarial alert does not prove malware.** An alert indicates unusual residual or boundary-violation structure relative to clean training data.

## Overview

Sprint 11 implements two modular, pickle-free runtime defense components under `src/defenses/`, evaluates them on the locked Phase 2 EMBER2018 cohort (`phase2-ember2018-val256-v1`, `n=256`, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`, policy `docs/sprint8_reviewed_scalar_policy.json`), and exposes a token-protected standalone `POST /detect` endpoint without bypassing the M1 freeze gate.

- **Measured report:** [`docs/results/defense_sprint11_sanitizer_detector.json`](results/defense_sprint11_sanitizer_detector.json)
- **Measured figures:** [`sprint11_sanitizer_clean_accuracy.png`](figures/sprint11_sanitizer_clean_accuracy.png) · [`sprint11_bpda_robustness.png`](figures/sprint11_bpda_robustness.png)
- **Reproduce (CPU, ~51s):** `.venv/bin/python -m scripts.run_sprint11_defenses`

Local ignored bundles are saved strictly under `models/sprint11/{sanitizer,detector}/` (JSON manifests with SHA-256 hashes, NPZ arrays loaded with `allow_pickle=False`, and `weights_only=True` PyTorch `.pt` state dicts).

## 1. Input Sanitizer (`src/defenses/sanitizer.py`)

Fitted strictly on **12,000** clean stratified EMBER2018 `train` rows (`assert_no_cohort_leakage` verified; locked `val` cohort never touched) in **7.09s**:

1. **`clip`:** per-feature `[0.5%, 99.5%]` percentile bounds.
2. **`iqr_clamp`:** per-feature IQR fence (`factor=3.0`, falling back to z-score/clip bounds for zero-IQR features).
3. **`squeeze`:** uniform step quantization (`step=0.05` on standardized features).
4. **`dae` (optional):** lightweight PyTorch `DenoisingAutoencoder` (`2381 -> 128 -> 64 -> 128 -> 2381`, Gaussian noise `std=0.08`, 4 epochs).

### Clean operating-validation impact (`n=256`)

| Pipeline | Clean accuracy | F1 | Benign FPR | Confusion `[[TN, FP], [FN, TP]]` |
|---|---:|---:|---:|---|
| `cpu_candidate_v1` (raw) | **91.41%** | 0.9308 | **6.52%** | `[[86, 6], [16, 148]]` |
| `cpu_candidate_v1` + no-DAE (`clip+iqr+squeeze`) | 89.06% | 0.9103 | **6.52%** | `[[86, 6], [22, 142]]` |
| `cpu_candidate_v1` + full (`+DAE`) | 73.44% | 0.7888 | 33.70% | `[[61, 31], [37, 127]]` |
| `hardened_v1` (raw, S9) | 81.64% | 0.8498 | 17.39% | `[[76, 16], [31, 133]]` |
| `hardened_v1` + no-DAE (`clip+iqr+squeeze`) | 78.52% | 0.8232 | 20.65% | `[[73, 19], [36, 128]]` |
| `hardened_v1` + full (`+DAE`) | 72.27% | 0.7842 | 39.13% | `[[56, 36], [35, 129]]` |

### Clean input shift summary (`n=256`)

| Configuration | Changed features (mean / max) | L2 shift (mean / p95 / max) | L∞ shift (mean / max) |
|---|---:|---:|---:|
| No-DAE (`clip+iqr+squeeze`) | 2341.0 / 2341 | 14.47 / 45.66 / 221.34 | 9.56 / 164.30 |
| Full (`+DAE`) | 2381.0 / 2381 | 35.35 / 70.12 / 229.05 | 13.10 / 164.41 |

**Key finding:** The non-DAE sanitizer (`clip+iqr_clamp+squeeze`) preserves benign FPR (**6.52%**) and retains **89.06%** clean accuracy (-2.34 pp vs raw baseline). By contrast, the 4-epoch bottleneck DAE introduces severe global reconstruction drift (`L2 mean = 35.35`), degrading clean accuracy by **-17.97 pp** and raising benign FPR to **33.70%** on `cpu_candidate_v1` (**39.13%** on `hardened_v1`).

![Clean accuracy with input sanitization](figures/sprint11_sanitizer_clean_accuracy.png)

## 2. Standalone Adversarial Detector (`src/defenses/detector.py`)

The primary deployed detector (`detector_v1`, `sanitizer_only` mode, **52** residual/bound-violation/stage-delta features) is a tiny PyTorch `DetectorMLP` (`64 -> 32 -> 1`, `LayerNorm + ReLU + Dropout`) with **zero** dependency on classifier weights so `POST /detect` operates independently of the M1 freeze gate.

- **Training split:** 1,800 clean + 1,800 `linf_box` FGSM/PGD-5 (`ε ∈ {0.01, 0.05, 0.10}`) rows from `train` (**3.90s** fit).
- **Threshold calibration:** separate 450-row clean + 450-row adversarial `train`-derived slice targeting `FPR = 5%` (`threshold = 0.0013`, `calibration_fpr = 5.11%`, `calibration_tpr = 100.0%`). Because clean residual scores cluster near 0 on dense `linf_box` training pairs, the calibrated threshold sits low at `0.0013` and yields **1.56%** FPR on the locked 256-row operating-validation cohort.

### Seen vs unseen vs policy-constrained detection (`n=256`, clean FPR = 1.56%)

| Attack | Category | Full (+DAE) AUC / TPR | No-DAE AUC / TPR | +Classifier ablation AUC / TPR |
|---|---|---:|---:|---:|
| `linf_fgsm_eps0p05` | Seen L∞ | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `linf_fgsm_eps0p10` | Seen L∞ | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `linf_pgd10_eps0p05` | Seen L∞ | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `linf_pgd10_eps0p10` | Seen L∞ | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `policy_fgsm_eps0p1` | 18-feat policy | **0.5112 / 1.95%** | 0.5118 / 2.34% | 0.5110 / 4.69% |
| `policy_pgd_eps0p1_i10` | 18-feat policy | **0.5153 / 1.56%** | 0.5109 / 2.34% | 0.5089 / 4.30% |
| `policy_cw_l2_i20_bs3` | 18-feat policy | **0.4998 / 1.56%** | 0.4993 / 2.34% | 0.4991 / 3.91% |
| `unseen_cw_l2_logit_margin` | Unseen CW-L2 | **0.9550 / 91.41%** | **0.9571 / 91.41%** | 0.9457 / 91.41% |
| `unseen_cnn_transfer_fgsm_eps0p10` | Unseen transfer | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `unseen_cnn_transfer_pgd10_eps0p10` | Unseen transfer | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `adaptive_bpda_pgd10_base_nodae` | Adaptive BPDA | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `adaptive_bpda_pgd10_base_full` | Adaptive BPDA | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |
| `adaptive_bpda_pgd10_hardened_full` | Adaptive BPDA | **1.0000 / 100.00%** | 1.0000 / 100.00% | 1.0000 / 100.00% |

**Honest limitation — sparse 18-feature blind spot:** While global residual statistics catch dense `linf_box`, unseen logit-margin CW-L2 (**AUC 0.9550, TPR 91.41%**), unseen `tabular_cnn` transfers (**AUC 1.0000**), and BPDA adaptive attacks (**AUC 1.0000**), they are **nearly blind** to sparse 18-feature scalar-policy perturbations (`AUC 0.50–0.52`, `TPR 1.56%–1.95%`). Even adding classifier-side squeezing (`|p_raw - p_san|`) only lifts TPR to `3.91%–4.69%` because those 18-feature perturbations induce `≤ 0.48%` baseline flips in the first place. Detecting sparse modifiable-feature attacks requires policy-focused feature monitoring (deferred to Sprint 12).

**No-DAE ablation takeaway:** Removing the DAE yields identical **1.0000** AUC/TPR on all dense seen, CNN-transfer, and BPDA attacks, and slightly higher AUC on unseen CW-L2 (**0.9571** vs **0.9550**) without the clean-accuracy penalty.

## 3. Sanitizer-Aware Adaptive Attack (BPDA-PGD-10, `ε=0.10`)

Evaluates straight-through Backward Pass Differentiable Approximation (forward evaluates exact `S(x)`, backward uses `∂S/∂x ≈ I`):

| Pipeline | Raw PGD-10 acc (no san.) | Non-adaptive sanitized acc | Adaptive BPDA-PGD-10 acc | Adaptive ASR | Detector AUC / TPR |
|---|---:|---:|---:|---:|---:|
| `cpu_candidate_v1` + no-DAE | 5.47% | 8.59% | **7.42%** | 91.67% | 1.0000 / 100.00% |
| `cpu_candidate_v1` + full (`+DAE`) | 5.47% | 51.17% | **50.00%** | 31.91% | 1.0000 / 100.00% |
| `hardened_v1` + full (`+DAE`) | 63.28% | 69.92% | **69.14%** | **4.32%** | 1.0000 / 100.00% |

**Interpretation:**
- Light input sanitization (`clip+iqr_clamp+squeeze`) does **not** defend an unhardened MLP against adaptive BPDA PGD-10 (**7.42%** robust accuracy vs **5.47%** raw).
- The heavy bottleneck DAE lifts BPDA-PGD-10 accuracy to **50.00%** (`cpu_candidate_v1`) and **69.14%** (`hardened_v1`), **but** only by imposing severe clean-accuracy and FPR degradation (**73.44%/33.70%** and **72.27%/39.13%**).
- Because BPDA optimizes across all 2,381 features, the standalone detector flags **100.00%** of adaptive BPDA inputs at `1.56%` clean FPR — however, a detector-aware adaptive adversary optimizing specifically to minimize sanitizer residual remains out of scope for Sprint 11.

![Robust accuracy under sanitizer-aware BPDA](figures/sprint11_bpda_robustness.png)

## 4. API & Audit History Integration

- **`POST /detect`** (`api/prediction.py`, `api/main.py`): token-protected (`PREDICTION_API_TOKEN`), shares exact bearer auth (`503`/`401`/`429`), `Content-Type: application/json` (`415`), streaming 2 MiB / 15 s body limits (`413`/`408`), strict Pydantic schema (`422`), and generic error responses with zero filesystem path leakage.
- **Fail-closed semantics:** when `models/sprint11/` is absent or fails SHA-256 verification, `POST /detect` returns HTTP 200 with `detector_status: "unavailable"`, `detector_score: null`, `detector_threshold: null`, `detector_alert: null`, empty `detections`, and `advisory: "An adversarial alert does not prove malware."` — **never** `"clean"` or `false`.
- **Backward-compatible history (`src/evaluation/prediction_history.py`):** `PredictionHistory.append()` accepts optional keyword-only `detector_status`, `detector_version`, `detector_score`, `detector_threshold`, `detector_flag`, and `sanitizer_version` while preserving the default `detector_status: None`, POSIX `0o600` file permissions, and exact `/history` and `/report` CSV compatibility tested by `tests/test_sprint4.py`.
- **Dashboard (`dashboard/web/defenses.html`, `defenses.js`, `defenses.css`, `locale.js`):** displays sanitizer shift metrics, seen vs unseen detector tables (with no-DAE and classifier-assisted ablations), BPDA adaptive findings, and an explicit **Alert ≠ Malware** badge under the strict `self`-only CSP.

## 5. Runtime Breakdown

| Stage | CPU time (s) |
|---|---:|
| Sanitizer fit (12,000 rows, 4 DAE epochs) | 7.09 |
| Detector train/cal adversarial generation | 1.81 |
| Standalone detector fit | 3.90 |
| Unseen CW-L2 logit-margin probe (`steps=40`) | 5.02 |
| Adaptive BPDA-PGD-10 (`3` pipelines) | 2.79 |
| **Total end-to-end pipeline** | **50.89** |

## 6. Reproducible Limitations & Next Steps (Sprint 12)

1. Candidate/exploratory evidence only; M1 remains blocked below 93% accuracy.
2. Global residual detector cannot detect sparse 18-feature scalar-policy attacks (`AUC ≈ 0.50–0.52`).
3. A 4-epoch bottleneck DAE causes unacceptable clean FPR degradation (`33.70%` / `39.13%`); Sprint 12 ablation should compare `no-DAE` vs stronger/residual DAE and evaluate stacked `sanitizer + detector + hardened_v1 / ensemble_3` trade-offs.
4. No detector-evading (white-box-against-detector) adaptive attack was tested yet; Sprint 12 should explicitly note or probe that threat vector.

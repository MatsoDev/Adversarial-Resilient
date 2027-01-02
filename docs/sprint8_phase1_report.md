# Phase 1 Report — EMBER2018 Static Malware Detection & Attacks

> **Two-domain Colab Pro GPU reset (Branch `feat/colab-two-domain-reset`).** Re-evaluates M1, `TabularCNN` surrogate convergence, white-box attacks (`FGSM`, `PGD`, `CW-L2`), CleverHans cross-check, surrogate transfer, and `adversarial_ember_v1` at GPU scale while retaining the earlier CPU baseline/reference artifacts (`sprint4_*`, `attack_reference.json`, `transfer_reference.json`) for auditability.
>
> **Environment:** Google Colab Pro Tesla T4 (`CUDA 13.0`, Python `3.13.18`, PyTorch `2.14.1+cu130`, `numpy 2.4.6`, `lightgbm 4.6.0`), recorded in [`results/phase1_ember_gpu/colab_env_smoke.json`](results/phase1_ember_gpu/colab_env_smoke.json) and [`results/phase1_ember_gpu/colab_env_cleverhans.json`](results/phase1_ember_gpu/colab_env_cleverhans.json).

---

## 1. M1 Baseline Model Pool & Single-Shot Official Test Gate

All model selection, tuning, calibration, and operating thresholds were locked strictly on the `90,000`-row temporal validation split (`50/25/25` partition; `22,500`-row operating validation) **before** evaluating the official `200,000`-row test split **once** on the winning `LightGBM` model only.

| Model | Role / Split | Accuracy | F1 | ROC-AUC | FPR | Gate status |
|---|---|---:|---:|---:|---:|---|
| `TabularCNN` (`best_ep=15/23`) | Transfer surrogate (`op-val`) | 86.7733% | 0.8960 | 0.93085 | 17.20% | `transfer_source` |
| `TabularMLP` reg. (`best_ep=1`) | Neural sweep (`op-val`) | 90.0533% | 0.9193 | 0.96640 | 7.23% | `blocked_validation_accuracy` |
| `TabularMLP` best (`best_ep=1`) | Neural sweep (`op-val`) | 91.2178% | 0.9291 | 0.97105 | 6.50% | `blocked_validation_accuracy` |
| `HistGBDT` | GBDT pool (`op-val`) | 93.5200% | 0.9479 | 0.98289 | 3.97% | `>= 93%` val (runner-up) |
| **`LightGBM`** | GBDT pool (`op-val`) | **94.6711%** | **0.9573** | **0.98917** | **2.95%** | **Winner (`>= 93%` val)** |
| **`LightGBM`** | **Official `200,000`-row test (single shot)** | **96.8565%** | **0.9685** | **0.99355** | **3.00%** | **`passed_test_gate`** |

- **`LightGBM` test confusion matrix:** `[[96999, 3001], [3286, 96714]]`, CPU inference `0.0728 ms/row` ([`ember_m1_gbdt_test_once.json`](results/phase1_ember_gpu/ember_m1_gbdt_test_once.json)).
- **Why FastAPI `/predict` and `/upload` remain HTTP `503`:** `src/models/frozen.py` enforces `FrozenBaseline(..., require_frozen=True)` for differentiable PyTorch `baseline_v1` bundles. Because the PyTorch MLP stayed below `93%` (`91.2178%`, overfitting after epoch 1 under EMBER's temporal/base-rate shift), we honestly keep PyTorch `baseline_v1` unfrozen rather than forcing a freeze or weakening the gate.
- **Earlier CPU/local references preserved:** `sprint4_m1_attempt.json` (`90.9467%` CPU) and `sprint4_extended_10epochs.json` (`92.18%` extended) remain intact in `docs/results/`.

![EMBER2018 M1 model comparison](figures/phase1_ember_models.png)

---

## 2. Pilot Timing Check (`n=256`, ART + CleverHans 4.0.0)

Source: [`results/phase1_ember_gpu/ember_attacks_pilot256_seed42.json`](results/phase1_ember_gpu/ember_attacks_pilot256_seed42.json) (`196.7s`, `0.768s/sample`).

- All **13/13** configurations completed the isolated **`CleverHans 4.0.0`** cross-check cleanly.
- Under the 18-feature scalar policy ([`sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json), `problem_space_validated: false`), **`CW-L2` dropped from `20.70%` unconstrained success rate to `0.00%` constrained ASR**; `FGSM ε=0.20` recorded `0.43%` ASR.

---

## 3. Multi-Seed Attacks & Converged `TabularCNN` Transfer (`n=1,000 × 3` seeds)

Sources: [`ember_attacks_n1000_seed42.json`](results/phase1_ember_gpu/ember_attacks_n1000_seed42.json), [`ember_attacks_n1000_seed1337.json`](results/phase1_ember_gpu/ember_attacks_n1000_seed1337.json), [`ember_attacks_n1000_seed2026.json`](results/phase1_ember_gpu/ember_attacks_n1000_seed2026.json), and [`ember_surrogate_cnn_gpu_v1.json`](results/phase1_ember_gpu/ember_surrogate_cnn_gpu_v1.json) (`86.7733%` op-val, `+13.15 pp` over the retired 1-epoch `73.62%` CPU surrogate).

| Attack | ε / iterations | White-box MLP ASR (mean, seeds) | `CNN → MLP` transfer ASR (mean, seeds) |
|---|---|---:|---:|
| `FGSM` | `0.05` | 0.04% `[0.00, 0.11, 0.00]` | 0.00% `[0.00, 0.00, 0.00]` |
| `FGSM` | `0.10` | 0.15% `[0.22, 0.11, 0.11]` | 0.00% `[0.00, 0.00, 0.00]` |
| `FGSM` | `0.20` | 0.33% `[0.33, 0.44, 0.22]` | 0.04% `[0.00, 0.00, 0.11]` |
| `PGD-10` | `0.10` | 0.11% `[0.11, 0.11, 0.11]` | 0.00% `[0.00, 0.00, 0.00]` |
| `PGD-10` | `0.20` | 0.22% `[0.11, 0.44, 0.11]` | 0.04% `[0.00, 0.00, 0.11]` |
| `PGD-20` | `0.20` | 0.29% `[0.22, 0.44, 0.22]` | 0.07% `[0.00, 0.11, 0.11]` |
| `CW-L2` | `100` iter (policy) | 0.00% `[0.00, 0.00, 0.00]` | 0.00% `[0.00, 0.00, 0.00]` |

Conditional transfer (`source flips ∧ both clean-correct`) remained **`0/7`, `0/4`, `0/2`** across the three seeds: even with a properly converged `TabularCNN` surrogate (`86.77%`), sparse 18-feature scalar-policy perturbations show near-zero cross-architecture transfer to the MLP.

![EMBER2018 18-feature scalar-policy ASR across 3 seeds](figures/phase1_ember_attacks_n1000.png)

---

## 4. Regenerated `adversarial_ember_v1` Dataset Manifest (`n=1,000`)

Manifest: [`data/manifests/adversarial_ember_v1_gpu.json`](data/manifests/adversarial_ember_v1_gpu.json) (clean accuracy `91.10%`, `manifest_id: fa587f83644584b5...`, `evidence_stage: candidate_exploratory`, `problem_space_validated: false`). Full `.npz` feature arrays remain in Google Drive; only the compact SHA-256 manifest is committed.

| Config ID | Attacked acc | Conditional ASR | Mean `L0` | Mean `L2` | Mean `L∞` |
|---|---:|---:|---:|---:|---:|
| `fgsm_eps0p01` | 91.10% | 0.00% | 4.06 | 0.0198 | 0.0100 |
| `fgsm_eps0p05` | 91.10% | 0.00% | 4.37 | 0.0946 | 0.0500 |
| `fgsm_eps0p1` | 90.90% | 0.22% | 4.49 | 0.1797 | 0.1000 |
| `pgd_eps0p01_i10` | 91.10% | 0.00% | 4.06 | 0.0198 | 0.0100 |
| `pgd_eps0p05_i10` | 91.10% | 0.00% | 4.49 | 0.0953 | 0.0500 |
| `pgd_eps0p1_i10` | 91.00% | 0.11% | 4.59 | 0.1827 | 0.1000 |
| `cw_l2_i20_bs3` | 91.10% | 0.00% | 0.76 | 0.0070 | 0.0049 |

*Limitation:* Numeric feature-space perturbations under the 18-feature scalar policy do **not** validate executable PE validity or preserved malware behavior.

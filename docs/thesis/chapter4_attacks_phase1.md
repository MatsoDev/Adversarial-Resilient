# Chapter 4 — Phase 1 Baselines, Attacks, Transfer & Dataset

**Owner:** AI (AI Engineer) · **Milestone:** M6 Draft (`candidate_exploratory`)

---

## 4.1 Tooling Verification: MNIST Quickstart (Sprint 1)

Before handling EMBER2018, Sprint 1 verified the CPU PyTorch + IBM ART (`1.18.1`) stack via `scripts/art_quickstart.py --fast --seed 42` on MNIST (`5,000`-row train subset, `2` epochs, `SmallCNN`; [`docs/results/art_quickstart_results.json`](../results/art_quickstart_results.json)):

- **Clean test accuracy (`10k`):** **`92.0%`** (`0.92`; subset clean: `0.909` for FGSM/PGD `n=1,000`, `0.95` for CW-L2 `n=20`).
- **FGSM (`ε=0.3`, `n=1,000`):** adv. acc **`0.066`**, overall error rate **`0.934`**, mean `L2 = 6.446`, mean `L∞ = 0.300`.
- **PGD (`ε=0.3`, `eps_step=0.1`, `max_iter=10`, `n=1,000`):** adv. acc **`0.045`**, overall error rate **`0.955`**, mean `L2 = 5.790`, mean `L∞ = 0.300`.
- **CW-L2 (`max_iter=10`, `confidence=0.0`, `n=20`):** adv. acc **`0.25`**, overall error rate **`0.75`**, mean `L2 = 1.785`, mean `L∞ = 0.505`.
- *Clarification:* The Sprint 1 JSON preserves its historical overall adversarial error rate (`1 - adv_accuracy`) under the `attack_success_rate` key; all subsequent EMBER experiments use paired clean-correct conditional ASR.

![ART MNIST accuracy vs epsilon](../figures/art_accuracy_vs_eps.png)

## 4.2 Classical & Neural EMBER Baselines (Sprint 3)

Sprint 3 trained four baseline families on an identical `10,000`-row stratified EMBER2018 `train` subset (raw train-only scaler, `seed=42`) evaluated across all `90,000` validation rows (batch `20261105T231122Z-c6c9c704`, official test unopened; [`baseline_reference.json`](../results/baseline_reference.json)):

| Model | Validation Acc | Precision | Recall | F1 | ROC-AUC | FPR |
|---|---:|---:|---:|---:|---:|---:|
| Logistic Regression | `83.26%` | `89.79%` | `83.34%` | `0.8644` | `0.8695` | `16.87%` |
| **Random Forest** | **`84.74%`** | `91.56%` | `83.90%` | `0.8757` | **`0.9418`** | **`13.76%`** |
| Linear SVM (`LinearSVC`) | `83.29%` | `89.56%` | `83.66%` | `0.8651` | `0.8598` | `17.37%` |
| PyTorch MLP (10 epochs) | `81.56%` | `90.13%` | `79.96%` | `0.8474` | `0.9070` | `15.58%` |

These 10k-row numbers fell below the deployment-quality target (`LinearSVC` logged a convergence warning and raw-scaled MLP BCE spiked to `369.31`), directly motivating Sprint 4's full-data training and `signed-log1p-standardize-v1` scaling.

## 4.3 Full-Data Tuning & M1 Freeze Gate Status (Sprint 4 & Follow-Ups)

Every Sprint 4+ full-data baseline search used all **`510,000`** EMBER2018 training rows and disjoint validation partitions (`45,000` selection / `22,500` calibration / `22,500` operating-val). Models were selected deterministically by **minimum selection NLL** (first trial wins ties), temperature-calibrated on the `22,500` calibration partition, and gated against **`≥ 93.0000%`** operating-validation accuracy before opening the `200,000`-row official test split ([`baseline_candidate.md`](../model_cards/baseline_candidate.md), [`sprint4_m1_attempt.json`](../results/sprint4_m1_attempt.json)):

| Run / Environment | Selection Winner | Temp. `T` | Op-Val Acc (`n=22,500`) | ROC-AUC | F1 | Gate (`≥93%`) |
|---|---|---:|---:|---:|---:|---|
| CPU 6-config × 3 epochs (`sprint4_search_3epochs.json`) | MLP `256/128`, `lr=0.0003`, ep. 3 | `1.78625` | `92.1778%` | `0.968780` | `0.936850` | **Blocked** |
| CPU 10-epoch extension (`sprint4_extended_10epochs.json`) | Retained ep. 3 (later NLL rose) | — | `92.1778%` | — | — | **Blocked** |
| GPU 4-config regularized × 10 ep (`sprint4_regularized_gpu10.json`, GTX 1660 SUPER) | AdamW MLP `128/64`, ep. 3 | — | `91.4311%` | `0.967061` | — | **Blocked** |
| **GPU owner follow-up** (`owner-baseline-run-01`, CUDA torch 2.5.1) | MLP trial 2, ep. 4 | — | **`92.5778%`** | `0.97093` | `0.94068` | **Blocked (−0.4222 pp)** |
| **Local CPU Attempt 1** (`cpu_candidate_v1`, `sprint4_m1_attempt.json`) | MLP `1024/512/128`, `lr=0.0003`, `wd=0.02`, `do=0.30`, ep. 1 | `1.36547` | **`90.9467%`** | **`0.97102`** | `0.92657` | **Blocked (−2.0533 pp)** |

### Key `cpu_candidate_v1` Operating-Validation Details (`n = 22,500`)
- **Default threshold (`0.5`):** accuracy **`90.9467%`**, precision **`96.3849%`**, recall **`89.2059%`**, FPR **`5.9550%`**, FNR **`10.7941%`**, confusion matrix `[[7612, 482], [1555, 12851]]`.
- **95%-TPR threshold (`0.172113`):** accuracy **`89.9244%`**, recall **`95.0021%`**, FPR **`19.1129%`**, confusion matrix `[[6547, 1547], [720, 13686]]`.
- **Calibration effect:** NLL `0.25311 → 0.23972`; Brier `0.07115 → 0.07032`.
- **Note on Trial 3:** In `sprint4_m1_attempt.json`, Trial 3 (`MLP 512/256/128`, `lr=0.0008`, ep. 4) reached **`92.7067%`** selection accuracy (`0.97290` ROC-AUC), yet lost to Trial 1 under the predeclared minimum-selection-NLL rule (`0.26240` vs. `0.25878`). We did not override the selection rule post hoc.
- **Official 200,000-row EMBER2018 test split:** **UNOPENED** (`test_evaluated: false`, `test_metrics: null`). `FrozenBaseline(..., require_frozen=True)` blocks every candidate bundle with HTTP `503` on `/predict` and `/upload`.

> **Two-Domain GPU Reset Update (`feat/colab-two-domain-reset`):** Subsequent Colab Pro Tesla T4 runs ([`sprint8_phase1_report.md`](../sprint8_phase1_report.md), `docs/results/phase1_ember_gpu/`) evaluated `LightGBM` (**`94.6711%` op-val → `96.8565%` single-shot official `200,000`-row test**, `passed_test_gate`) and `HistGBDT` (`93.5200%` op-val) alongside PyTorch neural sweeps (`91.2178%` / `90.0533%` `< 93%`, keeping HTTP `503`), trained a converged **`TabularCNN` surrogate (`86.7733%` op-val, `+13.15 pp` over 1-epoch `73.62%`)**, verified `13/13` `CleverHans 4.0.0` cross-checks (`n=256` pilot), ran `n=1,000 × 3`-seed attacks (`0.04%–0.33%` WB ASR; `0.00%–0.07%` transfer ASR), and regenerated `adversarial_ember_v1` (`n=1,000`, [`adversarial_ember_v1_gpu.json`](../data/manifests/adversarial_ember_v1_gpu.json)). The historical CPU baseline/attack sections below remain intact for auditability.
>
> **Historical CPU M1 Gate Verdict:** Earlier PyTorch-only runs stayed **`blocked_validation_accuracy`** (**`92.5778%`** unarchived owner-host GPU / **`90.9467%`** local CPU < **`93.0000%`**).

## 4.4 Sprint 5 Exploratory White-Box Attacks & CleverHans Cross-Check

Using the owner-authorized single-feature sensitivity probe (`general.size`, index `616`, max `+64 KiB`, all other `2,380` features frozen; [`sprint5_size_probe_policy.json`](../sprint5_size_probe_policy.json)), Sprint 5 evaluated **21 ART configurations** against the unfrozen `sprint4_candidate` (`92.1778%` full op-val) on a deterministic **128-row** operating-validation cohort (`seed=42`, `indices_sha256: c252bc576c9bad2be032ec5ade689b6ec3cb834169467762d359bfa7a15cf081`; [`docs/results/attack_reference.json`](../results/attack_reference.json)):

| Attack Family | Configurations | Correct / 128 | Accuracy | Conditional ASR (`/122`) | CleverHans Cross-Check |
|---|---:|---:|---:|---:|---|
| Clean cohort | — | `122` | `95.3125%` | — | — |
| FGSM `ε = 0` control | `1` | `122` | `95.3125%` | `0 / 122` (`0.00%`) | `100%` agreement |
| FGSM `ε ∈ {0.05, 0.1, 0.2}` | `3` | `121` each | `94.53125%` | `1 / 122` (`0.819672%`) | `100%` agreement |
| PGD `ε = 0` controls | `4` | `122` each | `95.3125%` | `0 / 122` (`0.00%`) | `100%` agreement |
| PGD positive `ε`, step `0.01/0.025`, iter `10/20` | `12` | `121` each | `94.53125%` | `1 / 122` (`0.819672%`) | `100%` agreement |
| Post-projected CW-L2 (`100` iter, `5` search steps) | `1` | `122` | `95.3125%` | `0 / 122` (`0.00%`) | `100%` agreement |

All **21 independent CleverHans cross-checks** achieved **100% prediction agreement** with ART on this cohort. In the recorded `FGSM ε=0.05` example ([`sprint8_phase1_report.md`](../sprint8_phase1_report.md)):
- **Validation row `50020`** (`true_label = 1` malicious): clean score `0.502112` (predicted malicious) → perturbed `general.size` `408,265 → 450,606` (`+0.0500` standardized) → attacked score `0.499643` (flipped to benign — **boundary-straddling single flip**).
- **Validation row `1614`** (`true_label = 0` benign): clean score `0.002109` → perturbed `288,312 → 318,213` → attacked score `0.002121` (stayed benign).
- **Before/after confusion matrices (`n=128`):** Clean `[[46, 0], [6, 76]]` → Attacked `[[46, 0], [7, 75]]`.

*Scope caveat:* A `0.78 pp` drop on a single scalar coordinate does **not** prove general robustness; it reflects how tightly freezing `2,380` features constrains a boundary-flip search. Note also that Sprint 7's recovered cohort summary preserves `L0` distributions; positive `L2`/`L∞` per-row distributions for the 128-row Sprint 5 run are unavailable in the saved Sprint 5/7 artifacts.

## 4.5 Black-Box Surrogate Transfer Evaluation (Sprint 8 P1-03)

To measure `AML.T0043.002` with zero target queries during crafting, we trained a 1-epoch `TabularCNN` surrogate (`cpu_surrogate_v1`, identical `seed`, partitions, and scaler; **`73.6178%`** full op-val accuracy, **`89/128 = 69.53%`** clean on cohort) and replayed attacks crafted under the **reviewed 18-feature scalar policy** against `cpu_candidate_v1` (`TabularMLP`, **`90.9467%`** op-val, **`119/128 = 92.97%`** clean on cohort; [`docs/results/transfer_reference.json`](../results/transfer_reference.json), [`sprint8_phase1_report.md`](../sprint8_phase1_report.md)):

- **Transferred attacks (9 configs):** `FGSM` (`ε ∈ {0, 0.01, 0.05, 0.1}`), `PGD` (`ε ∈ {0, 0.01, 0.05, 0.1}`, `step_size=0.01, iter=10`), and post-projected `CW-L2` (`iter=15, bs=5`).
- **Result:** **`0 / 89`** source flips and **`0 / 119`** transferred target flips across every configuration (`conditional_transfer.denominator = 0`, `rate = null`).
- **Matched target white-box comparator:** **`1 / 119`** flip (`0.84%` ASR, `92.19%` accuracy; `malware_evasion = 1 / 76`) at `ε = 0.1` for both `FGSM` and `PGD`; `0 / 119` for smaller budgets and post-projected `CW-L2`.
- **Honest interpretation:** Two factors explain zero transfer: (1) tight 18-feature scalar constraints (`L∞ ≤ 0.1`, mostly nondecreasing integers), and (2) an undertrained 1-epoch CPU `TabularCNN` surrogate (`73.62%` vs. `90.95%` target). Stronger cross-architecture transfer under diagnostic unconstrained `linf_box` is evaluated in Chapter 5 (3×3 M3 matrix).

## 4.6 Versioned Adversarial Dataset: `adversarial_ember_v1` (Sprint 8 P1-04)

Generated offline via `scripts/generate_adversarial_dataset.py` (`src/attacks/dataset.py`) against `cpu_candidate_v1` on the locked **256-row** operating-validation cohort (`seed=42`, `92` benign / `164` malicious, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`; [`docs/data_cards/adversarial_ember_v1.md`](../data_cards/adversarial_ember_v1.md), [`docs/data/manifests/adversarial_ember_v1.json`](../data/manifests/adversarial_ember_v1.json)):

- **Local ignored storage:** `data/adversarial/ember2018_candidate_v1/` (`6.1 MB`, `allow_pickle=False`, verified SHA-256 digests).
- **Manifest ID:** `1ce48fea1d2ba9078846b2b58b912e3aa1d27ac65e0a2f92d70efefba539195d`
- **Clean baseline on 256-row cohort:** **`234 / 256` (`91.4062%`)** (`148` malicious, `86` benign, `22` preexisting errors).

| Config | Correct / 256 | Accuracy | Flips (`ASR / 234`) | Malware Evasion (`/148`) | FP Induction (`/86`) | Mean `L0` | Mean `L2` | Mean `L∞` | Runtime (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fgsm_eps0p01` | `234` | `91.4062%` | `0` (`0.0000%`) | `0` | `0` | `4.133` | `0.02002` | `0.01000` | `0.42` |
| `fgsm_eps0p05` | `234` | `91.4062%` | `0` (`0.0000%`) | `0` | `0` | `4.453` | `0.09578` | `0.05000` | `0.23` |
| `fgsm_eps0p1` | `233` | `91.0156%` | `1` (`0.4274%`) | `1` | `0` | `4.625` | `0.18322` | `0.10000` | `0.23` |
| `pgd_eps0p01_i10` | `234` | `91.4062%` | `0` (`0.0000%`) | `0` | `0` | `4.133` | `0.02002` | `0.01000` | `2.98` |
| `pgd_eps0p05_i10` | `234` | `91.4062%` | `0` (`0.0000%`) | `0` | `0` | `4.559` | `0.09629` | `0.05000` | `2.94` |
| `pgd_eps0p1_i10` | `233` | `91.0156%` | `1` (`0.4274%`) | `1` | `0` | `4.703` | `0.18593` | `0.10000` | `3.02` |
| `cw_l2_i20_bs3` | `234` | `91.4062%` | `0` (`0.0000%`) | `0` | `0` | `0.227` | `0.00100` | `0.00073` | `63.55` |

Under `cw_l2_i20_bs3`, ART logged a **`5.86%`** pre-projection success rate inside the unconstrained solver box, which reverted completely to **`0 / 234`** flips after enforcing the 18-feature scalar policy projection. Note that `fgsm_eps0p01` and `pgd_eps0p01_i10` produced byte-identical SHA-256 outputs (`b1120636316c...`) because PGD uses `step_size = 0.01 == ε`.

## 4.7 Phase 1 Takeaway Motivating Phase 2

The 18-feature scalar policy shows that bounded scalar edits rarely flip `cpu_candidate_v1` (`≤ 1/234` at `ε=0.10`). However, as Chapter 5 immediately reveals, when all `2,381` standardized coordinates are opened to gradient-based optimization (`linf_box`, `ε=0.10`), the exact same undefended baseline collapses from **`91.41%` down to `5.47%`** (`94.02%` conditional ASR) under `PGD-10` and **`8.98%`** under raw logit-margin `CW-L2` — proving that the baseline MLP possesses virtually no intrinsic adversarial margin.

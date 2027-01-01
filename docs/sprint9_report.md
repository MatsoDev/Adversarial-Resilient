# Sprint 9 Report — Locked Phase 2 Protocol & Adversarial Training (`hardened_v1`)

**Evidence stage:** `candidate_exploratory` (`baseline_frozen: false`).
**M1 gate status:** Blocked at **92.5778%** historical GPU / **90.9467%** local CPU operating-validation accuracy (< **93%** freeze gate). The official EMBER2018 test split remains unopened.
**Protocol ID:** [`phase2-ember2018-val256-v1`](phase2_evaluation_protocol.md) · **Committed JSON:** [`docs/results/defense_sprint9_hardened_v1.json`](results/defense_sprint9_hardened_v1.json) · **Figures:** [`sprint9_policy_protocol.png`](figures/sprint9_policy_protocol.png) · [`sprint9_linf_stress.png`](figures/sprint9_linf_stress.png).

## Summary of Deliverables

1. **Locked Phase 2 Evaluation Protocol:** [`docs/phase2_evaluation_protocol.md`](phase2_evaluation_protocol.md) and reusable `src/defenses/protocol.py` locking the 5 rules for Sprints 9–12, including `assert_no_cohort_leakage()`, unified classification/paired/directional metrics, and schema-v1 report building.
2. **Madry-Style Adversarial Training:** `src/defenses/adversarial_training.py` providing batched PyTorch PGD (`pgd_batch`, supporting both `policy_scalar` mask/bounds projection and `linf_box` standardized L∞ ball projection), `AdversarialTrainer` (`fit()` / `defend()` / `save_bundle()`), and SHA-256-verified `load_hardened_bundle()`.
3. **One-Command Pipeline:** `scripts/run_defense_pipeline.py` runs train → replayed Phase 1 attacks → adaptive ART FGSM/PGD → held-out CW-L2 → diagnostic unconstrained L∞ stress check → schema validation → JSON + PNG output in one command (`192.17s` total CPU runtime).
4. **Schema Validator, API & Dashboard:** Torch-free `src/evaluation/defense_results.py`, `ArtifactStore.defenses()` in `src/evaluation/artifacts.py`, `GET /v1/defenses` in `api/artifacts.py`, and CSP-safe bilingual `/dashboard/defenses.html` (`defenses.js`, `defenses.css`, nav links on all dashboard pages, and EN/AR keys in `locale.js`).
5. **Local Ignored Model Bundle:** `models/sprint9/hardened_v1/` (weights SHA-256 `350bc90de7b4704fcdd9f4e1cb89ad320bee35c65331a3b8a18a64e05278045c`), reusing the exact `scaler.npz` and `features.json` from `models/sprint4/cpu_candidate_v1/`.

## Training Configuration & Leakage Guard

- **Training rows:** `25,000` stratified rows from EMBER2018 `train` split (`seed = 42`, `train_indices_sha256: a40a1c21c8ed1fe426a5d3040bea50529e98eff0c76a9609b81067af4888e510`).
- **Leakage prevention:** `data/adversarial/ember2018_candidate_v1/*.npz` originates from the locked 256-row operating-validation cohort (`cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`, `split: "val"`). It was **strictly excluded from training** (`phase1_val_npz_used_in_training: false`).
- **Hyperparameters:** `epochs = 5`, `batch_size = 256`, `clean_ratio = 0.5`, `pgd_steps = 5`, `random_start = true`, `eps_schedule = [0.01, 0.03, 0.05, 0.075, 0.1]`, `constraint_mode = "linf_box"`, `learning_rate = 3e-4`, `weight_decay = 0.02`, `hidden = [1024, 512, 128]`, `dropout = 0.3`.
- **Training runtime:** `127.45s` CPU (`~24.6–26.5s/epoch`); total end-to-end pipeline `192.17s`.

| Epoch | ε | Train loss | Disjoint monitor acc (n=1,024) | Disjoint monitor FPR | Duration |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.010 | 0.3252 | 84.77% | 10.87% | 24.6s |
| 2 | 0.030 | 0.2480 | 84.08% | 8.42% | 25.0s |
| 3 | 0.050 | 0.2360 | 84.67% | 10.33% | 25.4s |
| 4 | 0.075 | 0.2473 | 84.86% | 11.14% | 26.5s |
| 5 | 0.100 | 0.2666 | 85.74% | 11.41% | 25.4s |

## Clean Performance & Tradeoff (`n = 256` Locked Cohort)

| Model | Full op-val acc (n=22,500) | Cohort clean acc | Precision | Recall | F1 | Benign FPR | Confusion matrix `[[TN,FP],[FN,TP]]` |
|---|---:|---:|---:|---:|---:|---:|---|
| `cpu_candidate_v1` (baseline) | 90.9467% | **91.41%** (234/256) | 96.10% | 90.24% | 93.08% | **6.52%** | `[[86, 6], [16, 148]]` |
| `hardened_v1` (Madry AT, 25k rows) | 84.9556% | **81.64%** (209/256) | 89.26% | 81.10% | 84.98% | **17.39%** | `[[76, 16], [31, 133]]` |

**Honest tradeoff assessment:** Training `hardened_v1` from scratch on 25,000 rows (vs. 510,000 baseline rows) with 50% `linf_box` PGD perturbations incurred a **-9.77 pp** clean accuracy drop on the 256-row cohort (**-5.99 pp** on the full 22,500-row operating-validation partition) and increased benign FPR from **6.52%** to **17.39%** (+10.87 pp). Under protocol rule 4, this clean/FPR cost means `hardened_v1` alone is **not** a deployment candidate — Sprints 10–12 must evaluate distillation, ensembles, and full-data training schedules to recover clean accuracy while keeping robustness.

## Primary Locked Protocol: Replayed vs. Adaptive (18-Feature Scalar Policy)

All rows enforce [`docs/sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json) (`policy_sha256: 8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77`).

| Type | Model | Attack | Budget / params | Robust acc | Conditional ASR | FPR | Mean L0 / L2 / L∞ |
|---|---|---|---|---:|---:|---:|---|
| Replayed (Phase 1) | `cpu_candidate_v1` | FGSM | ε=0.01 | 91.41% (234/256) | 0.00% (0/234) | 6.52% | 4.13 / 0.0200 / 0.0100 |
| Replayed (Phase 1) | `hardened_v1` | FGSM | ε=0.01 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 4.13 / 0.0200 / 0.0100 |
| Replayed (Phase 1) | `cpu_candidate_v1` | FGSM | ε=0.05 | 91.41% (234/256) | 0.00% (0/234) | 6.52% | 4.45 / 0.0958 / 0.0500 |
| Replayed (Phase 1) | `hardened_v1` | FGSM | ε=0.05 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 4.45 / 0.0958 / 0.0500 |
| Replayed (Phase 1) | `cpu_candidate_v1` | FGSM | ε=0.10 | 91.02% (233/256) | 0.43% (1/234) | 6.52% | 4.62 / 0.1832 / 0.1000 |
| Replayed (Phase 1) | `hardened_v1` | FGSM | ε=0.10 | 81.25% (208/256) | 0.48% (1/209) | 18.48% | 4.62 / 0.1832 / 0.1000 |
| Replayed (Phase 1) | `cpu_candidate_v1` | PGD | ε=0.01, i=10 | 91.41% (234/256) | 0.00% (0/234) | 6.52% | 4.13 / 0.0200 / 0.0100 |
| Replayed (Phase 1) | `hardened_v1` | PGD | ε=0.01, i=10 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 4.13 / 0.0200 / 0.0100 |
| Replayed (Phase 1) | `cpu_candidate_v1` | PGD | ε=0.05, i=10 | 91.41% (234/256) | 0.00% (0/234) | 6.52% | 4.56 / 0.0963 / 0.0500 |
| Replayed (Phase 1) | `hardened_v1` | PGD | ε=0.05, i=10 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 4.56 / 0.0963 / 0.0500 |
| Replayed (Phase 1) | `cpu_candidate_v1` | PGD | ε=0.10, i=10 | 91.02% (233/256) | 0.43% (1/234) | 6.52% | 4.70 / 0.1859 / 0.1000 |
| Replayed (Phase 1) | `hardened_v1` | PGD | ε=0.10, i=10 | 81.25% (208/256) | 0.48% (1/209) | 18.48% | 4.70 / 0.1859 / 0.1000 |
| Replayed (Phase 1) | `cpu_candidate_v1` | CW-L2 | i=20, bs=3 | 91.41% (234/256) | 0.00% (0/234) | 6.52% | 0.23 / 0.0010 / 0.0007 |
| Replayed (Phase 1) | `hardened_v1` | CW-L2 | i=20, bs=3 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 0.23 / 0.0010 / 0.0007 |
| Adaptive (fresh) | `hardened_v1` | FGSM | ε=0.01 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 3.64 / 0.0188 / 0.0100 |
| Adaptive (fresh) | `hardened_v1` | FGSM | ε=0.05 | 81.25% (208/256) | 0.48% (1/209) | 18.48% | 3.93 / 0.0916 / 0.0500 |
| Adaptive (fresh) | `hardened_v1` | FGSM | ε=0.10 | 81.25% (208/256) | 0.48% (1/209) | 18.48% | 4.09 / 0.1772 / 0.1000 |
| Adaptive (fresh) | `hardened_v1` | PGD | ε=0.01, i=10 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 3.64 / 0.0188 / 0.0100 |
| Adaptive (fresh) | `hardened_v1` | PGD | ε=0.05, i=10 | 81.25% (208/256) | 0.48% (1/209) | 18.48% | 4.04 / 0.0918 / 0.0500 |
| Adaptive (fresh) | `hardened_v1` | PGD | ε=0.10, i=10 | 81.25% (208/256) | 0.48% (1/209) | 18.48% | 4.18 / 0.1791 / 0.1000 |
| Held-out CW-L2 | `hardened_v1` | CW-L2 | i=15, bs=3 | 81.64% (209/256) | 0.00% (0/209) | 17.39% | 0.04 / 0.0000 / 0.0000 |

Because the 18-feature scalar policy restricts mutations tightly in standardized space, both baseline and hardened models record `≤ 1` flipped sample across every policy-constrained configuration at `ε ≤ 0.1`.

## Diagnostic Unconstrained L∞ Stress Check (All 2,381 Features)

> **Scope warning:** These probes perturb all 2,381 standardized features without PE-feasibility constraints. They are diagnostic only and do **not** represent realistic executable modifications.

| Model | Attack | ε | Robust acc | Conditional ASR | FPR |
|---|---|---:|---:|---:|---:|
| `cpu_candidate_v1` | FGSM | 0.01 | 82.42% (211/256) | 9.83% (23/234) | 11.96% |
| `cpu_candidate_v1` | FGSM | 0.05 | 52.73% (135/256) | 42.31% (99/234) | 42.39% |
| `cpu_candidate_v1` | FGSM | 0.10 | **7.03%** (18/256) | **92.31%** (216/234) | 84.78% |
| `cpu_candidate_v1` | PGD-10 | 0.01 | 82.03% (210/256) | 10.26% (24/234) | 11.96% |
| `cpu_candidate_v1` | PGD-10 | 0.05 | 32.03% (82/256) | 64.96% (152/234) | 50.00% |
| `cpu_candidate_v1` | PGD-10 | 0.10 | **5.47%** (14/256) | **94.02%** (220/234) | 86.96% |
| `hardened_v1` | FGSM | 0.01 | 78.91% (202/256) | 3.35% (7/209) | 21.74% |
| `hardened_v1` | FGSM | 0.05 | 72.27% (185/256) | 11.48% (24/209) | 30.43% |
| `hardened_v1` | FGSM | 0.10 | **65.23%** (167/256) | **20.10%** (42/209) | 35.87% |
| `hardened_v1` | PGD-10 | 0.01 | 78.91% (202/256) | 3.35% (7/209) | 21.74% |
| `hardened_v1` | PGD-10 | 0.05 | 70.31% (180/256) | 13.88% (29/209) | 31.52% |
| `hardened_v1` | PGD-10 | 0.10 | **63.28%** (162/256) | **22.49%** (47/209) | 38.04% |

Under strong unconstrained L∞ PGD-10 at `ε = 0.10`, Madry adversarial training raised robust accuracy from **5.47%** (`14/256`) to **63.28%** (`162/256`) (**+57.81 pp**) and reduced conditional ASR from **94.02%** to **22.49%**, while clearly exposing the clean-accuracy and FPR penalty incurred by training on a 25k-row CPU subset.

![Baseline vs. adversarially trained detector (18-feature scalar policy)](figures/sprint9_policy_protocol.png)

![Accuracy under unconstrained L∞ attacks](figures/sprint9_linf_stress.png)

## Reproduction

```bash
.venv/bin/python -m scripts.run_defense_pipeline \
  --train-rows 25000 --epochs 5 --clean-ratio 0.5 \
  --eps-schedule 0.01,0.03,0.05,0.075,0.1 --pgd-steps 5 \
  --constraint-mode linf_box --cw-iterations 15 --cw-binary-search-steps 3 --seed 42
```

## Caveats & Next Steps (Sprint 10)

- **Clean accuracy & FPR recovery:** Re-run adversarial training on more rows / GPU (or combine with Sprint 10 ensemble + defensive distillation) before recommending any hardened configuration.
- **No problem-space claim:** Scalar policy bounds do not recompute coupled PE histograms, hashes, or section tables; technical Security review remains scoped to scalar feature space only.
- **M1 still blocked:** `FrozenBaseline(..., require_frozen=True)` remains strictly enforced on `/predict` and `/upload`.

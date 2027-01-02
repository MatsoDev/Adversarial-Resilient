# Adversarial EMBER2018 v1 (`candidate_exploratory`)

> **GPU Regeneration (`n=1,000`, `feat/colab-two-domain-reset`):** A larger `1,000`-row GPU-regenerated manifest is banked at [`adversarial_ember_v1_gpu.json`](../data/manifests/adversarial_ember_v1_gpu.json) (`clean_acc=91.10%`, `manifest_id: fa587f83644584b5...`, max constrained ASR `0.22%` at `fgsm_eps0p1`, `L0=0.76–4.59`, `problem_space_validated: false`; full `.npz` arrays stored in Google Drive). See [`sprint8_phase1_report.md`](../sprint8_phase1_report.md). The historical `n=256` CPU manifest below is retained for auditability.

This data card documents the versioned offline adversarial feature-space dataset
recorded in [the compact manifest](../data/manifests/adversarial_ember_v1.json).
It is labeled **`candidate/exploratory`** (`evidence_stage: "candidate_exploratory"`,
`experiment_stage: "development_candidate_not_frozen"`). The PyTorch M1 baseline freeze
gate remains blocked (`91.2178%` GPU / `90.9467%` CPU < **93%**), while **`LightGBM`**
passed M1 (`94.6711%` op-val → **`96.8565%`** single-shot official `200,000`-row test).

## Storage and integrity

- **Ignored local arrays:** `data/adversarial/ember2018_candidate_v1/` (6.1 MB;
  `clean.npz`, 7 attack `.npz` files, and `metadata.json`). Arrays are never
  committed to Git.
- **Committed manifest:** [adversarial_ember_v1.json](../data/manifests/adversarial_ember_v1.json)
  (`manifest_id: 1ce48fea1d2ba9078846b2b58b912e3aa1d27ac65e0a2f92d70efefba539195d`).
- **Safe read-back:** `src/attacks/dataset.py` loads every `.npz` archive with
  `allow_pickle=False` and verifies per-file SHA-256 digests, sizes, and finiteness
  via `verify_adversarial_dataset()`.
- **Source dataset:** EMBER2018 v2 ([EMBER data card](ember2018.md)),
  `manifest_sha256: 53643be4950cab02d5230a227dfde4d809d0438c69c9a16811d0a30edc01d84f`,
  `feature_schema_sha256: 2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1`,
  `preprocessing_sha256: 18314d68ea1d7f587f54c67d482d7a80cea370e21d22fff541513d70b522181d`.

## Provenance and generation settings

- **Source model:** ignored CPU candidate `models/sprint4/cpu_candidate_v1/`
  (`TabularMLP`, `sprint4_candidate`, `blocked_validation_accuracy`,
  `90.9467%` across all 22,500 operating-validation rows, temperature
  `1.3654655146026624`, `weights_sha256: 628af28e63e5aa4f5a705e8e3ae574132936306fd71936efeb291e9c084bb50e`).
- **Cohort:** 256 deterministic stratified rows drawn from the 22,500-row
  operating-validation partition (`split: "val"`, `seed: 42`,
  `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`):
  92 benign (`0`) and 164 malicious (`1`).
- **Constraint policy:** [sprint8_reviewed_scalar_policy.json](../sprint8_reviewed_scalar_policy.json)
  (18 scalar features, `sha256: 8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77`,
  `reviewed_feature_space`, `problem_space_validated: false`).
- **Attack library:** ART (`adversarial-robustness-toolbox` 1.20.1), untargeted,
  signed-log1p standardized coordinates, `random_start: false`, L0 tolerance `1e-6`.
  FGSM and PGD project after every step; CW-L2 projects only after generation.
- **CLI generator:** `scripts/generate_adversarial_dataset.py` (reusable module:
  `src/attacks/dataset.py`).

## Measured summary metrics

Clean baseline on the 256-row operating-validation cohort: **234 / 256**
(**91.4062%** accuracy; 148 clean-correct malicious, 86 clean-correct benign,
22 preexisting errors).

| Configuration | File SHA-256 (prefix) | Attacked correct / 256 | Accuracy | Induced flips (ASR / 234) | Malware evasion / 148 | FP induction / 86 | Mean L₀ | Mean L₂ | Mean L∞ | Runtime (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fgsm_eps0p01` | `b1120636316c` | 234 | 91.4062% | 0 (0.0000%) | 0 | 0 | 4.133 | 0.02002 | 0.01000 | 0.42 |
| `fgsm_eps0p05` | `e4f3fd98bb55` | 234 | 91.4062% | 0 (0.0000%) | 0 | 0 | 4.453 | 0.09578 | 0.05000 | 0.23 |
| `fgsm_eps0p1` | `a3af953e19ce` | 233 | 91.0156% | 1 (0.4274%) | 1 | 0 | 4.625 | 0.18322 | 0.10000 | 0.23 |
| `pgd_eps0p01_i10` | `b1120636316c` | 234 | 91.4062% | 0 (0.0000%) | 0 | 0 | 4.133 | 0.02002 | 0.01000 | 2.98 |
| `pgd_eps0p05_i10` | `39baa1f033e9` | 234 | 91.4062% | 0 (0.0000%) | 0 | 0 | 4.559 | 0.09629 | 0.05000 | 2.94 |
| `pgd_eps0p1_i10` | `ec6012cae90d` | 233 | 91.0156% | 1 (0.4274%) | 1 | 0 | 4.703 | 0.18593 | 0.10000 | 3.02 |
| `cw_l2_i20_bs3` | `b853894a7c27` | 234 | 91.4062% | 0 (0.0000%) | 0 | 0 | 0.227 | 0.00100 | 0.00073 | 63.55 |

`clean.npz` digest: `4e113cf08102fae9a064c3722a16d896026544d913abf8f72bae6062eb0a1c0c` (1,229,806 bytes).
`fgsm_eps0p01` and `pgd_eps0p01_i10` produce identical bytes because PGD uses
`step_size = 0.01 == epsilon`. Under `cw_l2_i20_bs3`, ART reported a **5.86%**
pre-projection attack success rate inside the unconstrained solver box, which
reverted to **0 / 234** flips after enforcing the 18-feature scalar projection.

### Figures

Static `sprint7_*.png` figures were retired; all exact per-row metrics remain
recorded in the manifest JSON and verified `.npz` arrays.

## Limitations

- **Candidate/exploratory only:** generated against an unfrozen CPU candidate
  below the 93% M1 gate; not accepted as a frozen Phase 1 benchmark.
- **Feature-space only:** scalar bounds and integer rounding do not recompute
  coupled histograms, hashes, entropy, or PE headers, and do not verify
  executable validity or malware functionality preservation.
- **Small bounded cohort:** 256 operating-validation rows are intended for
  reproducible offline analysis and plotting, not full-distribution robustness
  certification.
- **Related evidence:** see the paired
  [candidate transfer evaluation](../results/transfer_reference.json) and the
  [Sprint 8 Phase 1 report](../sprint8_phase1_report.md).

# Sprint 4 — baseline report

**Date:** 2026-11-11. Scope: [Sprint 4](sprint4.md), grounded in the original
tune/freeze milestone and approved early feature prediction delivery.

## Phase 1 closure M1 attempt — 2026-12-31

After regenerating the full local EMBER2018 processed arrays (`510,000` train /
`90,000` validation / `200,000` official test; `--verify-only` passed on all 14
artifacts with `subset=False`), a four-trial, eight-epoch CPU AdamW + cosine
schedule search (`batch_size=512`, `grad_clip=1.0`, `seed=42`, `--threads 4`)
was executed using [the predeclared CPU search config](results/sprint4_cpu_search_config.json).
Unmodified generated evidence: [local CPU Attempt 1 report](results/sprint4_m1_attempt.json).

| Trial | Architecture | LR | Weight decay | Dropout | Best epoch | Selection accuracy | Selection NLL | Selection ROC-AUC |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | MLP 1024/512/256 | 0.0005 | 0.010 | 0.25 | 1 | 90.7800% | 0.27324 | 0.97004 |
| 1 | MLP 1024/512/128 | 0.0003 | 0.020 | 0.30 | 1 | 90.9067% | 0.25878 | 0.97083 |
| 2 | MLP 768/384/192 | 0.0005 | 0.005 | 0.20 | 1 | 91.1933% | 0.26511 | 0.97116 |
| 3 | MLP 512/256/128 | 0.0008 | 0.010 | 0.25 | 4 | 92.7067% | 0.26240 | 0.97290 |

Under the locked deterministic selection rule (`minimum selection NLL; first trial wins ties`),
Trial 1 (`epoch=1`, selection NLL `0.25878`) won selection over Trial 3
(which reached **92.7067%** selection accuracy and **0.97290** ROC-AUC at epoch 4
with selection NLL `0.26240`). Independent temperature calibration (`T=1.36547`
on 22,500 calibration rows, improving calibration NLL `0.25311 -> 0.23972` and
Brier score `0.07115 -> 0.07032`) yielded the following results on the 22,500
operating-validation rows:

- **Status:** `blocked_validation_accuracy` (M1 freeze gate `>= 93.0000%` strictly untouched; `models/sprint4/baseline_v1` was not frozen and the completed candidate bundle was retained at ignored `models/sprint4/cpu_candidate_v1/`).
- **Default threshold (`0.5`) operating-validation metrics:** accuracy **90.9467%** (`0.909467`), ROC-AUC **0.97102** (`0.971023`), F1 **0.92657**, precision **96.3849%**, recall **89.2059%**, FPR **5.9550%**, FNR **10.7941%**, confusion matrix `[[7612, 482], [1555, 12851]]`.
- **95%-TPR operating threshold (`0.172113`):** accuracy **89.9244%**, recall **95.0021%**, FPR **19.1129%**, confusion matrix `[[6547, 1547], [720, 13686]]`.
- **Official 200k test split:** **UNOPENED** (`test_evaluated: false`, `test_metrics: null`).

A second focused CPU search (`Attempt 2`) was cancelled before completion and
M1 retries were capped per owner/user directive (`2027-01-01T00:40:28Z`), keeping
the 93.0000% validation and test accuracy gates strictly untouched and recording
M1 honestly as `blocked_validation_accuracy` with the official 200k test split
unopened. Across all measured runs, the highest full-data operating-validation
accuracy remains **92.5778%** (`0.97093` ROC-AUC) from the prior
`owner-baseline-run-01` run documented in [the Sprint 6 report](sprint6_report.md#baseline-training-follow-up--2026-11-21),
while local CPU Attempt 1 recorded **90.9467%** operating-validation accuracy
(`0.97102` ROC-AUC) on the NLL-selected Trial 1 and **92.7067%** selection
accuracy (`0.97290` ROC-AUC) on Trial 3.

## Measured follow-up — 2026-11-14

The full six-configuration, three-epoch search completed on the local Windows
CPU environment, after all 14 processed EMBER artifacts passed verification.
Unmodified generated evidence: [three-epoch report](results/sprint4_search_3epochs.json).
All 510,000 training rows and the full 90,000-row validation allocation were
used (45,000 selection / 22,500 calibration / 22,500 operating rows).

| Configuration | Selection accuracy | Selection NLL |
|---|---:|---:|
| MLP 256/128, lr 0.001 | 91.9444% | 0.286667 |
| MLP 256/128, lr 0.0003 | 91.8400% | 0.283261 |
| MLP 512/256/128 | 92.2267% | 0.289325 |
| MLP dropout 0.4 | 91.2089% | 0.294537 |
| MLP batch 512 | 91.4133% | 0.307321 |
| CNN | 81.2711% | 0.453088 |

Selection by NLL chose lr 0.0003 at epoch 3. After independent temperature
calibration (T=1.78625), operating-partition accuracy was **92.1778%**,
ROC-AUC **0.968780**, F1 **0.936850**. Confusion matrix:
`[[7685, 409], [1351, 13055]]`. This failed the 93% validation gate; the
official test split was **not evaluated** and no frozen model was declared.

The same selection-winning configuration is now being extended to the CLI's
documented ten-epoch budget in a new directory. This extension was chosen from
the selection-loss evidence while official test remained unopened. Reproduce:

```bash
python scripts/tune_baseline.py --data-dir data/processed/ember2018 --output-dir models/sprint4/extended-10epochs --epochs 10 --trial-index 1 --threads 2
```

The CLI import order now initializes torch before dataframe libraries on
Windows. Tuning also reapplies its recorded thread budget after seeding, which
otherwise silently reset torch to one thread. No torch installation changed.

The [ten-epoch extension](results/sprint4_extended_10epochs.json) also retained
epoch 3 and remained below the gate. Later selection NLL increased, providing
evidence of overfitting rather than a benefit from a longer budget alone.
Official test remained unopened. An affine-calibration diagnostic used only
the calibration partition: NLL improved (0.231875 → 0.213967), while calibration
accuracy worsened (92.00% → 91.76%); it was not adopted as an accuracy fix.

The owner then explicitly authorized GPU use. A pre-existing CUDA torch 2.5.1
installation successfully trained a synthetic smoke fixture using the GTX 1660
SUPER; no packages were downloaded/replaced. A new
[predeclared regularized search](results/sprint4_regularized_search_config.json)
varies AdamW weight decay, dropout and width. The winner is still selected by
selection NLL, with final calibration/operating/test evaluation on CPU. See
[the optional runtime instructions](sprint4.md#optional-existing-gpu-runtime).

The [completed regularized GPU report](results/sprint4_regularized_gpu10.json)
selected the 128/64 AdamW model at epoch 3 (selection NLL 0.27918). Its
operating-validation accuracy was **91.4311%**, ROC-AUC **0.967061**, below 93%.
Official test again remained unopened. This result does not improve on the
earlier 92.1778% candidate's accuracy; GPU acceleration is not a quality fix.
No model was manually marked frozen. The owner's delegated fallback permits
only explicitly labelled validation exploration; see [Sprint 5](sprint5.md).

## Implemented

- Predeclared CPU MLP hyperparameter search (learning rate, depth, dropout,
  batch size), 1D-CNN comparison, deterministic checkpoint selection and MLflow
  provenance.
- Signed-log1p/train-only scaling to address the Sprint 3 extreme-BCE finding;
  disjoint model-selection/calibration/operating validation partitions;
  temperature calibration with before/after NLL and Brier scores.
- Required binary metrics, confusion matrices and transferred 95%-TPR
  operating threshold. Official test is never used for training, selection,
  calibration or threshold selection.
- Immutable local weights/config/scaler/schema/hash bundles; full-data 93%
  validation and test gates before `baseline_v1` is eligible for prediction.
- Authenticated, bounded, rate-budgeted `/predict` and `/v1/baseline`, with
  explicit raw/scaled representation and schema/preprocessing identities.
  Primary HTML dashboard feature-entry panel; no uploads or persisted history.

## Measurement and M1

Real-data model measurement is being performed in this working session. M1 is
not declared complete without a passing full-data test result. Generated
experiment outputs are never substituted with synthetic scores.

The first full preprocessing attempt in `/tmp/opencode/sprint4-full-ember`
stopped safely on its disk-headroom check (required about 9.1 GB, available
7.7 GB). The rerun uses ignored `data/processed/sprint4-ember` on the repository
filesystem, without copying raw datasets or modifying committed data manifests.
It completed with **510,000 / 90,000 / 200,000** train/validation/test rows.
`--verify-only` passed for all **14 artifacts**. Independently compared train,
validation and test X/y hashes, and the feature-schema hash: all match the
committed Sprint 2 reference manifest exactly.

The measured model command is:

```bash
python scripts/tune_baseline.py --data-dir data/processed/sprint4-ember \
  --output-dir models/sprint4/baseline_v1 --epochs 3 \
  --report docs/results/sprint4_baseline.json
```

All six configurations use the full training split, three epochs, seed 42 and
two CPU threads. Validation partitions are 45,000 selection / 22,500 calibration
/ 22,500 operating-point rows. The reduced epoch budget is explicit; it is not
represented as a converged exhaustive search.

## Verification

### Sprint 3 extreme-loss investigation

An independent chunked audit fitted signed-log1p statistics on all 510,000
training rows and inspected validation only. It compared the recreated Sprint 3
10,000-row scaler (same stratified row selection and seed 42), the Sprint 2 full
raw train-only scaler and the new full signed-log1p/train-only scaler:

| Validation feature-range diagnostic | S3 subset raw | Full raw | Full signed-log1p |
|---|---:|---:|---:|
| Maximum absolute coordinate | 337,882,337.97 | 158,576,065.13 | 392.06 |
| 99th percentile of per-row maximum absolute coordinate | 99.99 | 70.72 | 63.74 |
| 99.9th percentile of per-row maximum absolute coordinate | 1,654.33 | 279.34 | 162.28 |
| Rows with any absolute standardized coordinate >1,000 | 126 | 21 | 0 |

Maximum absolute raw validation value was 4,294,967,296. This confirms that raw
standardization can expose the network to extreme validation coordinates; the
signed-log transform substantially reduces that numerical issue without
dropping rows or clipping values. It does **not** prove that outliers alone
caused Sprint 3's poor generalization: training coverage and architecture also
change, and this is not a controlled accuracy/robustness ablation.

Reproduce the audit by streaming 512-row training chunks into
`StandardScaler.partial_fit(sign(X) * log1p(abs(X)))`, then computing per-row
maximum absolute standardized values on all validation chunks. Compare with
`scaler_mean.npy` / `scaler_scale.npy` from the same processed directory;
`src.models.frozen.transform` implements the signed-log version. Recreate the
Sprint 3 scaler with `sample_rows(train.X, train.y, 10000, 42)` from
`src.models.sampling`, then `StandardScaler.fit` on those selected raw rows.
This helper was extracted from `src.models.training._sample` during the
repository audit; row selection and index-hash formats are unchanged.
Neither audit
nor hyperparameter selection evaluates official test labels.

### Executed checks

- `make lint`: passed.
- `make test`: **289 passed, 3 skipped**; the skips are opt-in real-data
  checks. Existing matplotlib/pyparsing deprecation warnings remain.
- `make coverage`: **289 passed, 3 skipped**, **89%** total line/branch coverage.
- `make security`: passed; no known audited dependency vulnerabilities and no
  medium/high Bandit findings.
- `node --check dashboard/web/prediction.js`: passed. The suite's Node-backed
  minimal-DOM test exercised identity loading, successful prediction, invalid
  input rejection and unavailable-model UI behavior (not a full browser test).
- Full real EMBER preprocessing and subsequent `--verify-only`: passed.
- `git diff --check`: passed.

Docker rebuild/runtime and a full graphical-browser session were not rerun in
Sprint 4.

## Limitations

The feature model does not scan executables and does not certify file safety.
No adversarial robustness is measured in Sprint 4. Temperature calibration may
not transfer under temporal shift. The CNN sees feature ordering, not byte
adjacency. A 93% gate is a minimum research milestone, not deployment approval.
Trusted local bundles and a single local research token are not a multi-user
security boundary; shared exposure still requires TLS, external auth and
operational controls. Browser interaction, production deployment and sustained
load testing are not established by the Python regression suite.

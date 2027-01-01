# Chapter 3 — Methodology, Datasets & Locked Evaluation Protocol

**Owner:** DS (Data Scientist / Second ML Engineer) · **Milestone:** M6 Draft (`candidate_exploratory`)

---

## 3.1 Clean-Room EMBER2018 v2 Pipeline

Because the archived upstream `elastic/ember` extraction library carries an **AGPL-3.0** license, `src/data/ember.py` implements an independent clean-room vectorizer matching the published **EMBER2018 feature version 2** layout (`2,381` `float32` dimensions), while the MIT-licensed raw JSONL corpus (`9,946,142,816` bytes across six `train_features_*.jsonl` files and one `test_features.jsonl`) is read strictly in place without copying or committing raw records ([`docs/data_cards/ember2018.md`](../data_cards/ember2018.md)).

### Archive Integrity & Preprocessing Verification
- **Source archive size:** `1,696,539,273` bytes
- **Verified upstream archive SHA-256:** `b6052eb8d350a49a8d5a5396fbe7d16cf42848b86ff969b77464434cf2997812`
- **Committed full-run manifest:** [`docs/data/manifests/ember2018.json`](../data/manifests/ember2018.json) (`manifest_sha256: 53643be4950cab02d5230a227dfde4d809d0438c69c9a16811d0a30edc01d84f`, `generated_at: 2026-12-31T20:23:49+00:00`, `subset: false`)
- **Feature schema SHA-256:** `2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1`
- **Preprocessing SHA-256 (`signed-log1p-standardize-v1`):** `18314d68ea1d7f587f54c67d482d7a80cea370e21d22fff541513d70b522181d`
- **Verification:** `scripts/preprocess.py --dataset ember --verify-only` rehashed all **14** processed artifacts (`train`/`val`/`test` arrays, labels, scalers, schema/manifest files) with zero duplicate `sha256` across splits and zero non-finite entries.

### Chronological Split & Class Balance

During Sprint 2 verification, we caught and fixed a critical bug where an ascending sort placed the *earliest* 15% (`2006-12`) in validation; regression tests now lock latest-first chronological ordering with deterministic `sha256` tie-breaking ([`DECISIONS.md`](../DECISIONS.md)). The `200,000` unlabelled source train rows (`label = -1`) are excluded from supervised arrays.

| Split | Rows | Benign (`0`) | Malicious (`1`) | `appeared` Window | Role |
|---|---:|---:|---:|---|---|
| **Train** | `510,000` | `267,626` | `242,374` | `2006-12 … 2018-09` | Model training, scaler fitting, Phase 2 defenses |
| **Validation (total)** | `90,000` | `32,374` | `57,626` | `2018-09 … 2018-10` | Split into 3 disjoint partitions (below) |
| — *Selection (50%)* | `45,000` | — | — | `2018-09 … 2018-10` | Hyperparameter & epoch selection by NLL |
| — *Calibration (25%)* | `22,500` | — | — | `2018-09 … 2018-10` | Independent temperature scaling ($T$) |
| — *Operating val (25%)* | `22,500` | — | — | `2018-09 … 2018-10` | M1 gate check + Phase 1/2 locked cohorts |
| **Official Test** | `200,000` | `100,000` | `100,000` | `2018-11 … 2018-12` | **Unopened (`test_evaluated: false`)** |

*Note:* September 2018 appears in both train and validation because `appeared` has monthly resolution; zero exact `sha256` hashes overlap across splits. The natural shift toward a higher malicious share in validation (`64.0%` vs. `47.5%` in train) reflects real-world temporal drift.

### Archived Secondary Dataset: CIC-IDS-2017

Sprint 2 also preprocessed and manifested `CIC-IDS-2017` ([`docs/data_cards/cicids2017.md`](../data_cards/cicids2017.md), `docs/data/manifests/cicids2017.json`, `17` verified artifacts): `2,830,743` raw rows (`2,273,097` BENIGN / `557,646` attack), `77` features after dropping duplicate `Fwd Header Length.1`, `4,376` `Inf` values, `1,358` `NaN` values, `2,867` invalid rows dropped (`0.1013%`), `330,614` `float32` duplicates dropped (`307,775` raw `float64`), yielding `2,497,262` cleaned rows (`1,748,083` train / `374,589` val / `374,590` test; stratified 70/15/15). Because rare class *Heartbleed* (`11` rows) had zero validation examples and no time-based split or IDS model was authorized, CIC-IDS-2017 remains **inactive** in Phase 1 and Phase 2.

![CIC-IDS-2017 class distribution](../figures/data_cicids_class_counts.png)

![CIC-IDS-2017 records per capture file](../figures/data_cicids_per_file.png)

![Flow duration by traffic class](../figures/data_cicids_hist_flow_duration.png)

![Flow bytes per second by traffic class](../figures/data_cicids_hist_flow_bytes.png)

![Flow packets per second by traffic class](../figures/data_cicids_hist_flow_packets.png)

## 3.2 Signed-Log1p Feature Scaling

Sprint 3 exposed extreme numerical instability when fitting a plain linear `StandardScaler` on raw EMBER2018 columns (maximum absolute raw validation value: **`4,294,967,296`**; MLP validation BCE loss spiked to **`369.31`**; [`baseline_reference.json`](../results/baseline_reference.json)). Before Sprint 4 modeling, we introduced **`signed-log1p-standardize-v1`** (`src/models/frozen.py`):

$$z = \frac{\operatorname{sign}(x) \cdot \ln(1 + |x|) - \mu_{\text{train}}}{\sigma_{\text{train}}}$$

Fitted strictly on the `510,000` training rows (with zero-variance columns clamped to scale `1`), signed-log1p eliminated extreme validation outliers without dropping rows or clipping ([`DECISIONS.md`](../DECISIONS.md)):

| Validation Feature-Range Diagnostic | S3 Subset Raw (10k) | Full Raw (510k) | Full Signed-Log1p (510k) |
|---|---:|---:|---:|
| Maximum absolute standardized coordinate | `337,882,337.97` | `158,576,065.13` | **`392.06`** |
| 99th percentile of per-row max `\|z\|` | `99.99` | `70.72` | **`63.74`** |
| 99.9th percentile of per-row max `\|z\|` | `1,654.33` | `279.34` | **`162.28`** |
| Rows with any `\|z\| > 1,000` | `126` | `21` | **`0`** |

## 3.3 Feature-Space Constraint Policies vs. Diagnostic Probes

Two distinct perturbation regimes are kept strictly separated across every experiment and report:

1. **Historical Sprint 5 single-feature probe** ([`sprint5_size_probe_policy.json`](../sprint5_size_probe_policy.json)): Permits only raw `general.size` (index `616`) to increase integrally by at most `65,536` bytes (`64 KiB`), freezing all other `2,380` features. Retained solely for hash-verified provenance of `attack_reference.json` (`constraint_sha256: b2ff017d3cef536d59fd1cd349bda8015b50f0e29643d1c6426c5156c1d98e0f`).
2. **Reviewed 18-feature scalar policy** ([`sprint8_reviewed_scalar_policy.json`](../sprint8_reviewed_scalar_policy.json), reviewed by SS-A/SS-C on `2026-12-31`, `problem_space_validated: false`): Allows bounded perturbations strictly on **18** scalar coordinates while locking the remaining **`2,363`** coordinates immutable:
   - *Strings:* `512` `numstrings` (int, `↑ ≤ 256`), `513` `avlength` (cont., `↑ ≤ 64.0`), `514` `printables` (int, `↑ ≤ 16,384`), `611` `entropy` (cont., `[0, 8]`, `↑ ≤ 2.0`), `612` `paths` (int, `↑ ≤ 16`), `613` `urls` (int, `↑ ≤ 16`), `614` `registry` (int, `↑ ≤ 16`), `615` `MZ` (int, `↑ ≤ 8`).
   - *General:* `616` `size` (int, `↑ ≤ 65,536`), `617` `vsize` (int, `↑ ≤ 65,536`), `619` `exports` (int, `↑ ≤ 16`), `620` `imports` (int, `↑ ≤ 32`), `625` `symbols` (int, `↑ ≤ 64`).
   - *Section counts:* `688` `num_sections`, `689` `zero_size_sections`, `690` `empty_name_sections`, `691` `rx_sections`, `692` `w_sections` (all int, nondecreasing, `↑ ≤ 2`).
   - *Two cryptographic digests (clarified in commit `7f26982`):* canonical JSON `policy_sha256` = `8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77` (used in `FeaturePolicy`, `adversarial_ember_v1.json`, and historical Sprint 9/10 JSONs) and raw file bytes `policy_file_sha256` = `75be2639d85a4c06a0f80fd99332414092075330432cdf7e74a959b92a38128e` (used under `policy_sha256` in historical Sprint 11/12 JSONs). Both are validated by `tests/test_results_docs_consistency.py`.
3. **Diagnostic unconstrained `L∞` stress probe (`linf_box`):** Perturbs all `2,381` standardized features with no PE-feasibility bounds (`ε ∈ {0.01, 0.05, 0.10}`). Because the 18-feature scalar policy saturates at `≤ 1` flip on `n=256`, `linf_box` probes are included strictly inside a separated `stress_checks` block to measure whether defenses genuinely resist optimization rather than relying on projection saturation. **They are not realizable PE attacks.**

## 3.4 Locked Phase 2 Evaluation Protocol (`phase2-ember2018-val256-v1`)

Locked in Sprint 9 ([`docs/phase2_evaluation_protocol.md`](../phase2_evaluation_protocol.md), `src/defenses/protocol.py`), five non-negotiable rules govern every Sprint 9–12 defense evaluation:

1. **Identical cohort, budgets, and policy:** Every defense evaluates on the exact **256-row** stratified EMBER2018 operating-validation cohort (`seed=42`, `92` benign / `164` malicious, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`) reusing `cpu_candidate_v1`'s exact `scaler.npz` and `features.json`, at `ε ∈ {0.01, 0.05, 0.10}`.
2. **Adaptive re-attacks:** Replaying saved Phase 1 perturbations is labeled `replayed_phase1` and strictly separated from fresh white-box / BPDA `adaptive_policy` and `adaptive_linf_or_bpda` evaluations.
3. **Held-out attack validation:** Defenses trained on `L∞` PGD must face held-out `L2` (`CW-L2`) and cross-architecture transfer evaluations reported independently.
4. **Clean accuracy & benign FPR side-by-side:** No defense may claim robustness gains without reporting clean accuracy, precision, recall, F1, confusion matrix, benign FPR, conditional ASR (`flips / clean_correct`), directional outcomes (`malware_evasion` vs. `false_positive_induction`), and exact `L0`/`L2`/`L∞` norms (`L0` tolerance `1e-6`).
5. **Schema-v1 JSON compatibility:** Every sprint outputs a compact, torch-free validated JSON (`src/evaluation/defense_results.py`) under `docs/results/defense_sprint<N>_*.json`.

### Automated Data-Leakage Guard
Because the 256-row cohort belongs to `split="val"`, it is **never** passed into adversarial training, distillation, ensemble fitting, sanitizer fitting, or detector threshold tuning. `assert_no_cohort_leakage(train_indices, locked_indices)` raises `ValueError` on any index overlap. All Phase 2 model fitting draws strictly from `data/processed/ember2018/train_X.npy` (`phase1_val_npz_used_in_training: false`).

## 3.5 Evaluation Metric Definitions

- **Paired Accuracy:** Fraction of all evaluated cohort rows classified correctly before and after perturbation at `threshold = 0.5`.
- **Conditional Attack Success Rate (ASR):** `successful_attacks / clean_correct` across both classes (preexisting errors are excluded from the denominator; zero denominator emits JSON `null`). *Historical note:* Sprint 1's committed MNIST quickstart JSON used overall adversarial error rate (`1 - adv_accuracy`) under the ASR label; it is preserved unedited for provenance ([`art_quickstart_results.json`](../results/art_quickstart_results.json)).
- **Directional Outcomes:** `malware_evasion` (`y=1, before=1 → after=0`), `false_positive_induction` (`y=0, before=0 → after=1`), and `preexisting_errors` (`before != y`).
- **Conditional Transfer Rate:** Target flips divided by rows where *both* source and target were initially correct and the source attack succeeded.
- **Reproducibility Controls:** Deterministic `SEED = 42` (`src/utils/seed.py`), CPU-compatible PyTorch defaults (`2.14.1+cpu`), `allow_pickle=False` on every `np.load`, `weights_only=True` on PyTorch loads, and gitignored `models/` / `data/processed/` / `data/adversarial/` directories.

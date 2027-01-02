# Model Card — Baseline Candidates (`cpu_candidate_v1` & `owner-baseline-run-01`)

**Release:** `v1.0.0 · Sprint 16` · **Card status:** `candidate_exploratory` (`baseline_frozen: false`)
**Primary domain:** Static Windows PE malware classification (EMBER2018 v2, `2,381` numeric features)
**Evidence sources:** [`docs/results/sprint4_m1_attempt.json`](../results/sprint4_m1_attempt.json) · [`docs/data/manifests/ember2018.json`](../data/manifests/ember2018.json) · [`docs/results/sprint13_inference_latency.json`](../results/sprint13_inference_latency.json)

> **Two-Domain Reset Update (Colab Pro GPU, `feat/colab-two-domain-reset`):** In the subsequent Phase 1 GPU evaluation ([`sprint8_phase1_report.md`](../sprint8_phase1_report.md)), **`LightGBM` passed M1** (**`94.6711%`** op-val → **`96.8565%`** single-shot official `200,000`-row test, `ROC-AUC 0.99355`, `FPR 3.00%`; [`ember_m1_gbdt_test_once.json`](../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json)), while `HistGBDT` hit `93.5200%` op-val and PyTorch neural candidates stayed `< 93%` (`91.2178%` GPU / `90.0533%` regularized). Because `src/models/frozen.py` enforces `FrozenBaseline(..., require_frozen=True)` for differentiable PyTorch `baseline_v1` bundles, `POST /predict`, `POST /upload`, and `GET /v1/baseline` intentionally remain **HTTP `503`**. The historical CPU/owner-GPU cards below are preserved verbatim for auditability.
>
> **Historical M1 PyTorch Freeze Gate Status — BLOCKED (`blocked_validation_accuracy`)**
>
> Neither full-data baseline candidate cleared the predeclared **93.0000%** operating-validation accuracy freeze gate:
> - **Best historical GPU candidate (`owner-baseline-run-01`):** **`92.5778%`** (`0.97093` ROC-AUC, `−0.4222 pp` vs. `93%`)
> - **Local CPU reference candidate (`cpu_candidate_v1`):** **`90.9467%`** (`0.97102` ROC-AUC, `−2.0533 pp` vs. `93%`)
>
> The official **`200,000`-row EMBER2018 test split remains unopened** (`test_evaluated: false`, `test_metrics: null`). `FrozenBaseline(..., require_frozen=True)` stays strictly enforced on `POST /predict` and `POST /upload`, failing closed with HTTP `503`. All downstream Sprint 5–16 evaluations reuse `cpu_candidate_v1` strictly on a **`candidate_exploratory`** basis.

---

## 1. Model Identity & Provenance

### 1.1 Local CPU Candidate (`cpu_candidate_v1`) — Reference Model for Sprints 5–13

| Field | Value (from `sprint4_m1_attempt.json`) |
|---|---|
| Local bundle path (gitignored) | `models/sprint4/cpu_candidate_v1` |
| `model_version` | `sprint4_candidate` |
| `status` | `blocked_validation_accuracy` (`baseline_frozen: false`) |
| Architecture | `TabularMLP` (`2381 → 1024 → 512 → 128 → 1`) |
| Optimizer / Schedule | `adamw`, `lr=0.0003`, `weight_decay=0.02`, `dropout=0.3`, `grad_clip=1.0`, `cosine` LR, `batch_size=512` |
| Selection rule | Minimum selection NLL; first trial wins ties |
| Selected trial / epoch | Trial `1` (out of 4), Epoch `1` (of 8 max), `training_seconds=1100.65` |
| Temperature scaling | `temperature = 1.3654655146026624` (calibration partition, `n=22,500`) |
| Operating threshold (95% target TPR) | `0.1721130078528367` (default eval threshold `0.5`) |
| Preprocessing | `signed-log1p-standardize-v1` (fit on `train` split only; `train_raw_max_abs = 4294967296.0`) |
| Seed / Runtime | `seed=42`, Python `3.11.16`, PyTorch `2.14.1+cpu`, NumPy `1.26.4`, CPU (`4` threads) |
| MLflow run ID | `e7ea5d19c9f3469ca383255bbe7a2424` |
| Code revision | `52aa062f330a1902518ee2fa0d6a7ba70ae058ed` |
| Generated at | `2026-12-31T21:29:08.782064+00:00` |

**SHA-256 Digests (`cpu_candidate_v1`):**

| Artifact | SHA-256 | Size (bytes) |
|---|---|---:|
| Bundle digest (`bundle_sha256`, per S8/S9 records) | `fe51af75a4067e30fdefb6ec1b1015fe41494128eb580a24f597ddf4dee668cb` | — |
| `weights.pt` | `628af28e63e5aa4f5a705e8e3ae574132936306fd71936efeb291e9c084bb50e` | `12,152,862` |
| `scaler.npz` | `455134a7ee5ef6a8275a4ac242b995ccf7bf9e8524c185bbb781e9cc9a8ff41e` | `38,600` |
| `features.json` (`feature_schema_sha256`) | `2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1` | `43,137` |
| `preprocessing_sha256` | `18314d68ea1d7f587f54c67d482d7a80cea370e21d22fff541513d70b522181d` | — |
| `manifest_sha256` (EMBER2018 source) | `53643be4950cab02d5230a227dfde4d809d0438c69c9a16811d0a30edc01d84f` | — |
| TorchScript trace (`cpu_candidate_v1.torchscript.pt`) | `fb96033daa7ea0d164b4c98af82cabc214fa10077010477ec72611f5ea8af532` | `12,176,180` |

### 1.2 Historical GPU Candidate (`owner-baseline-run-01`)

| Field | Value (historical Sprint 6 GPU follow-up) |
|---|---|
| Local bundle path (not present on clean checkout) | `models/sprint4/owner-baseline-run-01/bundle.json` |
| Hardware / Runtime | GTX 1660 SUPER, PyTorch `2.5.1+cu121` (evaluated on CPU) |
| Code revision | `8c4fef1` |
| Selected trial / epoch | MLP trial index `2`, epoch `4`, `seed=42` (`510,000` train rows) |
| Operating-validation accuracy (`threshold=0.5`, `n=22,500`) | **`92.5778%`** (F1 `0.94068`, ROC-AUC `0.97093`) |
| Status | `blocked_validation_accuracy` (below `93.0000%` gate; official test unopened) |

*(Prior earlier candidate: `92.1778%` operating-validation accuracy.)*

---

## 2. Training & Evaluation Data

Both candidates use the clean-room **EMBER2018 v2** chronological split (`docs/data/manifests/ember2018.json`, `seed=42`, zero cross-split SHA-256 duplicates, zero label conflicts):

| Partition | Rows | Label `0` (Benign) | Label `1` (Malicious) | Date Range (`appeared`) | Index SHA-256 (first 16) |
|---|---:|---:|---:|---|---|
| `train` | `510,000` | `267,626` | `242,374` | `2006-12` – `2018-09` | `3490adb8bbb3c417` |
| `val` — `selection` (50%) | `45,000` | — | — | `2018-09` – `2018-10` | `6b655dc471395c55` |
| `val` — `calibration` (25%) | `22,500` | — | — | `2018-09` – `2018-10` | `378a5c9e5ca2264c` |
| `val` — `operating` (25%) | `22,500` | — | — | `2018-09` – `2018-10` | `c921a0f7275e2679` |
| `test` (**UNOPENED**) | `200,000` | `100,000` | `100,000` | `2018-11` – `2018-12` | — |

Unlabeled rows (`label=-1`, `200,000` in raw train JSONL) are excluded from supervised training and validation. Phase 2 comparisons use a locked `256`-row subset of the operating-validation partition (`cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`, `92` benign / `164` malicious).

---

## 3. Quantitative Performance (`cpu_candidate_v1`)

### 3.1 Calibration (`n=22,499`–`22,500`) & Operating-Validation (`n=22,500`) Splits (`sprint4_m1_attempt.json`)

| Split / Operating Point | Threshold | Accuracy | Precision | Recall | F1 | FPR | ROC-AUC | Log Loss | Brier | CM `[[TN, FP], [FN, TP]]` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Calibration (`before` cal.) | `0.5000` | `90.9467%` | `96.47%` | `89.12%` | `0.9265` | `5.81%` | `0.9711` | `0.2531` | `0.0712` | `[[7623, 470], [1567, 12840]]` |
| Calibration (`after` cal., `T=1.3655`) | `0.5000` | `90.9467%` | `96.47%` | `89.12%` | `0.9265` | `5.81%` | `0.9711` | `0.2397` | `0.0703` | `[[7623, 470], [1567, 12840]]` |
| Operating `validation_metrics` | `0.5000` | `90.9467%` | `96.38%` | `89.21%` | `0.9266` | `5.96%` | `0.9710` | `0.2403` | `0.0710` | `[[7612, 482], [1555, 12851]]` |
| Operating 95%-TPR point | `0.1721` | `89.9244%` | `89.84%` | `95.00%` | `0.9235` | `19.11%` | `0.9710` | — | — | `[[6547, 1547], [720, 13686]]` |

*Note on Trial 3:* Within the same 4-trial CPU search, Trial 3 (`hidden=[512, 256, 128]`, `lr=0.0008`, `dropout=0.25`, `weight_decay=0.01`, best epoch `4`) reached **`92.7067%`** selection accuracy (`0.97290` ROC-AUC), but had higher selection NLL (`0.26240` vs. Trial 1's `0.25878`) and therefore was **not** selected by the predeclared minimum-NLL rule.

### 3.2 Locked Phase 2 Cohort (`n=256`) — Clean & Adversarial Baseline

| Evaluation (`phase2-ember2018-val256-v1`) | Accuracy | Benign FPR | ASR | Note |
|---|---:|---:|---:|---|
| Clean (`threshold=0.5`, CM `[[86, 6], [16, 148]]`) | `91.41%` | `6.52%` | — | F1 `0.9308`, ROC-AUC `0.9703` |
| 18-feature scalar policy `PGD-10` (`ε=0.10`, adapt.) | `90.62%` (`90.625%`) | — | — | `232/256` (`−0.38 pp` vs. `91%` M4 target) |
| Diagnostic unconstrained `L∞` `FGSM` (`ε=0.10`, adapt.) | `7.03%` | — | — | All 2,381 features (not PE-realizable) |
| Diagnostic unconstrained `L∞` `PGD-10` (`ε=0.10`, adapt.) | `5.47%` | — | — | CM `[[12, 80], [162, 2]]` |
| Diagnostic raw-logit `CW-L2` (`steps=40`) | `8.98%` | — | — | Sprint 12 probe (`c=10.0`; Sprint 10 soft probe used `c=1.0`: `63.67%`) |
| `tabular_cnn` transfer `PGD-10` (`ε=0.10`) | `87.50%` | — | — | Cross-architecture transfer |

### 3.3 CPU Inference Latency (`sprint13_inference_latency.json`)

Measured on `Linux-7.0.0-48-generic-x86_64-with-glibc2.43`, Python `3.11.16`, PyTorch `2.14.1+cpu` (`6` threads), synthetic `float32` tensors, `warmup=10`, `iterations=50`, forward pass only (no disk I/O):

| Runtime | Batch Size | p50 (ms) | p95 (ms) | p99 (ms) | Throughput (rows/s) | Parity (`max \|Δ logit\|`) |
|---|---:|---:|---:|---:|---:|---:|
| Eager PyTorch | `1` | `1.1914` | `1.3512` | `1.3832` | `832.69` | — |
| TorchScript (`trace`) | `1` | `1.0000` | `1.0241` | `1.1026` | `995.00` | `0.0` (`16` samples) |
| TorchScript (`trace`) | `8` | `1.7100` | `1.8345` | `1.8720` | `4690.16` | `0.0` |
| TorchScript (`trace`) | `32` | `2.1350` | `2.4979` | `2.9419` | `14759.25` | `0.0` |

*ONNX export:* `skipped_missing_dependency` (`onnx` not installed in pinned serving environment).

---

## 4. Intended Use, Prohibited Use & Limitations

- **Intended use:** Offline academic research, reproducible baseline comparison for adversarial ML experiments (`candidate_exploratory`), and read-only dashboard replay of recorded EMBER2018 feature-space runs.
- **Prohibited use:** Production malware gating, automated endpoint blocking, security-critical incident triage, legal/attribution decisions, or bypassing `FrozenBaseline(..., require_frozen=True)` to expose `/predict` or `/upload` on `<93%` candidate weights.
- **Known limitations:**
  1. **Temporal staleness:** Trained solely on EMBER2018 PE metadata (`2006–2018`); modern packers, compilers, and malware families are out of distribution.
  2. **Extreme vulnerability to dense white-box perturbations:** Accuracy drops from `91.41%` to `5.47%` under unconstrained `L∞` `PGD-10` (`ε=0.10`).
  3. **Feature-space only:** No Windows PE binary execution, rewrite, or coupled structural verification (`problem_space_validated: false`).
  4. **Multi-domain coverage:** `CIC-IDS-2017` is active as the Phase 2 defense domain (`docs/phase2_cicids_report.md`, `77` deduplicated flow features across `stratified`, `chronological_per_file`, and `day_holdout`).
  5. **Legacy export caveat:** TorchScript tracing emits a PyTorch `2.14.1+cpu` `FutureWarning` favoring `torch.export`/`torch.compile` in future releases.

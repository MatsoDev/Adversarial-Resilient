# Final Threat Analysis — Adversarial-Resilient Security Models

**Document ID:** `final-threat-analysis` · **Evidence stage:** `candidate_exploratory` (two-domain Colab Pro GPU reset on `feat/colab-two-domain-reset`)
**Primary sources:** [Threat model v1.0](../threat_model_v1.0.md) · [Phase 1 Report (`EMBER2018`)](../sprint8_phase1_report.md) · [Phase 2 Report (`CIC-IDS-2017`)](../phase2_cicids_report.md) · [Sprint 13 latency report](../sprint13_report.md) · [Security audit](SECURITY_AUDIT.md).

> **Two-Domain Gate & Archive Posture**
> - **Phase 1 (`EMBER2018`):** `LightGBM` passed M1 (`94.6711%` op-val → **`96.8565%` single-shot official `200,000`-row test**), while PyTorch neural candidates stayed `< 93%` (`91.2178%` GPU / `92.18%` extended / `90.9467%` CPU). FastAPI `POST /predict`, `POST /upload`, and `GET /v1/baseline` therefore keep `FrozenBaseline(..., require_frozen=True)` returning **HTTP `503`** for differentiable PyTorch `baseline_v1` bundles.
> - **Phase 2 (`CIC-IDS-2017`):** Full deduplicated `77`-dim suite banked across `stratified`, `chronological_per_file`, and `day_holdout` splits. Prior single-domain `EMBER2018` Phase 2 artifacts (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`, `defense_sprint*.json`) are retired from `main` and preserved at Git tag `archive/ember-only-v1`.

---

## 1. System Scope & Trust Boundaries

- **Domain 1 — Static PE malware (`EMBER2018 v2`):** `2,381` numeric features (`signed-log1p-standardize-v1`, `SEED=42`), clean-room vectorized, SHA-256 manifested.
- **Domain 2 — Network intrusion detection (`CIC-IDS-2017`):** `77` numeric flow features across three split strategies (`stratified`, `chronological_per_file`, `day_holdout`), deduplicated at `float32` precision.
- **Serving architecture:** Loopback-bound FastAPI JSON API (`api/main.py`, `api/artifacts.py`, `api/prediction.py`) with `--no-proxy-headers --no-server-header`, SQLite batch audit history (`data/external/prediction_history.sqlite3`), and optional local MLflow tracking (`MLFLOW_ALLOW_FILE_STORE=true`). The former `/dashboard/` UI has been removed.
- **Offline execution boundary:** Model training, attack generation (ART/CleverHans), surrogate transfer, and TorchScript export run strictly offline; **no HTTP endpoint triggers training, attack crafting, arbitrary file loading, or live malware/PCAP execution**.

---

## 2. What the System Defends (Measured Evidence)

### 2.1 Phase 1 (`EMBER2018`) — Baseline, Attacks & Converged Surrogate Transfer
From [`sprint8_phase1_report.md`](../sprint8_phase1_report.md) and `docs/results/phase1_ember_gpu/`:
- **`LightGBM` M1 test gate:** `96.8565%` accuracy, `0.9685` F1, `0.99355` ROC-AUC, `3.00%` FPR (`cm=[[96999, 3001], [3286, 96714]]`, `0.0728 ms/row` CPU).
- **CleverHans `4.0.0` cross-check (`n=256` pilot):** `13/13` configs `completed`; unconstrained `CW-L2` dropped from `20.70%` to `0.00%` under the 18-feature scalar policy.
- **Multi-seed constrained attacks (`n=1,000 × 3` seeds):** White-box `FGSM` mean ASR `0.04%–0.33%`, `PGD-10` `0.11%–0.22%`, `PGD-20 ε=0.20` `0.29%`, `CW-L2` `0.00%`. Even with a converged `TabularCNN` surrogate (`86.7733%` op-val, `+13.15 pp` over retired 1-epoch `73.62%`), `CNN → MLP` transfer ASR stayed `0.00%–0.07%` (conditional `0/7`, `0/4`, `0/2`).

### 2.2 Phase 2 (`CIC-IDS-2017`) — Adaptive Defense Suite
From [`phase2_cicids_report.md`](../phase2_cicids_report.md) and `docs/results/phase2_cicids_gpu/`:
1. **Madry adversarial training (`10` epochs, `n=1,000 × 3` seeds):**
   - `stratified`: `mlp_clean → hardened_mlp` lifted unconstrained `L∞ PGD-10 ε=0.2` from **`60.07%` → `67.23%`** (`+7.16 pp`), `ε=0.5` from `15.03%` → `23.47%` (`+8.44 pp`), and `CW-L2` from `13.90%` → `16.90%`; policy attacks stayed `≥ 99.83%`.
   - `chronological_per_file`: `hardened_mlp` reached `99.53%–99.67%` policy accuracy, `87.70%` unconstrained `PGD-10 ε=0.2`, `38.03%` at `ε=0.5`, and `30.97%` `CW-L2`.
2. **Input sanitization & standalone pickle-free detector (`sanitizer_only`):**
   - Clean `hardened_mlp` (`n=1,000`): `100.00%` raw / no-DAE → `99.80%` full (`+DAE`, `0.12%` FPR) on `stratified`; `99.80% → 99.70% → 99.30%` (`0.32%` FPR) on `chronological_per_file`.
   - Dense `L∞`, `CNN` transfer, and adaptive `BPDA`: **`0.9916–1.0000` ROC-AUC** (`98.9–100.0%` TPR) at `0.7%` (`stratified`) / `3.6%` (`chronological_per_file`) clean detector FPR.
   - Unseen `CW-L2` logit-margin: **`0.9106–0.9464`** (`stratified`) / **`0.8625–0.8659`** (`chronological_per_file`).
3. **Fail-closed 8-config `DefensePipeline` & verdict separation:**
   - `fail_closed_missing_detector_passed: True` on both splits (missing detector emits `status="error"` and `final_label="Unavailable"`, never `Benign`).
   - On `stratified` `aLinf`, `full_stacked_nodae` routes **`933/1,000`** flows to `Suspicious` (`0/67/933/0`) and `full_stacked_dae` routes **`852/1,000`** (`0/148/852/0`) — enforcing **`Alert ≠ Malware/Attack`**.
4. **Operational & API integrity controls:**
   - Bearer auth (`PREDICTION_API_TOKEN ≥ 32` chars, constant-time compare), `30 req/60 s` per-socket-peer budget (`--no-proxy-headers`), `2 MiB` / `15 s` streaming limits, `weights_only=True`, `allow_pickle=False` on every `np.load`, POSIX `0o600` SQLite permissions, CSV formula neutralization, PDF literal escaping, and centralized SHA-256 verification (`src/defenses/integrity.py`).

---

## 3. What the System Does NOT Defend & Known Weaknesses

1. **Severe cross-day generalization drop on `CIC-IDS-2017` (`day_holdout`):**
   - Holding out `Friday-PM` (DDoS + PortScan) collapses test accuracy from `> 99.4%` (`stratified` / `chronological_per_file`) to **`67.5915%` (`tabular_mlp`)**, **`67.5846%` (`tabular_cnn`)**, **`67.4796%` (`hist_gbdt`)**, and **`48.2700%` (`lightgbm`, `F1=0.0037`)**. In-distribution accuracy dramatically overstates unseen-attack generalization (Engelen et al., 2021).
2. **Defensive distillation collapse (rejected):**
   - `T=20 → 1` shrank mean input gradients (`T=1`: `0.0000`, `T=20`: `0.0002`) yet broke under adaptive `CW-L2` (`15.80%` `stratified`, `28.70%` `chronological_per_file`) and `PGD-10` (`50.70%` / `53.80%`).
3. **Standalone detector blind spot on sparse policy edits:**
   - `policy_cw_l2` scores **`0.5043` / `0.5002` ROC-AUC** (`0.9–4.0%` TPR); `policy_pgd10_eps0p2` scores `0.7423` full / `0.5145` no-DAE (`stratified`) and `0.6372` / `0.4829` (`chronological_per_file`).
4. **White-box detector-evading joint attacks (untested):**
   - Attacks jointly optimizing `L_adv = L_clf − λ·score_det` were **not** evaluated; `0.9916–1.0000` AUC against classifier-only BPDA must not be extrapolated to detector-aware adversaries.
5. **PyTorch `EMBER2018` temporal/base-rate shift overfitting:**
   - All 3 neural MLP architectures in `ember_m1_nn_gpu_v1.json` peaked at epoch 1 (`train_loss` `0.161 → 0.031` while `sel_nll` `0.259 → 0.535`), preventing a PyTorch `baseline_v1` freeze.
6. **Out-of-scope attack classes:**
   - Query-only black-box attacks (`AML.T0043.001`: HopSkipJump, ZOO), training-time poisoning/backdoors, live executable rewriting, and PCAP packet crafting remain out of scope.

---

## 4. Feature-Space vs. Problem-Space Realism Gap

Consistent with [Threat model v1.0 §5](../threat_model_v1.0.md#5-capabilities--constraints):

| Domain | Layer 1 (Scalar Bounds) | Layer 2 (Coupled Consistency) | Layer 3 (Artifact Realizability) | Layer 4 (Runtime Behavior) |
|---|---|---|---|---|
| `EMBER2018` (`18` scalar features) | `reviewed_scalar_feature_space` | **`not_established`** | **`not_established`** (no PE rewrite) | **`not_established`** |
| `CIC-IDS-2017` (`26` scalar features) | `0` violations vs. `2,830,743` raw rows | **`not_established`** (`coupled_rate_features_enforced: false`) | **`not_established`** (no PCAP rewrite) | **`not_established`** |

`problem_space_validated: false` applies across both domains. Unconstrained `L∞` probes are strictly diagnostic stress tests.

---

## 5. Framework Alignment — MITRE ATLAS v5.6.0 & OWASP ML Top 10 (2023 Draft)

| Framework ID | Classification | Status in Repository |
|---|---|---|
| `AML.T0043` | Craft Adversarial Data | In scope (feature-space only, both domains). |
| `AML.T0043.000` | White-Box Optimization | Measured (`FGSM`, `PGD`, `CW-L2`, `BPDA-PGD-10`). |
| `AML.T0043.002` | Black-Box Transfer | Measured (`EMBER` converged `CNN → MLP`; `CIC-IDS` 3×3 intra-ensemble). |
| `AML.T0015` | Evade AI Model | Applies **only** to evasion subset (`y=1 → 0`), **not** PE/PCAP-verified. |
| `AML.T0044` | Full AI Model Access | Assumed for white-box target/source runs; no theft claimed. |
| `AML.T0005` | Create Proxy AI Model | Contextual note only (shared public datasets; no extraction attack run). |
| `AML.T0043.001` | Black-Box Optimization (HSJ/ZOO) | **Explicitly excluded** (not implemented, not run). |
| `ML01:2023` | Input Manipulation Attack | Primary OWASP ML umbrella covering white-box and transfer runs. |
| `ML07:2023` | Transfer Learning Attack | **Explicitly excluded** (adversarial replay ≠ fine-tuning transfer). |

---

## 6. Application, Infrastructure & Supply-Chain Residual Risks

| ID | Surface | Severity (if exposed) | Status / Mitigation & Remaining Gap |
|---|---|---|---|
| R-01 | Unauthenticated artifact & MLflow endpoints | **High** (if exposed) | Mitigated by loopback-bound Uvicorn (`127.0.0.1`, `--no-proxy-headers`) and trusted-host validation. Remote access **requires** external TLS, multi-user auth, and distributed rate limiting. |
| R-02 | `Pillow==13.0.0` (`CVE-2026-137940`) | **Low** (unreachable, waived) | Upstream-unfixed (`Fix Versions: none`); `PIL`/`Pillow`/`ImageMath` are never imported in API paths. Scoped waiver in `Makefile` (`--ignore-vuln CVE-2026-137940`). |
| R-03 | Shared local SQLite DB (`prediction_history.sqlite3`) | **Low–Medium** | Capped at 100 batches; POSIX `0o600`; parameterized SQL; `schema_migrations` (`v1`); single shared bearer token across callers. |
| R-04 | Single-process rate limiter (`30 req/60 s`) | **Low** | In-memory 1024-peer LRU per router/process; restarts reset windows; not distributed. |
| R-05 | Transitive dependency locking & PyTorch audit gap | **Medium** | No hash-pinned lockfile for transitive PyPI wheels; `requirements-torch.txt` `+cpu` wheels require manual advisory monitoring. |
| R-06 | Legacy `torch.jit.trace` deprecation & missing ONNX | **Low** | PyTorch `2.14.1+cpu` emits `FutureWarning`; `onnx` export is `skipped_missing_dependency`. |
| R-07 | Missing isolated-lab PE/PCAP validation & live pentest | **Research gap** | Synthetic tests and static scans do not replace an independent pentest or isolated-lab PE/PCAP transformation audit. |

---

## 7. Sign-Off Posture

1. **Keep `FrozenBaseline(..., require_frozen=True)` enforced** (HTTP `503`) for `EMBER2018` PyTorch `baseline_v1` until a differentiable neural model clears `93%` (while clearly documenting `LightGBM`'s `96.8565%` single-shot test win).
2. **Report `day_holdout` alongside `stratified` and `chronological_per_file`** so `CIC-IDS-2017` results never conceal unseen-attack-day collapse (`48.27%–67.59%`).
3. **Reject defensive distillation** and **preserve `Alert ≠ Malware/Attack`** + **`unavailable != clean`** across APIs, docs, and defenses.
4. **Before non-loopback deployment:** add TLS + external multi-user auth + distributed rate limiting, and remove the `CVE-2026-137940` waiver once upstream `Pillow` fixes it.

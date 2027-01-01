# Final Threat Analysis — Adversarial-Resilient Security Models

**Document ID:** `final-threat-analysis` · **Milestone:** M5 (Sprint 14 Feature Freeze) · **Date:** 2027-01-01
**Evidence stage:** `candidate_exploratory` (`baseline_frozen: false`)
**Primary sources:** [Threat model v1.0](../threat_model_v1.0.md) · [Comparison Report v1](../comparison_report_v1.md) · [Sprint 10 M3 report](../sprint10_report.md) · [Sprint 11 report](../sprint11_report.md) · [Sprint 13 report](../sprint13_report.md) · [Security audit](SECURITY_AUDIT.md).

> **M1 Freeze Gate Status:** M1 remains **blocked** at **92.5778%** GPU / **90.9467%** CPU full operating-validation accuracy (< **93.0000%** freeze gate). The official EMBER2018 test split remains **unopened**. `FrozenBaseline(..., require_frozen=True)` stays enforced on `POST /predict` and `POST /upload`, failing closed with HTTP `503`. All Sprint 9–14 defense evaluations reuse candidate/exploratory bundles under locked cohort `phase2-ember2018-val256-v1` (`n=256`, `92` benign / `164` malicious, `cohort_indices_sha256: 44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`).

---

## 1. System Scope & Trust Boundaries

- **Active research domain:** Static Windows PE malware classification over EMBER2018 v2 `2,381`-dimensional numeric feature vectors (`signed-log1p-standardize-v1`, `SEED=42`).
- **Secondary domain (excluded):** Network intrusion detection (`CIC-IDS-2017`) is inactive (`secondary_domain: "inactive_no_trained_ids_evidence"`); no IDS model, attack run, or PCAP endpoint exists.
- **Serving architecture:** FastAPI service (`api/main.py`, `api/artifacts.py`, `api/prediction.py`) with bilingual (EN/AR) plain HTML/CSS/JS dashboard (`dashboard/web/`), SQLite batch audit history (`data/external/prediction_history.sqlite3`), optional local MLflow tracking, and read-only `./models:/app/models:ro` Docker Compose mounts.
- **Offline execution boundary:** Model training, attack generation (ART/CleverHans), surrogate transfer, and TorchScript export execute strictly offline; **no HTTP endpoint triggers training, attack crafting, arbitrary file loading, or live executable execution**.

---

## 2. What the System Defends (Measured Evidence)

All numbers below come directly from committed JSON reports on the locked 256-row operating-validation cohort (`docs/results/defense_sprint9_hardened_v1.json`, `defense_sprint10_m3.json`, `defense_sprint11_sanitizer_detector.json`, `defense_sprint12_comparison_v1.json`):

1. **Dense unconstrained white-box `L∞` evasion (diagnostic probe, all 2,381 features, `ε=0.10`):**
   - **Undefended baseline (`cpu_candidate_v1`):** `91.41%` clean → `5.47%` PGD-10 (`94.02%` ASR), `7.03%` FGSM (`92.31%` ASR), `8.98%` raw logit-margin CW-L2.
   - **Madry adversarial training (`hardened_v1`, Sprint 9):** `81.64%` clean → `63.28%` adaptive PGD-10 (**+57.81 pp** vs attacked baseline), `65.23%` FGSM, `73.83%` logit CW-L2 (clean benign FPR rises from `6.52%` to `17.39%`).
   - **Recommended stacked pipeline (`full_stacked_nodae`, Sprint 12):** `80.86%` clean (`17.39%` benign FPR) → **`65.23%` adaptive BPDA-PGD-10** (**+59.77 pp** vs attacked baseline), `68.75%` FGSM, **`75.00%` logit CW-L2**, and **`100.00%` dense-attack detection** (`1.56%` clean detector FPR) at `1.038 ms/sample` CPU.
   - **Verdict separation invariant:** On attacked dense PGD-10/BPDA inputs, `detector_only`, `full_stacked_nodae`, and `full_stacked_dae` leave **0** adversarial samples silently labeled `Benign` (benign-classified rows with alerts surface `final_label="Suspicious"` without mutating `classifier_verdict` to `Malware`).
2. **Unseen dense attack families & cross-architecture transfer (`detector_v1`, Sprint 11–12):**
   - Unseen `tabular_cnn` transfer FGSM/PGD-10 (`ε=0.10`): **AUC `1.0000` / TPR `100.00%`** at `1.56%` clean FPR.
   - Unseen logit-margin CW-L2 (`steps=40`): **AUC `0.9550` / TPR `91.41%`** (full sanitizer) and **`0.9571` / `91.41%`** (no-DAE) against baseline attacks; **AUC `0.9076` / TPR `82.03%`** against hardened attacks (`1.56%` clean FPR).
   - Cross-architecture ensemble diversity (Sprint 10): `hardened_mlp` + `tabular_cnn` + non-differentiable `hist_gbdt` yields **28.91%** clean disagreement; cross-family transfer ASR is `2.39%–19.11%` vs `92.09%` same-model white-box ASR on `tabular_cnn` (`hist_gbdt` non-differentiable source marked `n/a_non_differentiable`).
3. **Fail-closed operational & API integrity (Sprints 4–14):**
   - Missing, tampered, or failing pipeline stages return `status="error"` and `final_label="Unavailable"` (never `Benign`); missing detector bundles return `detector_status="unavailable"` and `detector_alert=null` (never `clean` or `false`).
   - Strict bearer auth (`PREDICTION_API_TOKEN` ≥ 32 chars, constant-time compare), `30 req/60 s` per-socket-peer budget (`--no-proxy-headers`), `2 MiB` / `15 s` streaming limits, `weights_only=True`, `allow_pickle=False` on every `np.load`, POSIX `0o600` SQLite permissions, CSV formula neutralization, PDF literal escaping, and self-only browser CSP.

---

## 3. What the System Does NOT Defend & Known Weaknesses

1. **Below M4 91% robustness target:**
   - Primary 18-feature scalar policy (adaptive PGD-10, `ε=0.10`): best measured accuracy is **`90.62%`** (`undefended_baseline` / `detector_only`, `-0.38 pp` below 91%); `full_stacked_nodae` achieves **`80.47%`**.
   - Diagnostic unconstrained `L∞` PGD-10 / BPDA (`ε=0.10`): best measured accuracy is **`68.75%`** (`full_stacked_dae`, at unacceptable `52.17%` clean benign FPR), `67.19%` (`ensemble_only`), and **`65.23%`** (`full_stacked_nodae`) — **`-22.25 pp` to `-25.77 pp` below 91%**.
2. **Global residual detector blind spot on sparse 18-feature scalar-policy attacks (Sprint 11–12):**
   - Because `detector_v1` aggregates global reconstruction/bound residuals across all `2,381` coordinates, sparse perturbations restricted to the 18 SS-A/SS-C reviewed scalar features produce negligible global shift:
     - `policy_fgsm_eps0p1` (Sprint 11): **AUC `0.5112` / TPR `1.95%`** (`0.5118 / 2.34%` no-DAE).
     - `policy_pgd_eps0p1_i10` (Sprint 11): **AUC `0.5153` / TPR `1.56%`** (`0.5109 / 2.34%` no-DAE).
     - `policy_cw_l2_i20_bs3` (Sprint 11): **AUC `0.4998` / TPR `1.56%`** (`0.4993 / 2.34%` no-DAE).
     - `18-feat policy PGD-10` on `hardened_v1` (Sprint 12): **AUC `0.5058` / TPR `2.34%`**.
     - Even adding classifier-side prediction squeezing (`|p_raw - p_san|`) only lifted TPR to `3.91%–4.69%`.
   - **Impact:** Sparse policy-constrained attacks are effectively invisible to `detector_v1` (AUC ≈ chance `0.50–0.52`).
3. **White-box detector-evading adaptive attacks (untested):**
   - No adaptive adversary jointly optimizing against *both* classifier loss and sanitizer-residual minimization (`L_adv = L_clf - λ·score_det`) was evaluated in Sprints 9–12. High detection rates against classifier-only BPDA (`100.00%`) must **not** be extrapolated to detector-aware adversaries.
4. **No-DAE sanitization alone provides near-zero adaptive resilience:**
   - `sanitizer_only_nodae` (`clip+iqr_clamp+squeeze`) preserves `6.52%` clean FPR (`89.06%` clean acc) but collapses to **`7.42%`** under adaptive BPDA-PGD-10 (`+1.95 pp` vs undefended `5.47%`).
5. **Bottleneck DAE clean-FPR cost (unacceptable for default deployment):**
   - While the 4-epoch bottleneck `DenoisingAutoencoder` lifts BPDA-PGD-10 accuracy to `50.00%` (`cpu_candidate_v1`), `69.14%` (`hardened_v1`), and `68.75%` (`full_stacked_dae`), global reconstruction drift (`L2 mean = 35.35` on clean inputs) explodes benign clean FPR:
     - `cpu_candidate_v1 + DAE`: **`33.70%`** FPR (`73.44%` clean acc, `-17.97 pp`).
     - `hardened_v1 + DAE`: **`39.13%`** FPR (`72.27%` clean acc).
     - `full_stacked_dae`: **`52.17%`** FPR (`+45.65 pp` vs baseline `6.52%`, `73.83%` clean acc).
   - **Decision:** Keep DAE **disabled** on the default classification path until retrained with stronger regularization/epochs.
6. **Out-of-scope attack classes:**
   - Query-only black-box attacks (`AML.T0043.001`: HopSkipJump, ZOO) are **not implemented and not run**.
   - Training-time data poisoning / backdoors, supply-chain compromise of raw EMBER archives, live malware execution/packing, and active HTTP model-extraction defenses beyond bearer auth + rate limits remain out of scope.

---

## 4. Adaptive Evaluation, BPDA & Gradient-Masking Findings

Sprint 10 and Sprint 12 explicitly separated non-adaptive replay from fresh adaptive optimization to expose obfuscated gradients (Athalye et al. / Carlini & Wagner criteria):

| Configuration | Non-Adapt. L∞ PGD-10 | Adaptive L∞ / BPDA | Replay − Adaptive Gap | Verdict |
|---|---:|---:|---:|---|
| `undefended_baseline` | 5.47% | 5.47% | +0.00 pp | Baseline reference |
| `adv_trained_only` (`hardened_v1`) | 72.27% | 63.28% | **+8.98 pp** | Genuine partial resilience; fresh grads drop acc ~9 pp |
| `distilled_only` (`T=20→1`) | 14.06% | **4.30%** | **+9.77 pp** | **Failed (gradient masking)** — worse than baseline |
| `ensemble_only` (3-family vote) | 68.75% | 67.19% | +1.56 pp | Diverse non-diff tree + CNN reduce proxy gap |
| `sanitizer_only_nodae` | 8.59% | 7.42% (BPDA) | +1.17 pp | **Failed** — BPDA bypasses light sanitization |
| `full_stacked_nodae` | 69.53% | 65.23% (BPDA) | +4.30 pp | **Recommended reference stack** |
| `full_stacked_dae` | 69.53% | 68.75% (BPDA) | +0.78 pp | Marginal +3.52 pp BPDA vs **+34.78 pp** FPR vs no-DAE |

### Defensive Distillation Collapse (`11.4×` Median Gradient Shrinkage)

From `docs/sprint10_report.md` / `docs/results/defense_sprint10_m3.json` (`T=20.0 → 1.0`):

- Clean input-gradient median L2 norm `||∇x||₂` shrinks **11.4×** at `T=1`: `cpu_candidate_v1` `0.060839` → `distilled_student` **`0.005324`** (`0.0%` under `1e-6`, so sign-based PGD still recovers direction).
- At `T=20`, student median gradient is `0.036065` (`mean = 0.058681`), and soft targets compress tightly (`mean = 0.5002`, `std = 0.0704`).
- Under fresh unconstrained attacks, distillation **collapses below the undefended baseline**:
  - PGD-10 (`ε=0.10`): **`4.30%`** (vs `5.47%` baseline, `63.28%` `hardened_v1`).
  - FGSM (`ε=0.10`): **`5.08%`** (vs `7.03%` baseline).
  - Unconstrained logit-margin CW-L2 (`steps=40`): **`40.62%`** (`51.85%` ASR) vs `63.67%` (`30.34%` ASR) on `cpu_candidate_v1` (`6.25%` in Sprint 12 CW-L2 probe).
- **Decision:** Defensive distillation is **dropped** from the defense stack.

---

## 5. Four-Layer Feature-Space vs. Problem-Space Realism Gap

Consistent with [Threat model v1.0 §5](../threat_model_v1.0.md#5-capabilities--constraints) and `GET /v1/threat-context` (`sprint8-reviewed-v1`):

| Layer | Status | Rationale |
|---|---|---|
| 1. Scalar feature feasibility | `reviewed_scalar_feature_space` | Bounds, integrality, monotonicity, and `max_increase` caps reviewed by SS-A/SS-C on 18 indices (`512–514`, `611–617`, `619`, `620`, `625`, `688–692`); 2,363 indices locked immutable. |
| 2. Coupled structural consistency | **`not_established`** | Normalized byte/entropy/printable histograms, section hashes, and data directories are **not** recomputed jointly. |
| 3. Executable realizability | **`not_established`** | No Windows PE binary rewrite or re-extraction performed. |
| 4. Preserved runtime behavior | **`not_established`** | No modified executable executed or functionally verified. |

Diagnostic unconstrained `L∞` probes (`2,381` features) violate even Layer 1 and are strictly stress-test evidence, **not** realizable malware evasions.

---

## 6. Framework Alignment — MITRE ATLAS v5.6.0 & OWASP ML Top 10 (2023 Draft)

Aligned with reviewed ATLAS/OWASP mappings (`GET /v1/threat-context`, `sprint8-reviewed-v1`; `atlas-data` rev `f56c1468`, `OWASP ML01:2023` rev `eb418d2b`):

| Framework ID | Classification | Status in Repository |
|---|---|---|
| `AML.T0043` | Craft Adversarial Data | In scope (parent context, feature-space only). |
| `AML.T0043.000` | White-Box Optimization | Measured (FGSM, PGD, CW-L2, BPDA-PGD-10). |
| `AML.T0043.002` | Black-Box Transfer | Measured (`cpu_surrogate_v1` → `cpu_candidate_v1`, 3×3 M3 intra-ensemble). |
| `AML.T0015` | Evade AI Model | Applies **only** to `malware_evasion` subset (`y=1 → 0`), **not** benign false-positive induction, and **not** PE-verified. |
| `AML.T0044` | Full AI Model Access | Assumed threat model for white-box target/source runs; no theft claimed. |
| `AML.T0005` | Create Proxy AI Model | Contextual note only (shared EMBER dataset; no extraction attack run). |
| `AML.T0043.001` | Black-Box Optimization (HSJ/ZOO) | **Explicitly excluded** (not implemented, not run). |
| `ML01:2023` | Input Manipulation Attack | Primary OWASP ML umbrella covering white-box and transfer runs. |
| `ML07:2023` | Transfer Learning Attack | **Explicitly excluded** (adversarial replay ≠ fine-tuning transfer). |

---

## 7. Application, Infrastructure & Supply-Chain Residual Risks

| ID | Surface | Severity (if exposed) | Status / Mitigation & Remaining Gap |
|---|---|---|---|
| R-01 | Unauthenticated artifact, dashboard & MLflow endpoints | **High** (if exposed) | Mitigated by loopback default (`${BIND_ADDR:-127.0.0.1}`), `no-new-privileges:true`, `cap_drop: ALL`, `pids_limit: 512`. Shared/remote access **requires** an external TLS reverse proxy with per-user auth & distributed rate limiting. |
| R-02 | `docker-compose.yml` `mlflow` image pin drift | **Medium** | Python manifest upgraded to `mlflow==3.19.0` (fixes `CVE-2026-53995`, `CVE-2026-150441`), while Compose remains pinned to `ghcr.io/mlflow/mlflow:v3.17.2@sha256:2cc40b320899...` because local Docker daemon is stopped (digest not guessed). Must update and run `make docker-scan` once Docker daemon is available. |
| R-03 | `Pillow==13.0.0` (`CVE-2026-137940`) | **Low** (unreachable, waived) | Upstream-unfixed (`Fix Versions: none`) CWE-190 `ImageMath` `DIV_I`/`MOD_I` `SIGFPE` crash on mode-`I` TIFF. `PIL`/`Pillow`/`ImageMath` are never imported or called in API/app request paths. Explicitly waived in `Makefile` via `--ignore-vuln CVE-2026-137940` pending upstream fix; remove flag and upgrade once fixed. |
| R-04 | Shared local SQLite DB (`prediction_history.sqlite3`) | **Low–Medium** | Capped at 100 batches; no tokens or raw 2,381-dim arrays stored; POSIX `0o600` owner-only permissions; parameterized SQL; `schema_migrations` (`v1`). Local trusted-writer assumption remains; single shared bearer token across callers. |
| R-05 | Single-process rate limiter (`30 req/60 s`) | **Low** | In-memory 1024-peer LRU per router/process; `--no-proxy-headers` prevents `X-Forwarded-For` spoofing; restarts reset windows. Not a distributed abuse control. |
| R-06 | Transitive dependency locking | **Medium** | No hash-pinned lockfile for transitive PyPI wheels; `requirements-torch.txt` isolates `+cpu` index (scanned via Trivy, not `pip-audit`). |
| R-07 | Official MLflow container privileges | **Low–Medium** | `mlflow` keeps `cap_drop: ALL` and `no-new-privileges:true`, but omits hardcoded `user:` to avoid host `./mlruns` ownership breakage. |
| R-08 | Legacy `torch.jit.trace` deprecation (Sprint 13) | **Low** | PyTorch `2.14.1+cpu` emits `FutureWarning` recommending migration to `torch.export`/`torch.compile` in future releases. `onnx` export is `skipped_missing_dependency`. |
| R-09 | Missing isolated-lab PE verification & live pentest | **Research gap** | Synthetic tests, static scans, and headless browser checks do not replace an independent penetration test or isolated-lab Windows PE transformation audit. |

---

## 8. Final Sign-Off Posture (M5 Feature Freeze)

1. **Keep the M1 93% freeze gate strictly enforced.** Do not expose `/predict` or `/upload` on candidate bundles (`92.5778%` GPU / `90.9467%` CPU).
2. **Use `full_stacked_nodae` as the documented reference Phase 2 architecture** (`80.86%` clean, `17.39%` FPR, `65.23%` BPDA-PGD-10, `75.00%` logit CW-L2, `100.00%` dense detection at `1.56%` FPR). Never enable defensive distillation or the 4-epoch DAE on the default classification path.
3. **Never conflate detector alerts with malware verdicts or missing detectors with `"clean"`.** Always preserve `detector_status: "unavailable"` / `null` and the advisory *"An adversarial alert does not prove malware."*
4. **Before any non-loopback deployment:** add TLS + external multi-user auth + distributed rate limiting, refresh the Compose MLflow digest to `v3.19.0+` and pass `make docker-scan`, and upgrade `Pillow` (removing the scoped `--ignore-vuln CVE-2026-137940` waiver in `Makefile`) once an upstream fix lands.

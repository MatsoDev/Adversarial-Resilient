# Chapter 7 — Threat Analysis, Limitations, Supply-Chain Risks & Ethics

**Owner:** SS-C (Threat Analysis & Documentation Lead) · **Milestone:** M6 Draft (`candidate_exploratory`)
**Authoritative sources:** [`docs/threat_model_v1.0.md`](../threat_model_v1.0.md), [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md), [`docs/security/SECURITY_AUDIT.md`](../security/SECURITY_AUDIT.md), [`docs/sprint6_mappings.md`](../sprint6_mappings.md).

---

## 7.1 Threat Model Evolution (`v0.1 → v1.0 → Final Threat Analysis`)

Across both semesters, the security specification progressed through three versioned stages:
1. **`threat_model_v0.1.md` (Sprint 1):** Initial STRIDE-style attacker-centric draft with open questions on framework IDs, API exposure, and acceptable clean-accuracy drops.
2. **`threat_model_v1.0.md` (Phase 1 closure, reviewed by SS-A/SS-C `2026-12-31`):** Locked five assets (`A1` model weights/gates, `A2` splits/unopened test, `A3` preprocessing/schema hashes, `A4` API/dashboard/SQLite DB, `A5` artifacts/MLflow), resolved API exposure (`PREDICTION_API_TOKEN` ≥ 32 chars, `30 req/60 s`, `1–32 × 2,381` finite numbers), pinned MITRE ATLAS v5.6.0 and OWASP ML01:2023 IDs, and locked the 18-feature scalar policy.
3. **`final_threat_analysis.md` (Sprint 14 / M5 Feature Freeze):** Consolidated measured Phase 2 defense outcomes, adaptive/BPDA collapse modes, detector blind spots, and operational residual risks.

## 7.2 What Is Defended vs. What Is NOT Defended

### Defended (Within Static EMBER2018 v2 Feature Space, Measured Evidence)
- **Dense unconstrained white-box `L∞` evasion (`ε=0.10`, diagnostic probe):** `full_stacked_nodae` raises accuracy from **`5.47%`** (undefended `cpu_candidate_v1`, `94.02%` ASR) to **`65.23%`** adaptive `BPDA-PGD-10` (**+59.77 pp**), **`68.75%`** `FGSM`, and **`75.00%`** raw-logit `CW-L2` (`17.39%` clean benign FPR, `80.86%` clean acc).
- **Dense attack & transfer detection (`detector_v1`):** Flags **`100.00%`** (`AUC 1.0000`) of seen `L∞`, unseen `tabular_cnn` transfer, and classifier-only `BPDA-PGD-10` perturbations at **`1.56%`** clean detector FPR; flags **`91.41%`** (`AUC 0.9550` full / `0.9571` no-DAE) of unseen baseline `CW-L2` logit-margin attacks and **`82.03%`** (`AUC 0.9076`) against hardened `CW-L2`.
- **Verdict separation invariant:** On attacked dense `PGD-10` / `BPDA` inputs, `detector_only`, `full_stacked_nodae`, and `full_stacked_dae` leave **`0`** adversarial rows silently labeled `Benign` (benign-classified rows with alerts surface `final_label="Suspicious"` without mutating `classifier_verdict` to `Malware`).
- **Fail-closed operational & API integrity:** `FrozenBaseline(..., require_frozen=True)` blocks candidate `<93%` bundles (HTTP `503`); missing/tampered defense bundles trigger `status="error"` / `final_label="Unavailable"` per row (commit `7f26982`) or `detector_status="unavailable"` / `null`; `weights_only=True`, `allow_pickle=False`, POSIX `0o600` SQLite, CSV formula neutralization, PDF literal escaping, and strict self-only CSP.

### NOT Defended & Known Technical Weaknesses
1. **Below M4 91% robustness target (`below_target`):** Best adaptive 18-feature scalar policy accuracy is **`90.625%`** (`232/256`; `−0.375 pp` vs. `91%`); diagnostic `L∞` `BPDA-PGD-10` reaches **`68.75%`** (`+DAE`, `52.17%` FPR) / **`67.19%`** (`ensemble_only`) / **`65.23%`** (`full_stacked_nodae`).
2. **Sparse 18-feature detector blind spot:** Global residual aggregation over `2,381` dimensions is nearly blind to sparse perturbations restricted to the 18 reviewed scalar indices: **`AUC 0.5112 / TPR 1.95%`** (`policy_fgsm_eps0p1`), **`0.5153 / 1.56%`** (`policy_pgd_eps0p1_i10`), **`0.4998 / 1.56%`** (`policy_cw_l2_i20_bs3`), and **`0.5058 / 2.34%`** on hardened policy `PGD-10`. Classifier prediction squeezing (`|p_raw − p_san|`) raised TPR only to `3.91%–4.69%`.
3. **Untested detector-evading white-box adaptive attacks:** No adversary jointly optimizing $\mathcal{L}_{\text{adv}} = \mathcal{L}_{\text{clf}} - \lambda \cdot \text{score}_{\text{det}}$ was evaluated. Dense `BPDA` detection (`100.00%`) must **not** be extrapolated to detector-aware adversaries.
4. **Defensive distillation (`T=20→1`) failed completely:** Shrunk median input-gradient L2 norm **`11.4×`**, yet collapsed to **`4.30%`** adaptive `PGD-10` and **`40.62%`** unconstrained `CW-L2` (`6.25%` in Sprint 12 probe).
5. **No-DAE sanitization alone fails BPDA:** `sanitizer_only_nodae` collapses to **`7.42%`** adaptive `BPDA-PGD-10` (`+1.95 pp` vs. baseline).
6. **4-epoch bottleneck DAE clean-FPR explosion:** Reconstruction drift (`L2 mean = 35.35`) drives clean benign FPR to **`33.70%`** (`cpu_candidate_v1+DAE`), **`39.13%`** (`hardened_v1+DAE`), and **`52.17%`** (`full_stacked_dae`).
7. **Out-of-scope attack classes:** Query-only black-box (`AML.T0043.001`: `HopSkipJump`, `ZOO`), training-time poisoning/backdoors, raw archive supply-chain compromise, and active HTTP model extraction beyond bearer auth + rate limits.

## 7.3 The Four-Layer Feature-Space vs. Problem-Space Gap

Per [`threat_model_v1.0.md §5`](../threat_model_v1.0.md#5-capabilities--constraints) and `GET /v1/threat-context` (`sprint8-reviewed-v1`), **changing numbers in a feature vector does not prove a valid modified executable exists**:

| Layer | Status | Rationale |
|---|---|---|
| **1. Scalar feature feasibility** | `reviewed_scalar_feature_space` | Bounds, integrality, monotonicity, and `max_increase` caps reviewed by SS-A/SS-C on 18 indices; `2,363` indices locked immutable. |
| **2. Coupled structural consistency** | **`not_established`** | Normalized byte/entropy/printable histograms, section hashes, and data directories are **not** recomputed jointly. |
| **3. Executable realizability** | **`not_established`** | No Windows PE binary rewrite or re-extraction performed. |
| **4. Preserved runtime behavior** | **`not_established`** | No modified executable executed or functionally verified. |

Diagnostic unconstrained `L∞` probes (`2,381` coordinates) violate even Layer 1 and serve strictly as mathematical stress-test evidence.

## 7.4 MITRE ATLAS v5.6.0 & OWASP ML Top 10 (2023 Draft) Alignment

| Framework ID | Name | Status in Repository |
|---|---|---|
| `AML.T0043` | Craft Adversarial Data | In scope (feature space only) |
| `AML.T0043.000` | White-Box Optimization | Measured (`FGSM`, `PGD`, `CW-L2`, `BPDA-PGD-10`) |
| `AML.T0043.002` | Black-Box Transfer | Measured (`cpu_surrogate_v1 → cpu_candidate_v1`, 3×3 M3 intra-ensemble) |
| `AML.T0015` | Evade AI Model | Applies **only** to `malware_evasion` subset (`y=1 → 0`), **not** benign FP induction, **not** PE-verified |
| `AML.T0044` | Full AI Model Access | Assumed access model for white-box runs; no model theft claimed |
| `AML.T0005` | Create Proxy AI Model | Contextual note only (shared EMBER dataset; no extraction attack run) |
| `AML.T0043.001` | Black-Box Optimization (HSJ/ZOO) | **Explicitly excluded** (not implemented, not run) |
| `ML01:2023` | Input Manipulation Attack | Primary OWASP ML umbrella |
| `ML07:2023` | Transfer Learning Attack | **Explicitly excluded** (adversarial replay ≠ fine-tuning transfer) |

## 7.5 Residual Operational & Supply-Chain Risks

Summarized verbatim from [`docs/security/final_threat_analysis.md §7`](../security/final_threat_analysis.md#7-application-infrastructure--supply-chain-residual-risks):

| ID | Surface | Severity (if exposed) | Mitigation & Remaining Gap |
|---|---|---|---|
| **R-01** | Unauthenticated artifact, dashboard & MLflow endpoints | **High** (if exposed) | Loopback default (`${BIND_ADDR:-127.0.0.1}`), `no-new-privileges:true`, `cap_drop: ALL`, `pids_limit: 512`. Non-loopback exposure requires TLS reverse proxy, multi-user auth, and distributed rate limiting. |
| **R-02** | `docker-compose.yml` `mlflow` image pin drift | **Medium** | Python manifest uses `mlflow==3.19.0`; Compose remains pinned to `v3.17.2@sha256:2cc40b320899...` because local Docker daemon is stopped (digest not guessed). Refresh and run `make docker-scan` on a Docker-enabled host. |
| **R-03** | **`Pillow==13.0.0` (`CVE-2026-137940`)** | **Low** (unreachable) / **CI blocker** | Upstream-unfixed (`Fix Versions: none`) CWE-190 `ImageMath` `DIV_I`/`MOD_I` `SIGFPE` crash on mode-`I` TIFF. `PIL`/`Pillow`/`ImageMath` are never imported or called in API/app request paths. Intentionally left unmasked in `pip-audit` (no `--ignore-vuln`) for transparency. |
| **R-04** | Shared local SQLite DB (`prediction_history.sqlite3`) | **Low–Medium** | Capped at 100 batches, no tokens or raw arrays, POSIX `0o600`, parameterized SQL, `schema_migrations` (`v1`); single shared bearer token across callers. |
| **R-05** | Single-process rate limiter (`30 req/60 s`) | **Low** | In-memory 1,024-peer LRU per process; `--no-proxy-headers` blocks `X-Forwarded-For` spoofing; resets on restart. |
| **R-06** | Transitive dependency locking | **Medium** | No hash-pinned transitive lockfile; `requirements-torch.txt` isolates `+cpu` index (scanned by Trivy, not `pip-audit`). |
| **R-07** | Official MLflow container privileges | **Low–Medium** | `cap_drop: ALL` and `no-new-privileges:true` set; `user:` omitted to avoid host `./mlruns` ownership mismatch. |
| **R-08** | Legacy `torch.jit.trace` deprecation | **Low** | PyTorch `2.14.1+cpu` emits `FutureWarning`; `onnx` export is `skipped_missing_dependency`. |
| **R-09** | Missing isolated-lab PE check & live pentest | **Research gap** | Automated tests and static scans do not substitute for an independent penetration test or isolated-lab PE audit. |

## 7.6 Defensive Research Ethics & Data Governance

- **No live malware handling:** This project uses solely public, pre-extracted numeric feature datasets (`EMBER2018 v2`, archived `CIC-IDS-2017`) and synthetic test fixtures. No live malware binaries were downloaded, stored, disassembled, patched, executed, or redistributed.
- **No weaponized tooling:** Attack scripts operate strictly offline over standardized numeric arrays in memory/local ignored storage, enforcing explicit authorization flags (`--allow-candidate`, `--candidate-reason`, `--transfer-authorization`) and exposing **zero** HTTP attack-generation endpoints.
- **License hygiene:** Raw EMBER2018 data (MIT) is read in place and never committed; the AGPL-3.0 `elastic/ember` code was neither copied nor vendored (`src/data/ember.py` is clean-room).
- **Responsible disclosure & honesty:** Publishing negative findings (M1 blocked, M4 `below_target`, distillation collapse, DAE FPR explosion, sparse-policy detector blind spot, unfixed upstream Pillow advisory) prevents downstream teams from deploying fragile defenses under false confidence.
- **Non-causal explanation discipline:** Dashboard and thesis narratives state what changed observationally (feature values, scores, deltas) and avoid claiming access to opaque internal model reasoning or causal proofs from single-row deltas alone.

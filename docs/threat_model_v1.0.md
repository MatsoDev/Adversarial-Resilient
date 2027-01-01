# Threat model v1.0 (Phase 1 closure — technical Security reviewed)

> **Phase 2 Addendum Note (Sprint 14+):** This document captures the **Phase 1 closure baseline** (`v1.0`). Subsequent Phase 2 defenses (Sprints 9–12), TorchScript/PDF export (Sprint 13), and the **6** authenticated API routes (`GET /v1/baseline`, `POST /predict`, `POST /detect`, `POST /upload`, `GET /history`, `GET /report`) are documented in [`security/final_threat_analysis.md`](security/final_threat_analysis.md) and [`security/SECURITY_AUDIT.md`](security/SECURITY_AUDIT.md).

**Status:** Reviewed by Security (SS-A / SS-C), **2026-12-31**. Supersedes the
historical Sprint 1 v0.1 draft as the Phase 1 closure baseline matching the
implemented Sprint 1–8 architecture, pinned MITRE ATLAS / OWASP ML mappings,
and reviewed scalar feature-space policy. See [the API reference](../api/README.md)
and [security audit](security/SECURITY_AUDIT.md) for endpoint contracts and
application-security verification.

## 1. System in scope

- **Primary domain (active):** Static Windows PE malware detection on the
  **EMBER2018 v2** (`2381`-dimensional tabular feature vector) dataset, trained
  with `signed-log1p-standardize-v1` scaling (`SEED=42`), offline attack
  evaluation harness (`ART` white-box/transfer + optional `CleverHans`
  cross-check), FastAPI inference/artifact service, SQLite audit history, and
  bilingual (EN/AR) plain HTML/CSS/JS dashboard.
- **Secondary domain (excluded / inactive):** Network intrusion detection on
  **CIC-IDS-2017** is explicitly excluded from Phase 1 closure and Phase 2
  defense scope (`secondary_domain: "inactive_no_trained_ids_evidence"`). Sprint 2
  preprocessing manifests and EDA records remain archived for provenance only;
  no trained IDS model, attack run, or PCAP ingestion endpoint exists.
- **Tooling validation demo (out of security-claim scope):** MNIST ART
  quickstart (`scripts/art_quickstart.py`) and the offline educational CPU
  training walkthrough (`/v1/training-demo`, `docs/results/training_demo_trace.json`)
  validate library wiring and pedagogy only; neither supports malware
  robustness or baseline qualification claims.
- **Phase 2 defenses (planned Sprints 9–12):** Adversarial training
  (`hardened_v1`), 3-model ensemble + defensive distillation (M3), input
  sanitization + adversarial detector, and the integrated fail-closed
  `Sanitizer -> Detector -> Classifier -> Ensemble vote -> Result engine` pipeline
  (M4) are planned Phase 2 deliverables and are **not** yet implemented or
  claimed in v1.0.

## 2. Assets

- **A1 — Model weights, calibration & gates:** Operator-controlled model
  bundles (`models/sprint4/<bundle>/`), temperature scalar, validation/test
  thresholds, and the strict 93.0000% M1 validation/test freeze gate.
- **A2 — Training, validation & held-out test data:** EMBER2018 v2 feature
  matrices and labels (`train` 510k, `val` 90k partitioned into 45k selection /
  22.5k calibration / 22.5k operating, and `test` 200k preserved unopened while
  M1 is blocked).
- **A3 — Feature & preprocessing pipeline:** Clean-room EMBER2018 v2 vectorizer
  (`src/data/ember.py`), `signed-log1p` transform + train-only `StandardScaler`
  (`src/models/frozen.py`), and `feature_schema_sha256` / `preprocessing_sha256`
  identity bindings.
- **A4 — Inference API, dashboard & local audit DB:** FastAPI service
  (`api/main.py`, `api/artifacts.py`, `api/prediction.py`), local SQLite batch
  history (`data/external/prediction_history.sqlite3`), and browser dashboard
  (`dashboard/web/`).
- **A5 — Evaluation artifacts, provenance & MLflow logs:** Committed reference
  reports (`docs/results/*.json`), SHA-256 manifests (`docs/data/manifests/`),
  and opt-in local `mlruns/` provenance.

## 3. Attacker goals

- **Evasion (in scope):** Induce misclassification at inference time using
  bounded, policy-constrained feature perturbations—primarily **malware evasion**
  (detected malware flipped to benign), while also measuring untargeted
  all-class **false-positive induction** (correctly classified benign samples
  flipped to malicious) separately so neither is conflated.
- **Poisoning / backdoors (out of scope):** No training-time write access to
  public EMBER2018 source JSONL files or local processed arrays is modeled;
  source hashes are verified against `SOURCE_SHA256` and manifest digests.
- **Model theft / extraction (out of scope for Phase 1 claims):** Surrogate
  transfer (`AML.T0043.002`) evaluates pre-trained distinct bundles sharing
  public EMBER2018 training data and preprocessing; active query-driven model
  extraction over HTTP is out of scope and mitigated operationally by bearer
  authentication and per-peer rate budgeting.

## 4. Attacker knowledge (resolved)

- **White-box (`AML.T0043.000`):** Full access to target architecture, weights,
  temperature calibration, and gradients (internal red-team / offline harness
  assumption for FGSM, PGD, and CW-L2).
- **Black-box transfer (`AML.T0043.002`):** Zero target gradients and zero
  target queries during crafting (`target_queries_during_crafting: 0`,
  `selection: "predeclared_all_rows_no_target_filter"`). Examples are crafted
  against a distinct white-box surrogate sharing EMBER2018 training data and
  `signed-log1p` scaling, then replayed unchanged against the target. Shared
  training data and scaler are explicitly disclosed as attacker knowledge
  assumptions, not an unknown-data black-box threat model.
- **Query-only black-box (`AML.T0043.001`):** HopSkipJump and ZOO are **not
  implemented and not run** (`optional_attacks` = `"not_implemented_not_run"`).
- **Resolved Semester 2 API exposure question (from v0.1 §4):** Authenticated
  prediction endpoints (`POST /predict`, `POST /upload`) expose **both**
  calibrated positive-class probabilities (`score_type:
  "temperature_calibrated_probability"`) and binary labels (`label` in `{0, 1}`
  at `threshold: 0.5`), gated behind `PREDICTION_API_TOKEN` and the
  `30 req/60 s` per-peer query budget (Section 10 Q2).

## 5. Capabilities & constraints

- **Feature-space scalar policy (`docs/sprint8_reviewed_scalar_policy.json`):**
  Perturbations are restricted to the 18 SS-A/SS-C reviewed scalar coordinates
  (`512`–`514`, `611`–`617`, `619`, `620`, `625`, `688`–`692`) with finite bounds,
  `integer: true` on all count/size indices (`513` `strings.avlength` and `611`
  `strings.entropy` continuous), monotonicity (`nondecreasing: true`) on
  additive counts/sizes, and explicit `max_increase` budgets. All remaining
  2,363 coordinates (normalized byte/entropy/printable histograms, binary flags,
  COFF/optional header fields, hashed section/import/export bins, and data
  directories) are strictly immutable. Historical Sprint 5 reference
  [`attack_reference.json`](results/attack_reference.json) retains its
  immutable single-feature (`616` `general.size`) owner-authorized probe policy
  ([`sprint5_size_probe_policy.json`](sprint5_size_probe_policy.json)) for
  hash-verified provenance.
- **Four-layer realism gap (explicitly unresolved beyond scalar bounds):**
  1. *Scalar feature feasibility:* **Reviewed** (`reviewed_scalar_feature_space`).
  2. *Coupled structural consistency:* **Not established** — histograms,
     normalized distributions, section hashes, and data directories are not
     recomputed jointly.
  3. *Executable realizability:* **Not established** — no PE binary rewrite or
     re-extraction is performed.
  4. *Preserved behavior:* **Not established** — no modified executable is run
     or functionally verified.
- **Compute & safety:** Offline CPU-compatible research execution; public
  feature datasets only; no live malware binaries executed or distributed.

## 6. In / out of scope

- **In scope:** Static EMBER2018 v2 feature-space evasion (FGSM, PGD, CW-L2 in
  ART with optional CleverHans cross-check; white-box and surrogate transfer),
  strict M1 qualification/candidate provenance separation, Phase 2 defenses
  planned for Sprints 9–12, and Sprint 4–8 FastAPI/SQLite/dashboard security
  boundaries.
- **Out of scope:** CICIDS2017 / live PCAP ingestion, HopSkipJump/ZOO black-box
  query optimization, training-time poisoning, supply-chain attacks on raw
  EMBER downloads, live malware execution/packing, and unauthenticated public
  exposure.

## 7. Assumptions

- Defensive research only; public feature datasets verified by SHA-256 against
  `SOURCE_SHA256` and manifest digests; deterministic `SEED=42`; CPU-compatible
  evaluation and API serving (`weights_only=True`, `allow_pickle=False`).
- Local dataset, model, result, and MLflow directories are writable only by
  trusted operators; SHA-256 digests detect corruption/drift, not an untrusted
  concurrent local writer.
- Services remain loopback-bound (`127.0.0.1`) unless fronted by an external
  TLS reverse proxy with multi-user authentication, distributed rate limiting,
  and centralized audit logging.

## 8. Evaluation metrics (aligned with `src/evaluation/`)

- **Paired clean & attacked accuracy:** Fraction of all evaluated cohort rows
  classified correctly before and after attack (identical row order and
  `threshold: 0.5`).
- **All-class conditional Attack Success Rate (ASR):** `successful_attacks /
  clean_correct`, counting initially correct rows (both benign and malicious)
  flipped to an error. Preexisting clean errors are excluded from the
  denominator (`asr_denominator = clean_correct`); zero denominator yields
  JSON `null`.
- **Directional class outcomes (`src/attacks/transfer.py`):**
  - `malware_evasion`: initially detected malicious rows (`y=1, before=1`)
    flipped to benign (`after=0`).
  - `false_positive_induction`: initially correct benign rows (`y=0, before=0`)
    flipped to malicious (`after=1`).
  - `preexisting_errors`: count of rows where `before != y` (never counted as
    attack successes).
- **Standardized perturbation norms:** Mean `L0`, `L2`, and `Linf` computed across
  all evaluated rows in **signed-log1p standardized model coordinates** (`L0`
  counts coordinate deltas `> 1e-6` tolerance; `epsilon` is in standardized
  coordinates, not raw bytes or percentages).
- **Conditional transfer (`conditional_transfer`):** `numerator / denominator`
  over rows where **both** surrogate and target were initially correct and the
  surrogate attack succeeded (`(source_before == y) & (target_before == y) &
  (source_after != y)`), measuring target flips on those transferred examples.
- **Model qualification & Phase 2 metrics:** Accuracy, Precision, Recall, F1,
  ROC-AUC, Brier score, log loss, confusion matrix, FPR at 95% TPR, and
  (Phase 2) adaptive vs. non-adaptive robust accuracy, detector TPR/FPR,
  ablation deltas, and CPU inference latency.

## 9. Framework mappings (SS-C reviewed & pinned)

All mappings use pinned authoritative sources served at
`GET /v1/threat-context` (`id: "sprint8-reviewed-v1"`):

- **MITRE ATLAS v5.6.0**
  ([`atlas-data` rev `f56c1468`](https://github.com/mitre-atlas/atlas-data/blob/f56c1468731d6428e5bf875263b4643b46d67437/dist/ATLAS.yaml)):
  - **AML.T0043** (*Craft Adversarial Data*): parent context for feature-space
    evasion perturbations.
  - **AML.T0043.000** (*White-Box Optimization*): FGSM, PGD, and post-projected
    CW-L2 using target gradients.
  - **AML.T0043.002** (*Black-Box Transfer*): FGSM, PGD, and CW-L2 crafted on a
    distinct white-box surrogate and replayed unchanged on the target with zero
    target queries.
  - **AML.T0015** (*Evade AI Model*): applies **only** to the
    `malware_evasion` directional subset (`y=1` flipped to `0`), not benign
    `false_positive_induction`, and does not prove PE executable evasion.
  - **AML.T0044** (*Full AI Model Access*): describes the assumed white-box
    access (target in white-box runs; surrogate only in transfer runs).
  - **AML.T0005** (*Create Proxy AI Model*): contextual note only; no new
    surrogate extraction/proxy training is claimed beyond using a distinct
    EMBER-trained surrogate bundle.
  - **AML.T0043.001** (*Black-Box Optimization* — HopSkipJump/ZOO): explicitly
    **not implemented and not run**.
- **OWASP ML Security Top Ten (2023 draft)**
  ([`ML01:2023` rev `eb418d2b`](https://github.com/OWASP/www-project-machine-learning-security-top-10/blob/eb418d2b5c202d74b58e41f3195f9aaaa93e0563/docs/ML01_2023-Input_Manipulation_Attack.md)):
  - **ML01:2023** (*Input Manipulation Attack*): covers both white-box and
    transfer adversarial input manipulation.
  - **ML07:2023** (*Transfer Learning Attack*): explicitly **excluded** —
    adversarial-example replay is input manipulation (`ML01:2023`), not
    malicious knowledge transfer via fine-tuning.

## 10. Open questions — resolved decisions

1. **Functionality-preserving constraints for EMBER features?**
   **Resolved (two-tier scope):** Scalar feature-space bounds, integrality,
   monotonicity, and increase caps are reviewed and enforced across the 18
   supported scalar indices in
   [`sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json)
   (`FeaturePolicy`, `security_review: "reviewed_scalar_feature_space"`).
   Coupled structural recomputation, PE binary realizability, and preserved
   execution behavior remain open research gaps (`problem_space_validated:
   false`) until an isolated-lab PE transformation check is authorized.
2. **Allowed query budget / rate limits for Semester 2 API?**
   **Resolved:** All five authenticated inference/audit endpoints
   (`GET /v1/baseline`, `POST /predict`, `POST /upload`, `GET /history`,
   `GET /report`) enforce `PREDICTION_API_TOKEN` (>=32 non-whitespace
   characters, constant-time `hmac.compare_digest`), a **30 requests / 60 s**
   per-socket-peer sliding/window budget (1024-peer LRU, `--no-proxy-headers`,
   dynamic `Retry-After`), **2 MiB** streamed body cap, **15 s** streaming
   timeout, **1–32 rows × 2381 finite numbers** (`raw` `<=1e30`, `scaled`
   `<=1e6`), and loopback-only default (`127.0.0.1`). Multi-user/shared
   deployments still require an external TLS reverse proxy with per-user auth
   and distributed rate limiting.
3. **Which ATLAS / OWASP items do we formally claim?**
   **Resolved:** Pinned MITRE ATLAS v5.6.0 (`AML.T0043`, `AML.T0043.000`,
   `AML.T0043.002`, `AML.T0015` malware-evasion subset only, `AML.T0044`,
   `AML.T0005` contextual) and OWASP ML Top 10 2023 draft (`ML01:2023`),
   explicitly excluding `AML.T0043.001` and `ML07:2023` (Section 9).
4. **Acceptable clean-accuracy drop for hardening?**
   **Resolved (Phase 2 Sprint 9 gate placeholder):** No Phase 2 defense may
   claim improvement by trading away clean performance silently. Under the
   Sprint 9 locked evaluation protocol ([`phase2_evaluation_protocol.md`](phase2_evaluation_protocol.md)),
   all Phase 2 defenses (`hardened_v1`, ensemble, distillation, sanitizer,
   detector, full 5-stage pipeline) must be evaluated on identical cohorts/splits
   reporting clean accuracy, false-positive rate (FPR), and adaptive +
   non-adaptive robust accuracy side-by-side; the exact maximum clean-accuracy
   drop / FPR tolerance threshold is locked in the Sprint 9 evaluation protocol
   (`S9-01`) before `hardened_v1` training begins.

## 11. Implementation security audit (2026-10-26)

Historical Sprint 2 baseline recorded in
[`security/SECURITY_AUDIT.md`](security/SECURITY_AUDIT.md). Model evasion remains
the primary research threat, while application-security controls govern API
exposure, artifact loading, and dependencies.

## 12. Artifact-service and training trust boundaries (2026-11-11)

Historical Sprint 3 read-only boundary summary retained in
[`security/SECURITY_AUDIT.md`](security/SECURITY_AUDIT.md): allowlisted artifact
IDs (`ArtifactStore`), finite-float JSON parsing, POSIX `O_NOFOLLOW`/`O_NONBLOCK`/`S_ISREG`
file checks, canonical training-filename and mandatory SHA-256 verification, and
trusted-local-directory assumptions.

## 13. Sprint 4 implemented prediction boundary

- `GET /v1/baseline` and `POST /predict` accept bounded JSON feature rows only
  (no executables or PCAP uploads) behind `PREDICTION_API_TOKEN`.
- `FrozenBaseline` (`src/models/frozen.py`) requires `model_version ==
  "baseline_v1"`, `status == "frozen"`, `test_evaluated is True`, `>= 93%`
  validation and test accuracy, mandatory artifact SHA-256 verification, and
  CPU `torch.load(..., weights_only=True)` + `np.load(..., allow_pickle=False)`.
  Candidates (`blocked_validation_accuracy`) fail closed with HTTP 503.

## 14. Sprint 5–8 attack, transfer, upload, history, and UI boundaries

- **Offline attack & transfer execution (`src/attacks/experiment.py`,
  `src/attacks/transfer.py`):** No HTTP route triggers attack generation or
  loads arbitrary model paths. `run_experiment()` verifies dataset manifests,
  canonical filenames, feature schema hashes, and policy digests before
  running ART/CleverHans. Candidate mode (`--allow-candidate`) requires
  `split="val"`, an explicit `--candidate-reason`, hash-verified operating-partition
  reconstruction, and (for transfer) an explicit `--transfer-authorization`;
  official `test` remains inaccessible in candidate mode.
- **Validated read-only HTTP artifact routes (`api/artifacts.py`,
  `src/evaluation/artifacts.py`):** `GET /v1/attacks`, `GET /v1/transfers`,
  `GET /v1/threat-context`, `GET /v1/training-demo`, and `GET /v1/status`
  serve validated, bounded JSON (`2 MiB` per file, `4 MiB` aggregate listing
  cap, mtime-keyed cache, `Cache-Control: no-store`, strict API CSP). Invalid
  reports are excluded and counted rather than crashing or fabricating zeros.
- **Authenticated upload, SQLite history & CSV export (`api/prediction.py`,
  `src/evaluation/prediction_history.py`):**
  - `POST /upload`, `GET /history`, and `GET /report` share the bearer token,
    case-insensitive `Content-Type: application/json` check, threadpool
    JSON/Pydantic parsing, `2 MiB` / `15 s` body streaming bounds, and
    `30 req/60 s` per-peer rate limit with `POST /predict`.
  - `PredictionHistory` persists batch metadata and predictions (never bearer
    tokens or raw 2381-dim feature arrays) in `data/external/prediction_history.sqlite3`
    capped at 100 batches. On POSIX, files are created with mode `0600`, symlinks
    and non-regular files are rejected, and existing permissive modes are
    tightened fail-closed (`follow_symlinks=False` or `fchmod` on `O_NOFOLLOW`
    fd). All SQL queries are parameterized.
  - `GET /report` exports `text/csv` with formula neutralization (`_csv_safe`
    prefixing `'`) on every cell and explicitly marks `detector_status` as
    `"unavailable"` until Sprint 11.
- **Dashboard CSP, DOM safety & caching (`api/main.py`, `dashboard/web/*`):**
  HTML pages enforce a self-only CSP (`script-src 'self'`, no `unsafe-inline`,
  `frame-ancestors 'none'`) with HTML escaping (`esc`), DOM-only Markdown
  rendering allowing only `https://github.com` anchors, `?v=<hash>` query
  versioning on local CSS/JS/asset references, `Cache-Control: no-store` on
  HTML/JSON/`/openapi.json`, and `Cache-Control: public, max-age=3600`
  restricted to HTTP `200` non-HTML `/dashboard/*` assets.

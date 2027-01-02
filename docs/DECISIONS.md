# Decisions Log (ADRs)

Enduring architectural, security, and research-protocol decisions. Empirical measurements live in `docs/results/*.json` and the sprint reports; this log records non-obvious *why*.

---

## ADR-01 · Release Versioning vs. Model Qualification (`v1.0.0 · Sprint 16`)
- **Decision:** `dashboard/web/release.js` versions the software/documentation handover (`v1.0.0 · Sprint 16`) independently of model qualification.
- **Why:** Allows closing the semester handover cleanly while keeping M1 honestly **blocked** (`92.5778%` GPU / `92.18%` extended / `90.9467%` CPU `< 93%`, official 200k EMBER2018 test split unopened, `FrozenBaseline(..., require_frozen=True)` returning HTTP `503`) and Phase 2 marked `candidate_exploratory` (`baseline_frozen: false`).

## ADR-02 · Freeze Gate & Candidate Exploration Boundary
- **Decision:** Require full training/validation coverage plus validation and test accuracy `≥ 93%` (`subset is False`, `test_evaluated is True`) before freezing `baseline_v1`. Explicit offline `--allow-candidate` mode operates solely on hash-verified operating-validation rows and rejects `test`-split access.
- **Why:** Prevents weak candidates from silently enabling `/predict` or `/upload`, and prevents test-set leakage during iterative tuning/attacks.

## ADR-03 · Split Validation 50/25/25 & Signed-`log1p` Preprocessing
- **Decision:** Partition EMBER time-held-out validation 50/25/25 for model selection, temperature calibration, and operating-point evaluation (minimizing selection NLL; transferring the validation-selected 95%-TPR threshold to test). Use signed-`log1p` + train-only scaling frozen inside the model bundle.
- **Why:** Eliminates extreme BCE outliers numerically without claiming adversarial sanitization, and keeps calibration/threshold choices untouched by the official test split.

## ADR-04 · Clean-Room EMBER Vectorizer & In-Place Manifest Versioning
- **Decision:** Implement `src/data/ember.py` from the published 2,381-dim specification rather than bundling AGPL-3.0 `elastic/ember`. Read raw datasets in place (CLI `--source` > env > `data/raw/<name>` > `~/Documents/<name>`) and version via SHA-256 JSON manifests (`docs/data/manifests/*.json`) instead of DVC/LFS.
- **Why:** Preserves MIT license compatibility and avoids copying/committing multi-gigabyte public datasets.

## ADR-05 · Dataset Split, Cleaning & Duplicate Semantics
- **Decision:** Use time-based validation for EMBER2018 (`appeared` then `sha256`, grouping identical hashes and removing official test duplicates; 0 duplicates on the local copy). For CIC-IDS-2017, strip headers, verify/drop identical `Fwd Header Length.1`, canonicalize U+FFFD labels, replace `±inf` with NaN and drop invalid rows (`2,867`, `0.1013%`), deduplicate globally at stored `float32` precision (`330,614` rows removed; `5,228` label conflicts keep first occurrence), and split 70/15/15 stratified (seed `42`, train-only scaling).
- **Why:** Prevents cross-split leakage of rows indistinguishable in stored `float32` precision; subset runs mark `subset: true` and never overwrite full manifests.

## ADR-06 · Locked Phase 2 Protocol, Policy Fingerprints & Integrity Checks
- **Decision:** Lock the 256-row operating-validation cohort (`seed=42`, SHA `44f3192eb8c7...`) and 18 reviewed scalar features (`docs/sprint8_reviewed_scalar_policy.json`). Record both canonical sorted-key JSON `policy_sha256` (`8809e9affad9...`) and raw-byte `policy_file_sha256` (`75be2639d85a...`); historical Sprint 9/10 JSON retains canonical and Sprint 11/12 retains file hash under `policy_sha256`. Centralize defense bundle containment/size/SHA-256 verification in `src/defenses/integrity.py`.
- **Why:** Guarantees reproducible apples-to-apples ablation across defenses and fails closed (`Unavailable` per input row) on absent or tampered bundles.

## ADR-07 · [SUPERSEDED by ADR-17] M4 Scope Decision: Single-Domain EMBER2018
- **Status:** Superseded by `ADR-17` (archived under Git tag `archive/ember-only-v1`).
- **Original Decision:** Narrowed Phase 2 defense scope to single-domain EMBER2018 using `full_stacked_nodae` (reported `below_target` at `90.625%` policy / `65.23%` BPDA vs. `91%`). Retained here solely for historical traceability.

## ADR-08 · Verdict Separation & Fail-Closed Detection Semantics
- **Decision:** Separate `classifier_verdict`, discrete `ensemble_vote`, `detector_alert`, and `final_label` (`Malware`, `Benign`, `Suspicious`, `Unavailable`). Never mutate `classifier_verdict` to `Malware` from a detector alert (`Alert ≠ Malware`), and never represent missing/errored detectors as `clean` or `false` (`unavailable != clean`).
- **Why:** Adversarial alerts indicate perturbation anomalies, not confirmed malware; failing open hides blind spots and outages.

## ADR-09 · Feature-Space vs. Problem-Space Realism
- **Decision:** Treat realism as four independent layers (numeric bounds, coupled consistency, executable realizability, preserved behavior). Attack coordinates are standardized model inputs projected via inverse preprocessing (`constraints.py`); constrained PGD projects each step while CW projects after optimization. Keep `problem_space_validated: false`.
- **Why:** Scalar numeric feasibility never proves a modified PE binary remains valid or functional.

## ADR-10 · CPU-First Pinned Stack & Scoped PyTorch Index
- **Decision:** Support Python `3.11–3.12` (dropped `3.10` for EOL and Pillow security baseline). Pin `numpy<2` and CPU `torch`/`torchvision` wheels exclusively in `requirements-torch.txt` (scoped `--extra-index-url`). Require explicit `MLFLOW_ALLOW_FILE_STORE=true` for local `mlruns/`. Allow opt-in CUDA training only in an isolated pre-existing operator environment without replacing pinned CPU wheels.
- **Why:** Prevents dependency-confusion shadowing of normal PyPI packages and keeps API, calibration, evaluation, and CI strictly CPU-compatible.

## ADR-11 · Pure-HTML/SVG, Light-Editorial, Strict-CSP Dashboard
- **Decision:** Retire legacy Streamlit UI and decorative WebP assets in favor of a zero-build, light-only (`color-scheme: light`), hairline-bordered editorial dashboard served directly by FastAPI under strict self-only CSP (`script-src 'self'`, no inline styles/scripts, no CDNs/webfonts, logical CSS properties, tokens exclusively in `theme.css`). Render empirical charts as pure SVG with non-color patterns and exact-data table fallbacks.
- **Why:** Maximizes projector legibility, grayscale/print distinction, accessibility, CSP hardening, and zero-dependency maintainability.

## ADR-12 · Formal Bilingual EN/AR Presentation & Term Isolation
- **Decision:** Default English (`en`, LTR) with Modern Standard Arabic (`ar`, RTL) in `locale.js`. Keep Western numerals and untranslated technical terms (`white-box`, `black-box`, `transfer`, `surrogate`, `cohort`, `norm`, `perturbation`, `frozen benchmark`, `freeze gate`, `frozen baseline`, `frozen model`, `feature space`, `adversarial example`, `adversarial attack`, `ASR`) in English without parenthetical Arabic glosses. Never translate API option values, JSON keys, or hashes.
- **Why:** Avoids broken sentence flow and opaque literal coinages while keeping UI values aligned with backend contracts.

## ADR-13 · Shared Sampling, Bounded Artifact Reads & Local-Only API
- **Decision:** Extract experiment sampling/hashing into `src/models/sampling.py`. Enforce `2 MiB` per-file / `4 MiB` aggregate artifact budgets, regular-file checks, strict finite JSON parsing, `0o600` POSIX SQLite history (`100`-batch cap), pure-Python `%PDF-1.4` export, and loopback-only defaults (`127.0.0.1`) with bearer token gating for prediction/detection/history/export routes.
- **Why:** Maintains clean package boundaries, bounds memory/DoS exposure without external services, and avoids unauthenticated network exposure.

## ADR-14 · Repository Boundaries & CI Efficiency
- **Decision:** Enforce layer direction (`src/` never imports `api/`, `dashboard/`, `scripts/`, `tests/`), relative Markdown link validity, and index reachability via pytest (`test_architecture.py`, `test_docs_links.py`, `test_repository_hygiene.py`). Run CI push triggers on `main` only (all PR checks retained) with SHA-pinned Actions. Dependabot remains removed (`557b34b`); updates are reviewed manually. Keep autonomous agent commit/push/merge policy in [CONTRIBUTING.md](../CONTRIBUTING.md).
- **Why:** Eliminates duplicate push+PR CI runs while enforcing architectural invariants automatically in tests.

## ADR-15 · Tests Never Mutate Committed Artifacts
- **Decision:** Redirect all test outputs via `tmp_path` / `output_dir` / `--output-dir`. Committed generated files (`docs/results/*.json`, `docs/figures/*`, `docs/data/eda_report.md`, `docs/data/manifests/*.json`) are regenerated by their scripts, never hand-edited. Real-data tests are gated behind `RUN_REAL_DATA_TESTS=1`.
- **Why:** Keeps CI deterministic and prevents accidental corruption of measured reference evidence.

## ADR-16 · Local Python/Uvicorn Delivery Without Container Configuration
- **Decision:** Serve the FastAPI API directly with Python/Uvicorn on loopback (`127.0.0.1`) and keep SQLite/MLflow workflows native. Do not ship `Dockerfile`, Compose manifests, or container scanning targets.
- **Why:** The container stack duplicated the native local run path, could not be verified locally while the daemon was stopped, and introduced image-digest drift maintenance without advancing the defensive research contribution. Dependency security relies on pinned requirements plus `make security`; `requirements-torch.txt` CPU wheels remain manually monitored because they are not on PyPI.

## ADR-17 · Two-Domain Colab Pro Reset (Phase 1 `EMBER2018` + Phase 2 `CIC-IDS-2017`)
- **Decision:** Supersede `ADR-07`. Restore the intended two-domain graduation project design while keeping the tested engineering core local and CPU-CI-verified, using Google Colab Pro (`Tesla T4`, `CUDA 13.0`, Drive 5 TB) strictly as an external GPU compute workbench. Archive the prior single-domain EMBER Phase 2 state under Git tag `archive/ember-only-v1`.
  - **Phase 1 (`EMBER2018`):** Compare `TabularMLP`, `TabularCNN`, `HistGBDT`, and `LightGBM` strictly on validation before evaluating the official `200,000`-row test split once on `LightGBM` (`96.8565%`, `passed_test_gate`). Keep PyTorch FastAPI `baseline_v1` unfrozen (HTTP `503`) because neural candidates remained `< 93%` (`91.2178%`). Train a converged `TabularCNN` surrogate (`86.7733%`) and run `n=1,000 × 3`-seed attacks + `adversarial_ember_v1` + CleverHans `4.0.0` cross-check.
  - **Phase 2 (`CIC-IDS-2017`):** Reuse `src/defenses/` via additive `src/defenses/cicids_protocol.py`, empirically verified `docs/cicids2017_scalar_policy.json` (26 mutable features, `0` violations across `2,830,743` raw rows, rate/summary coupling explicitly disabled), and `scripts/run_cicids_phase2.py`. Compare `stratified` (70/15/15), `chronological_per_file` (70/15/15 ordered within each capture file), and `day_holdout` (unseen Fri-PM DDoS+PortScan test). Reject defensive distillation (`T=20→1`, defeated by `CW-L2` logit-margin at `15.80%` / `28.70%`), preserve `Alert ≠ Malware/Attack`, and keep `unavailable != clean` fail-closed.
- **Why:** Realigns the project narrative and empirical depth with both domains of the graduation proposal, directly tests Engelen et al. (2021) temporal/unseen-day caveats, replaces the weak 1-epoch CPU surrogate and `256`-row EMBER Phase 2 runs, and keeps the local repository fully reproducible without requiring datasets or GPUs for CI.

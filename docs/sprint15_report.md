# Sprint 15 Report — Milestone M6: Thesis Draft, Presentation Deck, Demo Script & Operator Guide

**Date:** 2027-01-01 · **Branch:** `sprint15/thesis-slides-demo` · **Base commit:** `c54ceb4` (`main`)
**Milestone:** M6 — Thesis Draft + Demo Ready (`candidate_exploratory`)

> **Honest Gate & Checkpoint Status**
> - **M1 Freeze Gate:** **Blocked** at **`92.5778%`** historical GPU / **`90.9467%`** local CPU operating-validation accuracy (< **`93.0000%`** freeze gate). Official **`200,000`-row EMBER2018 test split remains unopened**. `FrozenBaseline(..., require_frozen=True)` stays strictly enforced on `POST /predict` and `POST /upload` (HTTP `503`).
> - **Phase 2 Evidence Stage:** All Sprint 9–14 evaluations are **`candidate_exploratory`** (`baseline_frozen: false`).
> - **M4 91% Checkpoint:** **`below_target`** (`90.625%` best adaptive 18-feature scalar policy vs. `91%`, displayed rounded as `90.62%` in Sprint 12 tables; `68.75%` `full_stacked_dae` / `67.19%` `ensemble_only` / `65.23%` `full_stacked_nodae` on diagnostic unconstrained `L∞` `BPDA-PGD-10`).
> - **UI Release String:** `dashboard/web/release.js` intentionally untouched (`v0.8.0 · Sprint 08` — owned by Sprint 16).

---

## 1. Summary of Deliverables

### 1.1 Eight-Chapter Graduation Thesis Draft (`docs/thesis/`)
All chapters are grounded strictly in committed JSON artifacts and sprint reports, with working relative links to existing figures under `docs/figures/` and `docs/results/`:

- [`thesis/README.md`](thesis/README.md) — Abstract, M1/M4 gate notice, chapter index, companion deliverable links, and editorial conventions.
- [`thesis/chapter1_introduction.md`](thesis/chapter1_introduction.md) — Motivation, problem statement, RQ1–RQ5, scope/non-goals, roadmap diagram, 9-member team roles (SS-C).
- [`thesis/chapter2_background.md`](thesis/chapter2_background.md) — FGSM, PGD, CW-L2, EMBER, CIC-IDS-2017 critique, adversarial training, distillation/gradient masking, ensembles, sanitization/BPDA, detection, MITRE ATLAS & OWASP ML alignment (SS-A/B).
- [`thesis/chapter3_methodology_datasets.md`](thesis/chapter3_methodology_datasets.md) — Clean-room EMBER2018 v2 pipeline, latest-15% chronological split, SHA-256 manifests, `signed-log1p-standardize-v1` outlier audit, dual policy digests (`policy_sha256` vs. `policy_file_sha256`), locked `phase2-ember2018-val256-v1` protocol (DS).
- [`thesis/chapter4_attacks_phase1.md`](thesis/chapter4_attacks_phase1.md) — MNIST quickstart, Sprint 3 baselines, Sprint 4+ tuning & M1 gate status, 21 ART/CleverHans cross-checks, surrogate transfer (`0/119`), and `adversarial_ember_v1` dataset (AI).
- [`thesis/chapter5_defenses_phase2.md`](thesis/chapter5_defenses_phase2.md) — Madry AT (`hardened_v1`), 3-family ensemble & 3×3 transfer matrix, distillation collapse (`11.4×` median gradient shrinkage → `4.30%` adaptive `PGD-10`), sanitizer no-DAE vs. DAE FPR cost (`33.70%–52.17%`), pickle-free detector (`AUC 1.0000` dense vs. `0.50–0.52` sparse blind spot), 5-stage pipeline, 8-config ablation, adaptive vs. non-adaptive gap, and M4 `below_target` decision (AI + DS).
- [`thesis/chapter6_system_design.md`](thesis/chapter6_system_design.md) — Architecture diagram, fail-closed FastAPI routes, SQLite `schema_migrations` (`0o600`), stdlib `%PDF-1.4` & CSV export, plain HTML/CSS/JS EN/AR dashboard with strict CSP, TorchScript parity (`max |Δ logit| = 0.0`, `hardened_v1` b1 p50 `0.9755 ms`), Docker Compose hardening, CI pipeline (`868 passed, 6 skipped`, `90.52%` coverage at M5 freeze), **plus post-Sprint-14 commits `7f26982` (`src/defenses/integrity.py`, per-row `Unavailable`, dual policy digests, `tests/test_results_docs_consistency.py`) and `c54ceb4` (dead-code cleanup, `requirements-legacy.txt` isolating legacy Streamlit, shared test fixtures)** (CS).
- [`thesis/chapter7_threat_analysis_ethics.md`](thesis/chapter7_threat_analysis_ethics.md) — Threat model v0.1 → v1.0 → Final Threat Analysis, defended vs. undefended matrix, 4-layer feature-space vs. problem-space gap, MITRE ATLAS v5.6.0 & OWASP ML01:2023 alignment, residual risks (`R-01`..`R-09` incl. unfixed upstream `Pillow==13.0.0 CVE-2026-137940`), and defensive research ethics (SS-C).
- [`thesis/chapter8_conclusion.md`](thesis/chapter8_conclusion.md) — RQ1–RQ5 evidence summary, honest limitations, lessons learned, and prioritized P1–P6 future work (All).

### 1.2 Presentation, Demo & Operations
- [`presentation/slides_outline.md`](presentation/slides_outline.md) — **20-slide** defense deck outline with title, key bullets, exact figures/tables, speaker owners, and evidence source links per slide.
- [`presentation/demo_script_10min.md`](presentation/demo_script_10min.md) — Minute-by-minute **10-minute scripted live demo** (`50020`/`1614` → aggregate Phase 1/2 → baseline vs. hardened & distillation failure → `Alert ≠ Malware` separation → PDF/CSV export → limitations) plus zero-server offline fallback path.
- [`operator_guide.md`](operator_guide.md) — Clean local & Docker Compose startup, env vars, copy-pasteable `curl` examples (`/health`, `/v1/*`, `/predict`, `/detect`, `/upload`, `/history`, `/report?format=csv|pdf`), dashboard overview, verification commands, and troubleshooting (reflecting `7f26982` and `c54ceb4`).
- Updated navigation & status: [`README.md`](README.md) and [`progress.md`](progress.md).

---

## 2. Post-Sprint-14 Codebase Changes Reflected

Sprint 15 was branched/fast-forwarded onto `main` (`c54ceb4`), incorporating two post-M5 commits documented accurately in Chapter 6, the Operator Guide, and this report:
- **`7f26982`** (`fix(defenses): harden bundle integrity, policy provenance, and error cardinality`): centralized SHA-256/containment/size-cap checks in `src/defenses/integrity.py`, preserved per-row `Unavailable` error results in `DefensePipeline`, emitted canonical `policy_sha256` + raw `policy_file_sha256`, and added `tests/test_defense_integrity.py` + `tests/test_results_docs_consistency.py`.
- **`c54ceb4`** (`chore: clean dead code and test duplication, isolate legacy Streamlit`): moved `streamlit==1.66.1` into `requirements-legacy.txt`, extracted shared `tests/data_fixtures.py` and `tests/ui_fixtures.py`, and removed dead CSS/code.

No source code (`src/`, `api/`, `dashboard/`, `tests/`) was modified in Sprint 15.

---

## 3. Verification

Run after authoring all Sprint 15 deliverables:

```bash
.venv/bin/python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py tests/test_results_docs_consistency.py -q
```

- Verifies architectural import boundaries, discoverability of every new `.md` file from `docs/README.md`, resolution of every relative Markdown link/figure path, repository hygiene (no committed datasets/weights/`.env`/`mlruns/`), and mechanical consistency between committed JSON outputs and sprint report numbers/hashes.
- Exact exit code and pass count are recorded in the Sprint 15 commit report back to the coordinator.

---

## 4. Pending External Human Actions (NOT Completed)

The following items require real humans outside automated documentation generation and remain explicitly **PENDING**:

1. **Live backup demo video recording (M6):** Record an MP4/screen-capture walkthrough following [`presentation/demo_script_10min.md`](presentation/demo_script_10min.md) labeled with commit hash and store safely offline/USB (never committed to Git).
2. **Independent Phase 1 demo reproduction (M2):** Second team member repeats [`sprint8_demo.md`](sprint8_demo.md) on their checkout and records commit, environment, and outcome.
3. **2 full live dress rehearsals with Q&A (M7 / Sprint 16):** Timed end-to-end rehearsals assigning Q&A topics across AI, DS, CS, and SS-A/B/C.
4. **Supervisor review, proofreading & defense sign-off (M6 → M7):** Academic review of the 8-chapter thesis draft, final slide deck design, and sign-off before Sprint 16 release tagging.
5. **Docker daemon tasks (deferred from Sprint 14):** Run `make docker-build docker-scan` and refresh the `docker-compose.yml` `mlflow` digest (`v3.17.2` → `v3.19.0+`) on a Docker-enabled host.

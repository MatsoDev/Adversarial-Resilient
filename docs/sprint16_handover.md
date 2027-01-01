# Sprint 16 Final Handover & Complete Sprint 9–16 Deliverable Audit (`v1.0.0 · Sprint 16`)

**Release:** `v1.0.0 · Sprint 16` (`dashboard/web/release.js`) · **Branch:** `sprint16/final-polish-handover` · **Milestone:** M7 — Final Polish & Handover
**Scope:** Traces **every** Sprint 9–16 deliverable from [`project_plan.md`](project_plan.md) (excluding optional CIC-IDS-2017 / PCAP network-IDS extension) to exact repository files, committed JSON evidence, and automated tests.

> **Honest Final Gate & Checkpoint Summary**
> - **M1 Freeze Gate (`≥93%`):** **BLOCKED** at **`92.5778%`** historical GPU / **`90.9467%`** local CPU operating-validation accuracy. Official **`200,000`-row EMBER2018 test split remains unopened** (`test_evaluated: false`). `FrozenBaseline(..., require_frozen=True)` stays strictly enforced on `POST /predict` and `POST /upload` (HTTP `503`).
> - **Phase 2 Evidence Stage:** All Sprint 9–14 evaluations are **`candidate_exploratory`** (`baseline_frozen: false`).
> - **M4 Robustness Checkpoint (`91%`):** **`below_target`** (`90.625%` best 18-feature scalar policy; `68.75%` `full_stacked_dae` / `67.19%` `ensemble_only` / `65.23%` `full_stacked_nodae` on diagnostic `BPDA-PGD-10`).
> - **External Human Items:** Explicitly **PENDING** (see §3 below — never marked complete by automation).

---

## 1. Sprint 9–16 Deliverable Audit Checklist

*Status key:* **Done (code/doc/evidence)** = implemented, measured/documented, and committed in repo · **Deferred (scope)** = intentionally omitted per M4 single-domain decision or optional plan clause · **Pending (human/host)** = requires human presenter, supervisor, or running Docker daemon.

### Sprint 9 · Adversarial Training (`hardened_v1`)

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| Locked 5-rule evaluation protocol | [`src/defenses/protocol.py`](../src/defenses/protocol.py), [`docs/phase2_evaluation_protocol.md`](phase2_evaluation_protocol.md) | `protocol_id: phase2-ember2018-val256-v1` | `tests/test_results_docs_consistency.py`, `tests/test_defense_integrity.py` | Done |
| Madry-style AT (`hardened_v1`) + one-command pipeline | `src/defenses/adversarial_training.py`, `scripts/run_defense_pipeline.py` | [`results/defense_sprint9_hardened_v1.json`](results/defense_sprint9_hardened_v1.json), [`figures/sprint9_adv_training.png`](figures/sprint9_adv_training.png) | `tests/test_sprint_cli_runners.py` | Done (`candidate_exploratory`) |
| Defense schema validator & `GET /v1/defenses` | `src/evaluation/defense_results.py`, `api/artifacts.py` | [`sprint9_report.md`](sprint9_report.md) | `tests/test_results_docs_consistency.py` | Done |
| `/dashboard/defenses.html` before/after comparison | `dashboard/web/defenses.html`, `dashboard/web/defenses.js` | live UI route `/dashboard/defenses.html` | `tests/test_html_dashboard.py`, `tests/e2e/verify_dashboard.mjs` | Done |

### Sprint 10 · Ensemble + Defensive Distillation (Milestone M3)

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| 3-family diverse ensemble (`hardened_mlp` + `tabular_cnn` + `hist_gbdt`) | `src/defenses/ensemble.py`, `scripts/run_sprint10_defenses.py` | [`results/defense_sprint10_m3.json`](results/defense_sprint10_m3.json) (`28.91%` disagreement; `hist_gbdt` `89.81%` full op-val) | `tests/test_sprint_cli_runners.py` | Done (`candidate_exploratory`) |
| Defensive distillation (`T=20→1`) + gradient-masking & CW-L2 check | `src/defenses/distillation.py`, `scripts/run_sprint10_defenses.py` | [`results/defense_sprint10_m3.json`](results/defense_sprint10_m3.json) (`11.4×` shrinkage; `4.30%` PGD-10) | `tests/test_results_docs_consistency.py` | Done (**dropped** from stack) |
| 3×3 intra-ensemble transfer matrix & M3 report | [`sprint10_report.md`](sprint10_report.md), [`figures/sprint10_m3_comparison.png`](figures/sprint10_m3_comparison.png) | [`results/defense_sprint10_m3.json`](results/defense_sprint10_m3.json) | `tests/test_results_docs_consistency.py` | Done |
| Dashboard vote vs. probability & transfer views | `dashboard/web/defenses.js` | live UI route `/dashboard/defenses.html` | `tests/js/dashboard.test.mjs` | Done |

### Sprint 11 · Input Sanitization + Adversarial Detector

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| Composable `InputSanitizer` (`clip`+`iqr_clamp`+`squeeze`+optional `DAE`) | `src/defenses/sanitizer.py`, `scripts/run_sprint11_defenses.py` | [`results/defense_sprint11_sanitizer_detector.json`](results/defense_sprint11_sanitizer_detector.json) (`33.70%` DAE FPR) | `tests/test_sprint_cli_runners.py` | Done (no-DAE active; DAE off) |
| Pickle-free `AdversarialDetector` (`52` residual/bound stats) | `src/defenses/detector.py`, `scripts/run_sprint11_defenses.py` | [`figures/sprint11_detector_roc.png`](figures/sprint11_detector_roc.png) (`AUC 1.0` dense / `0.50–0.52` policy) | `tests/test_results_docs_consistency.py` | Done (`candidate_exploratory`) |
| `POST /detect` (fail-closed `unavailable`/`null`) & nullable history fields | `api/prediction.py`, `src/evaluation/prediction_history.py` | [`sprint11_report.md`](sprint11_report.md) | `tests/test_sprint14_e2e_fixtures.py` | Done |
| Detector dashboard panel (`Alert ≠ Malware`) | `dashboard/web/research.html`, `dashboard/web/defenses.html` | live UI routes | `tests/e2e/verify_dashboard.mjs` | Done |

### Sprint 12 · Full Stacked Pipeline, Ablations & Comparison Report v1 (Milestone M4)

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| Fail-closed 5-stage `DefensePipeline` (`Sanitizer→Det→Clf→Ens→Result`) | `src/defenses/pipeline.py`, `scripts/run_sprint12_ablation.py` | [`results/defense_sprint12_comparison_v1.json`](results/defense_sprint12_comparison_v1.json) (`49.12s` CPU) | `tests/test_defense_integrity.py`, `tests/test_sprint14_e2e_fixtures.py` | Done |
| 8-configuration ablation + adaptive/BPDA vs. non-adaptive re-attacks | `scripts/run_sprint12_ablation.py` | [`figures/sprint12_ablation.png`](figures/sprint12_ablation.png), [`figures/sprint12_adaptive_vs_nonadaptive.png`](figures/sprint12_adaptive_vs_nonadaptive.png) | `tests/test_results_docs_consistency.py` | Done |
| **Comparison Report v1** + honest M4 checkpoint | [`comparison_report_v1.md`](comparison_report_v1.md), [`sprint12_report.md`](sprint12_report.md) | `checkpoint_m4.status = "below_target"` | `tests/test_results_docs_consistency.py` | Done (`below_target`) |
| Dashboard ablation toggle & pipeline flow | `dashboard/web/defenses.js` | live UI route `/dashboard/defenses.html` | `tests/js/dashboard.test.mjs` | Done |

### Sprint 13 · Backend Hardening, PDF/CSV Reports, SQLite Migrations & Export

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| Zero-dep `%PDF-1.4` & CSV export (`/report?format=csv\|pdf`) | `src/evaluation/pdf_report.py`, `api/prediction.py` | [`sprint13_report.md`](sprint13_report.md) | `tests/test_sprint14_e2e_fixtures.py` | Done |
| SQLite `schema_migrations` (`v1`, `0o600`), `/history` pagination/filters | `src/evaluation/prediction_history.py` | `unavailable != clean` invariant | `tests/test_sprint14_e2e_fixtures.py` | Done |
| TorchScript export (`max \|Δ logit\| = 0.0`), latency JSON, `GET /v1/latency` | `src/models/export.py`, `scripts/benchmark_inference.py`, `api/artifacts.py` | [`results/sprint13_inference_latency.json`](results/sprint13_inference_latency.json) (`onnx: skipped_missing_dependency`) | `tests/test_results_docs_consistency.py`, `tests/test_sprint_cli_runners.py` | Done |
| Dashboard PDF button, history pager, `/detect` panel, latency table | `dashboard/web/research.js`, `dashboard/web/defenses.js` | EN/AR, strict CSP | `tests/e2e/verify_dashboard.mjs` | Done |

### Sprint 14 · Containerization, CI Regression Gate & Final Threat Analysis (Milestone M5)

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| Hardened Docker Compose (`./models:/app/models:ro`, `cap_drop: ALL`, `pids_limit: 512`) | [`docker-compose.yml`](../docker-compose.yml) | valid schema; local daemon stopped | `tests/test_security_config.py` | Done (daemon scan pending) |
| CI deterministic attack/defense regression gate (28 synthetic fixtures) | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml), `tests/test_sprint14_e2e_fixtures.py` | `90.52%` coverage (`868 passed, 6 skipped` at M5 freeze) | `tests/test_sprint14_e2e_fixtures.py` | Done |
| **Final Threat Analysis** (ATLAS v5.6.0, OWASP ML01:2023, R-01..R-09) | [`security/final_threat_analysis.md`](security/final_threat_analysis.md) | registered at `/v1/reports/final-threat-analysis` | `tests/test_docs_links.py` | Done |
| Post-M5 integrity hardening & legacy isolation | `src/defenses/integrity.py`, `requirements-legacy.txt` | commits `7f26982`, `c54ceb4` | `tests/test_defense_integrity.py` | Done |
| Optional CIC-IDS-2017 / PCAP network-IDS pipeline | — | — | — | Deferred (scope) |

### Sprint 15 · Thesis Draft, Slides, Demo Script & Operator Guide (Milestone M6)

| Plan Deliverable | Repo File(s) | Committed Evidence JSON / Fig | Test Suite(s) | Status |
|---|---|---|---|---|
| 8-chapter graduation thesis draft | [`thesis/README.md`](thesis/README.md) (`chapter1`–`chapter8`) | grounded in committed S1–S14 evidence | `tests/test_docs_links.py` | Done (supervisor review pending) |
| 20-slide defense deck outline | [`presentation/slides_outline.md`](presentation/slides_outline.md) | slide-to-source trace | `tests/test_docs_links.py` | Done |
| 10-minute scripted live demo + offline fallback | [`presentation/demo_script_10min.md`](presentation/demo_script_10min.md) | `50020`/`1614` + Phase 2 ablation + PDF/CSV | `tests/test_docs_links.py` | Done (backup video pending) |
| Operator guide (local + Compose + `curl` examples) | [`operator_guide.md`](operator_guide.md) | reflects `7f26982`, `c54ceb4` | `tests/test_docs_links.py` | Done |

### Sprint 16 · Final Polish, Model Cards, Clean-Checkout Repro, Q&A & Release Sync (Milestone M7)

| Plan Deliverable | Repo File(s) | Evidence / Notes | Verification | Status |
|---|---|---|---|---|
| Model card — baseline candidates | [`model_cards/baseline_candidate.md`](model_cards/baseline_candidate.md) | exact hashes, `92.5778%` GPU / `90.9467%` CPU, M1 blocked | `tests/test_docs_links.py` | Done |
| Model card — hardened defense pipeline | [`model_cards/hardened_pipeline_v1.md`](model_cards/hardened_pipeline_v1.md) | `full_stacked_nodae`, S9–S12 ablation, distillation dropped, DAE off | `tests/test_docs_links.py` | Done |
| Clean-checkout reproduction guide | [`how_to_reproduce.md`](how_to_reproduce.md) | verified `python -m scripts.<name>` CLI flags | `tests/test_docs_links.py` | Done |
| Dress-rehearsal plan & role-assigned Q&A guide | [`presentation/defense_qa_guide.md`](presentation/defense_qa_guide.md) | 2 rehearsals + 16 Q&As across AI/DS/CS/SS | `tests/test_docs_links.py` | Done (rehearsals pending) |
| Unified **`v1.0.0 · Sprint 16`** release sync | `dashboard/web/release.js`, `tests/test_journey.py`, `README.md`, `dashboard/README.md`, `AGENTS.md`, `docs/` | historical Sprint 8 narrative preserved | `tests/test_journey.py`, `make js-check js-test` | Done |
| Complete Sprint 9–16 handover checklist | [`sprint16_handover.md`](sprint16_handover.md) | this document | `tests/test_docs_links.py` | Done |

---

## 2. Dataset Cards & Historical Records Reference

- **Dataset cards:** [`data_cards/ember2018.md`](data_cards/ember2018.md) · [`data_cards/cicids2017.md`](data_cards/cicids2017.md) (inactive secondary domain) · [`data_cards/adversarial_ember_v1.md`](data_cards/adversarial_ember_v1.md) · [`data_cards/sprint7_recorded_cases.md`](data_cards/sprint7_recorded_cases.md)
- **Preserved historical Sprint 8 records (not rewritten):** [`sprint8_demo.md`](sprint8_demo.md) · [`ai_journey.md`](ai_journey.md) · [`sprint8_phase1_report.md`](sprint8_phase1_report.md) · [`sprint8_defense_workshop.md`](sprint8_defense_workshop.md)

---

## 3. Explicit Pending External Human & Host Actions (NOT Completed)

1. **2 live dress rehearsals with Q&A (M7):** Follow [`presentation/defense_qa_guide.md`](presentation/defense_qa_guide.md) (§1); log timing & slide fixes.
2. **Live backup demo video recording (M6 → M7):** Record MP4/screen capture of [`presentation/demo_script_10min.md`](presentation/demo_script_10min.md) labeled with commit hash; store offline/USB (never in Git).
3. **Independent human reproduction of Phase 1 demo (M2):** Second team member executes [`sprint8_demo.md`](sprint8_demo.md) on a clean checkout and logs environment/outcome.
4. **Final supervisor review, proofreading & defense sign-off (M6 → M7):** Academic review of [`thesis/README.md`](thesis/README.md), slide deck visuals, and sign-off before Git tag publication (`v1.0.0`).
5. **Docker-enabled host verification & MLflow digest bump (deferred from Sprint 14):** Start Docker daemon, bump `docker-compose.yml` `mlflow` digest from `v3.17.2` to `v3.19.0+`, and pass `make docker-build docker-scan`.
6. **Pre-non-loopback deployment prerequisites (if ever hosted externally):** Add TLS reverse proxy, multi-user authentication, distributed rate limiting, and resolve or formally waive upstream-unfixed `Pillow==13.0.0` (`CVE-2026-137940`).

# Sprint 12 Report — Integrated Defense Pipeline & Ablation Study (M4)

**Date:** 2027-01-01 · **Branch:** `sprint12/full-pipeline-ablation` · **Status:** `candidate_exploratory` (`baseline_frozen: false`)
**Milestone M4 Deliverable:** [Comparison Report v1](comparison_report_v1.md)

---

## What Was Built

1. **Composable, fail-closed `DefensePipeline` ([`src/defenses/pipeline.py`](../src/defenses/pipeline.py)):**
   - Ordered stages: `sanitizer -> detector -> classifier -> ensemble -> result_engine`.
   - Captures per-stage `StageStatus` (`ok`, `disabled`, `unavailable`, `error`), `duration_ms`, and component `versions`.
   - **Fail-closed integrity:** any missing/errored enabled stage returns `status="error"` and `final_label="Unavailable"` with sanitized, path-free error descriptors — never emits `Benign`.
   - **Verdict separation:** returns `classifier_verdict`, discrete `ensemble_vote` (`vote_fraction` separate from probabilities), `detector_alert`, and `final_label` in `{"Malware", "Benign", "Suspicious", "Unavailable"}` with advisory `"An adversarial alert does not prove malware."`.
2. **Real 8-Configuration Ablation & Adaptive Re-Attack ([`scripts/run_sprint12_ablation.py`](../scripts/run_sprint12_ablation.py)):**
   - Reused saved Sprint 4, 9, 10, and 11 bundles read-only (zero retraining; **49.12s** CPU runtime).
   - Verified locked cohort hash `44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955`.
   - Evaluated non-adaptive Phase 1 / baseline replays separately from adaptive FGSM, PGD-10, 18-feature policy PGD-10, raw-logit CW-L2, CNN transfer, and BPDA-PGD-10.
   - Emitted validated [`results/defense_sprint12_comparison_v1.json`](results/defense_sprint12_comparison_v1.json) and two editorial figures: [`sprint12_ablation.png`](figures/sprint12_ablation.png) and [`sprint12_adaptive_vs_nonadaptive.png`](figures/sprint12_adaptive_vs_nonadaptive.png).
3. **Validator, Artifact Registry & Dashboard Integration:**
   - Extended torch-free [`src/evaluation/defense_results.py`](../src/evaluation/defense_results.py) with optional Sprint 12 `pipeline`, `ablation`, and `checkpoint_m4` checks (backward-compatible with Sprints 9–11).
   - Registered `"comparison-v1"`, `"sprint12"`, `"sprint12_ablation"`, and `"sprint12_adaptive_vs_nonadaptive"` in [`src/evaluation/artifacts.py`](../src/evaluation/artifacts.py).
   - Updated `/dashboard/defenses.html` (`defenses.js`, `defenses.css`, `locale.js`) with the 5-stage pipeline flow, 8-config ablation matrix, adaptive vs non-adaptive view toggle, M4 checkpoint card, bilingual strings, and direct links to Comparison Report v1 (preserving Sprints 9–11 views; strict CSP, no inline styles/JS).
4. **Tests:**
   - Added [`tests/test_sprint12_pipeline.py`](../tests/test_sprint12_pipeline.py) covering stage ordering, fail-closed propagation, verdict separation, validator edge cases, and FastAPI `GET /v1/defenses` + `/v1/reports/comparison-v1`.
   - Extended [`tests/js/dashboard.test.mjs`](../tests/js/dashboard.test.mjs) with Sprint 12 adaptive/replay toggle rendering tests.

## Key Measured Highlights

See [Comparison Report v1](comparison_report_v1.md) for full tables, confusion matrices, and deltas.

- **Best balanced stacked pipeline (`full_stacked_nodae`):** **80.86%** clean, **17.39%** clean FPR, **65.23%** adaptive BPDA-PGD-10, **75.00%** logit CW-L2, **100.00%** dense PGD-10 detection (**1.56%** detector FPR), **1.038 ms/sample** CPU.
- **Full `+DAE` tradeoff (`full_stacked_dae`):** **68.75%** BPDA-PGD-10 (+3.52 pp vs no-DAE), **52.17%** benign clean FPR (**+45.65 pp** vs baseline).
- **M4 91% target checkpoint:** `below_target` — **90.62%** best adaptive 18-feature scalar policy (`undefended_baseline`), **68.75%** / **65.23%** best diagnostic L∞ / BPDA. Recommended scope decision: narrow to single-domain EMBER2018 hardening, drop distillation, keep no-DAE sanitization on the default path.

## Provenance & Limits

- M1 remains blocked at **92.5778%** GPU / **90.9467%** CPU (< **93%** freeze gate); `FrozenBaseline(..., require_frozen=True)` stays enforced on `/predict` and `/upload`.
- Official EMBER2018 test split remains unopened.
- `policy_sha256` records `sha256_file` (`75be2639d85a...`); Sprint 9/10 used canonical JSON hash (`8809e9affad9...`) over the identical file.

# Presentation Deck Outline — Final Defense (~20 Slides)

**Project:** Adversarial-Resilient Security Models — Graduation Project 2026–2027, Pharos University in Alexandria
**Team:** 9 members (AI, DS, 2 CS, 5 SS: SS-A / SS-B / SS-C) · **Milestone:** M6 Draft (Sprint 15)
**Target duration:** ~15–18 min talk + 10 min live demo ([`demo_script_10min.md`](demo_script_10min.md)) + Q&A
**Status note for presenters:** Always state **M1 blocked (`92.5778%` GPU / `90.9467%` CPU < `93%`; official 200k test unopened)** and **M4 `below_target` (`90.625%` policy / `65.23%` `full_stacked_nodae` BPDA vs `91%`)** up front — honesty strengthens academic defense credibility.

---

### Slide 1 — Title & Team Identity
- **Key points:** Project title, Pharos University in Alexandria (2026–2027), 9-member cross-disciplinary structure (AI, DS, 2 CS, SS-A/B/C), M6/M7 defense scope.
- **Visual:** Repository logo ([`../figures/arsm-logo.png`](../figures/arsm-logo.png)) + clean team badge bar.
- **Speaker:** SS-C (Lead)
- **Source:** [`../thesis/README.md`](../thesis/README.md)

### Slide 2 — Why Adversarial Malware Detection Matters
- **Key points:** Static ML malware detectors generalize beyond signatures, yet small input perturbations flip verdicts (`91.41% → 5.47%` under unconstrained `PGD-10`, `ε=0.10`). Two industry pitfalls: (1) non-adaptive/gradient-masked benchmarks, (2) claiming feature edits equal working malware.
- **Visual:** Two-column contrast diagram ("Illusion of Robustness" vs. "Our Honest Protocol").
- **Speaker:** SS-C
- **Source:** [`../thesis/chapter1_introduction.md`](../thesis/chapter1_introduction.md)

### Slide 3 — Problem Statement, Research Questions & Scope
- **Key points:** RQ1–RQ5 (M1 freeze gate, Phase 1 attacks/transfer, Phase 2 adaptive defenses, failure modes, hardened system). Primary domain: **EMBER2018 v2**. Secondary domain (`CIC-IDS-2017`): archived/inactive.
- **Visual:** Compact RQ1–RQ5 summary table.
- **Speaker:** SS-C
- **Source:** [`../thesis/chapter1_introduction.md`](../thesis/chapter1_introduction.md)

### Slide 4 — Threat Model v1.0 & Framework Alignment
- **Key points:** Assets `A1–A5`, white-box (`AML.T0043.000`) vs. zero-query transfer (`AML.T0043.002`) vs. excluded HSJ/ZOO (`AML.T0043.001`). OWASP `ML01:2023` (excluded `ML07:2023`). `AML.T0015` applies strictly to `malware_evasion` subset (`y=1→0`).
- **Visual:** Compact trust-boundary + ATLAS/OWASP ID matrix.
- **Speaker:** SS-C
- **Source:** [`../threat_model_v1.0.md`](../threat_model_v1.0.md), [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md)

### Slide 5 — Dataset: Clean-Room EMBER2018 v2 Pipeline
- **Key points:** `1,000,000` records, `2,381` static PE features, clean-room vectorizer (AGPL `elastic/ember` not vendored), `signed-log1p-standardize-v1` (max `|z|` `158.6M → 392.06`, rows `>1,000`: `21 → 0`), latest-15% chronological split (`510k` train / `90k` val / `200k` official test **unopened**), SHA-256 manifest (`14` artifacts verified).
- **Visual:** Split-distribution summary table from [`../data_cards/ember2018.md`](../data_cards/ember2018.md)
- **Speaker:** DS
- **Source:** [`../data_cards/ember2018.md`](../data_cards/ember2018.md), [`../data/README.md`](../data/README.md), [`../model_cards/baseline_candidate.md`](../model_cards/baseline_candidate.md)

### Slide 6 — Locked Phase 2 Protocol & Feature Policy
- **Key points:** `phase2-ember2018-val256-v1`: 5 locked rules, identical `256`-row operating-validation cohort (`92` benign / `164` malicious, `seed=42`, `cohort_indices_sha256: 44f3192eb8c7...`), `assert_no_cohort_leakage()`. **18-feature SS-reviewed scalar policy** vs. clearly separated **2,381-feature `linf_box` diagnostic probe**.
- **Visual:** 5-rule protocol diagram + scalar vs. unconstrained callout.
- **Speaker:** DS
- **Source:** [`../phase2_evaluation_protocol.md`](../phase2_evaluation_protocol.md), [`../sprint8_reviewed_scalar_policy.json`](../sprint8_reviewed_scalar_policy.json)

### Slide 7 — Baselines & Honest M1 Freeze Gate Status
- **Key points:** Sprint 3 10k-row baselines (`RF 84.74%`, `MLP 81.56%`). Sprint 4+ full `510k` searches: **`92.5778%`** unarchived owner-host GPU (`owner-baseline-run-01`, no committed JSON), **`92.18%`** committed extended, **`91.4311%`** committed GPU (`sprint4_regularized_gpu10.json`), **`90.9467%`** local CPU (`cpu_candidate_v1`, NLL-selected Trial 1; Trial 3 hit `92.7067%` selection acc). **Gate strictly enforced: M1 BLOCKED (`<93%`); 200k official test UNOPENED.**
- **Visual:** Bar chart/table comparing all 5 full-data runs against the dashed `93.0%` gate line.
- **Speaker:** AI
- **Source:** [`../results/baseline_reference.json`](../results/baseline_reference.json), [`../results/sprint4_m1_attempt.json`](../results/sprint4_m1_attempt.json), [`../model_cards/baseline_candidate.md`](../model_cards/baseline_candidate.md)

### Slide 8 — Phase 1 White-Box Attacks & CleverHans Cross-Check
- **Key points:** 21 ART configurations (`FGSM`, `PGD`, post-projected `CW-L2`) on 128-row cohort under single-feature `general.size` (`+64 KiB`) probe: **`122/128` (`95.31%`) → `121/128` (`94.53%`)** (`1` boundary flip: row `50020`, `0.5021 → 0.4996`). **21/21 CleverHans cross-checks: `100%` agreement.**
- **Visual:** Summary table of the measured Phase 1 cohort from [`../results/attack_reference.json`](../results/attack_reference.json)
- **Speaker:** AI
- **Source:** [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`../results/attack_reference.json`](../results/attack_reference.json)

### Slide 9 — Surrogate Transfer & Versioned Adversarial Dataset
- **Key points:** `cpu_surrogate_v1` (`TabularCNN`, `73.62%` op-val) → `cpu_candidate_v1` (`TabularMLP`, `90.95%`): **`0/89`** source flips, **`0/119`** transferred target flips under 18-feature policy (vs. `1/119` white-box). Versioned `adversarial_ember_v1` (`n=256`, `6.1 MB`, manifest SHA-256 verified): `1/234` flip (`0.4274%` ASR) at `ε=0.10`.
- **Visual:** Summary table from [`../data_cards/adversarial_ember_v1.md`](../data_cards/adversarial_ember_v1.md)
- **Speaker:** AI
- **Source:** [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`../data_cards/adversarial_ember_v1.md`](../data_cards/adversarial_ember_v1.md)

### Slide 10 — Phase 2 Defense 1: Madry Adversarial Training (`hardened_v1`)
- **Key points:** `25k` train rows, `5` epochs, `linf_box` PGD-5 (`127.45s` CPU). Unconstrained `PGD-10` (`ε=0.10`): **`5.47% → 63.28%` (`+57.81 pp`)**, ASR `94.02% → 22.49%`. Honest cost: clean cohort **`91.41% → 81.64%` (`−9.77 pp`)**, benign FPR **`6.52% → 17.39%` (`+10.87 pp`)**.
- **Visual:** [`../figures/sprint9_policy_protocol.png`](../figures/sprint9_policy_protocol.png) and [`../figures/sprint9_linf_stress.png`](../figures/sprint9_linf_stress.png)
- **Speaker:** AI
- **Source:** [`../sprint9_report.md`](../sprint9_report.md), [`../results/defense_sprint9_hardened_v1.json`](../results/defense_sprint9_hardened_v1.json)

### Slide 11 — Phase 2 Defenses 2 & 3: Diverse Ensemble & Distillation Collapse
- **Key points:** 3-family ensemble (`hardened_mlp` + `tabular_cnn` + non-diff `hist_gbdt`, **`28.91%`** clean disagreement); `hist_gbdt` hit **`89.81%`** op-val (**`7.61%`** FPR) on `25k` rows; cross-family transfer ASR `2.39%–19.11%` vs. `92.09%` WB on CNN. **Defensive distillation (`T=20→1`) FAILED:** median gradient shrank **`11.4×`**, yet collapsed to **`4.30%`** adaptive `PGD-10` and **`40.62%`** unconstrained `CW-L2` → **dropped.**
- **Visual:** [`../figures/sprint10_model_families.png`](../figures/sprint10_model_families.png), [`../figures/sprint10_transfer_heatmap.png`](../figures/sprint10_transfer_heatmap.png), and [`../figures/sprint10_distillation.png`](../figures/sprint10_distillation.png)
- **Speaker:** DS
- **Source:** [`../sprint10_report.md`](../sprint10_report.md), [`../results/defense_sprint10_m3.json`](../results/defense_sprint10_m3.json)

### Slide 12 — Phase 2 Defenses 4 & 5: Sanitizer Trade-off & Detector Blind Spot
- **Key points:** No-DAE (`clip+iqr+squeeze`): preserves **`6.52%`** FPR (`89.06%` clean) but collapses to **`7.42%`** `BPDA-PGD-10`. 4-epoch DAE: `69.14%` BPDA on `hardened_v1` but **`33.70%–39.13%`** clean FPR (`L2` drift `35.35`). Standalone pickle-free `detector_v1`: **`AUC 1.0000 / TPR 100.00%`** on dense/transfer/BPDA & **`0.9550 / 91.41%`** unseen CW-L2 (`1.56%` clean FPR), **blind spot `AUC 0.50–0.52`** on sparse 18-feature policy!
- **Visual:** [`../figures/sprint11_sanitizer_clean_accuracy.png`](../figures/sprint11_sanitizer_clean_accuracy.png) and [`../figures/sprint11_bpda_robustness.png`](../figures/sprint11_bpda_robustness.png)
- **Speaker:** DS
- **Source:** [`../sprint11_report.md`](../sprint11_report.md), [`../results/defense_sprint11_sanitizer_detector.json`](../results/defense_sprint11_sanitizer_detector.json)

### Slide 13 — Integrated 5-Stage Pipeline & 8-Config Ablation (M4)
- **Key points:** Fail-closed flow: `Sanitizer → Detector → Classifier → Ensemble vote → Result engine`. Recommended **`full_stacked_nodae`**: **`80.86%`** clean, **`17.39%`** FPR, **`65.23%`** `BPDA-PGD-10`, **`75.00%`** logit `CW-L2`, **`100.00%`** dense detection (`1.56%` FPR), **`0` silently `Benign`** attacked dense rows, **`1.038 ms/sample`** CPU. `full_stacked_dae`: `68.75%` BPDA but **`52.17%`** FPR.
- **Visual:** [`../figures/sprint12_ablation_accuracy.png`](../figures/sprint12_ablation_accuracy.png) and [`../figures/sprint12_ablation_fpr.png`](../figures/sprint12_ablation_fpr.png)
- **Speaker:** AI + DS
- **Source:** [`../comparison_report_v1.md`](../comparison_report_v1.md), [`../results/defense_sprint12_comparison_v1.json`](../results/defense_sprint12_comparison_v1.json)

### Slide 14 — Adaptive vs. Non-Adaptive Gap & M4 Checkpoint Decision
- **Key points:** Replay overstates robustness (`distilled_only`: **`+9.77 pp`**, `adv_trained_only`: **`+8.98 pp`**). M4 `91%` checkpoint: **`below_target`** (`90.625%` policy, `68.75%` / `65.23%` `L∞`). Scope decision: stay single-domain EMBER2018, keep `full_stacked_nodae`, drop distillation, keep 4-epoch DAE off default path.
- **Visual:** [`../figures/sprint12_replay_vs_adaptive.png`](../figures/sprint12_replay_vs_adaptive.png), [`../figures/sprint12_adaptive_gap.png`](../figures/sprint12_adaptive_gap.png), and [`../figures/sprint12_cnn_transfer.png`](../figures/sprint12_cnn_transfer.png)
- **Speaker:** AI
- **Source:** [`../comparison_report_v1.md`](../comparison_report_v1.md)

### Slide 15 — System Architecture, Hardening & Post-M5 Integrity
- **Key points:** One-way dependency rules (`tests/test_architecture.py`), fail-closed `/predict`, `/upload`, `/detect` (`unavailable != clean`), SQLite `schema_migrations` (`0o600`), stdlib **`%PDF-1.4`** + formula-safe CSV export, centralized SHA-256 verification (`src/defenses/integrity.py`), per-row `Unavailable` errors.
- **Visual:** Mermaid architecture diagram from [`../thesis/chapter6_system_design.md`](../thesis/chapter6_system_design.md)
- **Speaker:** CS-1
- **Source:** [`../architecture.md`](../architecture.md), [`../sprint13_report.md`](../sprint13_report.md)

### Slide 16 — Bilingual Dashboard, TorchScript Latency & CI Verification
- **Key points:** Plain HTML/CSS/JS EN/AR (RTL) dashboard, strict self-only CSP, zero inline scripts/styles. TorchScript parity **`max |Δ logit| = 0.0`**: `hardened_v1` b1 p50 **`0.9755 ms`** (`cpu_candidate_v1`: `1.0000 ms`; ONNX skipped). Loopback-bound Uvicorn serving (`--no-proxy-headers`, `--no-server-header`). Local verification: **`885 passed, 6 skipped`**, **`90.67%`** coverage, `19/19` JS tests (`--test-coverage-lines=75`); CI runs Node 22 headless Chromium CDP E2E (`tests/e2e/verify_dashboard.mjs`).
- **Visual:** Compact TorchScript latency table from [`../results/sprint13_inference_latency.json`](../results/sprint13_inference_latency.json) (dashboard UI screenshots removed with `dashboard/`)
- **Speaker:** CS-2
- **Source:** [`../sprint13_report.md`](../sprint13_report.md), [`../progress.md`](../progress.md), [`../results/sprint13_inference_latency.json`](../results/sprint13_inference_latency.json)

### Slide 17 — Live Demo Transition
- **Key points:** 10-minute scripted walkthrough: single measured case (`50020` / `1614`) → Phase 1/2 evidence → baseline vs. hardened → `Alert ≠ Malware` separation → PDF/CSV export → offline fallback ready if needed.
- **Visual:** Transition card linking to [`demo_script_10min.md`](demo_script_10min.md) (recorded backup video: **PENDING human recording**).
- **Speaker:** CS-1 + AI (handoff)
- **Source:** [`demo_script_10min.md`](demo_script_10min.md)

### Slide 18 — 4-Layer Realism Gap & Final Threat Analysis
- **Key points:** Only Layer 1 (scalar bounds on 18 features) is reviewed; Layers 2–4 (coupled consistency, PE binary validity, preserved runtime behavior) are **`not_established`**. Untested: detector-evading adaptive attacks, `HSJ`/`ZOO`. Residual risks: `R-01` loopback/TLS, `R-02` unfixed upstream `Pillow==13.0.0 CVE-2026-137940` (unreachable), `R-05` transitive lockfile & PyTorch audit gap.
- **Visual:** 4-layer status matrix (1 green/amber, 3 gray `not_established`).
- **Speaker:** SS-A / SS-C
- **Source:** [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md)

### Slide 19 — Honest Limitations & Key Lessons Learned
- **Key points:** M1 blocked (`92.5778%` GPU / `90.9467%` CPU), official test unopened; EMBER2018 temporal limit (2018); `25k` Phase 2 training subset; `11.4×` distillation warning; FPR matters as much as robust accuracy; fail-closed beats optimistic defaults.
- **Visual:** 4-card takeaway grid ("What Worked", "What Failed", "What Is Unproven", "What We Refused to Ship").
- **Speaker:** SS-C
- **Source:** [`../thesis/chapter8_conclusion.md`](../thesis/chapter8_conclusion.md)

### Slide 20 — Prioritized Future Work & Q&A Readiness
- **Key points:** P1 close M1 `≥93%` with full `510k` `LightGBM`/`HistGBDT`/tuned GPU MLP & open test **once**; P2 scale Madry AT + weighted ensemble; P3 retrain residual DAE + policy-aware sparse detector + joint adaptive attacks; P4 isolated-lab Windows PE validation; P5 Pillow/PyTorch audit hygiene & TLS proxy; P6 optional CIC-IDS-2017 / EMBER2024.
- **Visual:** Prioritized P1–P6 roadmap + thank-you / repo QR placeholder.
- **Speaker:** All (Q&A topic rotation: AI attacks/AT, DS data/distillation/detector, CS API/CI, SS-A/B PE/IDS, SS-C threat model/ethics).
- **Source:** [`../thesis/chapter8_conclusion.md`](../thesis/chapter8_conclusion.md)

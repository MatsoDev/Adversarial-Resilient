# Chapter 1 — Introduction, Motivation, Scope & Team Roles

**Owner:** SS-C (Threat Analysis & Documentation Lead) · **Milestone:** M6 Draft (`candidate_exploratory`)

---

## 1.1 Motivation

Machine-learning (ML) classifiers are increasingly deployed at the front line of cybersecurity to triage unknown Windows executables and network traffic at scale. Unlike traditional signature-matching engines, statistical and neural detectors generalize to previously unseen malware variants by learning patterns over high-dimensional static or behavioral features. However, this reliance on continuous feature representations introduces an asymmetric attack surface: **adversarial evasion**. An adversary with access to a detector's parameters—or even a surrogate model trained on similar public data—can introduce small, carefully crafted perturbations to input features that shift a classifier's decision from *Malicious* to *Benign* (malware evasion) or from *Benign* to *Malicious* (false-positive induction), without drastically altering surface-level norms.

For academic and engineering teams building security ML pipelines, two common pitfalls distort published findings:

1. **Inflated robustness from weak or non-adaptive evaluation.** Replaying stale perturbations generated against an undefended baseline, or reporting results on defenses exhibiting *gradient masking* (such as naive defensive distillation), creates the illusion of resilience that collapses immediately against fresh adaptive optimization.
2. **Conflating feature-space perturbations with real executable evasion.** Changing a single numeric coordinate (such as `general.size`) in a preprocessed vector without recomputing coupled byte histograms, section tables, and hashes—or verifying that a modified binary still executes—does **not** prove real-world malware bypass.

This graduation project addresses both pitfalls by engineering a **reproducible, fail-closed, honestly benchmarked** adversarial ML research platform that couples empirical rigor with operational security controls.

## 1.2 Problem Statement

Static Windows Portable Executable (PE) malware detectors trained on the **EMBER2018 v2** feature representation (`2,381` dimensions) suffer severe accuracy collapse under bounded white-box `L∞` feature-space perturbations (`91.41%` clean cohort accuracy dropping to **`5.47%`** under unconstrained `PGD-10`, `ε=0.10`, on our `cpu_candidate_v1` baseline). At the same time, deploying candidate defenses blindly risks degrading clean detection accuracy, spiking benign false-positive rates (FPR), obscuring genuine model weakness behind obfuscated gradients, or leaking unsafe inference artifacts over unauthenticated web interfaces.

We therefore formulate the core engineering and research problem as follows:

> *How can a multi-disciplinary student team design, evaluate, harden, and serve an adversarial-resilient static PE malware detection pipeline on commodity CPU hardware such that (a) data provenance, split hygiene, and baseline qualification gates cannot be bypassed silently, (b) every defense is benchmarked under locked adaptive and non-adaptive protocols with full clean/FPR accounting, and (c) every limitation—including the feature-space to problem-space gap—is surfaced transparently to operators and reviewers?*

## 1.3 Research Questions

| ID | Research Question | Primary Chapters |
|---|---|---|
| **RQ1** | Can classical and neural static PE classifiers trained on a strictly time-split EMBER2018 v2 corpus satisfy a predeclared **93.0000%** validation/test freeze gate under commodity CPU and local single-GPU budgets? | Ch. 3, Ch. 4 |
| **RQ2** | How vulnerable is a calibrated `TabularMLP` candidate to white-box (`FGSM`, `PGD`, `CW-L2`) and black-box surrogate transfer (`TabularCNN → TabularMLP`) perturbations under (a) an SS-reviewed 18-feature scalar policy and (b) unconstrained `L∞` diagnostic probes? | Ch. 4 |
| **RQ3** | To what extent do five distinct Phase 2 defenses—Madry adversarial training, a diverse 3-family ensemble, Papernot defensive distillation, composable input sanitization (no-DAE vs. bottleneck DAE), and a standalone residual detector—preserve clean accuracy/FPR while resisting **fresh adaptive** and **BPDA** re-attacks? | Ch. 5 |
| **RQ4** | Which failure modes emerge when defenses are evaluated honestly under adaptive optimization (e.g., gradient masking, autoencoder drift, sparse-attack detector blind spots), and what architecture best balances robustness, FPR, latency, and fail-closed safety? | Ch. 5, Ch. 7 |
| **RQ5** | How can research artifacts, gated inference, standalone detection, tamper-evident model bundles, audit history, and bilingual (EN/AR) visualizations be integrated into a hardened, CI-verified system without exposing raw datasets, weights, or unsafe fallbacks? | Ch. 6 |

## 1.4 Project Scope & Non-Goals

### In Scope
- **Primary domain:** Static Windows PE malware classification using **EMBER2018 v2** (`1,000,000` records, `2,381` numeric features; `signed-log1p-standardize-v1`, `SEED=42`).
- **Offline tooling validation:** MNIST quickstart demo (`scripts/art_quickstart.py`) and educational before/after `TabularMLP` walkthrough (`/v1/training-demo`) solely to verify library wiring and pedagogy.
- **Attacks (feature space):** White-box `FGSM`, `PGD`, `CW-L2`, straight-through `BPDA-PGD-10`, and offline surrogate transfer (`AML.T0043.000`, `AML.T0043.002`) via **IBM ART** with **CleverHans** cross-checks.
- **Defenses (Phase 2, Sprints 9–12):** Madry-style adversarial training (`hardened_v1`), diverse 3-model ensemble (`hardened_mlp` + `tabular_cnn` + non-differentiable `hist_gbdt`), Papernot defensive distillation (`T=20→1`), composable `InputSanitizer` (`clip` + `iqr_clamp` + `squeeze` + optional `DAE`), pickle-free standalone `AdversarialDetector` (`DetectorMLP`), and integrated fail-closed `DefensePipeline`.
- **Product & verification layer:** FastAPI service, plain HTML/CSS/JS bilingual (EN/AR) dashboard with strict CSP, SQLite batch audit history (`schema_migrations`, POSIX `0o600`), stdlib `%PDF-1.4` and formula-safe CSV export, TorchScript CPU latency benchmarks, loopback-first API/database hardening, GitHub Actions CI, and headless Chromium E2E tests.

### Explicitly Out of Scope
- **Network intrusion domain (`CIC-IDS-2017`):** Active Phase 2 defense domain (`77` cleaned, deduplicated `float32` flow features across `stratified`, `chronological_per_file`, and `day_holdout` splits), documented in [`phase2_cicids_report.md`](../phase2_cicids_report.md). Prior single-domain EMBER-only Phase 2 reports are archived at Git tag `archive/ember-only-v1`.
- **Optional supplementary datasets:** `CIC-MalMem` and `NSL-KDD` were skipped in Sprint 2.
- **Query-only black-box optimization (`AML.T0043.001`):** `HopSkipJump` and `ZOO` are **not implemented and not run**.
- **Problem-space PE rewriting & live malware:** No real Windows PE binaries are downloaded, modified, executed, or packed.
- **Training-time poisoning / supply-chain compromise:** Raw EMBER files are verified via SHA-256 digests; poisoning and backdoors are outside thesis scope.
- **Unauthenticated public deployment:** Services default to loopback (`127.0.0.1`); shared exposure requires external TLS, multi-user auth, and distributed rate limiting.

## 1.5 Two-Semester Roadmap & Gate Posture

The project followed the 16-sprint graduation schedule tracked in [`progress.md`](../progress.md):

```mermaid
flowchart LR
    M0["M0 · S1 (W1-2)<br/>Foundations & ART MNIST"] --> M1["M1 · S3-S4 (W5-8)<br/>Baseline Gate (BLOCKED <93%)"]
    M1 -. "candidate_exploratory" .-> M2["M2 · S5-S8 (W9-16)<br/>Attacks, Transfer & Dataset"]
    M2 --> M3["M3 · S9-S10 (S2 W1-4)<br/>AT, Ensemble & Distillation"]
    M3 --> M4["M4 · S11-S12 (S2 W5-8)<br/>Sanitizer, Detector & Ablation"]
    M4 --> M5["M5 · S13-S14 (S2 W9-12)<br/>Export, CI & Freeze"]
    M5 --> M6["M6 · S15 (S2 W13-14)<br/>Thesis, Slides & Demo"]
    M6 --> M7["M7 · S16 (S2 W15-16)<br/>Rehearsal & Final Defense"]
```

| Milestone | Status at Sprint 15 | Evidence Anchor |
|---|---|---|
| M0 · Foundations | Complete | [`art_quickstart_results.json`](../results/art_quickstart_results.json) |
| M1 · Frozen Baseline (`≥93%`) | **`LightGBM` passed** (`94.6711%` val → **`96.8565%` single-shot 200k test**); PyTorch neural `< 93%` (`91.2178%` GPU / `90.9467%` CPU, HTTP `503`) | [`baseline_candidate.md`](../model_cards/baseline_candidate.md), [`ember_m1_gbdt_test_once.json`](../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json) |
| M2 · Phase 1 Report & Adversarial Dataset | Complete (`n=1,000 × 3` seeds, converged `86.7733%` `TabularCNN` surrogate, `13/13` CleverHans `4.0.0`, `adversarial_ember_v1` manifest) | [`sprint8_phase1_report.md`](../sprint8_phase1_report.md) |
| M3 · Phase 2 `CIC-IDS-2017` AT, Ensemble & Distillation | Complete across `stratified`, `chronological_per_file`, and `day_holdout` (`distillation` rejected) | [`phase2_cicids_report.md`](../phase2_cicids_report.md) |
| M4 · Full Fail-Closed Defense Stack & Ablation | Complete (`8`-config ablation, `fail_closed_missing_detector_passed: True`, TorchScript parity `max_diff=0.0`) | [`phase2_cicids_report.md`](../phase2_cicids_report.md), [`hardened_pipeline_v1.md`](../model_cards/hardened_pipeline_v1.md) |
| M5 · Feature Freeze, Integrity Hardening & CI Gate | Complete (`868 passed, 6 skipped`, `90.52%` coverage; Pillow CVE noted) | [`final_threat_analysis.md`](../security/final_threat_analysis.md), [`progress.md`](../progress.md) |
| M6 · Thesis Draft, Slides & Demo Script | Drafted in Sprint 15; **backup video recording & supervisor review pending** | [`progress.md`](../progress.md) |
| M7 · Final Defense | Pending (**2 live dress rehearsals & supervisor sign-off pending**) | [`progress.md`](../progress.md) |

## 1.6 Team Structure & Thesis Ownership

Pharos University in Alexandria — **9 members** organized into four functional tracks with weekly cross-team syncs (30 min AI + Security, 20 min full-team stand-up):

| Track | Headcount | Core Engineering Ownership | Thesis Chapters |
|---|---:|---|---|
| **AI Engineer (AI)** | 1 | Baseline tuning, ART/CleverHans attack harness, surrogate transfer, Madry AT, ensemble & defense integration | Ch. 4, Ch. 5 |
| **Data Scientist / Second ML (DS)** | 1 | EMBER/CICIDS preprocessing, EDA, manifests, locked Phase 2 protocol, distillation, sanitizer & detector | Ch. 3, Ch. 5 |
| **Computer Science (CS)** | 2 | FastAPI service, plain HTML/CSS/JS EN/AR dashboard, SQLite migrations, PDF/CSV export, TorchScript benchmarks, CI & E2E | Ch. 6 |
| **Security — SS-A (Malware)** | 2 | EMBER feature layout, PE structure constraints, 18-feature scalar feasibility review | Ch. 2, Ch. 7 |
| **Security — SS-B (Network)** | 2 | CIC-IDS-2017 literature/critique (Engelen et al., 2021), attack taxonomy & network extension scoping | Ch. 2, Ch. 8 |
| **Security — SS-C (Lead)** | 1 | Threat model v0.1 → v1.0, MITRE ATLAS & OWASP ML Top 10 alignment, final threat analysis, ethics & documentation | Ch. 1, Ch. 7, Editor |

## 1.7 Summary of Thesis Contributions

1. **Clean-room, SHA-256-verified malware ML pipeline** over `1,000,000` EMBER2018 v2 records with a strict latest-15% chronological validation split and unopened 200k official test set ([Chapter 3](chapter3_methodology_datasets.md)).
2. **Honest baseline and Phase 1 attack evidence**, cross-checking **ART** against **CleverHans** across 21 exploratory configurations, executing zero-query surrogate transfer (`TabularCNN → TabularMLP`), and publishing a versioned 256-row adversarial dataset manifest ([Chapter 4](chapter4_attacks_phase1.md)).
3. **Locked adaptive Phase 2 evaluation (`phase2-ember2018-val256-v1`)** comparing five defense families and an 8-configuration ablation stack—quantifying real gains (`full_stacked_nodae`: **65.23%** BPDA-PGD-10, **100.00%** dense detection) alongside honest failures (distillation gradient shrinkage **11.4×** → **4.30%** adaptive PGD-10; 4-epoch DAE **52.17%** FPR; sparse-policy detector blind spot **AUC `0.50–0.52`**) ([Chapter 5](chapter5_defenses_phase2.md)).
4. **Hardened, fail-closed engineering platform** with strict M1 gating, centralized defense-bundle SHA-256 verification (`src/defenses/integrity.py`, commit `7f26982`), SQLite `schema_migrations`, stdlib `%PDF-1.4` export, bilingual EN/AR dashboard under strict CSP, TorchScript CPU latency parity (`max |Δ logit| = 0.0`), and automated JSON/report consistency guards ([Chapter 6](chapter6_system_design.md)).
5. **Four-layer feature-space vs. problem-space analysis** and pinned **MITRE ATLAS v5.6.0 / OWASP ML01:2023** threat posture distinguishing clearly between what is defended, what failed, and what requires isolated-lab PE validation ([Chapter 7](chapter7_threat_analysis_ethics.md)).

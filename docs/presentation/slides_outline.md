# Presentation Deck Outline — Final Defense (~20 Slides)

**Project:** Adversarial-Resilient Security Models — Graduation Project 2026–2027, Pharos University in Alexandria
**Team:** 9 members (AI, DS, 2 CS, 5 SS: SS-A / SS-B / SS-C) · **State:** Two-domain Colab Pro GPU reset complete (`feat/colab-two-domain-reset`)
**Target duration:** ~15–18 min talk + 10 min walkthrough ([`demo_script_10min.md`](demo_script_10min.md)) + Q&A
**Status note for presenters:** State both headline wins and honest caveats up front:
- **Phase 1 (`EMBER2018`):** **`LightGBM` passed M1 (`94.6711%` op-val → `96.8565%` single-shot 200k test)**; PyTorch neural candidates stayed `< 93%` (`91.2178%`), so FastAPI `/predict` and `/upload` intentionally remain **HTTP `503`**.
- **Phase 2 (`CIC-IDS-2017`):** In-distribution accuracy exceeds `99.4%`, but unseen `day_holdout` (Fri-PM) collapses to **`48.27%–67.59%`**, defensive distillation collapses to **`15.80%`/`28.70%` CW-L2**, and sparse policy edits evade the detector (`AUC ~0.50`).

---

### Slide 1 — Title & Team Identity
- **Key points:** Project title, Pharos University in Alexandria (2026–2027), 9-member structure (AI, DS, 2 CS, SS-A/B/C), two-domain scope (**`EMBER2018`** + **`CIC-IDS-2017`**).
- **Visual:** Repository logo ([`../figures/arsm-logo.png`](../figures/arsm-logo.png)).
- **Speaker:** SS-C (Lead)
- **Source:** [`../thesis/README.md`](../thesis/README.md)

### Slide 2 — Why Adversarial Security ML Needs Honest Evaluation
- **Key points:** Two common pitfalls: (1) non-adaptive/gradient-masked benchmarks (e.g., distillation), (2) treating numeric feature edits as valid PE binaries or PCAP traffic, or treating in-distribution random splits as unseen-attack generalization.
- **Visual:** "Illusion of Robustness" vs. "Our Two-Domain Honest Protocol".
- **Speaker:** SS-C
- **Source:** [`../thesis/chapter1_introduction.md`](../thesis/chapter1_introduction.md)

### Slide 3 — Research Questions & Two-Domain Design
- **Key points:** RQ1 (`EMBER2018` M1 gate), RQ2 (white-box + converged surrogate transfer), RQ3 (`CIC-IDS-2017` 3-split baselines + 5-family defense stack), RQ4 (failure modes under adaptive testing), RQ5 (hardened fail-closed API & CI).
- **Speaker:** SS-C
- **Source:** [`../thesis/chapter1_introduction.md`](../thesis/chapter1_introduction.md)

### Slide 4 — Threat Model v1.0 & Framework Alignment
- **Key points:** MITRE ATLAS `AML.T0043.000` (WB), `AML.T0043.002` (transfer), excluded `AML.T0043.001` (HSJ/ZOO); OWASP `ML01:2023`; `problem_space_validated: false` across both domains.
- **Speaker:** SS-C
- **Source:** [`../threat_model_v1.0.md`](../threat_model_v1.0.md), [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md)

### Slide 5 — Domain 1 Dataset: Clean-Room `EMBER2018 v2`
- **Key points:** `1,000,000` records, `2,381` static PE features, clean-room vectorizer, `signed-log1p-standardize-v1`, chronological split (`510k` train / `90k` val `50/25/25` / `200k` official test), SHA-256 verified manifest.
- **Speaker:** DS
- **Source:** [`../data_cards/ember2018.md`](../data_cards/ember2018.md), [`../data/README.md`](../data/README.md)

### Slide 6 — Phase 1 M1 Gate: GBDT Pass vs. PyTorch Overfitting
- **Key points:** `LightGBM` **`94.6711%` op-val → `96.8565%` single-shot official `200,000`-row test** (`F1 0.9685`, `AUC 0.99355`, `FPR 3.00%`, `0.0728 ms/row`); `HistGBDT` `93.5200%` op-val; PyTorch `TabularMLP` peaked at epoch 1 (`91.2178%`, reg. `90.0533%`) — so PyTorch `baseline_v1` stays unfrozen (**HTTP `503`**).
- **Visual:** [`../figures/phase1_ember_models.png`](../figures/phase1_ember_models.png)
- **Speaker:** AI
- **Source:** [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json`](../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json)

### Slide 7 — Phase 1 Attacks & CleverHans `4.0.0` Cross-Check
- **Key points:** Pilot `n=256`: `13/13` CleverHans `4.0.0` checks `completed`; unconstrained `CW-L2` `20.70% → 0.00%` constrained. Multi-seed `n=1,000 × 3`: WB `FGSM` mean ASR `0.04%–0.33%`, `PGD-10` `0.11%–0.22%`, `PGD-20 ε=0.20` `0.29%`, `CW-L2` `0.00%`.
- **Visual:** [`../figures/phase1_ember_attacks_n1000.png`](../figures/phase1_ember_attacks_n1000.png)
- **Speaker:** AI
- **Source:** [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`../results/phase1_ember_gpu/ember_attacks_n1000_seed42.json`](../results/phase1_ember_gpu/ember_attacks_n1000_seed42.json)

### Slide 8 — Converged `TabularCNN` Surrogate & `adversarial_ember_v1`
- **Key points:** Converged `TabularCNN` surrogate **`86.7733%` op-val** (`best_ep=15`, `+13.15 pp` over old 1-epoch `73.62%`). Transfer ASR `CNN → MLP` stayed **`0.00%–0.07%`** (`0/7`, `0/4`, `0/2` conditional). Regenerated `adversarial_ember_v1` (`n=1,000`, `clean_acc=91.10%`, max ASR `0.22%` at `fgsm_eps0p1`).
- **Speaker:** AI
- **Source:** [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md), [`../data/manifests/adversarial_ember_v1_gpu.json`](../data/manifests/adversarial_ember_v1_gpu.json)

### Slide 9 — Domain 2 Dataset: `CIC-IDS-2017` Three-Split Baseline Design
- **Key points:** Full cleaned, `float32`-deduplicated `77`-dim dataset across `stratified` (`1.75M/375k/375k`), `chronological_per_file`, and `day_holdout` (Fri-PM DDoS + PortScan unseen). Scalar policy: `26` mutable features (`0` violations across `2,830,743` raw rows; `coupled_rate_features_enforced: false`).
- **Speaker:** DS
- **Source:** [`../data_cards/cicids2017.md`](../data_cards/cicids2017.md), [`../cicids2017_scalar_policy.json`](../cicids2017_scalar_policy.json)

### Slide 10 — Empirical Temporal Leakage (`day_holdout` Collapse)
- **Key points:** `stratified`: `99.81%–99.93%` test acc (`LightGBM 99.9263%`). `chronological_per_file`: `99.43%–99.79%`. **`day_holdout` (Fri-PM unseen):** collapses to **`48.27%–67.59%`** (`LightGBM F1=0.0037`!), confirming Engelen et al. (2021).
- **Visual:** [`../figures/phase2_cicids_splits_baselines.png`](../figures/phase2_cicids_splits_baselines.png)
- **Speaker:** DS
- **Source:** [`../phase2_cicids_report.md`](../phase2_cicids_report.md)

### Slide 11 — Phase 2 Defense 1: Madry Adversarial Training (`n=1,000 × 3`)
- **Key points:** Full-data `10`-epoch Madry AT lifts `stratified` unconstrained `L∞ PGD-10 ε=0.2` from **`60.07% → 67.23%` (`+7.16 pp`)**, `ε=0.5` from **`15.03% → 23.47%` (`+8.44 pp`)**, `CW-L2` `13.90% → 16.90%`; policy attacks stay `≥ 99.83%`. `chronological_per_file`: `87.70%` at `PGD-10 ε=0.2`.
- **Visual:** [`../figures/phase2_cicids_at_robustness.png`](../figures/phase2_cicids_at_robustness.png)
- **Speaker:** AI
- **Source:** [`../phase2_cicids_report.md`](../phase2_cicids_report.md), [`../results/phase2_cicids_gpu/cicids_stratified/cicids_at.json`](../results/phase2_cicids_gpu/cicids_stratified/cicids_at.json)

### Slide 12 — Phase 2 Defenses 2 & 3: Ensemble Transfer & Distillation Collapse
- **Key points:** 3-family ensemble (`hardened_mlp` + `tabular_cnn` + non-diff `hist_gbdt`): `100.00%` clean (`stratified`), `99.80%`/`99.90%` (`chronological_per_file`). Cross-family transfer ASR `3.90%–16.20%` vs `87.20%` WB on CNN (`hist_gbdt`: `n/a_non_differentiable`). **Distillation (`T=20→1`) REJECTED:** mean gradient collapsed (`0.0000`/`0.0002`), adaptive `CW-L2` hit **`15.80%`/`28.70%`**.
- **Visual:** [`../figures/phase2_cicids_transfer_heatmap.png`](../figures/phase2_cicids_transfer_heatmap.png), [`../figures/phase2_cicids_distillation.png`](../figures/phase2_cicids_distillation.png)
- **Speaker:** DS
- **Source:** [`../phase2_cicids_report.md`](../phase2_cicids_report.md)

### Slide 13 — Phase 2 Defenses 4 & 5: Sanitizer & Standalone Detector Blind Spot
- **Key points:** Clean `hardened_mlp` (`stratified`): `100.00%` raw/no-DAE → `99.80%` full (`0.12%` FPR). Pickle-free detector (`0.7%` / `3.6%` clean FPR): **`0.9916–1.0000` AUC** on dense `L∞`/transfer/BPDA, `0.9106–0.9464` unseen `CW-L2`, **blind spot `0.5002–0.5043` AUC** on sparse `policy_cw_l2`!
- **Visual:** [`../figures/phase2_cicids_detector_auc.png`](../figures/phase2_cicids_detector_auc.png)
- **Speaker:** DS
- **Source:** [`../phase2_cicids_report.md`](../phase2_cicids_report.md)

### Slide 14 — Eight-Config Fail-Closed `DefensePipeline` & `Alert ≠ Attack`
- **Key points:** `fail_closed_missing_detector_passed: True` on both splits. `full_stacked_nodae` routes **`933/1,000`** (`stratified`) / **`948/1,000`** (`chronological_per_file`) dense-attacked flows to `Suspicious` (`0` silent `Benign`!) at `0.72%` clean FPR (`stratified`).
- **Visual:** [`../figures/phase2_cicids_ablation_labels.png`](../figures/phase2_cicids_ablation_labels.png), [`../figures/phase2_cicids_ablation_fpr.png`](../figures/phase2_cicids_ablation_fpr.png), [`../figures/phase2_cicids_replay_vs_adaptive.png`](../figures/phase2_cicids_replay_vs_adaptive.png)
- **Speaker:** AI + DS
- **Source:** [`../phase2_cicids_report.md`](../phase2_cicids_report.md), [`../model_cards/hardened_pipeline_v1.md`](../model_cards/hardened_pipeline_v1.md)

### Slide 15 — System Architecture, Fail-Closed API & Latency
- **Key points:** Strict one-way imports (`src/` never imports `api/`/`scripts/`/`tests/`), HTTP `503` M1 gate, `detector_status: "unavailable"` (`!= "clean"`), SQLite `0o600` + `%PDF-1.4`/CSV export. CPU TorchScript parity `max_diff=0.0`: `CIC-IDS` `hardened_mlp` `0.1933 → 0.1009 ms` (`155,652 rows/s` b32); `EMBER` reference in `sprint13_report.md`.
- **Speaker:** CS-1 / CS-2
- **Source:** [`../architecture.md`](../architecture.md), [`../sprint13_report.md`](../sprint13_report.md)

### Slide 16 — Live API Walkthrough Transition
- **Key points:** 10-minute OpenAPI `/docs` + read-only `/v1/*` + gated `/detect` & `/predict` walkthrough with offline PNG fallback.
- **Speaker:** CS-1 + AI
- **Source:** [`demo_script_10min.md`](demo_script_10min.md)

### Slide 17 — Four-Layer Realism Gap & Security Posture
- **Key points:** Only Layer 1 (scalar bounds) is checked (`18` EMBER, `26` CIC-IDS); Layers 2–4 (coupled consistency, PE/PCAP rewriting, runtime behavior) remain `not_established`. Residual risks `R-01`–`R-07` documented in Final Threat Analysis.
- **Speaker:** SS-A / SS-C
- **Source:** [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md)

### Slide 18 — Honest Limitations & Key Lessons Learned
- **Key points:** `day_holdout` drop (`48.27%–67.59%`), PyTorch EMBER epoch-1 overfitting, distillation collapse, sparse detector blind spot, untested joint detector-evading attacks, `unavailable != clean`.
- **Speaker:** SS-C
- **Source:** [`../thesis/chapter8_conclusion.md`](../thesis/chapter8_conclusion.md)

### Slide 19 — Prioritized Future Work & Q&A
- **Key points:** P1 differentiable `EMBER` model clearing `93%` (e.g., TabNet/FT-Transformer/deep ResNet with domain-shift regularization); P2 coupled flow-rate + PCAP/PE problem-space validation; P3 sparse policy-aware detector + joint adaptive attacks; P4 unseen-day domain generalization on `CIC-IDS-2017` / newer corpora; P5 TLS/auth proxy + dependency hygiene.
- **Speaker:** All
- **Source:** [`../thesis/chapter8_conclusion.md`](../thesis/chapter8_conclusion.md)

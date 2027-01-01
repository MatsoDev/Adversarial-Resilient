# Final Defense Dress-Rehearsal Plan & Examiner Q&A Guide (`v1.0.0 · Sprint 16`)

**Companion deliverables:** [`slides_outline.md`](slides_outline.md) (~20 slides) · [`demo_script_10min.md`](demo_script_10min.md) (10-min live walkthrough + offline fallback) · [`../thesis/README.md`](../thesis/README.md) (8-chapter thesis draft) · [`../comparison_report_v1.md`](../comparison_report_v1.md) · [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md)

> **⚠️ PENDING EXTERNAL HUMAN ACTIONS — NOT Completed**
> Automated tooling prepared this plan and Q&A bank, **not** the rehearsals themselves. The following must be executed by the real 9-member team before the M7 defense:
> 1. **Dress Rehearsal 1** (full timed talk + live demo + tough Q&A, recording issues & fixes) — **PENDING**
> 2. **Dress Rehearsal 2** (polished run-through + offline fallback drill + final slide timing check) — **PENDING**
> 3. **Live backup demo video recording** (following [`demo_script_10min.md`](demo_script_10min.md)) — **PENDING**
> 4. **Supervisor review, proofreading & final defense sign-off** — **PENDING**

---

## 1. Two-Rehearsal Schedule & Timed Defense Agenda

### Target Defense Slot (30 Minutes Total)

| Block | Duration | Owner(s) | Goal |
|---|---:|---|---|
| Slides 1–5: Motivation, Threat Model & Datasets | `4:00` | SS-C, DS | State M1/M4 honesty early; define EMBER2018 v2 & 4-layer realism gap |
| Slides 6–9: Protocol, Baselines, Attacks & Transfer | `4:00` | AI, DS | Present locked protocol, blocked M1 gate, 21 cross-checks, transfer `0/119` |
| Slides 10–16: Phase 2 Defenses, System & Latency | `5:00` | AI, CS | Contrast `hardened_v1`/`full_stacked_nodae` vs. distillation collapse & DAE FPR; show CI & latency |
| Slide 17: Live Demo (or Offline Fallback Video) | `10:00` | SS-C, AI, CS | Execute [`demo_script_10min.md`](demo_script_10min.md): `50020`/`1614` → ablation → `Alert ≠ Malware` → PDF/CSV |
| Slides 18–20: Realism Gap, Conclusion & Future Work | `2:00` | SS-C | Tie RQ1–RQ5 to measured evidence; present residual risks & P1–P6 roadmap |
| Examiner Q&A | `5:00+` | All (routed below) | Answer honestly using exact numbers; never extrapolate unrun experiments |

### Rehearsal 1 — Diagnostic Dry Run (`T − 7 days`) — **PENDING**
- **Focus:** End-to-end transitions, timing overrun cuts, live API/browser startup (`1280px+`, 100% zoom), and cold Q&A grilling across all 6 role buckets below.
- **Exit checklist:** Every speaker hits ±20 s of slot; every chart cites its exact JSON source; zero ungrounded claims; list of slide/demo defects opened and fixed before Rehearsal 2.

### Rehearsal 2 — Final Dress Rehearsal (`T − 2 days`) — **PENDING**
- **Focus:** Seamless 25-minute talk + demo using **exact defense laptop/resolution**, deliberate **network-off / server-down fallback drill** switching cleanly to the recorded backup video + static PNGs, and rapid-fire Q&A drills (<45 s concise answers).
- **Exit checklist:** Laptop tested offline; backup video saved on USB + local disk (not Git); `PREDICTION_API_TOKEN` never screen-shared; release label shows **`v1.0.0 · Sprint 16`**.

---

## 2. Role-Assigned Examiner Q&A Bank

Every answer below is strictly grounded in committed repository evidence.

### AI Engineer (AI) — Models, Adversarial Training, Distillation & BPDA

**Q1. Why didn't your baseline reach the 93% M1 freeze gate, and why didn't you just tune on the test set or lower the gate?**
- *Answer:* Our best historical GPU candidate (`owner-baseline-run-01`, GTX 1660 SUPER, unarchived owner-host run — no committed JSON in `docs/results/`) hit **`92.5778%`** (`0.97093` ROC-AUC, `−0.4222 pp` below `93%`); highest committed GPU run is `91.4311%` (`sprint4_regularized_gpu10.json`), committed extended run is `92.18%` (`sprint4_extended_10epochs.json`), and local CPU candidate (`cpu_candidate_v1`, minimum-NLL Trial 1) hit **`90.9467%`** (`0.97102` ROC-AUC; Trial 3 reached `92.7067%` selection accuracy but lost minimum-NLL selection). Tuning on the **`200,000`-row official EMBER2018 test split** would cause data leakage, and lowering the gate after observing results would be p-hacking. Instead, we kept the test split **unopened** (`test_evaluated: false`), kept `FrozenBaseline(..., require_frozen=True)` returning HTTP `503` on `/predict`/`/upload`, and ran Phase 2 honestly under `candidate_exploratory` provenance.
- *Source:* [`docs/results/sprint4_m1_attempt.json`](../results/sprint4_m1_attempt.json), [`docs/model_cards/baseline_candidate.md`](../model_cards/baseline_candidate.md).

**Q2. Why did defensive distillation (`T=20→1`) fail completely — worse than the undefended baseline?**
- *Answer:* Classic **gradient masking** (Carlini & Wagner). High-temperature distillation (teacher trained at `T=1.0`, student matched to `T=20.0` soft targets) shrank clean input-gradient median L2 norm **`11.4×`** at `T=1` (`cpu_candidate_v1` `0.060839` → `distilled_student` **`0.005324`**), with soft targets squeezed near `0.5` (`mean=0.5002`, `std=0.0704`). Because `0.0%` of gradients fell below `1e-6`, sign-based PGD still recovered attack direction, and fresh adaptive attacks collapsed `distilled_student` to **`4.30%`** `PGD-10` (vs. `5.47%` baseline), **`5.08%`** `FGSM`, and **`6.25%`** Sprint 12 CW-L2 probe (`c=10.0`; vs. `40.62%` / `51.85%` ASR in Sprint 10 `c=1.0` soft logit probe vs. `63.67%` baseline). We **dropped distillation** rather than keeping a misleading defense.
- *Source:* [`docs/results/defense_sprint10_m3.json`](../results/defense_sprint10_m3.json), [`docs/results/defense_sprint12_comparison_v1.json`](../results/defense_sprint12_comparison_v1.json).

**Q3. Why is `full_stacked_nodae` (`65.23%` BPDA) recommended over `full_stacked_dae` (`68.75%` BPDA)?**
- *Answer:* Adding the 4-epoch bottleneck DAE only gains **`+3.52 pp`** under `BPDA-PGD-10`, while exploding clean benign FPR from **`17.39%` → `52.17%`** (**`+34.78 pp`**, dropping clean accuracy from `80.86%` to `73.83%`). A detector that falsely flags over half of benign software is unusable operationally. `full_stacked_nodae` keeps `hardened_v1`'s `17.39%` clean FPR, achieves **`75.00%`** logit `CW-L2`, and preserves **`100.00%`** dense-perturbation detection (`1.56%` clean detector FPR) at **`1.038 ms/sample`** CPU.
- *Source:* [`docs/comparison_report_v1.md`](../comparison_report_v1.md).

**Q4. Why didn't you hit the M4 91% robustness target?**
- *Answer:* We report M4 honestly as **`below_target`**. On the primary 18-feature scalar policy (`PGD-10`, `ε=0.10`), best adaptive accuracy is **`90.625%`** (`232/256`, `−0.38 pp` below `91%`). On diagnostic unconstrained `L∞` `BPDA-PGD-10` (all `2,381` features), `hardened_v1` improves dramatically from `5.47%` → **`63.28%`** (`+57.81 pp`) and `full_stacked_nodae` reaches **`65.23%`** (`+59.77 pp`), still `−25.77 pp` below `91%` because we trained on a `25,000`-row CPU subset (`5` epochs, `5` PGD steps) instead of full `510,000`-row GPU AT. Per the project plan's M4 checkpoint rule, we narrowed scope to single-domain EMBER2018 hardening done honestly.
- *Source:* [`docs/results/defense_sprint12_comparison_v1.json`](../results/defense_sprint12_comparison_v1.json).

---

### Data Scientist (DS) — Splits, Preprocessing, Sanitizer, DAE & Statistics

**Q5. How do you guarantee zero data leakage between training, validation, calibration, and the locked Phase 2 cohort?**
- *Answer:* First, EMBER2018 v2 uses a strict chronological split (`train`: `2006-12`–`2018-09`, `510k`; `val`: `2018-09`–`2018-10`, `90k` split `50/25/25` into selection `45k`, calibration `22.5k`, operating `22.5k`; `test`: `2018-11`–`2018-12`, `200k` **unopened**), with **0** cross-split SHA-256 duplicates. Second, `signed-log1p-standardize-v1` is fit on `train` only. Third, `assert_no_cohort_leakage()` verifies the locked `256`-row Phase 2 cohort (`cohort_indices_sha256: 44f3192eb8c7...`) is never touched during Sprint 9–11 training or calibration.
- *Source:* [`docs/data/manifests/ember2018.json`](../data/manifests/ember2018.json), [`docs/phase2_evaluation_protocol.md`](../phase2_evaluation_protocol.md).

**Q6. Why did the DAE raise clean benign FPR to `33.70%–52.17%`?**
- *Answer:* Our lightweight CPU autoencoder (`hidden=128`, `bottleneck=64`, `noise_std=0.08`, trained only **`4` epochs** on `12,000` rows) exhibits large clean reconstruction drift: **`l2_shift_mean = 35.35`** (`linf_shift_mean = 13.10`) across `2,381` dimensions, versus `14.47` (`linf 9.56`) for no-DAE (`clip+iqr_clamp+squeeze`). Benign PE files compressed through a 64-dim bottleneck lose fine-grained cues, pushing the classifier toward false positives (`33.70%` on `cpu_candidate_v1+DAE`, `39.13%` on `hardened_v1+DAE`, `52.17%` on `full_stacked_dae`).
- *Source:* [`docs/results/defense_sprint11_sanitizer_detector.json`](../results/defense_sprint11_sanitizer_detector.json).

**Q7. Isn't `n=256` small for making statistical claims?**
- *Answer:* Yes — one sample flip shifts accuracy by `0.39 pp` (`1/256`), and `1.56%` detector FPR equals just `4/256` false alarms. That is why we always report exact numerators/denominators, confusion matrices, and **full `22,500`-row operating-validation clean accuracy** alongside the locked `256`-row adversarial cohort (e.g., `hist_gbdt`: `89.8133%` full vs. `87.89%` cohort; `hardened_v1`: `84.9556%` full vs. `81.64%` cohort), and treat results as `candidate_exploratory` rather than final `200k` test benchmarks.
- *Source:* [`docs/results/defense_sprint10_m3.json`](../results/defense_sprint10_m3.json).

---

### Computer Science (CS) — Architecture, Fail-Closed API, Latency & Deployment

**Q8. How does your system ensure a missing model, failed detector, or malformed upload never silently returns "Benign"?**
- *Answer:* Three layers enforce fail-closed semantics: (1) `FrozenBaseline(..., require_frozen=True)` refuses unverified or `<93%` candidate bundles (HTTP `503`); (2) `src/defenses/integrity.py` verifies containment, size caps, and SHA-256 manifests before loading any defense bundle; (3) `DefensePipeline` returns per-row `status="error"` / `final_label="Unavailable"` on non-finite inputs or raising stages, and `POST /detect` returns `detector_status="unavailable"` and `detector_alert=null` (never `clean` or `false`). In SQLite `/history`, SQL `NULL` never matches `detector_flag=false`.
- *Source:* [`docs/thesis/chapter6_system_design.md`](../thesis/chapter6_system_design.md), `tests/test_sprint14_e2e_fixtures.py`.

**Q9. What is the real CPU inference overhead of your hardened stack, and why no ONNX?**
- *Answer:* Exported via `torch.jit.trace` with exact numerical parity (`max |Δ logit| = 0.0` across `16` samples), `hardened_v1` batch-1 p50 drops from `1.1117 ms` (eager) to **`0.9755 ms`** (`15,996.53 rows/s` at batch 32). The full `full_stacked_nodae` Python pipeline runs at **`1.038 ms/sample`** CPU (`~9×` baseline `0.117 ms/sample`). ONNX export is honestly reported as **`skipped_missing_dependency`** because adding unpinned `onnx` was avoided to keep the pinned CPU runtime environment minimal and reproducible.
- *Source:* [`docs/results/sprint13_inference_latency.json`](../results/sprint13_inference_latency.json).

**Q10. How did you verify security and reproducibility across the app and CI?**
- *Answer:* Plain HTML/CSS/JS dashboard with strict self-only CSP (zero inline scripts/styles, zero CDN), constant-time `PREDICTION_API_TOKEN` (`≥32` chars), `30 req/60 s` per-socket rate limiter (`--no-proxy-headers`), `2 MiB`/`15 s` streaming caps, POSIX `0o600` SQLite DB, formula-safe CSV and stdlib `%PDF-1.4` exports matching verbatim, loopback-bound Uvicorn entrypoints (`--no-server-header`), CI deterministic 28-fixture gate (`tests/test_sprint14_e2e_fixtures.py`), and `90.52%` combined line+branch coverage (`868 passed, 6 skipped` at Sprint 14 freeze).
- *Source:* [`docs/progress.md`](../progress.md), [`docs/security/SECURITY_AUDIT.md`](../security/SECURITY_AUDIT.md).

---

### Security — Malware (SS-A), Network (SS-B) & Threat Analysis (SS-C)

**Q11. Why does `detector_v1` achieve `AUC 1.0000` on PGD-10/BPDA yet only `AUC 0.50–0.52` on your 18-feature scalar policy? (SS-A)**
- *Answer:* That is one of our most important honest findings. `detector_v1` consumes `52` **global** sanitizer residual/bound summary statistics aggregated across all `2,381` features. Dense unconstrained `L∞` attacks perturb ~`2,315–2,371` coordinates, creating a huge global residual (`AUC 1.0000`, `TPR 100.00%`). By contrast, the 18-feature scalar policy modifies only **`~4.7` coordinates** on average in fully projected Phase 1 replay (`AUC 0.5112` FGSM, `0.5153` PGD-10, `0.4998` CW-L2; `TPR 1.56%–2.34%`). Note on Sprint 12 `adaptive_policy`: the committed JSON (`0.5058` AUC) used continuous 18-feature box relaxation without `FeaturePolicy.project()`, modifying **`~15.43` coordinates** on `cpu_candidate_v1` (fixed in code for future runs). **Sparse attacks require per-feature or domain-invariant detectors**, listed as future work.
- *Source:* [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md).

**Q12. Are your adversarial examples actually runnable, evasive Windows malware? (SS-A / SS-C)**
- *Answer:* **No — explicitly NOT claimed.** We enforce a **four-layer realism framework**: Layer 1 (`scalar feature feasibility`) is reviewed by SS-A/SS-C on 18 indices (`512–514`, `611–617`, `619`, `620`, `625`, `688–692`), with `2,363` indices locked immutable. Layer 2 (`coupled structural consistency` — histograms, section hashes, data directories), Layer 3 (`PE binary realizability`), and Layer 4 (`preserved runtime behavior`) are all **`not_established`**. Unconstrained `L∞` probes violate even Layer 1 and are labeled strictly as diagnostic stress tests.
- *Source:* [`docs/threat_model_v1.0.md`](../threat_model_v1.0.md), [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md).

**Q13. Why is CIC-IDS-2017 / PCAP network intrusion detection missing from the final defense stack? (SS-B)**
- *Answer:* We completed clean-room preprocessing, manifests, and EDA for CIC-IDS-2017 in Sprint 2 (`docs/data_cards/cicids2017.md`). Following the Semester 1 contingency and the **M4 Week-8 checkpoint rule** (*"narrow the scope — one domain, fewer defenses done well — rather than adding more"*), we kept `secondary_domain: "inactive_no_trained_ids_evidence"` and concentrated Phase 2 engineering on rigorous adaptive evaluation of EMBER2018 rather than delivering shallow claims in two domains.
- *Source:* [`docs/comparison_report_v1.md`](../comparison_report_v1.md#6-milestone-m4-checkpoint-assessment-91-target).

**Q14. What about a white-box attacker who jointly optimizes against *both* the classifier and `detector_v1`? (SS-A / SS-C)**
- *Answer:* That joint adaptive loss (`L_adv = L_clf − λ·score_det`) is explicitly listed as **untested** in our Final Threat Analysis (§3.3). High detection rates (`100.00%`) against classifier-only BPDA **must not** be extrapolated to detector-aware adversaries. Similarly, query-only black-box attacks (`AML.T0043.001`: HopSkipJump, ZOO) and data poisoning are outside our measured scope.
- *Source:* [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md).

**Q15. Why does `make security` still show a finding for `Pillow==13.0.0`? (SS-C)**
- *Answer:* `CVE-2026-137940` (`ImageMath` `DIV_I`/`MOD_I` `SIGFPE` crash on mode-`I` TIFF) is **upstream-unfixed** (`Fix Versions: none`) and `PIL`/`Pillow`/`ImageMath` are never imported or reachable in any API or dashboard request path. `Makefile` applies an explicit, scoped waiver (`--ignore-vuln CVE-2026-137940`) tracked as risk `R-02`, with instructions to remove the flag once an upstream fix releases. Meanwhile, `mlflow` was bumped to `3.19.0` in Python manifests, clearing its earlier advisories; `requirements-torch.txt` CPU wheels remain a manually monitored audit gap because they are not on PyPI.
- *Source:* [`docs/security/final_threat_analysis.md`](../security/final_threat_analysis.md#7-application-infrastructure--supply-chain-residual-risks).

**Q16. Why does the pipeline output `Suspicious` instead of upgrading `Benign` + detector alert to `Malware`? (SS-C)**
- *Answer:* Because of our core invariant: ***"An adversarial alert does not prove malware."*** A benign file perturbed by corruption, packing quirks, or test artifacts can trigger an anomaly detector without being malicious. Auto-labeling alerts as `Malware` would inflate false positives and mislead SOC analysts; surfacing `final_label="Suspicious"` while preserving `classifier_verdict` separates detection evidence from classification truth.
- *Source:* [`docs/sprint11_report.md`](../sprint11_report.md), [`docs/results/defense_sprint12_comparison_v1.json`](../results/defense_sprint12_comparison_v1.json).

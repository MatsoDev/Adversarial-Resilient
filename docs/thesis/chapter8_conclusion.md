# Chapter 8 — Conclusion, Lessons Learned & Future Work

**Owner:** All (9-member team) · **Milestone:** M6 Draft (`candidate_exploratory`)

---

## 8.1 Summary of Measured Contributions

Across 15 sprints spanning two semesters, this project delivered a complete, reproducible, security-hardened research platform for evaluating adversarial attacks and defenses on static PE malware features (`EMBER2018 v2`):

| Research Question | Measured Answer | Evidence Chapter |
|---|---|---|
| **RQ1 (M1 `≥93%` baseline gate)** | **Blocked.** Best historical GPU candidate: **`92.5778%`** (`0.97093` ROC-AUC); best local CPU candidate (`cpu_candidate_v1`): **`90.9467%`** (`0.97102` ROC-AUC; Trial 3 reached `92.7067%` selection accuracy but lost NLL selection). Official **200,000-row test split kept unopened**; freeze gate enforced in code. | Ch. 4 |
| **RQ2 (Phase 1 attacks & transfer)** | Under the 18-feature scalar policy (`adversarial_ember_v1`, `n=256`), `FGSM`/`PGD` (`ε=0.10`) induced **`1/234` flip (`0.4274%` ASR)** and post-projected `CW-L2` induced **`0/234`**. Under the Sprint 5 single-feature probe (`n=128`), all **21 CleverHans cross-checks agreed 100%** with ART. Zero-query `TabularCNN → TabularMLP` policy transfer yielded **`0/119`** flips (undertrained 1-epoch surrogate). Conversely, unconstrained `L∞` `PGD-10` (`ε=0.10`) collapsed the baseline from **`91.41%` → `5.47%`** (`94.02%` ASR). | Ch. 4 |
| **RQ3 (Phase 2 adaptive defenses)** | Madry AT (`hardened_v1`) lifted unconstrained `PGD-10` from **`5.47%` → `63.28%`** (`+57.81 pp`; clean `81.64%`, FPR `17.39%`). Recommended stacked pipeline **`full_stacked_nodae`** reached **`65.23%`** adaptive `BPDA-PGD-10` (**`+59.77 pp`**), **`75.00%`** raw-logit `CW-L2`, and **`100.00%`** dense-attack detection at **`1.56%`** clean detector FPR (`1.038 ms/sample` CPU, `0` attacked dense rows silently labeled `Benign`). M4 91% checkpoint: **`below_target`** (`90.625%` policy / `68.75%` `+DAE` / `65.23%` no-DAE). | Ch. 5 |
| **RQ4 (Failure modes under adaptive testing)** | Three decisive negative findings: (1) **Defensive distillation (`T=20→1`)** shrank median gradients **`11.4×`** yet collapsed to **`4.30%`** adaptive `PGD-10` and **`40.62%`** unconstrained `CW-L2`; (2) **4-epoch bottleneck DAE** drove clean benign FPR to **`33.70%–52.17%`** (`L2` drift `35.35`); (3) **global residual detector** exhibited **`AUC 0.50–0.52`** blind spot on sparse 18-feature scalar-policy perturbations. | Ch. 5, Ch. 7 |
| **RQ5 (Hardened product & CI)** | FastAPI service with fail-closed `/predict`/`/upload`/`/detect`, centralized SHA-256 verification (`src/defenses/integrity.py`, `7f26982`), SQLite `schema_migrations` (`0o600`), stdlib `%PDF-1.4` & CSV export, bilingual EN/AR dashboard under strict CSP, TorchScript parity (`max |Δ logit| = 0.0`, `hardened_v1` b1 p50 **`0.9755 ms`**), read-only Docker Compose mounts, legacy Streamlit isolation (`c54ceb4`), and CI verification (**`868 passed, 6 skipped`**, **`90.52%`** coverage at M5 freeze). | Ch. 6 |

## 8.2 Honest Limitations

1. **Unfrozen candidate baselines:** No model passed the predeclared `93.0000%` M1 gate; the official `200,000`-row EMBER2018 test split has never been evaluated.
2. **Temporal staleness:** EMBER2018 ends in December 2018; neither accuracy nor robustness claims generalize automatically to 2026–2027 malware families.
3. **Feature-space only:** Layers 2–4 (coupled structural consistency, valid PE binary rewriting, preserved runtime execution) remain **`not_established`**.
4. **Small Phase 2 cohort & CPU budget:** Locked evaluation uses `n=256` operating-validation rows; Phase 2 models (`hardened_v1`, `tabular_cnn`, `hist_gbdt`, distillation) trained on `25,000`-row stratified subsets rather than all `510,000` training rows.
5. **Untested joint detector-aware adversaries & query-only black-box attacks:** No attack minimized `detector_v1` residual score alongside classifier loss; `HopSkipJump` and `ZOO` (`AML.T0043.001`) were not run.
6. **Operational prerequisites open:** Local Docker daemon stopped during Sprint 14 (`mlflow` Compose digest remains `v3.17.2`, Trivy scan skipped locally), `Pillow==13.0.0 CVE-2026-137940` remains unfixed upstream, and non-loopback deployment lacks external TLS/multi-user auth.
7. **Pending human validation (M2/M6/M7):** Independent human reproduction of the Phase 1 walkthrough, **live backup demo video recording**, **2 full live dress rehearsals with Q&A**, and **supervisor review / defense sign-off** have not yet occurred.

## 8.3 Key Research & Engineering Lessons Learned

1. **Never trust non-adaptive or gradient-masked robustness scores.** Comparing non-adaptive replay against fresh `PGD-10`, `BPDA`, and raw logit-margin `CW-L2` immediately invalidated defensive distillation (`14.06% → 4.30%`, `+9.77 pp` replay gap) and exposed a `+8.98 pp` gap even on `hardened_v1`.
2. **Clean accuracy and benign FPR are first-class security metrics.** A `+3.52 pp` `BPDA` improvement (`65.23% → 68.75%`) purchased at a **`+34.78 pp` benign FPR penalty** (`17.39% → 52.17%`) is an unacceptable operational regression.
3. **Early numerical diagnostics save weeks.** Discovering raw standardization's `4.29e9` outlier coordinates in Sprint 3/4 and switching to `signed-log1p-standardize-v1` eliminated every `|z| > 1,000` validation coordinate (`126 → 0`).
4. **Fail-closed contracts beat optimistic defaults.** Enforcing `FrozenBaseline(..., require_frozen=True)`, `detector_status: "unavailable"` (`!= "clean"`), per-row `Unavailable` errors, and mechanical JSON-to-doc consistency tests (`tests/test_results_docs_consistency.py`) prevents accidental drift across a 9-person team.
5. **One domain executed honestly beats two domains done shallowly.** Keeping Phase 2 locked to EMBER2018 allowed genuine ablation depth instead of stretching thin into unvalidated CIC-IDS-2017 defenses.

## 8.4 Prioritized Future Work

| Priority | Work Item | Concrete Target / Acceptance Criterion |
|---|---|---|
| **P1 (Critical)** | **Close the M1 `≥93%` baseline gate** | Train full-data (`510,000` rows) gradient-boosted trees (`LightGBM`/`HistGBDT`) and tuned deeper MLPs/ResNets on GPU, using the locked NLL rule (plus evaluating full-data `hist_gbdt`, which already reached `89.81%` op-val on just `25k` rows!). Freeze `baseline_v1` and open the `200,000`-row official test split **once**. |
| **P2 (High)** | **Scale Madry AT & weighted ensembles** | Retrain `hardened_v1` on all `510,000` rows (closing the `−9.77 pp` clean / `+10.87 pp` FPR subset gap) and test weighted ensembles combining full-data `hist_gbdt` + `hardened_mlp` (dropping or upgrading the weaker `tabular_cnn`). |
| **P3 (High)** | **Retrain DAE & close the sparse detector blind spot** | Replace the 4-epoch bottleneck DAE with a residual/regularized autoencoder trained longer to push clean FPR below `10%`; add **policy-aware per-feature anomaly monitoring** over the 18 scalar indices to lift detector AUC above `0.50–0.52`, and evaluate **joint detector-evading adaptive attacks**. |
| **P4 (Medium)** | **Isolated-lab Windows PE problem-space validation** | Execute benign PE append/section-padding transforms in an isolated VM, recompute coupled EMBER2018 features (closing Layers 2–3), and verify functional equivalence (Layer 4). |
| **P5 (Medium)** | **Deployment & CI hygiene closure** | Refresh `docker-compose.yml` `mlflow` digest to `v3.19.0+` and pass `make docker-scan` on a running Docker daemon; monitor/upgrade `Pillow` once an upstream fix for `CVE-2026-137940` lands; migrate `torch.jit.trace` to `torch.export`; add TLS + OIDC reverse proxy before any non-loopback hosting. |
| **P6 (Stretch)** | **Secondary domain (`CIC-IDS-2017` / PCAP) & newer corpora** | Implement a chronological IDS split (addressing Engelen et al. 2021 flaws) and optional query-only black-box attacks (`HopSkipJump`/`ZOO`); evaluate temporal robustness against newer PE benchmarks (e.g., EMBER2024, out of scope here). |

## 8.5 Concluding Statement

Adversarial resilience in cybersecurity ML is not achieved by stacking textbook defenses and quoting a single best number. This thesis shows—through transparent, hash-verified, adaptive experimentation—that **honest measurement itself is a primary defensive contribution**: knowing exactly where a model breaks (`5.47%` baseline `PGD-10`), which defenses deceive practitioners (`11.4×` distillation gradient shrinkage), where detectors go blind (`AUC 0.50–0.52` sparse policy), and when to refuse unsafe inference (`M1 blocked`, `Unavailable`) gives security engineers a trustworthy foundation to iterate toward deployable resilience.

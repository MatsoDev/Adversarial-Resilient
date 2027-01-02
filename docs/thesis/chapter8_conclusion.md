# Chapter 8 — Conclusion, Lessons Learned & Future Work

**Owner:** All (9-member team) · **Milestone:** M6 Draft (`candidate_exploratory`)

---

## 8.1 Summary of Measured Contributions

Across 15 sprints spanning two semesters, this project delivered a complete, reproducible, security-hardened research platform for evaluating adversarial attacks and defenses on static PE malware features (`EMBER2018 v2`):

| Research Question | Measured Answer | Evidence Chapter |
|---|---|---|
| **RQ1 (`EMBER2018` M1 `≥93%` gate)** | **Split outcome.** **`LightGBM` passed** (`94.6711%` op-val → **`96.8565%` single-shot official `200,000`-row test**, `F1 0.9685`, `AUC 0.99355`, `FPR 3.00%`). PyTorch `TabularMLP` candidates stayed `< 93%` (`91.2178%` GPU / `92.18%` extended / `90.9467%` CPU, overfitting after epoch 1), so FastAPI `/predict` and `/upload` stay **HTTP `503`**. | Ch. 4 |
| **RQ2 (`EMBER2018` attacks & surrogate)** | Pilot `n=256`: `13/13` `CleverHans 4.0.0` `completed`; unconstrained `CW-L2` `20.70% → 0.00%` constrained. Converged `TabularCNN` surrogate **`86.7733%`** (`+13.15 pp` over 1-epoch `73.62%`). Multi-seed `n=1,000 × 3`: WB `FGSM` `0.04%–0.33%`, `PGD-10` `0.11%–0.22%`, `PGD-20 ε=0.20` `0.29%`, `CW-L2` `0.00%`; `CNN → MLP` transfer **`0.00%–0.07%`** (`0/7`, `0/4`, `0/2`). Regenerated `adversarial_ember_v1` (`n=1,000`). | Ch. 4 |
| **RQ3 (`CIC-IDS-2017` 3-split & defenses)** | In-distribution `> 99.4%` (`stratified` `LightGBM 99.9263%`; `chronological_per_file` `99.43%–99.79%`), but unseen Fri-PM **`day_holdout` drops to `48.27%–67.59%`** (`LightGBM F1=0.0037`). Madry AT (`10` ep., `n=1,000 × 3`) lifts `stratified` `L∞ PGD-10 ε=0.2` **`60.07% → 67.23%`** (`+7.16 pp`). Fail-closed `DefensePipeline` routes **`933/1,000`** dense-attacked flows to `Suspicious` (`Alert ≠ Malware/Attack`). | Ch. 5 |
| **RQ4 (Failure modes under adaptive testing)** | (1) **Defensive distillation (`T=20→1`)** collapsed gradients (`0.0000`/`0.0002`) yet broke under `CW-L2` (`15.80%` / `28.70%`) → **rejected**; (2) **global residual detector** catches dense/transfer/BPDA at **`0.9916–1.0000` AUC** yet misses sparse `policy_cw_l2` (**`0.5002–0.5043` AUC**); (3) **cross-day shift** collapses unseen attack detection (`day_holdout`). | Ch. 5, Ch. 7 |
| **RQ5 (Hardened API, export & CI)** | Loopback FastAPI service with fail-closed `/predict`/`/upload`/`/detect` (`unavailable != clean`), SHA-256 verification (`src/defenses/integrity.py`), SQLite `0o600`, `%PDF-1.4`/CSV export, CPU TorchScript parity (`max_diff=0.0`; `CIC-IDS` `hardened_mlp` `0.1009 ms` b1 p50, `155,652 rows/s` b32), and automated JSON-to-doc consistency tests. | Ch. 6 |

## 8.2 Honest Limitations

1. **Unfrozen candidate baselines:** No model passed the predeclared `93.0000%` M1 gate; the official `200,000`-row EMBER2018 test split has never been evaluated.
2. **Temporal staleness:** EMBER2018 ends in December 2018; neither accuracy nor robustness claims generalize automatically to 2026–2027 malware families.
3. **Feature-space only:** Layers 2–4 (coupled structural consistency, valid PE binary rewriting, preserved runtime execution) remain **`not_established`**.
4. **Small Phase 2 cohort & CPU budget:** Locked evaluation uses `n=256` operating-validation rows; Phase 2 models (`hardened_v1`, `tabular_cnn`, `hist_gbdt`, distillation) trained on `25,000`-row stratified subsets rather than all `510,000` training rows.
5. **Untested joint detector-aware adversaries & query-only black-box attacks:** No attack minimized `detector_v1` residual score alongside classifier loss; `HopSkipJump` and `ZOO` (`AML.T0043.001`) were not run.
6. **Operational prerequisites open:** `Pillow==13.0.0 CVE-2026-137940` remains unfixed upstream, PyTorch CPU wheels are not covered by `pip-audit`, and non-loopback deployment lacks external TLS/multi-user auth.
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
| **P5 (Medium)** | **Deployment & CI hygiene closure** | Monitor/upgrade `Pillow` once an upstream fix for `CVE-2026-137940` lands; add automated coverage for `requirements-torch.txt` CPU-wheel advisories; migrate `torch.jit.trace` to `torch.export`; add TLS + OIDC reverse proxy before any non-loopback hosting. |
| **P6 (Stretch)** | **Secondary domain (`CIC-IDS-2017` / PCAP) & newer corpora** | Implement a chronological IDS split (addressing Engelen et al. 2021 flaws) and optional query-only black-box attacks (`HopSkipJump`/`ZOO`); evaluate temporal robustness against newer PE benchmarks (e.g., EMBER2024, out of scope here). |

## 8.5 Concluding Statement

Adversarial resilience in cybersecurity ML is not achieved by stacking textbook defenses and quoting a single best number. This thesis shows—through transparent, hash-verified, adaptive experimentation—that **honest measurement itself is a primary defensive contribution**: knowing exactly where a model breaks (`5.47%` baseline `PGD-10`), which defenses deceive practitioners (`11.4×` distillation gradient shrinkage), where detectors go blind (`AUC 0.50–0.52` sparse policy), and when to refuse unsafe inference (`M1 blocked`, `Unavailable`) gives security engineers a trustworthy foundation to iterate toward deployable resilience.

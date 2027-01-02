# Project Progress

> **Current state:** Two-domain **Colab Pro GPU reset** complete on branch `feat/colab-two-domain-reset` (prior single-domain EMBER Phase 2 archived at Git tag `archive/ember-only-v1`). All generated figures are rendered locally via `src/evaluation/figures.py` from real Colab Pro Tesla T4 JSON outputs — zero fabricated measurements, zero dashboard UI in this branch.

---

## Milestone Summary

| Milestone | Status | Key measured result | Evidence |
|---|---|---|---|
| **M0 · Foundations & quickstart** | Complete | Clean-room EMBER vectorizer, CIC-IDS-2017 cleaner/manifest, ART quickstart | [`data/eda_report.md`](data/eda_report.md), [`results/art_quickstart_results.json`](results/art_quickstart_results.json) |
| **M1 · `EMBER2018` Baseline Gate** | Split outcome: **GBDT PASS / PyTorch blocked** | **`LightGBM` `94.6711%` op-val → `96.8565%` single-shot official `200,000`-row test (`passed_test_gate`)**; `HistGBDT` `93.5200%` op-val; PyTorch `TabularMLP` `91.2178%` GPU (`90.9467%` CPU / `92.18%` extended `< 93%`, so FastAPI `/predict` remains HTTP `503`) | [`sprint8_phase1_report.md`](sprint8_phase1_report.md), [`results/phase1_ember_gpu/ember_m1_gbdt_test_once.json`](results/phase1_ember_gpu/ember_m1_gbdt_test_once.json), [`results/sprint4_m1_attempt.json`](results/sprint4_m1_attempt.json), [`results/sprint4_extended_10epochs.json`](results/sprint4_extended_10epochs.json) |
| **M2 · `EMBER2018` Attacks, Surrogate & Transfer** | Complete (`candidate_exploratory`) | Converged `TabularCNN` surrogate **`86.7733%` op-val** (`best_ep=15`, `+13.15 pp` over 1-epoch CPU `73.62%`); pilot `256` `13/13` CleverHans `4.0.0` `completed` (`CW-L2` `20.70%` unconstrained → `0.00%` constrained); `n=1,000 × 3` seeds WB `FGSM/PGD` `0.04%–0.33%` ASR, `CNN → MLP` transfer `0.00%–0.07%`; regenerated `adversarial_ember_v1` (`n=1,000`) | [`sprint8_phase1_report.md`](sprint8_phase1_report.md), [`results/phase1_ember_gpu/`](results/phase1_ember_gpu/), [`data/manifests/adversarial_ember_v1_gpu.json`](data/manifests/adversarial_ember_v1_gpu.json) |
| **Phase 2 · `CIC-IDS-2017` Baselines & Splits** | Complete | Full deduplicated `77`-dim dataset across 3 splits: `stratified` `99.81%–99.93%`, `chronological_per_file` `99.43%–99.79%`, **`day_holdout` (Fri-PM unseen) `48.27%–67.59%`** (exposing severe unseen-day generalization drop) | [`phase2_cicids_report.md`](phase2_cicids_report.md), [`results/phase2_cicids_gpu/`](results/phase2_cicids_gpu/) |
| **Phase 2 · `CIC-IDS-2017` Defenses (AT, Ensemble, Distillation, Sanitizer, Detector, 8-Config Ablation)** | Complete (`problem_space_validated: false`) | Madry AT boosts `stratified` `L∞ PGD-10` `60.07% → 67.23%`; distillation (`T=20→1`) collapses to `15.80%` / `28.70%` under `CW-L2` (rejected); standalone detector hits `0.9916–1.0000` AUC on dense/BPDA/transfer vs. `0.50–0.77` blind spot on sparse policy edits; fail-closed check `PASS` (`Unavailable`, never `Benign`); `full_stacked_*` routes `852–933/1,000` dense-attacked flows to `Suspicious` (`Alert ≠ Attack`) | [`phase2_cicids_report.md`](phase2_cicids_report.md), [`results/phase2_cicids_gpu/`](results/phase2_cicids_gpu/) |
| **Sprint 13 · Backend & Export** | Complete | TorchScript parity `0.0` (`max_abs_logit_diff`), loopback FastAPI `/v1/*`, `/detect`, token-gated `/predict`/`/upload`, pure-Python PDF export; ONNX `skipped_missing_dependency` | [`sprint13_report.md`](sprint13_report.md), [`results/sprint13_inference_latency.json`](results/sprint13_inference_latency.json) |
| **Dashboard UI** | Out of scope (removed at `9053561`) | Rebuilding any UI is intentionally separated onto a future branch after results freeze | `git show 9053561` |

---

## Core Scientific & Security Invariants

1. **Test-split discipline:** EMBER2018 official `200,000`-row test split stayed unopened during all tuning sweeps and was evaluated **once** on validation-locked `LightGBM` (`96.8565%`).
2. **Fail-closed serving:** `FrozenBaseline(..., require_frozen=True)` continues to return HTTP `503` on `/predict`, `/upload`, and `/v1/baseline` because no PyTorch neural bundle passed `>= 93%`.
3. **Verdict separation:** `Alert ≠ Malware/Attack` and `unavailable != clean`.
4. **Feature-space boundary:** `problem_space_validated: false` on both `EMBER2018` (`18` scalar features) and `CIC-IDS-2017` (`26` scalar features, arithmetic rates uncoupled).

---

## Historical Reference Note

- Prior CPU-only EMBER Phase 2 artifacts (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`, `defense_sprint*.json`, `figures/sprint*.png`) are retired from `main` and preserved at Git tag `archive/ember-only-v1` (Decision `ADR-17` in [`DECISIONS.md`](DECISIONS.md)).
- Existing CPU `transfer_reference.json` (`candidate_exploratory`) remains archived under `docs/results/transfer_reference.json`.
- Real black-box transfer against external/deployed detectors and problem-space PE/PCAP realization remain future work.

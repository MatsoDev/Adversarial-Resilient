# 10-Minute Live Demo Script & Offline Fallback Walkthrough

**Project:** Adversarial-Resilient Security Models (two-domain Colab Pro GPU reset)
**Goal:** Walk evaluators through the FastAPI `/v1/*` research API, the `EMBER2018` M1 gate (`LightGBM` passed `96.8565%` test vs. PyTorch `< 93%` HTTP `503`), the `CIC-IDS-2017` `day_holdout` drop, `Alert ≠ Malware/Attack` separation, and fail-closed `/detect` (`unavailable != clean`).

> **⚠️ PENDING EXTERNAL HUMAN ACTION — Backup Video & Dress Rehearsals:** Recording a backup screen-capture video plus running 2 timed dress rehearsals with Q&A are human team tasks pending before the final defense.

---

## 1. Pre-Demo Checklist (5 Minutes Before Presenting)

1. Start FastAPI from repo root:
   ```bash
   .venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-server-header
   ```
   Verify with `curl -sf http://127.0.0.1:8000/health` → `{"status":"ok"}`.
2. Open Swagger/OpenAPI UI at **`http://127.0.0.1:8000/docs`** (the former `/dashboard/` UI has been removed; use JSON routes + committed figures in §4).
3. Keep `PREDICTION_API_TOKEN` **out of screen share** if invoking authenticated `/detect`, `/predict`, or `/report`.

---

## 2. Minute-by-Minute Walkthrough (10:00 Total)

| Time | Segment | Speaker | Action & Talking Points | Grounded Evidence |
|---|---|---|---|---|
| **0:00–1:15** | **1. Opening & Two-Domain Honesty** | SS-C | Query `GET /v1/status`. Explain the two-domain architecture (`EMBER2018` static PE + `CIC-IDS-2017` network flows) and state up front: `LightGBM` passed EMBER M1 (`96.8565%` single-shot test), while PyTorch neural `baseline_v1` stayed `< 93%` (`91.2178%`), so `/predict` and `/upload` intentionally stay HTTP `503`. | `GET /v1/status`, [`../sprint8_phase1_report.md`](../sprint8_phase1_report.md) |
| **1:15–3:00** | **2. Phase 1 (`EMBER2018`) Results** | AI | Show [`phase1_ember_models.png`](../figures/phase1_ember_models.png) and [`phase1_ember_attacks_n1000.png`](../figures/phase1_ember_attacks_n1000.png). Walk through `LightGBM` (`94.6711%` op-val → `96.8565%` 200k test), converged `TabularCNN` surrogate (`86.7733%`), `13/13` CleverHans `4.0.0` cross-checks, and `n=1,000 × 3` seeds constrained ASR (`0.04%–0.33%` WB, `0.00%–0.07%` transfer). | [`../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json`](../results/phase1_ember_gpu/ember_m1_gbdt_test_once.json), [`../data/manifests/adversarial_ember_v1_gpu.json`](../data/manifests/adversarial_ember_v1_gpu.json) |
| **3:00–4:30** | **3. Phase 2 (`CIC-IDS-2017`) Three-Split Reality** | DS | Show [`phase2_cicids_splits_baselines.png`](../figures/phase2_cicids_splits_baselines.png): `> 99.4%` in-distribution (`stratified` / `chronological_per_file`) vs. **`48.27%–67.59%`** on unseen Fri-PM `day_holdout` (`LightGBM F1=0.0037`). | [`../phase2_cicids_report.md`](../phase2_cicids_report.md) |
| **4:30–6:30** | **4. Madry AT, Transfer & Distillation Failure** | AI + DS | Show [`phase2_cicids_at_robustness.png`](../figures/phase2_cicids_at_robustness.png), [`phase2_cicids_transfer_heatmap.png`](../figures/phase2_cicids_transfer_heatmap.png), and [`phase2_cicids_distillation.png`](../figures/phase2_cicids_distillation.png). Highlight Madry AT (`60.07% → 67.23%` at `PGD-10 ε=0.2`), cross-family transfer (`3.90%–16.20%` vs `87.20%` WB on CNN), and **distillation rejected** (`15.80%`/`28.70%` CW-L2). | [`../phase2_cicids_report.md`](../phase2_cicids_report.md) |
| **6:30–8:00** | **5. Detector Blind Spot & `Alert ≠ Malware/Attack`** | DS | Show [`phase2_cicids_detector_auc.png`](../figures/phase2_cicids_detector_auc.png), [`phase2_cicids_ablation_labels.png`](../figures/phase2_cicids_ablation_labels.png), [`phase2_cicids_ablation_fpr.png`](../figures/phase2_cicids_ablation_fpr.png), and [`phase2_cicids_replay_vs_adaptive.png`](../figures/phase2_cicids_replay_vs_adaptive.png). Dense AUC `0.9916–1.0000` vs. sparse `policy_cw_l2` **`0.5002–0.5043`**. Explain `933/1,000` `Suspicious` routing (`0` silent `Benign`). | [`../model_cards/hardened_pipeline_v1.md`](../model_cards/hardened_pipeline_v1.md) |
| **8:00–9:00** | **6. Fail-Closed API & Latency** | CS | Call `GET /v1/reports/phase2-cicids`, `GET /v1/figures/phase2_cicids_ablation_labels`, and show gated `POST /predict` (`503`) and `POST /detect` (`detector_status: "unavailable"`, never `"clean"`). Briefly cite CPU TorchScript parity (`max_diff=0.0`). | [`../results/sprint13_inference_latency.json`](../results/sprint13_inference_latency.json) |
| **9:00–10:00** | **7. Limitations & Q&A** | SS-C | Summarize `problem_space_validated: false`, `coupled_rate_features_enforced: false`, untested joint detector-evading attacks, and residual risks `R-01`–`R-07`. | [`../security/final_threat_analysis.md`](../security/final_threat_analysis.md) |

---

## 3. Critical Honesty Rules

- **Do NOT** bypass `FrozenBaseline(..., require_frozen=True)` or forge a `baseline_v1` metadata file.
- **Do NOT** claim numeric feature edits prove valid Windows PE executables or live PCAP network packets.
- **Do NOT** describe `detector_status: "unavailable"` as `"clean"` or `"safe"`.
- **Do NOT** present `stratified` `99.9%` accuracy without `day_holdout` (`48.27%–67.59%`).

---

## 4. Offline Fallback Path (Zero-Server Recovery)

Committed static PNGs (rendered strictly via `src/evaluation/figures.py`, zero server required):
- **Phase 1 (`EMBER2018`):** [`../figures/phase1_ember_models.png`](../figures/phase1_ember_models.png), [`../figures/phase1_ember_attacks_n1000.png`](../figures/phase1_ember_attacks_n1000.png)
- **Phase 2 (`CIC-IDS-2017`):** [`../figures/phase2_cicids_splits_baselines.png`](../figures/phase2_cicids_splits_baselines.png), [`../figures/phase2_cicids_at_robustness.png`](../figures/phase2_cicids_at_robustness.png), [`../figures/phase2_cicids_transfer_heatmap.png`](../figures/phase2_cicids_transfer_heatmap.png), [`../figures/phase2_cicids_distillation.png`](../figures/phase2_cicids_distillation.png), [`../figures/phase2_cicids_detector_auc.png`](../figures/phase2_cicids_detector_auc.png), [`../figures/phase2_cicids_ablation_labels.png`](../figures/phase2_cicids_ablation_labels.png), [`../figures/phase2_cicids_ablation_fpr.png`](../figures/phase2_cicids_ablation_fpr.png), [`../figures/phase2_cicids_replay_vs_adaptive.png`](../figures/phase2_cicids_replay_vs_adaptive.png)

One-line CLI fallback:
```bash
.venv/bin/python -m pytest tests/test_results_docs_consistency.py tests/test_sprint14_e2e_fixtures.py -q
```

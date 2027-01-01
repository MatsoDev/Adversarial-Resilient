# 10-Minute Live Demo Script & Offline Fallback Walkthrough

**Project:** Adversarial-Resilient Security Models — Milestone M6 (Sprint 15)
**Goal:** Walk evaluators from one concrete measured case → aggregate Phase 1 & Phase 2 evidence → baseline vs. hardened comparison → detector alert separation (`Alert ≠ Malware`) → PDF/CSV export contract → honest limitations, **without fabricating predictions or bypassing the M1 freeze gate**.

> **⚠️ PENDING EXTERNAL HUMAN ACTION — Live Backup Video Recording:**
> Recording an actual MP4/screen-capture backup video of this 10-minute walkthrough (plus **2 full live dress rehearsals** with Q&A) is a **PENDING human task** assigned to the team before the M7 defense. Automated tooling cannot record live presenter audio/video. Use the **Offline Fallback Path (§4)** below during dry runs and in case of live-demo failure.

---

## 1. Pre-Demo Checklist (5 Minutes Before Presenting)

1. Run from the repo root using the pinned virtual environment:
   ```bash
   .venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-server-header
   ```
   *(Optional: verify with `curl -sf http://127.0.0.1:8000/health` → `{"status":"ok"}`.)*
2. Open browser at **`http://127.0.0.1:8000/dashboard/`** (100% zoom, `1280px+` viewport, close unrelated tabs).
   - Confirm `dashboard/web/release.js` displays **`v1.0.0 · Sprint 16`**.
3. Pre-load tabs in order:
   - Tab 1: `/dashboard/` (Overview & Phase 1 recorded case journey)
   - Tab 2: `/dashboard/attacks.html` (Attack comparison 5-tab heatmap, grouped norm bars & CleverHans check)
   - Tab 3: `/dashboard/defenses.html` (Interactive 5-stage pipeline simulator, Pareto/dumbbell ablation charts, detector ROC-AUC & CPU latency)
   - Tab 4: `/dashboard/research.html` (Interactive EDA charts, 16-report Methodology, gated upload/predict, standalone `/detect` panel, history & CSV/PDF export)
   - Tab 5 (optional quick look): `/dashboard/transfer.html` (Transfer flow diagram, 4-layer realism ladder & ATLAS/OWASP mappings)
4. Keep `PREDICTION_API_TOKEN` **out of screen share** if testing authenticated `/detect` live; never paste real secrets into slides or chat.

---

## 2. Minute-by-Minute Live Walkthrough (10:00 Total)

| Time | Segment | Speaker | Exact Action & Talking Points | Grounded Evidence Shown |
|---|---|---|---|---|
| **0:00–1:00** | **1. Opening & Gate Honesty** | SS-C | Start on Tab 1 (`/dashboard/`). Point out the bilingual **EN / AR (RTL)** switch briefly (toggle once, toggle back to EN). State up front: *"We evaluate EMBER2018 v2 static PE features. Our M1 baseline freeze gate is strictly enforced at 93% — best candidates are 92.5778% GPU and 90.9467% CPU, so the official 200,000-row test split remains unopened and live `/predict` stays gated at HTTP 503."* | `overview-arabic-rtl.png`, `/v1/status`, M1 status |
| **1:00–2:45** | **2. Single Measured Case (`50020` vs `1614`)** | AI | Inside **Phase 1 demonstration** on Tab 1, replay **validation row `50020`** (`FGSM ε=0.05`, seed 42, `general.size` probe): malicious row with clean score **`0.502112`** crosses threshold `0.5` to **`0.499643`** (flipped to benign) when raw `general.size` shifts `408,265 → 450,606`. Then replay **row `1614`** (benign): score shifts `0.002109 → 0.002121`, stays benign. Emphasize: *"This is an observational feature-space delta on a boundary sample — NOT proof of a valid modified PE binary or internal model reasoning."* | [`docs/results/attack_reference.json`](../results/attack_reference.json) |
| **2:45–4:15** | **3. Aggregate Phase 1 Evidence** | AI | Switch to Tab 2 (`/dashboard/attacks.html`). Show aggregate cohort **`122/128` (`95.31%`) before → `121/128` (`94.53%`) after** (`1` flip; `0.78 pp` drop) and confirm **21/21 CleverHans cross-checks agreed 100%**. Mention `adversarial_ember_v1` (`n=256`, `1/234` flip at `ε=0.10` scalar policy) and `transfer.html` (`0/119` transferred flips from 1-epoch `TabularCNN` surrogate). | `attack-comparison.png`, [`sprint8_phase1_report.md`](../sprint8_phase1_report.md) |
| **4:15–6:15** | **4. Baseline vs. Hardened & Distillation Failure** | AI + DS | Switch to Tab 3 (`/dashboard/defenses.html`). Contrast the **18-feature scalar policy** (saturated at `≤1` flip) against the **diagnostic unconstrained `L∞` `PGD-10` probe (`ε=0.10`)**: undefended baseline collapses **`91.41% → 5.47%`** (`94.02%` ASR), while Madry `hardened_v1` reaches **`63.28%`** (**`+57.81 pp`**, clean `81.64%`, FPR `17.39%`). Toggle **Adaptive vs. Non-Adaptive** view to show **defensive distillation (`T=20→1`)** shrinking median gradients **`11.4×`** yet collapsing from `14.06%` replay to **`4.30%`** adaptive `PGD-10` (*dropped from stack*). Show the 5-stage pipeline (`Sanitizer → Detector → Classifier → Ensemble vote → Result engine`) and highlight **`full_stacked_nodae`**: **`65.23%`** BPDA-PGD-10, **`75.00%`** logit CW-L2, **`1.038 ms/sample`** CPU (vs. `full_stacked_dae` `52.17%` clean FPR). | [`sprint12_ablation_accuracy.png`](../figures/sprint12_ablation_accuracy.png), [`sprint12_ablation_fpr.png`](../figures/sprint12_ablation_fpr.png), [`sprint12_replay_vs_adaptive.png`](../figures/sprint12_replay_vs_adaptive.png), [`sprint12_adaptive_gap.png`](../figures/sprint12_adaptive_gap.png), [`sprint12_cnn_transfer.png`](../figures/sprint12_cnn_transfer.png), [`comparison_report_v1.md`](../comparison_report_v1.md) |
| **6:15–7:30** | **5. Detector Alert Separation (`Alert ≠ Malware`)** | DS | Stay on Tab 3 detector panel, then briefly show Tab 4 (`/dashboard/research.html`) `/detect` panel. Show `detector_v1` ROC/TPR: **`100.00%` TPR (`AUC 1.0000`)** on dense `L∞`, CNN transfer, and classifier-only `BPDA` at **`1.56%`** clean FPR; **`91.41%` (`AUC 0.9550`)** on unseen baseline `CW-L2` (`82.03%` on hardened `CW-L2`). **Crucially state the blind spot:** sparse 18-feature policy attacks score **`AUC 0.50–0.52`** (`TPR 1.56%–2.34%`). Read the advisory verbatim: *"An adversarial alert does not prove malware."* Explain that when `/detect` has no local `models/sprint11/` bundle, it returns **`detector_status: "unavailable"`, `detector_alert: null`** — **never `"clean"`**. | [`sprint11_sanitizer_clean_accuracy.png`](../figures/sprint11_sanitizer_clean_accuracy.png), [`sprint11_bpda_robustness.png`](../figures/sprint11_bpda_robustness.png), `POST /detect` |
| **7:30–8:45** | **6. Gated `/predict`, History & PDF/CSV Export** | CS | On Tab 4 (`/dashboard/research.html`), show the intentionally **gated** `/predict` & `/upload` controls (`503` while M1 is blocked — demonstrating fail-closed safety). Point to `/history` pagination/filtering (`unavailable != clean`) and the **CSV + `%PDF-1.4` export** controls (zero third-party PDF libs, formula neutralization, matching row counts). Briefly show the **CPU TorchScript latency table** on Tab 3 (`hardened_v1` b1 p50 **`0.9755 ms`**, `max |Δ logit| = 0.0`, ONNX `skipped_missing_dependency`). | [`sprint13_inference_latency.json`](../results/sprint13_inference_latency.json) |
| **8:45–10:00** | **7. Honest Limitations & Close** | SS-C | Switch to Tab 5 (`/dashboard/transfer.html`) or close on Slide 18/20. Summarize the **4-layer realism gap** (only Layer 1 scalar bounds reviewed; Layers 2–4 `not_established`), **M4 `below_target`** (`90.625%` policy / `65.23%` no-DAE BPDA vs `91%`), untested detector-evading adaptive attacks, `Pillow==13.0.0 CVE-2026-137940` (unfixed upstream, unreachable), and top future priority (**close M1 `≥93%` and open official 200k test once**). Invite questions. | [`final_threat_analysis.md`](../security/final_threat_analysis.md) |

---

## 3. Critical Honesty Rules During Live Demo

- **Do NOT** claim the demo runs a live Windows executable scanner or alters real `.exe` malware.
- **Do NOT** disable `FrozenBaseline(..., require_frozen=True)` or forge a `baseline_v1` metadata file to make `/predict` return `200`.
- **Do NOT** promise an adversarial alert on sparse 18-feature policy perturbations (measured `AUC 0.50–0.52`).
- **Do NOT** describe `detector_status: "unavailable"` as `"clean"` or `"safe"`.
- **If an audience member asks for a live upload with a qualifying frozen bundle:** note clearly that no bundle meets the 93% M1 gate yet; show the deterministic **28-fixture CI regression suite** (`tests/test_sprint14_e2e_fixtures.py`) that validates `/predict`, `/upload`, `/detect`, `/history`, and CSV/PDF export end-to-end on synthetic approved fixtures.

---

## 4. Offline Fallback Path (Zero-Server / Network-Failure Recovery)

If `uvicorn`, browser, or localhost fails during the defense:

1. **Recorded Backup Video:** **[PENDING — Human action required before M7 defense.]** Once recorded, store locally (gitignored) and on a USB drive; label explicitly as *"Recorded fallback run — commit `<hash>`"*.
2. **Committed Static Screenshots & Figures (always in Git, zero server needed):**
   - Overview (Arabic RTL): [`../figures/dashboard/overview-arabic-rtl.png`](../figures/dashboard/overview-arabic-rtl.png)
   - Attack comparison: [`../figures/dashboard/attack-comparison.png`](../figures/dashboard/attack-comparison.png)
   - Sprint 9 Madry AT: [`../figures/sprint9_policy_protocol.png`](../figures/sprint9_policy_protocol.png), [`../figures/sprint9_linf_stress.png`](../figures/sprint9_linf_stress.png)
   - Sprint 10 ensemble & distillation: [`../figures/sprint10_model_families.png`](../figures/sprint10_model_families.png), [`../figures/sprint10_transfer_heatmap.png`](../figures/sprint10_transfer_heatmap.png), [`../figures/sprint10_distillation.png`](../figures/sprint10_distillation.png)
   - Sprint 11 sanitizer & BPDA: [`../figures/sprint11_sanitizer_clean_accuracy.png`](../figures/sprint11_sanitizer_clean_accuracy.png), [`../figures/sprint11_bpda_robustness.png`](../figures/sprint11_bpda_robustness.png)
   - Sprint 12 8-config ablation: [`../figures/sprint12_ablation_accuracy.png`](../figures/sprint12_ablation_accuracy.png), [`../figures/sprint12_ablation_fpr.png`](../figures/sprint12_ablation_fpr.png)
   - Sprint 12 adaptive gap & transfer: [`../figures/sprint12_replay_vs_adaptive.png`](../figures/sprint12_replay_vs_adaptive.png), [`../figures/sprint12_adaptive_gap.png`](../figures/sprint12_adaptive_gap.png), [`../figures/sprint12_cnn_transfer.png`](../figures/sprint12_cnn_transfer.png)
   - Research overview UI: [`../figures/dashboard/research-overview.png`](../figures/dashboard/research-overview.png)
3. **One-line CLI fallback (prints exact metrics from committed JSONs without HTTP):**
   ```bash
   .venv/bin/python -m pytest tests/test_sprint14_e2e_fixtures.py -q
   ```

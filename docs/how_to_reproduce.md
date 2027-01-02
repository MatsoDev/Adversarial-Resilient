# Clean-Checkout Reproduction Guide (`v1.0.0 · Sprint 16`)

This guide reproduces the software test suite, recorded bilingual dashboard, EMBER2018 preprocessing, exploratory attacks, `adversarial_ember_v1` dataset, Sprint 9–12 Phase 2 defenses, and Sprint 13 TorchScript latency benchmarks from a clean checkout.

> **Honest Gate & Two-Domain Reset Notice (`feat/colab-two-domain-reset`)**
> - **Phase 1 (`EMBER2018`):** `LightGBM` passed M1 (**`94.6711%`** op-val → **`96.8565%`** single-shot official `200,000`-row test), while differentiable PyTorch neural candidates stayed `< 93%` (**`91.2178%`** GPU / **`92.18%`** extended / **`90.9467%`** CPU). Live `/predict` and `/upload` stay gated behind `FrozenBaseline(..., require_frozen=True)` (HTTP `503`).
> - **Phase 2 (`CIC-IDS-2017`):** Full GPU suite runs via `scripts/run_cicids_phase2.py` (see [`colab_workflow.md`](colab_workflow.md) and [`phase2_cicids_report.md`](phase2_cicids_report.md)). Legacy EMBER-only Phase 2 reports (`sprint{9,10,11}_report.md`, `comparison_report_v1.md`, `defense_sprint*.json`) are archived at Git tag `archive/ember-only-v1`.
> - **No datasets, weights, `.env`, or `mlruns/`** are included in Git; Sections 1–3 require **zero** external data or model weights.

---

## 1. Prerequisites & Clean Setup (No Data Needed)

- **OS:** Linux (canonical CI) or Windows (use `python scripts/setup_environment.py` where `make` is absent); pinned CPU `torch`/`torchvision` wheels have no native macOS wheels on the configured index (matches [`development.md`](development.md)).
- **Python:** **3.11 or 3.12 only** (CI matrix: 3.11 & 3.12).
- **Node.js:** 20+ for `make js-check` / `make js-test`; 22+ for headless Chromium E2E.
- **Disk / RAM:** ~2 GB for `.venv` + code; **~20+ GB free disk** only if running full EMBER2018 preprocessing (Section 4).

```bash
git clone https://github.com/MatsoDev/Adversarial-Resilient.git
cd Adversarial-Resilient
make setup PY=python3.11   # or PY=python3.12
```

`make setup` installs `requirements-dev.txt` first and `requirements-torch.txt` second so the scoped PyTorch `+cpu` index cannot shadow PyPI packages.

> **Final v1.0.0 Release & Gate Summary:** Release label `v1.0.0 · Sprint 16` (`dashboard/web/release.js`) versions the repository/dashboard software independently of model qualification. M1 remains **blocked** (`92.5778%` GPU / `92.18%` extended / `90.9467%` CPU operating-validation < `93%`; 200k EMBER2018 test split unopened), Phase 2 defenses are `candidate_exploratory` (`baseline_frozen: false`), M4 is `below_target` (`91%`), and real black-box transfer remains pending. Pending external human actions: 2 live dress rehearsals, backup demo video, independent Phase 1 reproduction, and supervisor sign-off.

---

## 2. Automated Verification Suite (No Data Needed)

Run from the repository root:

```bash
# Lint + format check (mirrors CI)
make lint

# Full pytest + combined line/branch coverage (fail_under = 85.0%)
# Sprint 14 M5 freeze recorded: 868 passed, 6 skipped, 0 failed; 90.52% coverage
make coverage

# Fast targeted architectural, docs, hygiene, drift & UI checks
.venv/bin/python -m pytest \
  tests/test_architecture.py \
  tests/test_docs_links.py \
  tests/test_repository_hygiene.py \
  tests/test_results_docs_consistency.py \
  tests/test_journey.py \
  tests/test_html_dashboard.py \
  tests/test_dashboard_presentation.py -q

# Sprint 14 deterministic 28-fixture E2E regression gate
.venv/bin/python -m pytest tests/test_sprint14_e2e_fixtures.py -q

# JavaScript syntax & helper unit tests with coverage
make js-check && make js-test

# Dependency audit + static security scan (waives upstream-unfixed Pillow 13.0.0 CVE-2026-137940)
make security
```

*(Headless Chromium E2E against a running local server on port 8000, Node 22+:)*
```bash
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000
```

---

## 3. Serve the Recorded Dashboard (`v1.0.0 · Sprint 16`, No Data/Weights Needed)

```bash
# Option A (port 8000; Linux/Windows)
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-server-header

# Option B (port 8501; Make shortcut)
make dashboard
```

Open **`http://127.0.0.1:8000/dashboard/`** (or `:8501/dashboard/`), confirm the release badge **`v1.0.0 · Sprint 16`**, and verify:
- `GET /health` → `{"status":"ok"}`
- `GET /v1/runs`, `/v1/attacks`, `/v1/transfers`, `/v1/defenses`, `/v1/latency`, `/v1/training-demo` return committed evidence with **zero weights or `.npy` arrays**.
- `POST /predict` and `POST /upload` return HTTP `503` (or `401` without a `≥32`-char `PREDICTION_API_TOKEN`) because M1 is blocked.

> **Important:** Native Uvicorn does **not** load `.env` automatically; export env vars or pass `--env-file .env`. Keep `--no-proxy-headers` so `X-Forwarded-For` cannot spoof the per-peer rate limiter (`30 req/60 s`) and `--no-server-header` to suppress the `Server` banner.

Optional local MLflow UI (`mlflow==3.19.0` requires explicit opt-in for local file stores):
```bash
MLFLOW_ALLOW_FILE_STORE=true .venv/bin/python -m mlflow ui --host 127.0.0.1 --port 5000 --backend-store-uri ./mlruns
```

---

## 4. Reproducing the Offline Research Pipeline (Requires Local EMBER2018 Raw Data)

Place raw EMBER2018 JSONL files at `data/raw/EMBER-Dataset`, or set `EMBER_DATA_DIR`, or pass `--source`. Never copy or commit raw/processed data. See [`data/README.md`](data/README.md) for checksums and source resolution.

### 4.1 EMBER2018 v2 Preprocessing & Verification

```bash
# Fast EMBER2018-only synthetic-size smoke test into /tmp
.venv/bin/python scripts/preprocess.py --dataset ember --max-samples 2000 \
  --output-dir /tmp/adversarial-resilient-smoke/ember --force --jobs 1

# Full clean-room EMBER2018 preprocessing (510k train / 90k val / 200k test, seed=42)
.venv/bin/python scripts/preprocess.py --dataset ember

# Verify SHA-256 digests against docs/data/manifests/ember2018.json
.venv/bin/python scripts/preprocess.py --dataset ember --verify-only

# Optional: combined EMBER2018 + CIC-IDS-2017 smoke, verify, and EDA (requires CIC-IDS-2017 too)
make data-smoke
.venv/bin/python scripts/preprocess.py --dataset all --verify-only
make eda
```

### 4.2 Baseline Candidate Training & Calibration (M1 Remains Blocked)

```bash
# Sprint 3 10k-row comparison baselines
.venv/bin/python scripts/train_baselines.py

# Sprint 4 full-data CPU tuning & calibration (exits 2 intentionally when M1 < 93%)
MLFLOW_ALLOW_FILE_STORE=true .venv/bin/python scripts/tune_baseline.py \
  --output-dir models/sprint4/cpu_candidate_v1
```

Recorded reference provenance: `docs/results/sprint4_m1_attempt.json` (`cpu_candidate_v1`, `90.9467%` full op-val, `mlflow_run_id: e7ea5d19c9f3469ca383255bbe7a2424`, `weights_sha256: 628af28e63e5aa4f5a705e8e3ae574132936306fd71936efeb291e9c084bb50e`).

### 4.3 Phase 1 Exploratory Attacks & `adversarial_ember_v1` Dataset

All scripts below enforce a **frozen baseline by default**. Pass `--allow-candidate` with `--candidate-reason` strictly for `operating_validation` exploration (official `test` split is rejected in candidate mode):

```bash
# White-box attacks against reviewed 18-feature scalar policy (optional --surrogate-dir for transfer)
.venv/bin/python scripts/run_attacks.py \
  --bundle-dir models/sprint4/cpu_candidate_v1 \
  --policy docs/sprint8_reviewed_scalar_policy.json \
  --split val --samples 128 --seed 42 \
  --allow-candidate --candidate-reason "reproduce exploratory val run"

# Versioned 256-row adversarial dataset (writes local .npz arrays + manifest + plots)
.venv/bin/python scripts/generate_adversarial_dataset.py \
  --bundle models/sprint4/cpu_candidate_v1 \
  --policy docs/sprint8_reviewed_scalar_policy.json \
  --split val --cohort-size 256 --seed 42 \
  --epsilon 0.01 0.05 0.1 --pgd-step-size 0.01 --pgd-iterations 10 \
  --allow-candidate --candidate-reason "reproduce adversarial_ember_v1"
```

### 4.4 Phase 2 Defenses (Sprints 9–12, **Must Use `python -m scripts.<name>`**)

> **Note:** Running `scripts/run_defense_pipeline.py` directly raises `ModuleNotFoundError: No module named 'src'`. Always invoke Sprint 9–13 runners via `python -m scripts.<module>` from the repo root.

To preserve committed `docs/results/` evidence untouched during a reproduction check, pass explicit temporary output paths where supported (e.g., `--report-out /tmp/...` or inspect `--help` first):

```bash
# Sprint 9: Madry-style adversarial training -> hardened_v1 (recorded runtime: 192.17s CPU)
.venv/bin/python -m scripts.run_defense_pipeline \
  --baseline-dir models/sprint4/cpu_candidate_v1 \
  --policy-path docs/sprint8_reviewed_scalar_policy.json \
  --train-rows 25000 --epochs 5 --batch-size 256 --clean-ratio 0.5 \
  --pgd-steps 5 --constraint-mode linf_box --seed 42

# Sprint 10 (M3): 3-family ensemble + defensive distillation (recorded runtime: 461.16s CPU)
.venv/bin/python -m scripts.run_sprint10_defenses \
  --baseline-dir models/sprint4/cpu_candidate_v1 \
  --hardened-dir models/sprint9/hardened_v1 \
  --policy-path docs/sprint8_reviewed_scalar_policy.json \
  --train-rows 25000 --cnn-epochs 4 --gbdt-max-iter 150 \
  --distill-rows 25000 --distill-epochs 5 --distill-temperature 20.0 --seed 42

# Sprint 11: Composable sanitizer + pickle-free residual detector (recorded runtime: 50.89s CPU)
.venv/bin/python -m scripts.run_sprint11_defenses \
  --sanitizer-train-rows 12000 --det-train-rows 1800 --det-cal-rows 450 \
  --dae-epochs 4 --target-fpr 0.05 --seed 42

# Sprint 12 (M4): Integrated 5-stage pipeline + 8-config ablation (recorded runtime: 49.12s CPU)
.venv/bin/python -m scripts.run_sprint12_ablation \
  --report-out /tmp/defense_sprint12_repro.json \
  --figures-dir /tmp/sprint12_figures
```

*(Note: `run_defense_pipeline`, `run_sprint10_defenses`, and `run_sprint11_defenses` require local `models/sprint4/cpu_candidate_v1` and processed EMBER arrays; `run_sprint12_ablation` reuses saved Sprint 4–11 bundles with zero retraining.)*

### 4.5 Sprint 13: TorchScript Export & CPU Latency Benchmark

```bash
.venv/bin/python -m scripts.benchmark_inference \
  --output-dir /tmp/torchscript_repro \
  --report-path /tmp/sprint13_latency_repro.json \
  --warmup 10 --iterations 50 --seed 42
```

Expect `max_abs_logit_diff = 0.0`, `max_abs_prob_diff = 0.0`, and `onnx_export.status = "skipped_missing_dependency"`.

---

## 5. Regenerating Committed Educational Trace (Optional)

```bash
.venv/bin/python -m scripts.generate_training_demo
```

This regenerates `docs/results/training_demo_trace.json` for `/dashboard/training-demo.html` (offline educational `TabularMLP` demo, **not** the frozen baseline).

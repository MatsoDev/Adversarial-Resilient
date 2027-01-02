# Architecture overview

Dataset preprocessing, baseline training/tuning, gated feature inference, offline feature-space attacks, surrogate transfer, and Phase 2 `CIC-IDS-2017` candidate defenses. Consult [progress](progress.md), [Phase 1 Report](sprint8_phase1_report.md), and [Phase 2 Report](phase2_cicids_report.md) for current gate status (`LightGBM` passed M1 at `96.8565%` test; PyTorch `baseline_v1` remains `< 93%` / HTTP `503`; Phase 2 `CIC-IDS-2017` suite banked under `candidate_exploratory`).

## Components and boundaries

```mermaid
flowchart LR
    Client[HTTP API client] -->|loopback HTTP| API[FastAPI]
    API --> Store[src/evaluation/artifacts.py]
    Store --> Docs[Committed JSON/MD/PNG evidence]
    API -->|authenticated metadata / prediction| Frozen[src/models/frozen.py]
    API -->|authenticated /detect| Defenses[src/defenses/pipeline.py]
    Frozen --> Bundle[Trusted local frozen bundle]
    Raw[Raw public feature datasets] --> Prep[scripts/preprocess.py]
    Prep --> Data[Processed arrays & manifests]
    Data --> Train[Training / tuning / defense CLIs]
    Train --> Bundle
    Train --> Docs
    Train --> MLflow[MLflow tracking]
    Data --> Attacks[scripts/run_attacks.py]
    Bundle --> Attacks
    Policy[Feature policy JSON] --> Attacks
    Attacks --> Docs
```

FastAPI serves JSON research artifacts and gated prediction/detection endpoints under strict HTTP security headers (the former `dashboard/web/` UI has been removed).

| Layer | Responsibilities |
|---|---|
| Config / seeds | `src/config.py`: paths, dataset resolution, default seed; `src/utils/seed.py`: deterministic Python/NumPy/torch seeding |
| Data | `src/data/`: clean-room EMBER2018 v2 vectorization, CIC-IDS-2017 cleaning/dedup, splits, atomic writes, loaders, manifest verification |
| Models | `src/models/`: `sampling.py`, `training.py`, `tuning.py`, `frozen.py`, `tabular.py` (`TabularMLP`, `TabularCNN`), `export.py` (TorchScript) |
| Attacks | `src/attacks/`: `runner.py` (ART), `constraints.py` (scalar policy projection), `experiment.py` (offline gates), `examples.py`, `transfer.py`, `dataset.py` |
| Defenses | `src/defenses/`: `protocol.py`, `integrity.py`, `adversarial_training.py`, `ensemble.py`, `distillation.py`, `sanitizer.py`, `detector.py`, `pipeline.py` |
| Evaluation | `src/evaluation/`: `binary.py`, `attacks.py`, `attack_results.py`, `defense_results.py`, `transfer_results.py`, `threat_context.py`, `prediction_history.py` (SQLite), `pdf_report.py` (`%PDF-1.4`), `artifacts.py` |
| HTTP | `api/main.py` (app factory, middleware), `api/artifacts.py` (read-only `/v1/*`), `api/prediction.py` (bearer-gated `/v1/baseline`, `/predict`, `/detect`, `/upload`, `/history`, `/report`) |
| CLIs | `scripts/`: `setup_environment.py`, `colab_setup.py`, `art_quickstart.py`, `preprocess.py`, `eda_datasets.py`, `train_baselines.py`, `tune_baseline.py`, `train_ember_gbdt.py`, `train_ember_surrogate.py`, `run_attacks.py`, `generate_adversarial_dataset.py`, `run_cicids_phase2.py`, `run_defense_pipeline.py`, `run_sprint10_defenses.py`, `run_sprint11_defenses.py`, `run_sprint12_ablation.py`, `benchmark_inference.py`, `generate_training_demo.py` |

See component READMEs: [API](../api/README.md), [Data](../src/data/README.md), [Models](../src/models/README.md), [Attacks](../src/attacks/README.md), [Evaluation](../src/evaluation/README.md), [Defenses](../src/defenses/README.md).

## Key Flows

1. **Data preparation:** `scripts/preprocess.py` reads raw sources in place (CLI `--source` > env > `data/raw/<name>` > `~/Documents/<name>`), writes arrays/scalers to gitignored `data/processed/`, and publishes full-run manifests to `docs/data/manifests/`. `scripts/eda_datasets.py` generates committed EDA JSON/figures/report.
2. **Training, calibration & freeze gate:** `train_baselines.py` runs validation-only comparisons. `tune_baseline.py` fits signed-`log1p` + train-only scaling across 50/25/25 selection/calibration/operating partitions. Only a non-subset run with `≥ 93%` operating-validation and test accuracy produces `status: "frozen"` / `model_version: "baseline_v1"`. Default prediction uses threshold `0.5`. Both paths require canonical filenames and mandatory SHA-256 digests (`require_hashes=True`).
3. **Offline attacks & transfer:** `scripts/run_attacks.py` verifies bundle, schema, cohort, and scalar policy before running ART attacks (`--allow-candidate` restricts to operating validation and rejects `test`). `src/attacks/transfer.py` crafts strictly on source and evaluates fixed inputs on target (`target_queries_during_crafting == 0`). `problem_space_validated` remains `false`.
4. **Phase 2 defenses:** `src/defenses/pipeline.py` runs fail-closed `sanitizer -> detector -> classifier -> ensemble -> result_engine`. Any missing/errored enabled stage returns `Unavailable` per row (`unavailable != clean`). `Alert ≠ Malware`. Bundle verification lives in `src/defenses/integrity.py`.
5. **HTTP lifecycle:** `TrustedHostMiddleware`, security headers, dual CSP, and generic `500` JSON apply to all responses. Artifact routes allowlist IDs with regular-file checks, `2 MiB` per-file cap, and `4 MiB` list budget. Authenticated routes enforce `PREDICTION_API_TOKEN` (`≥ 32` chars), `30 req/60 s` per-socket-peer budget (`--no-proxy-headers`), streamed `2 MiB` / `15 s` limits, and threadpool JSON/Pydantic parsing. `/health` is liveness only.

## Persistence & Deployment

- **Local persistence:** `data/external/prediction_history.sqlite3` (POSIX `0o600`, `100`-batch cap, `schema_migrations` v1), committed JSON/MD/PNG evidence in `docs/`, ignored `data/`, `models/`, `.env`, `mlruns/`.
- **Serving & exposure:** Documented Uvicorn commands bind loopback (`127.0.0.1`) with `--no-proxy-headers`. Shared exposure requires external TLS, multi-user auth, and distributed rate limiting. See [SECURITY_AUDIT.md](security/SECURITY_AUDIT.md).

## Architectural Rules

1. `src/` never imports `api/`, `scripts/`, or `tests/`.
2. Paths/constants come from `src/config.py`; seeds from `src/utils/seed.py`; shared sampling from `src/models/sampling.py`.
3. Python `3.11–3.12` only; CPU-compatible defaults; public feature datasets only (no live malware).
4. Static boundaries, docs reachability, and ignore policy are enforced by `tests/test_architecture.py`, `tests/test_docs_links.py`, and `tests/test_repository_hygiene.py`.

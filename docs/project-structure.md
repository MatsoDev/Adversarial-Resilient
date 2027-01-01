# Project structure

Placement reference for contributors and coding agents. See [docs index](README.md), [architecture](architecture.md), and [testing](testing.md).

## Repository Tree

```text
Adversarial-Resilient/
├── README.md, AGENTS.md, DESIGN.md, CONTRIBUTING.md, LICENSE
├── Makefile, pyproject.toml, .env.example
├── requirements.txt, requirements-dev.txt, requirements-security.txt, requirements-torch.txt
├── .github/workflows/ci.yml
├── api/
│   ├── main.py                  # app factory, security middleware, /dashboard mount
│   ├── artifacts.py             # read-only /v1/* routes
│   └── prediction.py            # bearer-gated /v1/baseline, /predict, /detect, /upload, /history, /report
├── dashboard/
│   └── web/                     # pure HTML/CSS/JS/SVG dashboard, theme.css, viz-engine.js, locale.js, arsm-logo.png
├── src/                         # shared library (never imports api/dashboard/scripts/tests)
│   ├── config.py                # central paths, SEED=42, dataset resolvers
│   ├── utils/seed.py            # deterministic Python/NumPy/torch seeding
│   ├── data/                    # ember.py, cicids2017.py, preprocessing.py, loader.py
│   ├── models/                  # tabular.py, sampling.py, training.py, tuning.py, frozen.py, export.py
│   ├── attacks/                 # runner.py, constraints.py, experiment.py, examples.py, transfer.py, dataset.py
│   ├── defenses/                # protocol.py, integrity.py, adversarial_training.py, ensemble.py, distillation.py, sanitizer.py, detector.py, pipeline.py
│   └── evaluation/              # binary.py, attacks.py, attack_results.py, defense_results.py, transfer_results.py, threat_context.py, prediction_history.py, pdf_report.py, artifacts.py
├── scripts/                     # runnable operator CLIs (setup, demo, preprocess, eda, train, tune, attacks, defenses, benchmark, training_demo)
├── tests/                       # flat pytest suite + tests/js/ + tests/e2e/verify_dashboard.mjs
├── docs/
│   ├── data/                    # guide, ember_feature_layout.md, generated eda_report.md & manifests/
│   ├── data_cards/              # ember2018.md, cicids2017.md, adversarial_ember_v1.md
│   ├── model_cards/             # baseline_candidate.md, hardened_pipeline_v1.md
│   ├── literature/              # paper notes
│   ├── presentation/            # slides_outline.md, demo_script_10min.md, defense_qa_guide.md
│   ├── security/                # SECURITY_AUDIT.md, final_threat_analysis.md
│   ├── thesis/                  # 8-chapter thesis draft
│   ├── figures/                 # committed reference PNGs & dashboard screenshots
│   └── results/                 # committed measured JSON evidence (baselines/ & attacks/ ignored)
├── data/                        # ignored runtime data (raw/, processed/, adversarial/, external/)
└── models/                      # ignored checkpoints/bundles (.gitkeep only)
```

## Ownership

| Location | Owns | Does not own |
|---|---|---|
| `src/data/` | Parsing, preprocessing, loaders, manifest verification | Training or HTTP |
| `src/models/` | Architectures, sampling, training, tuning, frozen inference, TorchScript export | Routes, UI, CLI parsing |
| `src/attacks/` | Offline attack adapters, scalar projection, transfer, dataset generation | HTTP execution or PE rewriting |
| `src/defenses/` | Locked Phase 2 protocol, bundle integrity, AT/ensemble/distillation/sanitizer/detector/pipeline | HTTP transport |
| `src/evaluation/` | Metrics, validators, SQLite history, PDF export, shared figure renderer (`figures.py`), bounded artifact readers | Model training |
| `api/` | Routing, auth, rate limits, CSP/headers, static serving | Training or data processing |
| `dashboard/web/` | Pure HTML/CSS/SVG UI, EN/AR RTL, same-origin HTTP calls | Build step, CDNs, local array/model loads |
| `scripts/` | Operator CLIs (`python -m scripts.<name>` for Sprints 9–13) | Shared library APIs |
| `tests/` | Flat `test_<area>.py`, synthetic fixtures, `tmp_path` outputs | Mutating `docs/` |
| `docs/` | Indexed guides, ADRs, reports, model/data cards, committed evidence | Datasets, weights, secrets |

## Generated vs. Maintained

**Generated / measured — never hand-edit (regenerate with scripts):**
- `docs/results/art_quickstart_results.json`, `docs/figures/art_accuracy_vs_eps.png` (`make demo`)
- `docs/data/eda_report.md`, `docs/results/data_eda.json`, `docs/figures/data_cicids_*.png` (`make eda`)
- `docs/data/manifests/*.json` (full default `scripts/preprocess.py` runs)
- `docs/results/training_demo_trace.json` (`python -m scripts.generate_training_demo`)
- `docs/results/baseline_reference.json`, `attack_reference.json`, `transfer_reference.json`, `defense_sprint*.json`, `sprint13_inference_latency.json`, `sprint4_*.json`, `docs/figures/sprint*.png` (rendered via `src/evaluation/figures.py`)
- Maintained policy inputs: `docs/sprint8_reviewed_scalar_policy.json`, `docs/sprint5_size_probe_policy.json`

## Conventions

- `src/` never imports `api/`, `dashboard/`, `scripts/`, or `tests/`; `api/` and `dashboard/` communicate via HTTP only.
- Ruff (`line-length = 100`), `snake_case` Python modules, `lower_snake_case.md` new docs (preserve existing names), logging instead of `print` in library code.
- Link every new doc under `docs/` from `docs/README.md` (`tests/test_docs_links.py`).
- `make clean` clears caches (`.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `__pycache__`) and preserves `mlruns/`.
- Do not add legacy Streamlit (`dashboard/app.py`), `requirements-legacy.txt`, `requirements-cleverhans.txt`, or `notebooks/`.
- Dependabot is intentionally removed (`557b34b`); review dependency updates manually with `make security`.

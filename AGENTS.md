# AGENTS.md — repository map

Adversarial-Resilient Security Models: ML malware/network detectors attacked
with adversarial examples (FGSM/PGD/CW), with defenses planned. The repo has a
pinned CPU environment, ART demo on MNIST,
read-only FastAPI artifact routes, classical/MLP training and recorded EMBER
validation runs, CPU MLP/CNN tuning/calibration and gated feature prediction.
FastAPI serves the HTML/CSS/JS dashboard at `/dashboard/` (**v1.0.0 · Sprint 16**
final release handover; see [`docs/sprint16_handover.md`](docs/sprint16_handover.md),
[`docs/how_to_reproduce.md`](docs/how_to_reproduce.md), and
[`docs/model_cards/`](docs/model_cards/baseline_candidate.md)). The historical Sprint 8 release
on `main` includes a Phase 1 walkthrough, a recorded case catalogue and case
links; the overview also links a separate before/after training demo
(`/dashboard/training-demo.html`) backed by `/v1/training-demo` and the
committed `docs/results/training_demo_trace.json`. `dashboard/app.py` remains
the legacy Streamlit reference.
See [team handoff](docs/team_handoff.md).
Sprint 2 supplies cleaned/versioned datasets, loaders, EDA and manifests.
See docs/progress.md and docs/sprint4_report.md for M1 status; implemented
freezing/prediction does not establish a passing full-data baseline. Sprint 5
adds offline ART/CleverHans adapters, a reviewed scalar-policy projector and a
read-only HTML attack explorer with 21 measured exploratory EMBER configurations.
Frozen-benchmark acceptance remains pending M1 and SS review; see docs/sprint5.md.
Sprint 6 adds offline surrogate transfer evaluation and read-only bilingual
threat/realism views. Real transfer measurements await inputs and authorization.
The owner-authorized baseline follow-up remained below the freeze gate.
Proposed mappings still await technical Security review.
See the [Sprint 6 report](docs/sprint6_report.md).
Candidate exploration is explicit, operating-validation only, and cannot enable
prediction. Defenses remain later-sprint work.

## Read first

1. [`README.md`](README.md) — overview, status, quick start.
2. [`docs/README.md`](docs/README.md) — documentation index.
3. [`docs/development.md`](docs/development.md) — setup, verification, demo,
   services, troubleshooting.
4. [`docs/configuration.md`](docs/configuration.md) — environment variables,
   dataset resolution, Compose ports.
5. [`docs/testing.md`](docs/testing.md) — test layout, conventions, optional
   real-data checks.
6. [`docs/project-structure.md`](docs/project-structure.md) — directory
   responsibilities, "where do I put ...?", conventions.
7. [`docs/architecture.md`](docs/architecture.md) — components, dependency
   rules, data flows, constraints.
8. [`docs/data/README.md`](docs/data/README.md) — dataset locations,
   preprocessing/EDA commands, loaders.
9. [`docs/DECISIONS.md`](docs/DECISIONS.md) — why non-obvious choices were
   made; check before re-litigating them.
10. [`docs/project_plan.md`](docs/project_plan.md) — scope/schedule baseline;
    [`docs/progress.md`](docs/progress.md) — current sprint status and
    checklist. Update `progress.md` when status changes, not the plan.
11. [`docs/security/SECURITY_AUDIT.md`](docs/security/SECURITY_AUDIT.md) —
    security baseline, fixed findings, verification, and residual risks.

For maintenance context, see [`docs/repository_audit.md`](docs/repository_audit.md):
cleanup evidence, deliberately retained legacy/history files, and validation limits.

## Commands (run from the repo root)

```bash
make setup              # create .venv, install deps, install pre-commit hooks
make lint               # ruff check + ruff format --check (mirrors CI)
make test               # pytest (synthetic fixtures; no datasets needed)
make coverage           # pytest + line/branch coverage (CI runs this)
make check              # lint + test
make security           # pip-audit + bandit (also a CI job)
make js-check           # node --check over dashboard/web/*.js
make js-test            # Node helper tests with coverage (Node optional locally)
make docker-build docker-scan  # build + Trivy scan of fixed HIGH/CRITICAL
make format             # rewrite files with ruff format
make demo               # scripts/art_quickstart.py --fast (real MNIST, minutes)
python -m pytest tests/test_art_quickstart_smoke.py  # isolated synthetic demo check
python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py -q
python -m scripts.generate_training_demo  # regenerate committed training demo trace
node tests/e2e/verify_dashboard.mjs http://127.0.0.1:8000  # headless Chromium CDP (Node 22+)
make data               # full EMBER + CICIDS preprocessing (needs local raw data)
make data-smoke         # deterministic 2000-row subset into /tmp
make eda                # regenerate docs/results/data_eda.json + figures/report
python scripts/preprocess.py --dataset all --verify-only
python -m uvicorn api.main:app --port 8000 --no-proxy-headers  # API + HTML (blocking)
make dashboard                                # same app on 8501; alternative, not required
docker compose up --build                      # api + dashboard + mlflow (.env first)
```

CI (`.github/workflows/ci.yml`) runs `make lint`, `make js-check`, `make js-test`
and `make coverage` on Python 3.11/Node 20, `make security`, `docker build` with
a Trivy scan, and a separate Node 22 headless Chromium E2E job; keep all green.
`make lint` includes formatting, so run it before every commit.

## Architectural rules (do not violate)

- **Dependency direction:** `api/`, `dashboard/`, `scripts/`, `tests/` may
  import `src/`; `src/` must never import them. `api/` and `dashboard/` do not
  import each other (HTTP only).
- **Paths/constants** come from `src/config.py`; **seeds** from
  `src/utils/seed.py`. Do not hard-code relative paths in modules.
- **New reusable code** → `src/<concern>/` (`data`, `models`, `attacks`,
  `defenses`, `evaluation`, `utils`). **New runnable demos** → `scripts/`.
  **New tests** → `tests/test_<area>.py` (flat), use `tmp_path` for outputs.
- **Docs** → `docs/`; link new documents from `docs/README.md`. Relative
  Markdown targets and discoverability from the index are checked by
  `tests/test_docs_links.py`; update links when moving files. Heading anchors
  and external/reference-style links still need manual review.
- **Shared experiment sampling** → `src/models/sampling.py`; do not import
  private helpers from another training pipeline. Keep canonical filename and
  mandatory-hash checks at training/inference boundaries.
- Stay within the sprint scope: do not implement speculative abstractions in
  placeholder packages.

## Hard constraints

- **Python 3.11–3.12 only** (CI: 3.11); CPU-compatible defaults, no CUDA requirement.
  Explicit owner authorization permits opt-in CUDA training (`docs/sprint4.md`);
  keep calibration, final evaluation, API and CI CPU-compatible. Never replace
  the pinned torch environment just to enable GPU use.
- **Never commit** datasets, model weights, `.env`, or `mlruns/`; check
  `git status` before committing. Model metadata is runtime output too;
  `models/` contents and local `.env.*` are ignored except tracked placeholders
  and the root `.env.example` template. Do not change ignore rules to hide source.
- **Generated files — never hand-edit:** `docs/results/art_quickstart_results.json`
  and `docs/figures/art_*.png` are produced by `scripts/art_quickstart.py`
  (`make demo`). `docs/results/data_eda.json`, `docs/figures/data_*.png`,
  `docs/data/eda_report.md`, and `docs/data/manifests/*.json` are produced by
  `scripts/eda_datasets.py` / full `scripts/preprocess.py` runs.
  `docs/results/training_demo_trace.json` is produced by
  `scripts/generate_training_demo.py` (offline educational demo, not the frozen
  baseline). All are intentionally committed; regenerate, don't edit.
- `docs/results/baseline_reference.json` is committed measured evidence, not a
  scratch output. Preserve its scores/provenance; local comparison JSON belongs
  in ignored `docs/results/baselines/`.
- **Tests must not write into `docs/`**: pass `output_dir` to
  `run_demo()`, `--output-dir` to the data CLIs, and use synthetic fixtures.
  Real-data tests are skipped unless `RUN_REAL_DATA_TESTS=1`.
- **Style:** ruff (`line-length = 100`), `ruff format`, logging instead of
  print in library code; Windows/Linux/macOS compatible paths.
- **Git:** Conventional Commits; branch naming and PR rules in
  [`CONTRIBUTING.md`](CONTRIBUTING.md). Agents may commit, push and merge
  without repeated permission requests; normal direct pushes to the intended
  target (including `main`) are allowed when GitHub rules permit.
  Task-specific restrictions, required checks/reviews and deployment safeguards
  still apply; never bypass protections.
  Inspect staged/unstaged/untracked work first; never commit or push unrelated
  user changes. Verify the remote base before selecting a task branch.
- **Data:** raw datasets are read in place (CLI `--source` > `EMBER_DATA_DIR` /
  `CICIDS_DATA_DIR` > `data/raw/<name>` > `~/Documents/<name>`); never copy or
  commit them. Versioning is manifest-based (SHA-256/counts/config), not
  DVC/LFS. See [`docs/data/README.md`](docs/data/README.md),
  [`docs/data/ember_feature_layout.md`](docs/data/ember_feature_layout.md), and
  [`docs/data_cards/`](docs/data_cards/).
- **Safety:** defensive research only — no live malware, no weaponized
  tooling, public feature datasets only (see
  [`docs/threat_model_v1.0.md`](docs/threat_model_v1.0.md)).

## Environment quirks

- CPU torch/torchvision wheels are installed from `requirements-torch.txt`;
  the PyTorch index is scoped there so normal PyPI packages cannot be
  shadowed. Install runtime/dev requirements first, then that file.
- `mlflow==3.19.0` keeps the local `mlruns/` file store behind an explicit
  opt-in (`MLFLOW_ALLOW_FILE_STORE=true`); the demo, training/tuning and Compose set it.
- CleverHans is deliberately isolated in `requirements-cleverhans.txt`.
- Compose binds published ports to `127.0.0.1` by default; do not set
  `BIND_ADDR=0.0.0.0` without TLS/authentication in front of MLflow and the
  dashboard (they have no built-in auth).
- Native uvicorn does not load `.env` automatically; export settings or use
  `--env-file .env`. HTML uses same-origin HTTP and ignores legacy `API_URL`.
- Prediction requires `PREDICTION_API_TOKEN` (>=32 characters) plus a verified
  frozen bundle at `models/sprint4/baseline_v1`; never bypass the freeze gate.

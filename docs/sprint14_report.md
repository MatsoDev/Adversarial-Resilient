# Sprint 14 Report — Milestone M5 Feature Freeze: Deployment Hardening, CI Regression Gate & Final Threat Analysis

**Date:** 2027-01-01 · **Branch:** `sprint14/deployment-ci-threat-analysis` · **Milestone:** M5 (Feature Freeze)
**Evidence stage:** `candidate_exploratory` (`baseline_frozen: false`)
**M1 Gate Status:** Blocked at **92.5778%** GPU / **90.9467%** CPU full operating-validation accuracy (< **93.0000%** freeze gate). Official EMBER2018 test split remains **unopened**.

---

## Summary of Deliverables

1. **Docker Compose Hardening (`docker-compose.yml`):**
   - Mounted `./models:/app/models:ro` on both `api` and `dashboard` services (replacing `./models/sprint4:/app/models/sprint4:ro`) so Sprint 4 and Sprint 9–13 candidate bundles are accessible read-only while preserving every hardening flag: loopback binding (`${BIND_ADDR:-127.0.0.1}`), `no-new-privileges:true`, `cap_drop: ALL`, `pids_limit: 512`, read-only `./docs` and `./dashboard` mounts, persistent `prediction-history` volume, no `./mlruns` mount on `api`, and service healthchecks.
   - Updated `tests/test_security_config.py` to assert the `./models:/app/models:ro` mounts, `pids_limit: 512`, and the CI regression gate step.
   - Kept the `mlflow` Compose image pinned to `ghcr.io/mlflow/mlflow:v3.17.2@sha256:2cc40b3208991940d824d04f339833a0b69507569012aa5ec545690608602fc0` because the local Docker daemon is stopped (digest intentionally not guessed).
2. **CI Deterministic Attack & Defense Regression Gate (`.github/workflows/ci.yml`):**
   - Added step `Sprint 14 deterministic attack and defense regression gate` running `python -m pytest tests/test_sprint14_e2e_fixtures.py -q` inside the `lint-test` job (Python 3.11 & 3.12 matrix).
   - Preserved all existing jobs, steps, permissions, concurrency rules, and SHA-pinned GitHub Actions intact.
3. **28-Fixture Deterministic E2E Suite (`tests/test_sprint14_e2e_fixtures.py`):**
   - Exceeds the 24-fixture target with **28** deterministic approved synthetic `2,381`-dim EMBER-format feature fixtures (`FIX-01`..`FIX-28`) using `tmp_path` only (zero writes to `docs/`):
     - **Clean baselines (4):** benign scaled/raw, malicious scaled/raw (`FIX-01`..`FIX-04`).
     - **Perturbed attacks (6):** FGSM `ε=0.05`/`0.10`, PGD-like bounded `L∞` `ε=0.10`, small-norm CW-L2, 18-feature scalar-policy sparse perturbation read directly from `docs/sprint8_reviewed_scalar_policy.json`, mixed clean+perturbed batch (`FIX-05`..`FIX-10`).
     - **Boundary values (5):** raw `±1e30`, scaled `±1e6`, max 32-row batch (`FIX-11`..`FIX-15`).
     - **Malformed / out-of-bounds / invalid-format (13):** `NaN`, `+Inf`, `-Inf`, 2380-dim, 2382-dim, empty batch, 33-row batch, raw `1e31`, scaled `1e7`, boolean element, string element, unexpected extra JSON key, mismatched `preprocessing_id` (`FIX-16`..`FIX-28`).
   - Exercises `DefensePipeline` (verdict separation + fail-closed `Unavailable` on non-finite input, missing detector, and raising stage without path leakage), `FrozenBaseline(..., require_frozen=True)` blocking candidate `<93%` bundles (HTTP `503`), `POST /predict`, `POST /upload`, `POST /detect` (both available and missing-artifact `unavailable`/`null` states), `GET /history` (legacy unparameterized, pagination, filtering with `None != False`, simulated restart persistence, POSIX `0o600`), `GET /report` (CSV + valid `%PDF-1.4` `xref` verbatim agreement, `422` invalid format), `GET /v1/defenses`, `GET /v1/latency`, `GET /v1/reports/final-threat-analysis`, `GET /v1/reports/sprint14`, missing-artifact `503`, `401`, `413` (>2 MiB), and `415`.
4. **Final Threat Analysis & Artifact Registry (`docs/security/final_threat_analysis.md`, `src/evaluation/artifacts.py`):**
   - Authored comprehensive SS final threat analysis grounded strictly in committed Sprint 8–13 JSON/reports (defended vs undefended scope, adaptive/BPDA gaps, `11.4×` distillation median gradient shrinkage, global residual detector blind spot `AUC 0.50–0.52` on sparse 18-feature policy, DAE clean-FPR cost `33.70%`–`52.17%`, 4-layer realism gap, MITRE ATLAS v5.6.0 & OWASP ML01:2023 alignment, and residual risk matrix).
   - Registered `"final-threat-analysis": "security/final_threat_analysis.md"` and `"sprint14": "sprint14_report.md"` in `ArtifactStore.REPORTS`.
   - Updated `api/README.md`, `docs/README.md`, and `docs/progress.md`.

---

## Verification Results

Verification evidence recorded from executed local commands on Python `3.11.16` and Node `v22.23.2`:

| Check | Command | Exit Code | Actual Result |
|---|---|---:|---|
| Format | `.venv/bin/python -m ruff format src scripts tests api dashboard` | `0` | `122 files left unchanged` |
| Lint + format check | `make lint` | `0` | `122 files already formatted`; `All checks passed!` |
| CI YAML | `yaml.safe_load(.github/workflows/ci.yml)` | `0` | Valid YAML; `lint-test` has 9 steps incl. Sprint 14 gate |
| Compose config | `docker compose --env-file .env.example -f docker-compose.yml -f <override empty env_file> config --quiet` | `0` | Valid Compose schema (direct `--env-file .env.example` without override exits `1` because `.env` is intentionally absent/uncommitted) |
| JS syntax | `make js-check` | `0` | Passed all `dashboard/web/*.js` files |
| JS tests + coverage | `make js-test` | `0` | `15/15` passed (`88.90%` line / `71.84%` branch / `87.72%` funcs) |
| Headless Chromium E2E | `node tests/e2e/verify_dashboard.mjs http://127.0.0.1:18080 /home/mohamed-amin/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome` | `0` | `ALL HEADLESS CHROMIUM E2E CHECKS PASSED` (desktop, tablet, mobile, EN/AR search, attacks tabs/bars, training demo, research Markdown) |
| `pip-audit` | `.venv/bin/python -m pip_audit -r requirements-dev.txt --progress-spinner off` | `1` | **1 upstream-unfixed advisory only:** `pillow 13.0.0` (`CVE-2026-137940`, `Fix Versions: none`) |
| Bandit | `.venv/bin/python -m bandit -q -r src scripts api dashboard -ll` | `0` | 0 medium/high findings |
| Full pytest + coverage | `make coverage` | `2` | **862 passed, 6 skipped, 0 failed** (`87.31s`); total line+branch coverage **`77.34%`** < `fail_under = 85.0%` (pre-existing gap: 6 Sprint 8–13 offline CLI runner scripts at `0%` account for `1,350` of `1,987` missed statements — `run_sprint12_ablation.py` `384`, `run_sprint11_defenses.py` `345`, `run_sprint10_defenses.py` `307`, `run_defense_pipeline.py` `227`, `generate_adversarial_dataset.py` `49`, `benchmark_inference.py` `38`; `pyproject.toml` floor intentionally **not** lowered) |
| Architecture / docs / hygiene | `.venv/bin/python -m pytest tests/test_architecture.py tests/test_docs_links.py tests/test_repository_hygiene.py -q` | `0` | Passed (rerun after finalizing `docs/sprint14_report.md`) |
| Docker build & Trivy scan | `docker info` / `make docker-build docker-scan` | `SKIPPED` | Docker CLI `29.10.2` installed, **daemon stopped** (`unix:///home/mohamed-amin/.docker/desktop/docker.sock: connect: no such file or directory`) |

---

## Unresolved Blockers & Pre-Deployment Actions

1. **M1 freeze gate (research milestone):** Best candidates remain below `93%` (`92.5778%` GPU / `90.9467%` CPU); official test split remains unopened; `/predict` and `/upload` remain gated on `FrozenBaseline(..., require_frozen=True)`.
2. **Docker daemon stopped locally:** `make docker-build docker-scan` and Compose `mlflow` image refresh (`v3.17.2` → `v3.19.0+` digest) must run on a host with a running Docker daemon (or CI `docker` job).
3. **Upstream-unfixed `Pillow==13.0.0` (`CVE-2026-137940`):** Unfixed upstream (`Fix Versions: none`); `PIL`/`Pillow`/`ImageMath` are never imported or reachable in API/app code. Kept unmasked in `pip-audit` so CI remains transparent.
4. **M4 robustness target gap:** Primary 18-feature policy adaptive PGD-10 peaks at `90.62%` (`-0.38 pp` below 91%); diagnostic unconstrained `L∞` BPDA-PGD-10 reaches `65.23%` (`full_stacked_nodae`, `17.39%` FPR).
5. **Pre-existing CI coverage floor shortfall (`77.34% < 85.0%`):** All `862` pytest tests pass (`6` skipped), but 6 Sprint 8–13 offline CLI runner scripts at `0%` coverage pull combined coverage down from `~89%` to `77.34%`. Needs either unit/smoke coverage for those scripts or an explicit repository decision on `pyproject.toml` `[tool.coverage.run].omit` (not altered in Sprint 14).
6. **External/non-loopback deployment prerequisites:** Requires TLS reverse proxy, multi-user authentication, and distributed rate limiting ahead of API, dashboard, and MLflow.

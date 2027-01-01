# Security Audit — Adversarial-Resilient Security Models

**Scope:** Living security baseline for the FastAPI service, bilingual HTML/CSS/pure-SVG dashboard, offline training/attack/defense pipelines, local SQLite prediction history, container/Compose stack, and CI supply-chain gates. Assessed against [Threat model v1.0](../threat_model_v1.0.md) and [Final threat analysis](final_threat_analysis.md).

> **Research & Deployment Boundary:** This is a defensive, loopback-first research stack. It is not a production multi-user service and carries no formal certification or external penetration test.

---

## 1. Active Controls

### API, Authentication & Request Boundaries (`api/main.py`, `api/prediction.py`)
- **Token-protected routes (6):** `GET /v1/baseline`, `POST /predict`, `POST /detect`, `POST /upload`, `GET /history`, and `GET /report` require `PREDICTION_API_TOKEN` (`≥ 32` non-whitespace chars, constant-time `hmac.compare_digest`, OpenAPI `HTTPBearer`). Missing/short/whitespace tokens fail closed with HTTP `503`.
- **Bounded request handling:** Case-insensitive `Content-Type: application/json`, streamed `2 MiB` body cap, `15 s` body-read timeout, threadpool JSON/Pydantic parsing (`extra="forbid"`, `allow_inf_nan=False`, `StrictFloat | StrictInt`, `FailFast()`, `1–32` rows × `2,381` finite numbers, lowercase 64-hex `preprocessing_id` / `feature_schema_sha256`), and per-socket-peer rate limit (`30 req/60 s`, `1,024`-peer LRU, dynamic `Retry-After`, `--no-proxy-headers` across entrypoints).
- **HTTP hardening:** `TrustedHostMiddleware` (`localhost,127.0.0.1,api,testserver` default), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, restrictive `Permissions-Policy`, `Cross-Origin-Resource-Policy: same-origin`, conditional HSTS on HTTPS, no CORS grant, suppressed `Server` header (`--no-server-header`), generic `500` JSON with control-character log sanitization, and `API_DOCS_ENABLED=false` toggle.

### Strict Browser CSP & Frontend (`dashboard/web/*`)
- **Dual CSP:** Restrictive self-only dashboard CSP (`script-src 'self'`, no `unsafe-inline`, no inline styles/handlers, no external URLs/CDNs/webfonts) and `default-src 'none'` on JSON API responses and `/openapi.json`.
- **Caching & versioning:** `?v=<hash>` content versioning on local CSS/JS assets; `Cache-Control: no-store` on HTML, `404`, JSON API routes, and `/openapi.json`; `public, max-age=3600` restricted to HTTP `200` non-HTML `/dashboard/*` assets.
- **Safe rendering:** `esc()` HTML escaping, dependency-free DOM-only Markdown renderer allowing only `https://github.com` anchors, and `credentials: 'omit'` + `redirect: 'error'` in `fetchJson()`.

### Artifacts, Models, Pipelines & Persistence
- **Bounded artifact reader (`src/evaluation/artifacts.py`):** Allowlisted IDs only; root containment; `O_NOFOLLOW` / `O_NONBLOCK` / `S_ISREG` regular-file checks (blocks FIFO hangs and symlink loops); strict finite JSON parsing (rejects `NaN`/`Infinity`/`1e999`); `2 MiB` per-file cap; `4 MiB` aggregate response budget with whole-batch truncation; mtime-keyed cache.
- **Freeze gate & model loading (`src/models/frozen.py`, `src/defenses/integrity.py`):** Canonical filenames, symlink-resolved root containment, `2 MiB` manifest cap, `128 MiB` artifact cap, mandatory lowercase 64-hex SHA-256 verification, `np.load(..., allow_pickle=False)`, CPU `torch.load(..., weights_only=True)`, and numeric bounds (`1e30` raw / `1e6` scaled). `FrozenBaseline(..., require_frozen=True)` fails closed (`503`) unless `baseline_v1` is `frozen`, `subset is False`, `test_evaluated is True`, and val/test accuracy `≥ 93%`. Tampered/missing defense bundles fail closed (`Unavailable` / `detector_status: "unavailable"`, never `Benign`/`clean`).
- **Offline training & attack invariants (`src/models/training.py`, `src/attacks/*`):** Canonical filenames and mandatory SHA-256 digests (`require_hashes=True`) bound to actual loaded arrays. Attacks/transfers remain strictly offline CLI operations (`--allow-candidate` blocks `test` split access; `target_queries_during_crafting == 0`; `problem_space_validated: false`).
- **Atomic writes (`src/data/preprocessing.py`):** `tempfile.mkstemp()` in destination directory (`0o600`), `fsync`, and `os.replace()`.
- **SQLite prediction history (`src/evaluation/prediction_history.py`):** Capped at `100` batches at `data/external/prediction_history.sqlite3`; excludes bearer tokens and raw `2,381`-dim feature vectors; `schema_migrations` (`v1`); POSIX mode `0o600` with `lstat()` symlink rejection and fail-closed permission tightening (`O_NOFOLLOW`/`fchmod`, no `follow_symlinks=True`); parameterized SQL only.
- **Report exports (`api/prediction.py`, `src/evaluation/pdf_report.py`):** CSV formula neutralization (`_csv_safe` prefixes `^[\s\ufeff]*[=+@-]|^[\r\n\t]`) and pure-Python stdlib `%PDF-1.4` export; invalid `?format` returns `422`.

### Containers, Supply Chain & CI
- **Container hardening (`Dockerfile`, `docker-compose.yml`):** Digest-pinned base image, pinned `pip`, no compiler toolchain, `COPY --chown`, non-root `appuser` (UID `1000`), `pip` removed after `pip check`, `cap_drop: ALL`, `no-new-privileges:true`, `pids_limit: 512`, read-only `./docs` and `./models` mounts, no `./mlruns` mount on `api`, and `${BIND_ADDR:-127.0.0.1}` loopback publishing.
- **Dependency isolation:** Scoped PyTorch `+cpu` index in `requirements-torch.txt` (prevents shadowing PyPI packages); `mlflow==3.19.0` requires explicit `MLFLOW_ALLOW_FILE_STORE=true` opt-in.
- **CI gates (`.github/workflows/ci.yml`):** SHA-pinned GitHub Actions, `persist-credentials: false`, Python `3.11`/`3.12` matrix (`85%` coverage floor), `make lint`, `make js-check`, `make js-test`, `make security` (`pip-audit` + `bandit -ll`), digest-pinned Trivy scan (`--ignore-unfixed`), and Node `22` headless Chromium E2E. Pre-commit checks private keys, JSON/TOML/AST, and Ruff formatting.

---

## 2. Resolved Findings Summary

| ID | Issue | Severity | Resolution |
|---|---|---|---|
| SEC-01 | Vulnerable dependency pins (`mlflow 2.15`, `torch 2.4.1`, `Pillow 10.4`, `starlette`, etc.) | High | Upgraded stack (`mlflow==3.19.0` also clears `CVE-2026-53995`, `CVE-2026-150441`); scoped CPU torch index; removed `pip` from runtime image |
| SEC-02 | Unauthenticated Compose services published on `0.0.0.0` | High (if exposed) | Default `${BIND_ADDR:-127.0.0.1}`, `cap_drop: ALL`, `no-new-privileges:true`, explicit MLflow file-store opt-in |
| SEC-03 | Missing `Host` allowlist & HTTP security headers | Medium | `TrustedHostMiddleware`, CSP, HSTS (HTTPS), `no-store`, `API_DOCS_ENABLED`, `--no-server-header`, generic `500` |
| SEC-04 | Arbitrary URL schemes & unbounded responses in legacy dashboard client | Medium | Validated `http`/`https` only, JSON/size caps, same-origin redirects (legacy UI retired) |
| SEC-05 | Manifest path traversal / symlink escape | Medium | `_resolve_manifest_artifact()` rejects `..`, absolute paths, NUL bytes, and external symlinks |
| SEC-06 | Predictable atomic-write `.tmp` paths | Low | `tempfile.mkstemp()` (`0o600`), `fsync`, and `os.replace()` |
| SEC-07 | Container build/runtime hardening gaps | Medium | Digest-pinned base, non-root UID `1000`, no compiler/`pip`, read-only mounts, healthchecks, PID limits |
| SEC-08 | Incomplete CI & supply-chain checks | Medium | SHA-pinned Actions, `persist-credentials: false`, `make security`, pinned Trivy scan, pre-commit hooks |
| SEC-16 | Training verification hashed manifest paths instead of canonical inputs; optional hashes | Medium | Mandatory canonical filenames and lowercase 64-hex SHA-256 digests (`require_hashes=True`) |
| SEC-17 | Unbounded aggregate `/v1/runs` response memory | Medium | `4 MiB` serialized response budget, whole-batch truncation, bounded-memory filename selection |
| SEC-18 | JSON numeric overflow (`1e999`) & FIFO/symlink-loop DoS | Low | Finite float parsing, regular-file `S_ISREG` / `O_NOFOLLOW` / `O_NONBLOCK` checks, normalized errors |

---

## 3. Open Residual Risks & Required Actions

| Risk | Status | Detail / Action Required |
|---|---|---|
| `Pillow==13.0.0` (`CVE-2026-137940`) | Waived (upstream-unfixed) | `ImageMath` `DIV_I`/`MOD_I` `SIGFPE` on crafted mode-`I` TIFF (`Fix Versions: none`). `PIL`/`ImageMath` is never imported in app or API paths. Explicitly waived in `Makefile` (`--ignore-vuln CVE-2026-137940`) pending upstream fix; remove flag and upgrade once fixed. |
| Compose `mlflow` image digest (`v3.17.2`) | Open (host action) | `docker-compose.yml` pin lags Python `mlflow==3.19.0` because the local Docker daemon was stopped. Bump digest to `v3.19.0+` and pass `make docker-build docker-scan`. |
| Unauthenticated shared exposure (SEC-02/09) | Mitigated (loopback) | Single shared token gates prediction/history only (no multi-user RBAC); artifact routes, dashboard, and MLflow have no auth. Place behind TLS reverse proxy, auth, and distributed rate limiting before setting `BIND_ADDR=0.0.0.0`. |
| MLflow container privileges | Open (operational) | Official MLflow image runs as root with no built-in auth; keep loopback-only. |
| Transitive dependency lockfile (SEC-10) | Open (supply chain) | Direct deps are pinned, but transitive deps lack `--require-hashes` lockfiles. Dependabot was intentionally removed (`557b34b`); review updates manually and re-run `make security`. |
| Debian base-image unfixed advisories (SEC-11) | Open (base image) | Raw Trivy scans report upstream-unfixed OS advisories (`--ignore-unfixed` passes); bump base digest periodically. |
| Trusted local writer & hardlink edge case | Accepted boundary | SHA-256 digests are not signatures; concurrent hostile filesystem mutation and hardlinks outside manifest roots are excluded from the local-research threat model. |
| Optional legacy CleverHans env | Historical note | Old TF/Keras `2.15` isolation carried historical advisories; never expose optional research overlays to network services or untrusted inputs. |
| Centralized audit trail / DAST (SEC-12) | Open (production) | No SIEM/alerting, retention policy, fuzzing, or independent penetration test. |
| Research-domain caveats | Enforced | `Alert ≠ Malware`, `unavailable != clean`, feature-space attacks only (problem-space PE validity unestablished), M1 blocked `< 93%`. |

---

## 4. Verification Entry Points

- `make lint && make js-check && make js-test`
- `make coverage` (includes `test_api_security.py`, `test_artifact_security.py`, `test_security_config.py`, `test_manifest_security.py`, `test_defense_integrity.py`, `test_web_security.py`, `test_sprint14_e2e_fixtures.py`)
- `make security` (`pip-audit -r requirements-dev.txt` + `bandit -q -r src scripts api -ll`)
- `make docker-build docker-scan` (requires running Docker daemon)
- Secrets hygiene: `docs/data/manifests/*.json` SHA-256 digests are integrity hashes, not credentials; `.env` is gitignored and `.env.example` holds placeholders only.

# Contributing

New here? Read [`README.md`](README.md) for the overview, the documentation
index at [`docs/README.md`](docs/README.md), and
[`docs/development.md`](docs/development.md) for setup and checks.
[`docs/project-structure.md`](docs/project-structure.md) says where code,
tests, and docs belong; [`docs/testing.md`](docs/testing.md) covers test
conventions and the optional real-data checks.

## Git workflow and agent authorization
- For implementation tasks, agents have standing permission to create focused
  commits, push, and merge into the intended target branch without repeatedly
  asking. A task-specific restriction overrides this permission.
- Determine the target from the current request and repository context; ask if
  it remains ambiguous. Direct, normal pushes to `main` or a sprint branch are
  permitted when GitHub rules allow them. Do not change or bypass protections.
- Use the simplest permitted integration path: a normal push for a small,
  verified change, or a task branch and normal merge for isolated work.
  Task branches use `sprint<N>/<topic>`, `feat/<topic>`, `fix/<topic>`,
  `docs/<topic>`, or `chore/<topic>`.
- When GitHub rules require a PR, use the template and wait for all required
  checks and approvals. There is no additional blanket one-reviewer requirement.
  Never use admin overrides or merge with known failing checks. If blocked,
  leave the PR open and report why; use auto-merge only when supported.
- Inspect staged, unstaged and untracked changes before starting; never include
  another contributor's staged work or unrelated local commits in your push.
  Review the final diff and run the applicable checks below before publishing.
- Inspect workflows before pushing or merging. This authorization does not
  authorize production deployments, paid operations, dependency changes,
  force-pushes, history rewrites, branch deletion or destructive cleanup.
  Ask separately when those actions are needed; never publish secrets or data.
- Reuse the existing environment and caches. Documentation-only work does not
  require dependency installation, Docker rebuilds or image downloads.
- Finish with the checks run, commit, pushed branch, and merge/PR status.

## Commit style (Conventional Commits)
`feat:`, `fix:`, `refactor:`, `docs:`, `chore:`, `test:`, `ci:` — e.g. `feat: add EMBER loader`.

## Verification checklist (direct pushes and PRs)
- `make check` passes (`make lint` + `make test`); paste output if touching
  demo/models.
- For browser UI changes, `make js-check js-test` passes and the relevant
  HTML/UI pytest files pass; `node tests/e2e/verify_dashboard.mjs` is optional
  locally (Node 22+ and Chromium) and runs in CI.
- `make security` passes when dependencies, HTTP behavior, containers, or CI
  changed.
- No datasets, weights, `.env`, or `mlruns/` committed.
- New docs linked from `docs/README.md`; relative links resolve
  (`tests/test_docs_links.py` also follows links to check index discoverability).
- Module moves preserve the dependency direction in `docs/architecture.md`
  (`tests/test_architecture.py`); update CLI paths, source-provenance hashes,
  runtime assets and references together, not just Python imports.
- Non-obvious choices logged in `docs/DECISIONS.md`.
- Security-impacting changes reviewed against
  [`docs/security/SECURITY_AUDIT.md`](docs/security/SECURITY_AUDIT.md).

## Code style
- Python 3.11–3.12 (CI uses 3.11); `pathlib`, `argparse`, `logging` (no
  `print` in library code).
- `make lint` must pass (`ruff check` + `ruff format --check`); keep functions
  small and typed where it helps.
- `make setup` installs pre-commit hooks (ruff lint + `ruff format`); run
  `make check` before pushing.
- Windows/Linux/macOS compatible paths; CPU-only (no CUDA assumptions).
- Ignore rules must exclude runtime metadata as well as weights while retaining
  templates and committed research evidence (`tests/test_repository_hygiene.py`).

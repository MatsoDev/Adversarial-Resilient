# Decisions log

## Sprint 16 final release (`v1.0.0`) & honest M1/M4 scoping — 2027-01-01

- **Tag the software/documentation handover as `v1.0.0 · Sprint 16`, not as a frozen baseline.** `dashboard/web/release.js` identifies the **UI/repository release** independently of model qualification. Publishing `v1.0.0 · Sprint 16` closes the Semester 2 software/documentation handover while preserving M1 as **`blocked_validation_accuracy`** (**`92.5778%`** historical GPU / **`90.9467%`** local CPU < **`93%`**, official `200,000`-row test split unopened, `FrozenBaseline(..., require_frozen=True)` enforced at HTTP `503`).
- **Keep M4 reported as `below_target` and ship `full_stacked_nodae` as the documented reference stack.** Primary 18-feature scalar policy peaks at `90.625%` vs. `91%`; diagnostic unconstrained `BPDA-PGD-10` reaches `65.23%` (`full_stacked_nodae`, `17.39%` clean FPR, `100.00%` dense detection at `1.56%` FPR). Defensive distillation remains **dropped** (`11.4×` gradient shrinkage → `4.30%` adaptive `PGD-10`) and the 4-epoch DAE remains **disabled** on the default path (`52.17%` clean FPR).
- **Preserve historical Sprint 8 narrative verbatim.** Historical records (`docs/sprint8_demo.md`, `docs/ai_journey.md`) keep their original `v0.8.0 · Sprint 08` context while active guides and `dashboard/web/release.js` advance to `v1.0.0 · Sprint 16`.
- **Separate automated deliverables from pending human/host actions.** Two live dress rehearsals, backup demo video recording, independent Phase 1 reproduction, supervisor sign-off, and Docker-host `mlflow` digest bump (`v3.17.2` → `v3.19.0+`) + `make docker-build docker-scan` remain explicitly marked **pending**.

## Phase 2 policy fingerprints and bundle integrity — 2027-01-01

- **Policy provenance records both digests.** `policy_sha256` is the canonical
  JSON digest matching `FeaturePolicy.digest` and the adversarial manifest;
  `policy_file_sha256` binds the raw policy file bytes. Sprint 9–12 runners now
  emit both via `load_reviewed_policy()`. Historical committed Sprint 9/10 JSON
  used the canonical digest and Sprint 11/12 JSON used the file digest under
  `policy_sha256`; those measured reports are preserved unchanged and documented
  in the [Phase 2 protocol](phase2_evaluation_protocol.md#policy-fingerprint-provenance).
- **Shared defense bundle verification.** `src/defenses/integrity.py` owns
  artifact manifest entries and fail-closed containment/size/SHA-256 checks so
  every Sprint 9–11 bundle loader applies the same contract.
- **Fail-closed pipeline cardinality.** Invalid input batches return one
  `Unavailable` sample per input row rather than collapsing to a single row.

## Arabic technical terminology — 2026-11-19

- **Scientific terms stay English, without inline glosses.** Use the English
  term alone for `white-box`, `black-box`, `transfer`, `surrogate`, `cohort`,
  `norm`, `perturbation`, `frozen benchmark`, `freeze gate`, `frozen baseline`,
  `frozen model`, `feature space`, `adversarial example`, `adversarial attack`
  and `ASR`. Arabic carries grammar and plain-language explanation around them.
- **Supersedes the first-use gloss.** The first decision kept the English term
  and added a short Arabic gloss in parentheses. Review found that the doubled
  form broke sentence flow, and that literal coinages such as “فضاء الخصائص”
  were not understood. Remove the gloss instead of repeating it; the
  terminology still awaits native Arabic review.
- **Presentation-only change.** Routes, API contracts, authentication, frozen
  gates, data, measurements and experiment scope are unchanged.

## Light academic presentation — 2026-11-19

- **Projector-oriented default:** replace the dark-only palette with a light,
  tokenized report style and larger text; preserve the existing stack and
  avoid adding a theme toggle, remote fonts, dependencies or product features.
- **Evidence and accessibility:** label the current reference's pending and
  exploratory status separately from data-driven per-experiment qualification.
  Give charts non-color patterns and table alternatives; identify the historical
  MNIST error-rate definition rather than changing its stored measurements.
- **Editorial scope:** revise interface prose in both languages, keep technical
  artifacts unchanged, and flag the Arabic glossary and actual projector
  readability for human review. See [verification limits](light_dashboard_review.md).

## Academic presentation follow-up — 2026-11-18

- **Formal Arabic, one shared visual identity.** Keep the plain frontend and
  existing dark-only behavior. Use restrained ink/slate/teal tokens and local
  Arabic/Latin system fonts rather than CDN fonts or a new dependency pipeline.
- **Translate UI, preserve evidence.** English is the source for journey markup;
  `locale.js` supplies Modern Standard Arabic, direction and numeric isolation.
  Raw JSON/identifiers/documents remain unchanged. Localize status `<pre>` blocks
  explicitly, and fix option values before translating labels so API identifiers
  cannot become translated text.
- **Presentation readiness is not research acceptance.** Prominent maturity
  labels retain M1, transfer, realism and defense limitations. See the
  [review and verification limits](dashboard_presentation.md).

## Sprint 6 — 2026-11-18

- **No laptop training/downloads.** Owner assigned training and all downloads
  to a colleague due to hardware/bandwidth limits. Deliver synthetic-tested
  transfer infrastructure and honest pending evidence; do not extend Sprint 5
  candidate authorization implicitly.
- **Craft on source, evaluate fixed inputs on target.** Reuse existing adapters
  and scalar projection. Require distinct weights, identical preprocessing and
  verified shared partitions; reject unsupported comparisons instead of silently
  transferring incompatible standardized coordinates. Keep a separate matched
  target white-box run and preserve old report playback.
- **Realism has four independent layers.** Numeric feasibility proves neither
  coupled consistency, executable realizability nor preserved behavior. Mappings
  are proposed/version-pinned, not Security approval. No lab, IDS activation,
  optional query attack, upload/persistence or defense expansion.
- Protocol, denominator contracts and acceptance blockers: [Sprint 6](sprint6.md).

## Autonomous Git workflow — 2026-11-18

- **Owner-authorized fast integration.** Agents may commit, push and merge
  verified task work without repeated permission requests, including normal
  direct target-branch pushes when GitHub rules permit. Remove the blanket
  one-reviewer/PR requirement, not platform protections or required approvals.
  Task-specific restrictions, pre-publication verification, unrelated-work
  isolation and separate production-deployment authorization remain binding.
  Documentation changes reuse the existing environment without Docker rebuilds
  or dependency downloads. The maintained policy is in
  [CONTRIBUTING.md](../CONTRIBUTING.md#git-workflow-and-agent-authorization).

## CI efficiency — 2026-11-18

- **Check PRs and integration pushes, not feature pushes twice.** The audited
  push and PR runs for `d0f7d49` both completed because their refs differ;
  ref-based concurrency cannot deduplicate them. Restrict push events to `main`
  and retain all PR checks and per-ref cancellation. Feature branches now need
  an open PR for hosted checks; local Make targets remain unchanged.
- **Reuse Docker layers without publishing images.** The sampled hosted builds
  spent 99–117 seconds building the image with no persistent layer cache.
  Owner-approved, SHA-pinned official Docker setup/build actions now use the
  GitHub Actions BuildKit cache. Explicit path context preserves `.dockerignore`;
  `load: true` preserves the local image used by Trivy and `push: false`
  retains build-only CI. No registry credentials or additional repository
  permissions are needed. Hosted cache performance must be measured in CI.

## Sprint 5 — 2026-11-14

- **Publish a team-facing plan copy.** The owner explicitly requested the new
  plan in a repository folder before merging the journey update. Commit the
  self-contained HTML snapshot under [plans/](plans/README.md), keep the
  canonical Markdown plan linked, and retain the ignored local Plan folder.


- **Owner-approved measured journey, same research scope.** Make a simple bilingual
  case walkthrough (English default, optional Egyptian Arabic) the HTML landing page, preserve technical pages, and retain
  the official logo with CSS dark-mode treatment within a dark navy/cyan theme. Individual
  cases must come from an actual rerun, never synthesized from aggregate scores.
  Deliberate case selection is labelled; failed attempts and preexisting errors
  remain distinguishable. Share one UI version (v0.5.2, Sprint 05), independent
  of model identity. Extend the journey in existing Sprints 6–16; defenses are
  planned until measured. See [journey guide](ai_journey.md) and the updated
  [project plan](project_plan.md). M1/SS gates remain unchanged.


- **Delegated exploratory fallback does not freeze a weak candidate.** After
  full-data searches missed 93%, the owner delegated the fallback choice.
  Retain the freeze/prediction gate, but allow explicit offline development
  experiments on hash-verified operating-validation rows. Reject official-test
  requests in candidate mode and preserve model/version/stage labels in reports
  and UI. This is exploratory evidence, not completed M1/frozen acceptance.

- **Optional CUDA training follows explicit owner authorization.** Reuse an
  existing trusted CUDA torch package in a fresh operator process, with no
  installation or replacement of the pinned CPU environment. Record actual
  runtime versions. Calibration, final test, application serving and CI retain
  CPU support; CUDA is never required. Introduce a predeclared regularized
  search after selection-loss overfitting, while official test remains unopened.

- **Owner approval and technical feasibility are separate labels.** Following
  explicit owner approval, the initial measured probe may use the committed
  size-only policy (nondecreasing, integral, maximum 64 KiB increase). It is
  labelled owner-authorized feature-space research, with SS validation pending;
  it cannot be presented as a realizable PE append or a comprehensive attack.
- **Honor the recorded CPU budget.** Apply the tuning thread setting after
  seeding, which otherwise resets torch to one thread. Preload torch before
  dataframe imports in the tuning CLI to avoid the observed Windows DLL error.

- **Preserve M1 and Security gates.** Implement/test the attack pipeline using
  synthetic fixtures while real measurements await a qualifying frozen bundle
  and a reviewed policy. No Sprint 3 model substitution or seeded UI scores.
- **Attack units are standardized model coordinates.** Apply raw bounds and
  integer policies through inverse preprocessing; retain exact cohort/model/data
  hashes. ASR conditions on originally correct rows across both classes.
- **Constrained PGD projects each step; CW projects after optimization.** Label
  this difference explicitly. Keep CW optimization parameters separate from
  Linf epsilon curves; do not claim optimal feasible CW or valid executables.
- **Use an optional torch-only CleverHans overlay.** Reuse the pinned CPU
  environment without TensorFlow or replacement torch wheels. Missing checks
  stay not run. The API reads bounded reports and never imports that overlay.
- **Keep local reports outside Git.** The read-only HTML explorer selects one
  exact experiment snapshot and norm; measured acceptance is still pending.
  Protocol and limitations: [Sprint 5 guide](sprint5.md).

## Repository maintenance — 2026-11-11

- **Keep the top-level boundaries and stable paths.** The audit found no static
  layer violations or nonempty byte-identical tracked files. Wholesale moves,
  removal of the tested legacy Streamlit UI, and removal of planned research
  boundaries would add risk without improving ownership. See the
  [audit evidence](repository_audit.md) and [placement reference](project-structure.md).
- **Shared experiment sampling has a neutral owner.** Extract row selection and
  provenance hashing into `src/models/sampling.py`, so Sprint 4 no longer imports
  private Sprint 3 training helpers or materializes a dummy feature array.
  Preserve stratification, sorted indices, seeds, float32 selected rows and the
  little-endian int64 hash format. Update tuning's source-provenance file list.
- **Reuse mandatory digest validation.** Sprint 3 now opts into the existing
  manifest verifier's `require_hashes=True`, like tuning/frozen loading, instead
  of maintaining a duplicate digest-format check. Keep input filename checks
  and all freeze/test gates unchanged.
- **Enforce the map using existing pytest.** Add static layer-boundary checks,
  index reachability and isolated Git-ignore checks. Correct the link checker's
  tilde/variable-length fence handling and empty targets. No new tooling or
  documentation framework is needed; anchors/external/reference-style links
  are still outside the lightweight checker's scope.
- **Remove only demonstrated clutter.** The parent `data/.gitkeep` is redundant
  with four tracked child placeholders. Unused MNIST mean/std constants conflict
  with the demo's intentional `ToTensor()`-only normalization. Compose's HTML
  service does not read the removed legacy `API_URL` entry. Ignore all local model
  metadata and `.env.*` variants, retaining `.env.example` and reference evidence.
- **Do not resurrect intentionally removed automation.** Dependabot configuration
  was removed in `557b34b`; correct current docs and annotate historical claims
  rather than silently restoring it. Dependency updates require maintainer review.

## Sprint 4 — baseline protocol and local prediction (2026-11-11)

- Treat the plan's 93% checkpoint as a real gate, not a reason to invent a
  successful freeze. Full training/validation coverage and test accuracy >=93%
  are required for `baseline_v1`; 95–97% stays a target. Subset candidates are
  retained as evidence but cannot be served as frozen models.
- Split time-held-out validation 50/25/25 for model selection, temperature
  calibration and operating-point evaluation; never tune on the official test.
  Minimize selection NLL, transfer the validation-selected 95%-TPR threshold to
  test and report actual test recall/FPR. A revealed test failure requires team
  review rather than repeated test-driven tuning.
- Investigate extreme Sprint 3 BCE using signed-log1p followed by train-only
  scaling, consistently frozen for inference. This is numerical preprocessing,
  not a claimed adversarial defense; no clipping or sanitization was added.
- Keep the approved prediction feature local and fail-closed: trusted local
  hash-verified weights-only neural bundles, a random bearer token, bounded
  JSON feature rows and per-peer query budgets. No uploads, persistence,
  multi-user identity service or attack endpoints. Details: [sprint4.md](sprint4.md).

## Sprint 3 — Dashboard and baseline validation (2026-11-06)

- The team approved dashboard development from Sprint 3 onward. Reuse
  Streamlit and FastAPI over HTTP; show measured validation results, provenance
  and clear empty/error states. Application history/audit storage remains
  later-sprint work. EMBER is a dataset, not a database service; earlier Sprint
  3 documentation incorrectly made database integration a prerequisite.
- The initial comparison uses 10,000 selected training rows and all 90,000
  validation rows, seed 42. All four models share selected-row/manifest hashes.
  Test predictions and baseline freezing remain Sprint 4 work.
- Memory-map large arrays before sampling, and fit scaling on selected train
  rows only. Reject corrupted inputs and invalid/incompatible comparison
  batches before showing results.
- The local torch installation was upgraded from 2.4.1+cpu to the existing
  repository pin 2.14.1+cpu before the user clarified that no download was
  needed. No dependency pins changed. This Windows/Python 3.12 environment
  needs early torch initialization during test collection to avoid native DLL
  initialization failure; `tests/conftest.py` does that on Windows only.

Entries record choices that are not obvious from the code, grouped by sprint
and date. Sprint reports and manifests remain the evidence for what was run;
this log explains why.

- **Python 3.11 canonical (CI), 3.10–3.12 tolerated.** Spec asked 3.10/3.11; this
  machine has 3.12.1, so pins were chosen to work on 3.11 (CI) and verified on
  3.12. See sprint1_report for actual `python --version`.
- **CPU torch via PyPI (+ `--extra-index-url .../cpu`).** Keeps `pip install`
  simple on Windows/Linux/macOS laptops; avoids CUDA wheels.
- **numpy==1.26.4 (not 2.x).** ART 1.18.x + torchvision + mlflow break on numpy 2
  on Windows in our tests; pin <2 until upstream supports it.
- **ART==1.18.1, torch==2.4.1, torchvision==0.19.1.** Mutually compatible,
  support py3.11/3.12, include FastGradientMethod/ProjectedGradientDescent/CarliniL2Method.
- **CleverHans isolated (`requirements-cleverhans.txt`).** cleverhans 4.0.0
  (2020) needs TF 2.15 + old scipy and conflicts with the ART stack; the demo
  imports it lazily behind `--cleverhans` and skips gracefully if missing.
- **MNIST `ToTensor()` only (0..1), no mean/std norm.** So ART `clip_values=(0,1)`
  and eps 0.05–0.3 are interpretable; normalization would shift clip bounds.
- **SmallCNN for demo, BaselineMLP as skeleton.** CNN hits >95% in 3 epochs on CPU;
  MLP kept for EMBER tabular intuition (Sprint 2).
- **`make` shim for Windows.** No `make` on this machine; Makefile targets also
  work via `python -m ...` (documented in README + report).
- **Docker not run here.** No Docker daemon; files written + `docker compose config`
  equivalent YAML check via Python; marked Not Verified in report.
- **setuptools==75.8.0.** mlflow 2.15.1 needs `pkg_resources`, removed in
  setuptools>=81. Fresh install pulled 84.0.0 and mlflow import failed;
  downgrade fixed it; pinned to keep `make setup` reproducible.
- **set_seed() thread handling.** `torch.set_num_interop_threads(1)` raises
  RuntimeError on second call per process; wrapped in try/except so tests and
  repeated demo runs don't crash.
- **`--fast` = 5000 train / 1000 FGSM-PGD / 20 CW / 2 epochs.** Full CW-200 +
  6-eps PGD grid exceeds 10 min on CPU (observed timeout); fast keeps
  `make demo` feasible while full 60k×3 epochs (clean 0.988) is logged separately.
- **Smoke test overwrites demo artifacts.** `--synthetic` writes to the same
  `docs/results` + `docs/figures`; Sprint 2 should redirect synthetic to temp.
  Restored real outputs by re-running `--fast` after tests.

## Post-merge maintenance (2026-10-15, Linux, Python 3.11.16)

Branch `chore/repository-structure-cleanup` (main is protected; nothing pushed
to it directly). Scope: repository navigation/documentation, hygiene fixes,
and one Makefile fix (`clean`); no changes to application code or CI behavior.

- **Documentation system added.** `docs/README.md` is now the documentation
  index; `docs/architecture.md` documents components/dependency rules/data
  flows; `docs/project-structure.md` is the "where does this belong" reference;
  `AGENTS.md` is the short navigation map for AI coding agents. The root README
  links to them. Rationale: future contributors and agents previously had to
  reverse-engineer the structure; there was no index and no agent instructions.
- **Dead `[tool.black]` config removed from `pyproject.toml`.** Black is not in
  any requirements file nor in pre-commit; `ruff format` (pre-commit hook) is
  the configured formatter. The section was misleading configuration only.
- **`scripts/art_quickstart.py` formatted with `ruff format`.** It was the only
  file that failed `ruff format --check` — the pre-commit `ruff-format` hook
  would have reformatted it on the next local commit. Purely line-wrapping
  changes; logic untouched.
- **Project plan converted to Markdown (`docs/project_plan.md`); HTML removed.**
  The HTML export rendered as raw source on GitHub and mixed the content with
  embedded CSS; every other doc is Markdown. Conversion used pandoc and was
  verified token-by-token against the original (the only added tokens are the
  header note pointing at the tracker and the ordinals pandoc emits for `<ol>`
  lists). The original export remains in git history (commit `c8a9d0a` added
  `docs/project_plan.html`) if the exact file is ever needed.
- **`docs/PR_sprint1.md` labeled as a historical snapshot.** Kept for the
  sprint record (the merged PR body also exists on GitHub); a header note
  now points readers to `sprint1_report.md` as the living report.
- **Living tracker added (`docs/progress.md`).** Division of labor: the plan
  holds scope and schedule (rare, deliberate edits), `progress.md` holds
  sprint/milestone status and the current checklist (updated constantly), and
  `sprintN_report.md` files remain the evidence of record. This keeps one
  authoritative place per question (what / now / what happened) instead of
  re-editing the plan or the README on every status change.
- **`make clean` keeps committed demo artifacts.** It used to delete
  `docs/results/art_quickstart_results.json` and `docs/figures/art_*` along
  with the caches, leaving a dirty working tree for no benefit — those files
  are committed reference outputs that `make demo` regenerates anyway. Clean
  removes only caches and `mlruns/` now.
- **Generated JSON ends with a newline.** `scripts/art_quickstart.py` now
  writes a trailing newline after `json.dump`, so `make demo` output matches
  the pre-commit `end-of-file-fixer` instead of leaving a one-byte diff in
  the committed artifact (found by running `pre-commit run --all-files`).

## Pre-merge audit (2026-10-15, Linux, Python 3.11.16)

- **Demo/test outputs are caller-supplied.** `run_demo(args, output_dir=...)`
  now writes results/figures/mlruns under `output_dir`; the smoke test uses
  pytest `tmp_path`. Fixes the Sprint 1 known issue where `pytest` overwrote
  the committed `docs/results` + `docs/figures` artifacts (reproduced before
  the fix, clean `git status` after).
- **Dashboard copied into the Docker image + `.dockerignore` added.** Compose
  mounts `./dashboard` at runtime, but the image is now self-contained; the
  ignore file keeps local builds small (`.venv`, data, docs, mlruns excluded
  from the context). No behavior change for CI.
- **API smoke test added.** `tests/test_api_health.py` covers `/health`
  (function + route registration) without adding `httpx`/TestClient deps.
- **Sprint 1 literature notes drafted.** `docs/literature/anderson_2018_ember.md`
  and `docs/literature/sharafaldin_2018_cicids2017.md` (templates were the only
  literature artifacts committed before). Numbers verified against the papers;
  marked draft for SS-A/SS-B review. Also corrected the Grosse et al. title in
  `reading_list.md` and added the CICIDS2017 data-quality critique (Engelen et
  al., 2021).

## Sprint 2 — Data pipeline (2026-10-25)

- **Datasets are read in place; nothing is downloaded or copied.** Resolution
  order is CLI `--source` > `EMBER_DATA_DIR` / `CICIDS_DATA_DIR` > repo-local
  `data/raw/<dataset>` > `~/Documents/<dataset>`. `src/config.py` owns the
  helpers; library code never hard-codes a personal path. The local copies are
  EMBER2018 feature v2 (not EMBER2024) and the eight original UNB/CIC CSV files
  (no Kaggle "cleaned" variant).
- **Manifest-based versioning instead of DVC/Git LFS.** Neither tool is
  installed and no remote is configured. Each run writes a JSON manifest with
  source names/sizes/SHA-256, row/label/split counts, feature dimensions, the
  preprocessing configuration and seed, output artifact hashes, UTC timestamp,
  and code revision. Compact full-run manifests are committed under
  `docs/data/manifests/`; arrays stay in gitignored `data/processed/`. DVC can
  later wrap the same directories without changing the loader API.
- **EMBER vectoriser is a clean-room implementation.** The published
  `elastic/ember` extraction code is AGPL-3.0, incompatible with this MIT
  repository. `src/data/ember.py` was written from the published 2381-dim
  specification. It uses `sklearn.feature_extraction.FeatureHasher` with the
  official `n_features`/`input_type` and default signed hashing. The raw EMBER
  data files themselves are MIT-licensed.
- **EMBER validation is time-based.** The official 200k test set is preserved
  untouched and never used for fitting/tuning. Labeled train records are sorted
  by `appeared` (then `sha256`) and the latest ~15% becomes validation. If that
  global split leaves a class missing/too small, the code falls back to the
  latest ~15% within each class and records `strategy = per_class_time`. Rows
  sharing a `sha256` are kept in the same split; train/val copies that duplicate
  official test hashes are removed and counted. On the local EMBER2018 copy
  there are zero duplicate sha256 values across all 1,000,000 records.
- **CICIDS cleaning choices.** UTF-8 with `errors="replace"` was selected after
  a probe (all eight files decode as UTF-8; latin-1 is the fallback). Column
  names are stripped (`65/79` headers had leading spaces), the
  `Fwd Header Length.1` column is verified identical to `Fwd Header Length`
  (2,830,743 rows checked, 0 mismatches) and dropped, web-attack U+FFFD labels
  are canonicalised, and `+/-inf` becomes NaN before rows with any NaN are
  dropped. Invalid rows are 2,867 (0.1013%), below the 1% safety threshold.
- **CICIDS duplicate detection is at stored float32 precision.** Exact
  duplicate rows are removed globally before splitting so no identical row can
  appear in two splits. Casting to the saved `float32` representation collapses
  rows that differ only beyond float32 precision; those rows are
  indistinguishable to a model, so they are treated as duplicates. The full run
  removed 330,614 such rows (203,796 within a file, 126,818 across files).
  An independent raw `float64` scan found 307,775 duplicate rows; the briefing's
  approximate ~254,479 was not reproducible with the local original CSVs, so the
  measured counts are reported instead. 5,228 identical feature rows had
  conflicting labels at float32 (5,052 at float64); the first occurrence is kept
  and the conflict count is recorded.
- **CICIDS split and scaling.** 70/15/15 stratified on the binary target with
  seed 42. Multiclass labels and a sorted mapping are preserved, but splits are
  not forced to include rare classes (Heartbleed is absent from validation in
  the full run). No resampling or class weighting is applied; Sprint 3 owns
  modelling decisions. The scaler is fitted on train only; zero-variance
  columns use `scale = 1`.
- **Subset manifests never masquerade as full runs.** `--max-samples` marks the
  manifest `subset: true`; for EMBER the sample is drawn before vectorisation
  (per source partition, stratified by label), while CICIDS samples cleaned,
  deduplicated rows. Full manifests are published to `docs/data/manifests/` only
  when the output directory is the default processed directory.
- **One-process CICIDS cleaning, multi-process EMBER vectorisation.** CICIDS
  dedup is global, so `--jobs` applies only to EMBER. EMBER metadata is scanned
  in parallel, final arrays are preallocated as `.npy` memmaps and atomically
  renamed after all workers finish, keeping peak memory bounded.
- **Ruff `UP017` suppressed for `datetime.timezone.utc`.** The project supports
  Python 3.10, where the `datetime.UTC` alias does not exist; `# noqa: UP017`
  keeps the 3.10–3.12 compatibility promised in the README/AGENTS.

## Repository maintenance (2026-10-26)

- **The README is an entry point, not the manual.** Setup/verification/demo/
  services moved to `docs/development.md`, and the data pipeline moved to
  `docs/data/README.md`. This keeps the root README short while preserving one
  authoritative place for operational detail.
- **Make targets are the command source of truth.** CI now calls `make lint`
  and `make test`; `make lint` includes `ruff format --check` so formatting is
  enforced remotely as well as by pre-commit. `make` resolves the repo venv
  automatically and falls back to the system Python.
- **Local dashboard defaults to `http://localhost:8000`.** Compose still sets
  `API_URL=http://api:8000` for the container network, so local development no
  longer requires an environment variable that only worked inside Docker.
- **`data/external/` is tracked with a `.gitkeep`.** `src/config.py` creates and
  documents the directory, so the ignore rule now excludes its contents instead
  of the directory itself. Unused `.env` template entries (`PYTHONPATH`,
  `SEED`, `MLFLOW_TRACKING_URI`) were removed because compose does not read
  them.

## Security audit (2026-10-26)

Scope: repository-wide application security review, dependency audit, container
and CI hardening, regression tests, and a written report at
[`security/SECURITY_AUDIT.md`](security/SECURITY_AUDIT.md).

- **Python 3.10 support dropped.** Python 3.10's upstream support ends in
  October 2026, and Pillow 13 (the first release without the known 2026 image-parser
  advisories) requires Python ≥3.11. The supported range is now 3.11–3.12;
  CI and Docker were already on 3.11.
- **Vulnerable pins upgraded together.** The old stack (`mlflow==2.15.1`,
  `Pillow==10.4.0`, `starlette==0.38.6`, `streamlit==1.39.0`, `torch==2.4.1`,
  `setuptools==75.8.0`) had known advisories, including a critical
  `torch.load` issue and remotely triggerable MLflow paths. The current pins
  were verified with `pip-audit` (no known vulnerabilities), OSV for the CPU
  torch/torchvision wheels, the full test suite, and a Docker build.
- **Torch index scoped to `requirements-torch.txt`.** `requirements.txt` no
  longer carries `--extra-index-url`; CPU torch/torchvision use exact `+cpu`
  versions from the PyTorch index. This removes the dependency-confusion
  surface for normal PyPI packages while keeping CPU-only wheels.
- **MLflow file store is an explicit opt-in.** MLflow 3.17 requires
  `MLFLOW_ALLOW_FILE_STORE=true` for `./mlruns`; the demo sets it in-process and
  Compose sets it for the MLflow service. The server is published on loopback by
  default and still has no built-in authentication.
- **HTTP hardening is centralized in the API factory.** `TrustedHostMiddleware`
  validates Host headers, and middleware adds CSP/HSTS (HTTPS only)/no-store and
  related headers. `API_DOCS_ENABLED` can hide generated docs. There is still no
  auth because no sensitive endpoint exists; future endpoints must add it.
- **Dashboard URLs are untrusted configuration.** `dashboard/client.py` accepts
  only absolute http/https URLs without credentials/query/fragment/backslashes,
  requires a JSON content type and object, and caps the health response. This
  closes the `file:`/arbitrary-scheme `urlopen` path flagged by Bandit.
- **Manifest paths are contained.** `verify_manifest_artifacts()` rejects
  absolute paths, `..` escapes, NUL bytes, malformed records, and symlinks that
  resolve outside the manifest root. Atomic writers now use `mkstemp`-created
  sibling files (0600, unpredictable) instead of fixed `.tmp` names.
- **Compose is loopback-first and least-privilege.** `BIND_ADDR` defaults to
  `127.0.0.1`; API/dashboard drop all capabilities, set `no-new-privileges`,
  limit PIDs, mount the dashboard source read-only, and define healthchecks.
  The dashboard/MLflow lack authentication, so exposing them requires a TLS
  reverse proxy with auth.
- **Supply chain checks are automated.** CI pins actions by commit SHA, removes
  persisted checkout credentials, adds a `security` job (`pip-audit` + Bandit),
  and Dependabot tracks pip, GitHub Actions, and Docker updates. Pre-commit adds
  private-key/JSON/TOML/AST checks.
- **Residual risks are explicit.** No TLS/authentication is implemented for the
  Compose stack; MLflow's official image now runs pinned by digest but still as
  root and without built-in auth; the full stack was health-checked on loopback
  but browser/MLflow artifact workflows and load were not exercised; and
  real-data tests remain opt-in. See the security report for the current status
  and verification evidence.

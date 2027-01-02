"""Bounded, allowlisted readers for research artifacts; never loads models/data arrays."""

from __future__ import annotations

import base64
import hashlib
import heapq
import json
import math
import os
import re
import stat
import threading
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from src.config import DOCS_DIR
from src.evaluation.attack_results import validate_attack_report
from src.evaluation.defense_results import validate_defense_report

DATASETS = ("ember2018", "cicids2017")
REPORTS = {
    "ember2018": "data_cards/ember2018.md",
    "cicids2017": "data_cards/cicids2017.md",
    "adversarial-ember": "data_cards/adversarial_ember_v1.md",
    "eda": "data/eda_report.md",
    "threat-model": "threat_model_v1.0.md",
    "feasibility": "feature_feasibility.md",
    "phase1": "sprint8_phase1_report.md",
    "phase2-protocol": "phase2_evaluation_protocol.md",
    "phase2-cicids": "phase2_cicids_report.md",
    "colab-workflow": "colab_workflow.md",
    "sprint13": "sprint13_report.md",
    "final-threat-analysis": "security/final_threat_analysis.md",
    "ember-literature": "literature/anderson_2018_ember.md",
    "cicids-literature": "literature/sharafaldin_2018_cicids2017.md",
}
FIGURES = (
    "art_accuracy_vs_eps",
    "data_cicids_class_counts",
    "data_cicids_per_file",
    "data_cicids_hist_flow_duration",
    "data_cicids_hist_flow_bytes",
    "data_cicids_hist_flow_packets",
    "phase1_ember_models",
    "phase1_ember_attacks_n1000",
    "phase2_cicids_splits_baselines",
    "phase2_cicids_at_robustness",
    "phase2_cicids_transfer_heatmap",
    "phase2_cicids_distillation",
    "phase2_cicids_detector_auc",
    "phase2_cicids_ablation_labels",
    "phase2_cicids_ablation_fpr",
    "phase2_cicids_replay_vs_adaptive",
)
PHASE2_CICIDS_ENV = "results/phase2_cicids_gpu/phase2_colab_env_smoke.json"
PHASE2_CICIDS_FILES: dict[tuple[str, str], str] = {
    ("stratified", "baselines"): (
        "results/phase2_cicids_gpu/cicids_stratified/cicids_baselines_stratified.json"
    ),
    ("stratified", "at"): "results/phase2_cicids_gpu/cicids_stratified/cicids_at.json",
    ("stratified", "ensemble_distill"): (
        "results/phase2_cicids_gpu/cicids_stratified/cicids_ensemble_distill.json"
    ),
    ("stratified", "sanitizer_detector"): (
        "results/phase2_cicids_gpu/cicids_stratified/cicids_sanitizer_detector.json"
    ),
    ("stratified", "ablation_and_latency"): (
        "results/phase2_cicids_gpu/cicids_stratified/cicids_ablation_and_latency.json"
    ),
    ("chronological_per_file", "baselines"): (
        "results/phase2_cicids_gpu/cicids_chronological_per_file/"
        "cicids_baselines_chronological_per_file.json"
    ),
    ("chronological_per_file", "at"): (
        "results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_at.json"
    ),
    ("chronological_per_file", "ensemble_distill"): (
        "results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_ensemble_distill.json"
    ),
    ("chronological_per_file", "sanitizer_detector"): (
        "results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_sanitizer_detector.json"
    ),
    ("chronological_per_file", "ablation_and_latency"): (
        "results/phase2_cicids_gpu/cicids_chronological_per_file/cicids_ablation_and_latency.json"
    ),
    ("day_holdout", "baselines"): (
        "results/phase2_cicids_gpu/cicids_day_holdout/cicids_baselines_day_holdout.json"
    ),
    ("pilot256", "baselines"): (
        "results/phase2_cicids_gpu/cicids_pilot256/cicids_baselines_pilot256.json"
    ),
    ("pilot256", "at"): "results/phase2_cicids_gpu/cicids_pilot256/cicids_at.json",
    ("pilot256", "ensemble_distill"): (
        "results/phase2_cicids_gpu/cicids_pilot256/cicids_ensemble_distill.json"
    ),
    ("pilot256", "sanitizer_detector"): (
        "results/phase2_cicids_gpu/cicids_pilot256/cicids_sanitizer_detector.json"
    ),
    ("pilot256", "ablation_and_latency"): (
        "results/phase2_cicids_gpu/cicids_pilot256/cicids_ablation_and_latency.json"
    ),
}
LIMIT = 2 * 1024 * 1024
RUN_RESPONSE_LIMIT = 4 * 1024 * 1024
MAX_BATCHES = 100
CACHE_TTL_SECONDS = 5.0


class Metrics(BaseModel):
    model_config = ConfigDict(extra="allow")
    accuracy: FiniteFloat = Field(ge=0, le=1)
    precision: FiniteFloat = Field(ge=0, le=1)
    recall: FiniteFloat = Field(ge=0, le=1)
    f1: FiniteFloat = Field(ge=0, le=1)
    roc_auc: FiniteFloat | None = Field(ge=0, le=1)
    false_positive_rate: FiniteFloat | None = Field(ge=0, le=1)
    confusion_matrix: list[list[int]] = Field(min_length=2, max_length=2)


class RunSummary(BaseModel):
    model_config = ConfigDict(extra="allow")
    run_id: str
    batch_id: str
    dataset: Literal["ember2018", "cicids2017"]
    model: Literal["logistic_regression", "random_forest", "linear_svm", "mlp"]
    model_version: str
    manifest_sha256: str
    train_indices_sha256: str
    val_indices_sha256: str
    evaluation_split: Literal["val"]
    test_evaluated: Literal[False]
    subset: bool
    train_rows: int = Field(gt=0)
    val_rows: int = Field(gt=0)
    config: dict
    generated_at: str
    metrics: Metrics
    history: list[dict]
    convergence_warnings: list[str]


class ArtifactUnavailable(ValueError):
    """A known artifact is missing, malformed, too large or outside its trusted root."""


class ArtifactStore:
    def __init__(self, root: Path = DOCS_DIR):
        self.root = root.resolve()
        self._cache_lock = threading.Lock()
        self._cache: dict[str, tuple[float, tuple, dict]] = {}

    def _dir_signature(self, directory: Path, references: Path | tuple[Path, ...]) -> tuple:
        entries: list[tuple[str, int, int]] = []
        if directory.resolve().is_relative_to(self.root):
            for path in sorted(directory.glob("*.json"), key=lambda p: p.name):
                try:
                    info = path.stat()
                    entries.append((path.name, info.st_mtime_ns, info.st_size))
                except OSError:
                    entries.append((path.name, -1, -1))
        ref_paths = (references,) if isinstance(references, Path) else references
        ref_sigs: list[tuple[str, int, int] | None] = []
        for reference in ref_paths:
            if reference.is_file():
                try:
                    info = reference.stat()
                    ref_sigs.append((reference.name, info.st_mtime_ns, info.st_size))
                except OSError:
                    ref_sigs.append((reference.name, -1, -1))
            else:
                ref_sigs.append(None)
        return (tuple(entries), tuple(ref_sigs))

    def _cached_list(
        self,
        key: str,
        list_key: str,
        directory: Path,
        references: Path | tuple[Path, ...],
        loader,
    ) -> dict:
        signature = self._dir_signature(directory, references)
        now = time.monotonic()
        with self._cache_lock:
            cached = self._cache.get(key)
            if cached is not None:
                expires_at, cached_sig, payload = cached
                if now < expires_at and cached_sig == signature:
                    return {**payload, list_key: list(payload[list_key])}
        payload = loader()
        with self._cache_lock:
            self._cache[key] = (time.monotonic() + CACHE_TTL_SECONDS, signature, payload)
        return {**payload, list_key: list(payload[list_key])}

    def attacks(self):
        """Bounded local report listing; missing results are pending, not zero scores."""
        directory = self.root / "results" / "attacks"
        reference = self.root / "results" / "attack_reference.json"
        transfer_reference = self.root / "results" / "transfer_reference.json"

        def _load():
            reports, unavailable, total, truncated = [], 0, 0, False
            paths = (
                heapq.nlargest(MAX_BATCHES + 1, directory.glob("*.json"), key=lambda p: p.name)
                if directory.resolve().is_relative_to(self.root)
                else []
            )
            files = ["results/attacks/" + p.name for p in paths[:MAX_BATCHES]]
            # Prepend committed references in deterministic order so attack_reference stays
            # first and transfer_reference is included ahead of any directory truncation.
            for ref_path, relative_ref in (
                (transfer_reference, "results/transfer_reference.json"),
                (reference, "results/attack_reference.json"),
            ):
                if ref_path.is_file():
                    files.insert(0, relative_ref)
            seen = set()
            for relative in files:
                try:
                    report = validate_attack_report(self.json(relative))
                    identity = (report["compatibility_id"], report["generated_at"])
                    if identity in seen:
                        continue
                    size = len(json.dumps(report).encode())
                    if total + size > RUN_RESPONSE_LIMIT - 512:
                        truncated = True
                        break
                    reports.append(report)
                    seen.add(identity)
                    total += size
                except (
                    ArtifactUnavailable,
                    ValueError,
                    KeyError,
                    TypeError,
                    OverflowError,
                    RecursionError,
                ):
                    unavailable += 1
            return {
                "schema_version": 1,
                "experiments": reports,
                "status": "completed" if reports else "pending",
                "pending_reason": "Requires frozen M1 baseline and explicit feature-space policy; technical review status is reported separately",
                "unavailable_reports": unavailable,
                "truncated": len(paths) > MAX_BATCHES or truncated,
            }

        return self._cached_list(
            "attacks", "experiments", directory, (reference, transfer_reference), _load
        )

    def defenses(self) -> dict:
        """Bounded local listing of validated Phase 2 defense reports (Sprints 9-12)."""
        directory = self.root / "results"

        def _dir_sig() -> tuple:
            entries: list[tuple[str, int, int]] = []
            if directory.resolve().is_relative_to(self.root):
                for path in sorted(directory.glob("defense_sprint*.json"), key=lambda p: p.name):
                    try:
                        info = path.stat()
                        entries.append((path.name, info.st_mtime_ns, info.st_size))
                    except OSError:
                        entries.append((path.name, -1, -1))
            return (tuple(entries),)

        def _sprint_sort_key(path: Path) -> tuple[int, str]:
            match = re.match(r"defense_sprint(\d+)_", path.name)
            return (int(match.group(1)) if match else 0, path.name)

        def _load() -> dict:
            reports, unavailable, total, truncated = [], 0, 0, False
            paths = (
                heapq.nlargest(
                    MAX_BATCHES + 1,
                    directory.glob("defense_sprint*.json"),
                    key=_sprint_sort_key,
                )
                if directory.resolve().is_relative_to(self.root)
                else []
            )
            seen: set[str] = set()
            for path in paths[:MAX_BATCHES]:
                relative = path.relative_to(self.root).as_posix()
                try:
                    report = validate_defense_report(self.json(relative))
                    identity = report["report_id"]
                    if identity in seen:
                        continue
                    size = len(json.dumps(report, allow_nan=False).encode("utf-8"))
                    if total + size > RUN_RESPONSE_LIMIT - 512:
                        truncated = True
                        break
                    reports.append(report)
                    seen.add(identity)
                    total += size
                except (
                    ArtifactUnavailable,
                    ValueError,
                    KeyError,
                    TypeError,
                    OverflowError,
                    RecursionError,
                ):
                    unavailable += 1
            return {
                "schema_version": 1,
                "defenses": reports,
                "status": "completed" if reports else "pending",
                "pending_reason": (
                    "Requires completed Phase 2 defense evaluation reports under "
                    "docs/results/defense_sprint*.json matching protocol schema v1."
                ),
                "unavailable_reports": unavailable,
                "truncated": len(paths) > MAX_BATCHES or truncated,
            }

        signature = _dir_sig()
        now = time.monotonic()
        with self._cache_lock:
            cached = self._cache.get("defenses")
            if cached is not None:
                expires_at, cached_sig, payload = cached
                if now < expires_at and cached_sig == signature:
                    return {**payload, "defenses": list(payload["defenses"])}
        payload = _load()
        with self._cache_lock:
            self._cache["defenses"] = (time.monotonic() + CACHE_TTL_SECONDS, signature, payload)
        return {**payload, "defenses": list(payload["defenses"])}

    def phase2_cicids(self) -> dict:
        """Bounded, allowlisted reader for banked Phase 2 CIC-IDS-2017 GPU results."""
        tracked_relatives = (PHASE2_CICIDS_ENV, *PHASE2_CICIDS_FILES.values())

        def _sig() -> tuple:
            sig: list[tuple[str, int, int] | None] = []
            for rel in tracked_relatives:
                path = self.root / rel
                if path.is_file():
                    try:
                        info = path.stat()
                        sig.append((rel, info.st_mtime_ns, info.st_size))
                    except OSError:
                        sig.append((rel, -1, -1))
                else:
                    sig.append(None)
            return tuple(sig)

        def _load() -> dict:
            environment = None
            total = 0
            unavailable = 0
            truncated = False
            splits: dict[str, dict[str, dict]] = {}
            env_path = self.root / PHASE2_CICIDS_ENV
            if env_path.is_file():
                try:
                    env_data = self.json(PHASE2_CICIDS_ENV)
                    total += len(json.dumps(env_data, allow_nan=False).encode("utf-8"))
                    environment = env_data
                except (ArtifactUnavailable, ValueError, TypeError, OverflowError, RecursionError):
                    unavailable += 1
            for (split, stage), relative in PHASE2_CICIDS_FILES.items():
                if not (self.root / relative).is_file():
                    continue
                try:
                    data = self.json(relative)
                    if data.get("schema_version") != 1:
                        raise ArtifactUnavailable("Unexpected Phase 2 CIC-IDS schema_version")
                    size = len(json.dumps(data, allow_nan=False).encode("utf-8"))
                    if total + size > RUN_RESPONSE_LIMIT - 512:
                        truncated = True
                        break
                    splits.setdefault(split, {})[stage] = data
                    total += size
                except (ArtifactUnavailable, ValueError, TypeError, OverflowError, RecursionError):
                    unavailable += 1
            stage_count = sum(len(stages) for stages in splits.values())
            return {
                "schema_version": 1,
                "domain": "cicids2017",
                "evidence_stage": "candidate_exploratory",
                "problem_space_validated": False,
                "coupled_rate_features_enforced": False,
                "status": "completed" if stage_count else "pending",
                "stage_count": stage_count,
                "environment": environment,
                "splits": splits,
                "unavailable_reports": unavailable,
                "truncated": truncated,
            }

        signature = _sig()
        now = time.monotonic()
        with self._cache_lock:
            cached = self._cache.get("phase2_cicids")
            if cached is not None:
                expires_at, cached_sig, payload = cached
                if now < expires_at and cached_sig == signature:
                    return {**payload, "splits": {k: dict(v) for k, v in payload["splits"].items()}}
        payload = _load()
        with self._cache_lock:
            self._cache["phase2_cicids"] = (
                time.monotonic() + CACHE_TTL_SECONDS,
                signature,
                payload,
            )
        return {**payload, "splits": {k: dict(v) for k, v in payload["splits"].items()}}

    def phase2_cicids_stage(self, split: str, stage: str) -> dict:
        """Serve one allowlisted Phase 2 CIC-IDS-2017 JSON report."""
        relative = PHASE2_CICIDS_FILES[(split, stage)]
        data = self.json(relative)
        if data.get("schema_version") != 1:
            raise ArtifactUnavailable("Phase 2 CIC-IDS artifact schema is invalid")
        return {
            "schema_version": 1,
            "domain": "cicids2017",
            "split": split,
            "stage": stage,
            "result": data,
        }

    def read(self, relative: str, limit: int = LIMIT) -> bytes:
        try:
            path = (self.root / relative).resolve()
            if not path.is_relative_to(self.root):
                raise ArtifactUnavailable("Artifact is outside the configured root")
            # Byte limits do not prevent a FIFO open from blocking indefinitely.
            # On POSIX, open atomically with O_NOFOLLOW/O_NONBLOCK and verify S_ISREG.
            if os.name == "posix":
                flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                fd = os.open(path, flags)
                try:
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        raise ArtifactUnavailable("Artifact is not a regular file")
                    handle = os.fdopen(fd, "rb")
                except BaseException:
                    os.close(fd)
                    raise
                with handle:
                    content = handle.read(limit + 1)
            else:
                if not path.is_file():
                    raise ArtifactUnavailable("Artifact is not a regular file")
                with path.open("rb") as handle:
                    content = handle.read(limit + 1)
        except (OSError, RuntimeError) as error:
            raise ArtifactUnavailable("Artifact not available") from error
        if len(content) > limit:
            raise ArtifactUnavailable("Artifact exceeds size limit")
        return content

    def json(self, relative: str) -> dict:
        data, _ = self._read_json(relative)
        return data

    def _read_json(self, relative: str) -> tuple[dict, bytes]:
        try:

            def reject_constant(value):
                raise ValueError("Nonfinite JSON value")

            def finite_float(value):
                number = float(value)
                if not math.isfinite(number):
                    raise ValueError("Nonfinite JSON value")
                return number

            content = self.read(relative)
            data = json.loads(content, parse_constant=reject_constant, parse_float=finite_float)
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            return data, content
        except (ValueError, UnicodeError, RecursionError) as error:
            raise ArtifactUnavailable("Artifact JSON is unavailable or malformed") from error

    def dataset(self, name: str) -> dict:
        if name not in DATASETS:
            raise KeyError(name)
        manifest_file = f"data/manifests/{name}.json"
        manifest, manifest_bytes = self._read_json(manifest_file)
        eda = self.json("results/data_eda.json")
        try:
            if manifest["dataset"] != name or not isinstance(manifest["subset"], bool):
                raise ValueError("Invalid manifest identity")
            summary = eda["datasets"][name]
            if not isinstance(summary["source"]["rows"], int) or not isinstance(
                manifest["splits"], dict
            ):
                raise ValueError("Invalid dataset shape")
        except (KeyError, TypeError, ValueError) as error:
            raise ArtifactUnavailable("Dataset artifact schema is invalid") from error
        return {
            "schema_version": 1,
            "dataset": name,
            "manifest": manifest,
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "eda": summary,
            "eda_generated_at": eda.get("generated_at"),
            "local_verification": "not_checked",
            "availability_note": "Committed report only; local arrays are not checked by this API.",
        }

    def runs(self) -> dict:
        folder = self.root / "results" / "baselines"
        reference = self.root / "results" / "baseline_reference.json"

        def _load():
            runs, unavailable = [], 0
            # Reserve space for the response envelope; conservatively count ASCII
            # serialization, which is at least as large as the UTF-8 HTTP response.
            remaining = RUN_RESPONSE_LIMIT - 256
            if folder.resolve().is_relative_to(self.root):
                files = heapq.nlargest(MAX_BATCHES + 1, folder.glob("*.json"))
            else:
                files = []
            if reference.is_file():
                files.append(reference)
            truncated = len(files) > MAX_BATCHES
            for path in files[:MAX_BATCHES]:
                try:
                    report = self.json(path.relative_to(self.root).as_posix())
                    batch = report["runs"]
                    if (
                        report["schema_version"] != 1
                        or not isinstance(batch, list)
                        or len(batch) > 4
                    ):
                        raise ValueError("Invalid batch")
                    for run in batch:
                        RunSummary.model_validate(run)
                        if run["batch_id"] != report["batch_id"] or "seed" not in run["config"]:
                            raise ValueError("Invalid batch identity/config")
                        matrix = run["metrics"]["confusion_matrix"]
                        if any(len(row) != 2 or any(value < 0 for value in row) for row in matrix):
                            raise ValueError("Invalid confusion matrix")
                    identities = {
                        (
                            r["dataset"],
                            r["manifest_sha256"],
                            r["train_indices_sha256"],
                            r["val_indices_sha256"],
                        )
                        for r in batch
                    }
                    if len(identities) > 1 or len({r["model"] for r in batch}) != len(batch):
                        raise ValueError("Incompatible comparison batch")
                    existing = {r["run_id"] for r in runs}
                    selected = [r for r in batch if r["run_id"] not in existing]
                    size = len(json.dumps(selected, allow_nan=False).encode("utf-8"))
                    if size > remaining:
                        truncated = True
                        break
                    runs.extend(selected)
                    remaining -= size
                except (ArtifactUnavailable, KeyError, TypeError, ValueError):
                    unavailable += 1
            return {
                "schema_version": 1,
                "runs": runs,
                "unavailable_batches": unavailable,
                "truncated": truncated,
            }

        return self._cached_list("runs", "runs", folder, reference, _load)

    def status(self) -> dict:
        """Compute live research-maturity flags from recorded artifacts only."""
        attack_data = self.attacks()
        experiments = attack_data["experiments"]
        defense_data = self.defenses()
        phase2_cicids_data = self.phase2_cicids()
        transfer_count = sum(1 for report in experiments if "transfer_source" in report["identity"])
        phase2_stage_count = phase2_cicids_data["stage_count"]
        defense_count = (
            len(defense_data["defenses"])
            + phase2_stage_count
            + sum(1 for report in experiments if report.get("defense"))
        )
        frozen_count = sum(
            1 for report in experiments if report.get("experiment_stage") == "frozen_baseline"
        )
        attack_label = (
            "Exploratory, feature-space only" if experiments else "Attack measurements pending"
        )
        transfer_label = "Transfer recorded" if transfer_count else "Real transfer pending"
        benchmark_label = (
            "Frozen benchmark recorded" if frozen_count else "Frozen benchmark not yet accepted"
        )
        defense_label = "Defense evaluations recorded" if defense_count else "Defenses planned"
        return {
            "schema_version": 1,
            "attack_experiments": len(experiments),
            "transfer_experiments": transfer_count,
            "frozen_experiments": frozen_count,
            "defense_experiments": defense_count,
            "phase2_cicids_stages": phase2_stage_count,
            "baseline_frozen": frozen_count > 0,
            "defense_status": "recorded" if defense_count else "planned",
            "summary": " · ".join((attack_label, transfer_label, benchmark_label, defense_label)),
        }

    def demo(self) -> dict:
        data = self.json("results/art_quickstart_results.json")
        if not isinstance(data.get("attacks"), dict) or not isinstance(
            data.get("accuracy_vs_eps"), list
        ):
            raise ArtifactUnavailable("Demo artifact schema is invalid")
        return {"schema_version": 1, "dataset": "MNIST", "purpose": "tooling_demo", "result": data}

    def training_demo(self) -> dict:
        """Serve the bounded, offline educational EMBER training trace."""
        data = self.json("results/training_demo_trace.json")
        required = ("provenance", "model", "training", "probe", "before", "after", "attribution")
        if data.get("schema_version") != 1 or not all(
            isinstance(data.get(key), dict) for key in required
        ):
            raise ArtifactUnavailable("Training demo artifact schema is invalid")
        history = data["training"].get("history")
        if not isinstance(history, list) or not history:
            raise ArtifactUnavailable("Training demo history is missing or empty")
        if not isinstance(data["attribution"].get("top_features"), list):
            raise ArtifactUnavailable("Training demo attribution is invalid")
        return data

    def latency(self) -> dict:
        """Serve the committed Sprint 13 CPU latency and TorchScript parity report."""
        data = self.json("results/sprint13_inference_latency.json")
        if (
            data.get("schema_version") != 1
            or not isinstance(data.get("models"), dict)
            or not data["models"]
            or not isinstance(data.get("onnx_export"), dict)
        ):
            raise ArtifactUnavailable("Latency benchmark artifact schema is invalid")
        return data

    def report(self, name: str) -> dict:
        if name not in REPORTS:
            raise KeyError(name)
        try:
            content = self.read(REPORTS[name]).decode("utf-8")
        except UnicodeError as error:
            raise ArtifactUnavailable("Report is not UTF-8") from error
        return {"schema_version": 1, "id": name, "content": content}

    def figure(self, name: str) -> dict:
        if name not in FIGURES:
            raise KeyError(name)
        content = self.read(f"figures/{name}.png")
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ArtifactUnavailable("Figure is not PNG")
        return {
            "schema_version": 1,
            "id": name,
            "png_base64": base64.b64encode(content).decode("ascii"),
        }

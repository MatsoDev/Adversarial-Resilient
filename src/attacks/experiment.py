"""Offline gated EMBER attack experiments; writes summaries, never exposes arrays."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import numpy as np
import torch

from src.attacks.constraints import FeaturePolicy
from src.attacks.examples import measured_examples
from src.attacks.runner import BinaryLogits, generate, library_version
from src.attacks.transfer import array_hash, directional_metrics, evaluate_transfer, source_bundle
from src.config import ROOT, SEED
from src.data.loader import load_ember
from src.data.preprocessing import (
    code_revision,
    sha256_file,
    verify_manifest_artifacts,
    write_json_atomic,
)
from src.evaluation.attack_results import validate_attack_report
from src.evaluation.attacks import attack_metrics, labels
from src.models.frozen import FrozenBaseline, transform
from src.models.sampling import index_hash, sample_indices, validation_partitions
from src.utils.provenance import resolve_device, runtime_provenance
from src.utils.seed import set_seed


def run_experiment(
    data_dir,
    bundle_dir,
    policy_path,
    configs,
    output,
    *,
    samples=128,
    split="test",
    seed=SEED,
    cleverhans=False,
    allow_candidate=False,
    candidate_reason="",
    surrogate_dir=None,
    transfer_authorization="",
    device="cpu",
):
    """Verify inputs, run paired attacks and write one new completed JSON report.

    ``data_dir``, ``bundle_dir``, ``policy_path`` and ``output`` are path-like.
    ``configs`` is a nonempty sequence of at most 100 AttackConfig objects.
    ``samples`` is an integer cap in [2, 4096]; ``split`` is "val" or "test";
    ``seed`` controls cohort sampling and attack generation.

    By default the bundle must pass M1. ``allow_candidate=True`` instead requires
    a full-data blocked candidate, ``split="val"`` and a nonblank string
    ``candidate_reason``; only its hash-verified operating partition is eligible.
    Both modes require matching data/schema identities and an explicit policy.
    Owner-authorized policies retain pending technical review, not SS acceptance.

    Return the validated report dict and atomically write it to ``output``.
    Existing outputs and invalid gates/inputs raise ValueError; filesystem and
    malformed-input errors can propagate. ``cleverhans=True`` requests an optional
    cross-check: missing/unsupported imports remain "not_run". Other runtime
    failures propagate rather than becoming zero scores. No arrays are published,
    and candidate execution never changes the bundle or prediction readiness.

    ``surrogate_dir`` additionally requests source-only crafting and a matched
    target white-box comparator. Two distinct verified bundles must share data,
    scaler and partition contracts. Candidate transfer also requires a separate
    real owner decision in ``transfer_authorization``; a flag is not permission.
    """
    if split not in {"val", "test"} or type(samples) is not int or not 2 <= samples <= 4096:
        raise ValueError("Use val/test and 2–4096 rows for bounded offline runs")
    if not configs or len(configs) > 100:
        raise ValueError("Expected 1–100 attack configurations")
    resolved_device = resolve_device(device)
    run_started = time.perf_counter()
    output, data_dir, bundle_dir = map(Path, (output, data_dir, bundle_dir))
    if output.exists():
        raise ValueError("Refusing to overwrite an existing experiment")
    if allow_candidate and (split != "val" or not candidate_reason.strip()):
        raise ValueError("Exploratory candidates require val split and an explicit reason")
    if surrogate_dir is not None and allow_candidate and not transfer_authorization.strip():
        raise ValueError("Candidate transfer requires explicit Sprint 6 owner authorization")
    baseline = (
        FrozenBaseline(bundle_dir, require_frozen=False)
        if allow_candidate
        else FrozenBaseline(bundle_dir)
    )
    record = baseline.record
    source = None
    if surrogate_dir is not None:
        source, source_identity = source_bundle(
            Path(surrogate_dir), baseline, bundle_dir, allow_candidate=allow_candidate
        )
    if allow_candidate and (
        record.get("model_version") != "sprint4_candidate"
        or record.get("status") not in {"blocked_validation_accuracy", "blocked_test_accuracy"}
        or record.get("subset") is not False
    ):
        raise ValueError("Exploratory mode accepts only verified full-data blocked candidates")
    manifest_path = data_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataset") != "ember2018" or manifest.get("subset"):
        raise ValueError("Expected full EMBER manifest")
    if sha256_file(manifest_path) != record["manifest_sha256"]:
        raise ValueError("Frozen model dataset manifest mismatch")
    required = [f"{split}_X", f"{split}_y", "feature_names"]
    artifacts = manifest["artifacts"]
    for key in required:
        suffix = ".json" if key == "feature_names" else ".npy"
        if artifacts[key]["file"] != key + suffix:
            raise ValueError("Incompatible dataset artifact filename")
    if verify_manifest_artifacts(
        {"artifacts": {k: artifacts[k] for k in required}}, data_dir, require_hashes=True
    ):
        raise ValueError("Dataset artifact verification failed")
    if sha256_file(data_dir / "feature_names.json") != record["feature_schema_sha256"]:
        raise ValueError("Feature schema mismatch")
    policy_record = json.loads(Path(policy_path).read_text(encoding="utf-8"))
    if policy_record.get("feature_schema_sha256") != record["feature_schema_sha256"]:
        raise ValueError("Policy feature schema mismatch")
    policy = FeaturePolicy(policy_record, 2381)
    # This box/integer projector cannot enforce normalized groups, hash
    # collisions, loader semantics or coupled derived structural fields.
    supported = {
        512,
        513,
        514,
        611,
        612,
        613,
        614,
        615,
        616,
        617,
        619,
        620,
        625,
        688,
        689,
        690,
        691,
        692,
    }
    if any(f["index"] not in supported for f in policy.record["features"]):
        raise ValueError("Policy requires a coupled or structural projector not implemented yet")
    if any(f["index"] not in {513, 611} and not f["integer"] for f in policy.record["features"]):
        raise ValueError("Count features must use integral projection")
    dataset = load_ember(split, root=data_dir, mmap_mode="r")
    if not np.isin(dataset.y, [0, 1]).all():
        raise ValueError("Expected binary labels")
    pool = np.arange(len(dataset.y))
    if allow_candidate:
        _, _, pool = validation_partitions(dataset.y, record["seed"])
        operating = record["partitions"]["operating"]
        if operating["indices_sha256"] != index_hash(pool) or operating["rows"] != len(pool):
            raise ValueError("Candidate operating-partition identity mismatch")
    if source is not None:
        # Reconstruct every partition, not only operating: provenance must show
        # training rows are train-only and evaluation rows never fit either model.
        partitions = record["partitions"]
        train_rows = manifest["splits"]["train"]["rows"]
        if partitions["train"] != {
            "rows": train_rows,
            "indices_sha256": index_hash(np.arange(train_rows)),
        }:
            raise ValueError("Transfer training partition mismatch")
        if split == "val":
            for name, rows in zip(
                ("selection", "calibration", "operating"),
                validation_partitions(dataset.y, record["seed"]),
                strict=True,
            ):
                if partitions[name] != {"rows": len(rows), "indices_sha256": index_hash(rows)}:
                    raise ValueError("Transfer validation partition mismatch")
    indices = pool[sample_indices(dataset.y[pool], samples, seed)]
    raw, y = np.asarray(dataset.X[indices]), dataset.y[indices]
    threads = torch.get_num_threads()
    set_seed(seed)
    torch.set_num_threads(threads)
    clean = transform(raw, baseline.mean, baseline.scale)
    model = BinaryLogits(baseline.model, record["temperature"])
    before = labels(model, clean)
    identity = {
        "dataset": "ember2018",
        "manifest_sha256": record["manifest_sha256"],
        "model_sha256": sha256_file(bundle_dir / "bundle.json"),
        "model_version": record["model_version"],
        "model_status": record.get("status", "frozen"),
        "split": split,
        "indices_sha256": index_hash(indices),
        "samples": len(y),
        "seed": seed,
        "feature_schema_sha256": record["feature_schema_sha256"],
        "preprocessing_sha256": record["preprocessing_sha256"],
        "constraint_sha256": policy.digest,
        "threshold": 0.5,
        "representation": "signed-log1p-standardized",
        "targeted": False,
        "cohort": "operating_validation" if allow_candidate else "stratified_all_classes",
        "available_cohort_rows": len(pool),
        "norm_l0_tolerance": 1e-6,
    }
    if source is not None:
        identity["transfer_source"] = source_identity
        identity["clean_sha256"] = array_hash(clean)
        identity["split_X_sha256"] = artifacts[f"{split}_X"]["sha256"]
        identity["split_y_sha256"] = artifacts[f"{split}_y"]["sha256"]
    # Identity includes exact rows, policy and model, not just a human version tag.
    group = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    rows = []
    for config in configs:
        row = {
            "attack": config.attack,
            "norm": config.norm,
            "parameters": config.parameters(),
            "projection": "after_generation" if config.attack == "CW-L2" else "each_step",
            "library": "ART",
            "library_version": library_version("ART"),
        }
        if source is not None:
            # Transfer is fixed before the independent target white-box run.
            row["transfer"] = evaluate_transfer(
                source, baseline, raw, y, indices, policy, config, seed=seed, device=resolved_device
            )
        attacked = generate(
            model,
            raw,
            y,
            baseline.mean,
            baseline.scale,
            policy,
            config,
            seed=seed,
            device=resolved_device,
        )
        after = labels(model, attacked)
        row["metrics"] = attack_metrics(y, before, after, clean, attacked)
        row["outcomes"] = directional_metrics(y, before, after)
        row["examples"] = measured_examples(
            model, clean, attacked, raw, y, indices, baseline.mean, baseline.scale, policy
        )
        cross = {"status": "not_run", "reason": "Optional isolated CleverHans check not requested"}
        if cleverhans:
            try:
                cross_version = library_version("CleverHans")
                other = generate(
                    model,
                    raw,
                    y,
                    baseline.mean,
                    baseline.scale,
                    policy,
                    config,
                    library="CleverHans",
                    seed=seed,
                    device=resolved_device,
                )
                other_labels = labels(model, other)
                cross = {
                    "status": "completed",
                    "library": "CleverHans",
                    "version": cross_version,
                    "metrics": attack_metrics(y, before, other_labels, clean, other),
                    "prediction_agreement": float(np.mean(after == other_labels)),
                    "mean_candidate_l2_difference": float(
                        np.linalg.norm(attacked.astype(np.float64) - other, axis=1).mean()
                    ),
                    "interpretation": "Independent implementations; agreement is not equivalence",
                }
            except (ImportError, PackageNotFoundError, NotImplementedError) as error:
                cross = {"status": "not_run", "reason": str(error)}
        row["cross_check"] = cross
        rows.append(row)
    result = {
        "schema_version": 1,
        "status": "completed",
        "compatibility_id": group,
        "generated_at": datetime.now(UTC).isoformat(),
        "identity": identity,
        "experiment_stage": "development_candidate_not_frozen"
        if allow_candidate
        else "frozen_baseline",
        "evidence_stage": "candidate_exploratory" if allow_candidate else "frozen_baseline",
        "candidate_reason": candidate_reason if allow_candidate else None,
        "transfer_authorization": transfer_authorization if source is not None else None,
        "baseline_qualification": {
            "status": record.get("status", "frozen"),
            "validation_metrics": record.get("validation_metrics"),
            "test_evaluated": record.get("test_evaluated", True),
            "test_metrics": record.get("test_metrics"),
        },
        "runtime": runtime_provenance(
            resolved_device,
            wall_time_seconds=time.perf_counter() - run_started,
            art_version=library_version("ART"),
        ),
        "constraint": {
            "status": policy.record["status"],
            "security_review": policy.record.get("security_review", "asserted_by_local_reviewer"),
            "reviewer": policy.record["reviewer"],
            "problem_space_validated": False,
            "policy": policy.record,
        },
        "asr_definition": "Clean-correct rows made incorrect / clean-correct rows (all classes)",
        "norm_units": "Signed-log1p standardized model coordinates; L0 tolerance 1e-6",
        "code_revision": code_revision(),
        "source_sha256": {
            str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
            for p in [
                *(ROOT / "src/attacks").glob("*.py"),
                ROOT / "src/evaluation/attacks.py",
                ROOT / "src/evaluation/attack_results.py",
                ROOT / "src/evaluation/transfer_results.py",
                ROOT / "src/models/frozen.py",
                ROOT / "src/models/sampling.py",
                ROOT / "src/utils/provenance.py",
                ROOT / "scripts/run_attacks.py",
            ]
        },
        "results": rows,
    }
    validate_attack_report(result)
    write_json_atomic(output, result)
    return result

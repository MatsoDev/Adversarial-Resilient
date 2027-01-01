"""Locked Phase 2 defense evaluation protocol shared across Sprints 9-12.

Enforces identical cohort provenance, leakage prevention, unified clean/robust
metric calculation (accuracy, precision, recall, F1, FPR, confusion matrix,
conditional ASR, directional outcomes, and L0/L2/Linf norms), and schema-v1
defense report construction.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from src.attacks.constraints import FeaturePolicy
from src.attacks.dataset import load_adversarial_array
from src.attacks.runner import BinaryLogits
from src.attacks.transfer import directional_metrics
from src.config import SEED
from src.data.preprocessing import code_revision, sha256_file, verify_manifest_artifacts
from src.evaluation.attacks import attack_metrics
from src.evaluation.binary import binary_metrics
from src.models.sampling import index_hash

PROTOCOL_ID = "phase2-ember2018-val256-v1"
LOCKED_COHORT_SIZE = 256
LOCKED_SEED = SEED
LOCKED_SPLIT = "val"
LOCKED_COHORT_NAME = "operating_validation"
LOCKED_COHORT_INDICES_SHA256 = "44f3192eb8c7471def304686b4639634f7b2a6479f32c06e78e148a9edb5f955"
LOCKED_EPSILONS: tuple[float, ...] = (0.01, 0.05, 0.1)
LOCKED_POLICY_RELPATH = "docs/sprint8_reviewed_scalar_policy.json"
LOCKED_ADV_MANIFEST_RELPATH = "docs/data/manifests/adversarial_ember_v1.json"
DEFAULT_BASELINE_BUNDLE_RELPATH = "models/sprint4/cpu_candidate_v1"
DEFAULT_ADV_DATASET_RELPATH = "data/adversarial/ember2018_candidate_v1"
EVALUATION_TYPES = frozenset(
    {
        "clean",
        "replayed_phase1",
        "adaptive_policy",
        "held_out_cw_l2",
        "stress_check_unconstrained",
    }
)
PROTOCOL_RULES: tuple[str, ...] = (
    "Same 256-row EMBER2018 operating-validation cohort, same epsilons (0.01, 0.05, 0.1), and same 18-feature reviewed scalar policy.",
    "Adaptive re-attacks run directly against each defended model; replayed Phase 1 perturbations are reported separately.",
    "Held-out attack validation evaluates L2 Carlini-Wagner (CW-L2) after Linf FGSM/PGD adversarial training.",
    "Clean accuracy, precision, recall, F1, confusion matrix, and FPR are reported alongside robust accuracy, conditional ASR, and L0/L2/Linf norms.",
    "All defense sprints emit a shared schema-v1 JSON report validated by src/evaluation/defense_results.py for ablation compatibility.",
)


@dataclass(frozen=True)
class LockedCohort:
    """Loaded operating-validation evaluation cohort with optional replayed arrays."""

    X_clean: np.ndarray
    X_raw: np.ndarray
    y: np.ndarray
    split_indices: np.ndarray
    cohort_indices_sha256: str
    replayed_arrays: dict[str, np.ndarray]
    manifest: dict[str, Any]


def _policy_fingerprints_from(raw: bytes, record: dict[str, Any]) -> dict[str, str]:
    canonical = json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8")
    return {
        "policy_sha256": hashlib.sha256(canonical).hexdigest(),
        "policy_file_sha256": hashlib.sha256(raw).hexdigest(),
    }


def policy_fingerprints(policy_path: Path) -> dict[str, str]:
    """Return canonical-JSON and raw-file SHA-256 fingerprints for a reviewed policy.

    ``policy_sha256`` matches ``FeaturePolicy.digest`` and the adversarial dataset
    manifest; ``policy_file_sha256`` binds the exact bytes on disk.
    """
    raw = Path(policy_path).read_bytes()
    record = json.loads(raw.decode("utf-8"))
    return _policy_fingerprints_from(raw, record)


def load_reviewed_policy(
    policy_path: Path, dimension: int
) -> tuple[FeaturePolicy, dict[str, Any], dict[str, str]]:
    """Load and validate a reviewed scalar policy with both provenance fingerprints."""
    raw = Path(policy_path).read_bytes()
    record = json.loads(raw.decode("utf-8"))
    policy = FeaturePolicy(record, dimension)
    return policy, record, _policy_fingerprints_from(raw, record)


def verify_ember_splits_manifest(
    data_dir: Path,
    splits: tuple[str, ...],
    *,
    expected_manifest_sha256: str | None = None,
) -> None:
    """Verify EMBER processed ``manifest.json`` hashes before memory-mapping splits."""
    root = Path(data_dir).resolve()
    manifest_path = (root / "manifest.json").resolve()
    if not manifest_path.is_relative_to(root) or not manifest_path.is_file():
        raise FileNotFoundError(f"Missing EMBER dataset manifest: {manifest_path}")
    if manifest_path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Oversized EMBER dataset manifest")
    if expected_manifest_sha256 is not None:
        if sha256_file(manifest_path) != expected_manifest_sha256:
            raise ValueError("EMBER dataset manifest SHA-256 mismatch")
    record = json.loads(manifest_path.read_text(encoding="utf-8"))
    artifacts = record.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("Invalid EMBER dataset manifest artifacts")
    required = [f"{split}_{suffix}" for split in splits for suffix in ("X", "y")]
    subset = {"artifacts": {key: artifacts[key] for key in required}}
    failures = verify_manifest_artifacts(subset, root, require_hashes=True)
    if failures:
        raise ValueError(f"EMBER split verification failed: {failures}")


def load_locked_cohort(
    adv_dataset_dir: Path,
    *,
    expected_indices_sha256: str | None = LOCKED_COHORT_INDICES_SHA256,
    require_replayed: bool = True,
) -> LockedCohort:
    """Load and verify the locked evaluation cohort using ``allow_pickle=False``."""
    root = Path(adv_dataset_dir).resolve()
    metadata_path = (root / "metadata.json").resolve()
    if not metadata_path.is_relative_to(root) or not metadata_path.is_file():
        raise FileNotFoundError(f"Missing adversarial dataset metadata: {metadata_path}")
    if metadata_path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Oversized adversarial dataset metadata")
    manifest = json.loads(metadata_path.read_text(encoding="utf-8"))

    clean_path = (root / "clean.npz").resolve()
    if not clean_path.is_relative_to(root) or not clean_path.is_file():
        raise FileNotFoundError(f"Missing clean cohort archive: {clean_path}")
    clean_entry = (manifest.get("artifacts") or {}).get("clean")
    if isinstance(clean_entry, dict):
        if "size_bytes" in clean_entry and clean_path.stat().st_size != clean_entry["size_bytes"]:
            raise ValueError("Size mismatch for clean cohort archive")
        if "sha256" in clean_entry and sha256_file(clean_path) != clean_entry["sha256"]:
            raise ValueError("SHA-256 mismatch for clean cohort archive")
    clean_data = load_adversarial_array(clean_path)
    X_clean = np.asarray(clean_data["X_clean"], dtype=np.float32)
    X_raw = np.asarray(clean_data["X_raw"], dtype=np.float32)
    y = np.asarray(clean_data["y"], dtype=np.int64)
    split_indices = np.asarray(clean_data["split_indices"], dtype=np.int64)

    if (
        X_clean.ndim != 2
        or X_raw.shape != X_clean.shape
        or y.ndim != 1
        or split_indices.ndim != 1
        or len(y) != len(X_clean)
        or len(split_indices) != len(y)
        or not np.isfinite(X_clean).all()
        or not np.isfinite(X_raw).all()
        or not np.isin(y, [0, 1]).all()
    ):
        raise ValueError("Invalid clean cohort arrays")

    actual_hash = index_hash(split_indices)
    if expected_indices_sha256 is not None and actual_hash != expected_indices_sha256:
        raise ValueError(
            f"Locked cohort index hash mismatch ({actual_hash} != {expected_indices_sha256})"
        )
    manifest_hash = manifest.get("cohort_indices_sha256")
    if isinstance(manifest_hash, str) and manifest_hash != actual_hash:
        raise ValueError(
            f"Cohort index hash does not match dataset metadata ({actual_hash} != {manifest_hash})"
        )

    replayed: dict[str, np.ndarray] = {}
    if require_replayed:
        for cfg in manifest.get("configurations", []):
            slug = cfg["id"]
            file_name = cfg["file"]
            target = (root / file_name).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                raise FileNotFoundError(f"Missing replayed artifact for {slug}: {file_name}")
            if "file_sha256" in cfg and sha256_file(target) != cfg["file_sha256"]:
                raise ValueError(f"SHA-256 mismatch for replayed artifact {slug}")
            adv_data = load_adversarial_array(target)
            X_adv = np.asarray(adv_data["X_adv"], dtype=np.float32)
            if X_adv.shape != X_clean.shape or not np.isfinite(X_adv).all():
                raise ValueError(f"Invalid replayed array for {slug}")
            if not np.array_equal(np.asarray(adv_data["y"], dtype=np.int64), y):
                raise ValueError(f"Label mismatch in replayed artifact {slug}")
            if not np.array_equal(
                np.asarray(adv_data["split_indices"], dtype=np.int64), split_indices
            ):
                raise ValueError(f"Row index mismatch in replayed artifact {slug}")
            replayed[slug] = X_adv

    return LockedCohort(
        X_clean=X_clean,
        X_raw=X_raw,
        y=y,
        split_indices=split_indices,
        cohort_indices_sha256=actual_hash,
        replayed_arrays=replayed,
        manifest=manifest,
    )


def assert_no_cohort_leakage(
    train_indices: np.ndarray,
    locked_indices: np.ndarray,
    *,
    train_split: str = "train",
    locked_split: str = LOCKED_SPLIT,
    label: str = "training",
) -> None:
    """Guard against accidentally leaking evaluation rows into training data.

    When ``train_split`` differs from ``locked_split`` (e.g., ``train`` vs ``val``),
    row numbers refer to different source arrays and are already split-disjoint.
    When splits match (or are unknown), enforce exact index disjointness.
    """
    if train_split != locked_split:
        return
    overlap = np.intersect1d(
        np.asarray(train_indices, dtype=np.int64),
        np.asarray(locked_indices, dtype=np.int64),
    )
    if overlap.size > 0:
        raise ValueError(
            f"Data leakage detected: {overlap.size} locked evaluation rows appear in {label}"
        )


def predict_probabilities(
    model: nn.Module,
    X: np.ndarray,
    *,
    temperature: float = 1.0,
    batch_size: int = 512,
) -> np.ndarray:
    """Return calibrated positive-class probabilities for standardized float32 inputs."""
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("Temperature must be finite and positive")
    arr = np.asarray(X, dtype=np.float32)
    if arr.ndim != 2 or not len(arr) or not np.isfinite(arr).all():
        raise ValueError("Expected nonempty finite 2D feature matrix")
    was_training = model.training
    model.eval()
    chunks: list[np.ndarray] = []
    try:
        with torch.inference_mode():
            for start in range(0, len(arr), batch_size):
                batch = torch.from_numpy(arr[start : start + batch_size])
                logits = model(batch)
                if logits.ndim == 2 and logits.shape[1] == 2:
                    probs = torch.softmax(logits, dim=1)[:, 1]
                else:
                    probs = torch.sigmoid(logits.reshape(-1) / temperature)
                chunks.append(probs.numpy().astype(np.float64))
    finally:
        if was_training:
            model.train()
    scores = np.concatenate(chunks, axis=0)
    if not np.isfinite(scores).all():
        raise ValueError("Model produced nonfinite scores")
    return scores


def evaluate_classifier_on_arrays(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    X_adv: np.ndarray | None = None,
    *,
    temperature: float = 1.0,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Evaluate clean (and optional paired adversarial) metrics with full FPR/F1/confusion."""
    y_arr = np.asarray(y, dtype=np.int64)
    clean_scores = predict_probabilities(model, X_clean, temperature=temperature)
    clean_cls = binary_metrics(y_arr, clean_scores, threshold)
    clean_preds = (clean_scores >= threshold).astype(np.int64)
    if X_adv is None:
        return {"classification": clean_cls}

    adv_scores = predict_probabilities(model, X_adv, temperature=temperature)
    adv_cls = binary_metrics(y_arr, adv_scores, threshold)
    adv_preds = (adv_scores >= threshold).astype(np.int64)
    paired = attack_metrics(y_arr, clean_preds, adv_preds, X_clean, X_adv)
    outcomes = directional_metrics(y_arr, clean_preds, adv_preds)
    return {
        "classification": adv_cls,
        "paired": paired,
        "outcomes": outcomes,
    }


def _batched_linf_attack(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    epsilon: float,
    steps: int,
    step_size: float,
    mask: np.ndarray | None = None,
    temperature: float = 1.0,
    batch_size: int = 256,
) -> np.ndarray:
    """Fast batched PyTorch FGSM/PGD probe in standardized model coordinates."""
    if not np.isfinite(epsilon) or epsilon < 0:
        raise ValueError("epsilon must be finite and nonnegative")
    if epsilon == 0:
        return np.asarray(X_clean, dtype=np.float32).copy()
    wrapped = BinaryLogits(model, temperature=temperature).eval()
    mask_t = (
        torch.from_numpy(np.asarray(mask, dtype=np.float32)).reshape(1, -1)
        if mask is not None
        else None
    )
    criterion = nn.CrossEntropyLoss()
    outputs: list[np.ndarray] = []
    was_training = model.training
    model.eval()
    try:
        for start in range(0, len(X_clean), batch_size):
            x0 = torch.from_numpy(np.asarray(X_clean[start : start + batch_size], dtype=np.float32))
            yt = torch.from_numpy(np.asarray(y[start : start + batch_size], dtype=np.int64))
            x = x0.clone()
            eff_step = epsilon if steps == 1 else min(step_size, epsilon)
            for _ in range(steps):
                x = x.detach().requires_grad_(True)
                loss = criterion(wrapped(x), yt)
                grad = torch.autograd.grad(loss, x)[0]
                step = eff_step * grad.sign()
                if mask_t is not None:
                    step = step * mask_t
                x = x.detach() + step
                delta = torch.clamp(x - x0, -epsilon, epsilon)
                if mask_t is not None:
                    delta = delta * mask_t
                x = x0 + delta
            outputs.append(x.detach().numpy().astype(np.float32))
    finally:
        if was_training:
            model.train()
    return np.concatenate(outputs, axis=0)


def run_linf_stress_check(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    model_name: str,
    epsilons: tuple[float, ...] = LOCKED_EPSILONS,
    pgd_steps: int = 10,
    step_size: float = 0.01,
    temperature: float = 1.0,
    mask: np.ndarray | None = None,
) -> list[dict[str, Any]]:
    """Run clearly labeled diagnostic L-inf FGSM/PGD stress checks (not policy-verified)."""
    import time

    scope = (
        "masked_feature_space_stress_check"
        if mask is not None
        else "unconstrained_feature_space_stress_check"
    )
    results: list[dict[str, Any]] = []
    for attack_name, steps in (("FGSM", 1), ("PGD", pgd_steps)):
        for eps in epsilons:
            started = time.perf_counter()
            X_adv = _batched_linf_attack(
                model,
                X_clean,
                y,
                epsilon=float(eps),
                steps=steps,
                step_size=step_size,
                mask=mask,
                temperature=temperature,
            )
            elapsed = time.perf_counter() - started
            ev = evaluate_classifier_on_arrays(model, X_clean, y, X_adv, temperature=temperature)
            slug_eps = f"{eps:g}".replace(".", "p")
            entry_id = (
                f"{model_name}_stress_fgsm_eps{slug_eps}"
                if attack_name == "FGSM"
                else f"{model_name}_stress_pgd_eps{slug_eps}_i{steps}"
            )
            results.append(
                {
                    "id": entry_id,
                    "model": model_name,
                    "attack": attack_name,
                    "evaluation_type": "stress_check_unconstrained",
                    "scope": scope,
                    "norm": "Linf",
                    "parameters": {
                        "epsilon": float(eps),
                        "iterations": steps,
                        "step_size": float(eps if steps == 1 else min(step_size, eps)),
                        "random_start": False,
                    },
                    "metrics": ev["paired"],
                    "classification": ev["classification"],
                    "outcomes": ev["outcomes"],
                    "runtime_seconds": float(elapsed),
                }
            )
    return results


def build_defense_report(
    *,
    sprint: int,
    defense_name: str,
    title: str,
    evidence_stage: str,
    baseline_frozen: bool,
    candidate_reason: str | None,
    cohort_size: int,
    cohort_indices_sha256: str,
    policy_sha256: str,
    policy_feature_count: int,
    policy_file_sha256: str | None = None,
    source_manifest_sha256: str,
    epsilons: tuple[float, ...] = LOCKED_EPSILONS,
    models: dict[str, dict[str, Any]],
    evaluations: list[dict[str, Any]],
    stress_checks: list[dict[str, Any]] | None = None,
    training: dict[str, Any] | None = None,
    runtime: dict[str, Any] | None = None,
    notes: list[str] | None = None,
    leakage_guard: str = "excluded_locked_val_cohort_from_training",
    phase1_val_npz_used_in_training: bool = False,
) -> dict[str, Any]:
    """Build a schema-v1 defense evaluation JSON report compatible across Sprints 9-12."""
    report: dict[str, Any] = {
        "schema_version": 1,
        "status": "completed",
        "sprint": int(sprint),
        "defense": defense_name,
        "title": title,
        "protocol_id": PROTOCOL_ID,
        "evidence_stage": evidence_stage,
        "baseline_frozen": bool(baseline_frozen),
        "candidate_reason": candidate_reason,
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "protocol": {
            "id": PROTOCOL_ID,
            "rules": list(PROTOCOL_RULES),
            "dataset": "ember2018",
            "split": LOCKED_SPLIT,
            "cohort": LOCKED_COHORT_NAME,
            "cohort_size": int(cohort_size),
            "cohort_indices_sha256": cohort_indices_sha256,
            "seed": LOCKED_SEED,
            "epsilons": [float(e) for e in epsilons],
            "representation": "signed-log1p-standardized",
            "threshold": 0.5,
            "norm_l0_tolerance": 1e-6,
            "policy_sha256": policy_sha256,
            **({"policy_file_sha256": policy_file_sha256} if policy_file_sha256 else {}),
            "policy_feature_count": int(policy_feature_count),
            "policy_problem_space_validated": False,
            "source_manifest_sha256": source_manifest_sha256,
            "leakage_guard": leakage_guard,
            "phase1_val_npz_used_in_training": bool(phase1_val_npz_used_in_training),
        },
        "models": models,
        "evaluations": evaluations,
        "stress_checks": list(stress_checks or []),
        "training": dict(training or {}),
        "runtime": dict(runtime or {}),
        "notes": list(notes or []),
    }
    report["report_id"] = hashlib.sha256(
        json.dumps(
            {
                "sprint": report["sprint"],
                "defense": report["defense"],
                "protocol_id": report["protocol_id"],
                "cohort_indices_sha256": cohort_indices_sha256,
                "policy_sha256": policy_sha256,
                "models": sorted(models.keys()),
                "evaluations": [e["id"] for e in evaluations],
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return report

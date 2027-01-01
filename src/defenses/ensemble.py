"""Diverse 3-model EMBER ensemble and intra-ensemble transferability (Sprint 10).

Combines three genuinely distinct model families trained on distinct subsets
and seeds of the EMBER2018 ``train`` split (never touching the locked 256-row
operating-validation cohort):

1. ``hardened_mlp`` — Sprint 9 Madry adversarially trained ``TabularMLP``.
2. ``tabular_cnn`` — 1D-CNN (``TabularCNN``) capturing local feature windows.
3. ``hist_gbdt`` — ``HistGradientBoostingClassifier`` (non-differentiable trees).

Discrete majority votes (``vote_fraction``) are always returned separately from
continuous member probabilities so callers never conflate votes with calibrated
probabilities.
"""

from __future__ import annotations

import hashlib
import shutil
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch
from sklearn.ensemble import HistGradientBoostingClassifier
from torch import nn

from src.attacks.constraints import FeaturePolicy
from src.attacks.runner import AttackConfig, BinaryLogits, generate
from src.attacks.transfer import directional_metrics
from src.data.preprocessing import code_revision, sha256_file, write_json_atomic
from src.defenses.integrity import artifact_entry, load_bundle_manifest, verify_artifacts
from src.defenses.protocol import _batched_linf_attack, predict_probabilities
from src.evaluation.attacks import attack_metrics
from src.evaluation.binary import binary_metrics
from src.models.frozen import BUNDLE_FILES, PREPROCESSING
from src.models.tabular import TabularCNN
from src.utils.seed import set_seed

NON_DIFFERENTIABLE_STATUS = "n/a_non_differentiable"
GBDT_MODEL_FILENAME = "model.joblib"


@dataclass
class EnsembleMember:
    """One named classifier participating in a heterogeneous ensemble."""

    name: str
    architecture: str
    differentiable: bool
    predict_fn: Callable[[np.ndarray], np.ndarray]
    model: nn.Module | None = None
    temperature: float = 1.0

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return positive-class probabilities in ``[0, 1]`` as float64."""
        arr = np.asarray(X, dtype=np.float32)
        if arr.ndim != 2 or not len(arr) or not np.isfinite(arr).all():
            raise ValueError(f"Invalid feature matrix passed to member {self.name!r}")
        scores = np.asarray(self.predict_fn(arr), dtype=np.float64).reshape(-1)
        if len(scores) != len(arr) or not np.isfinite(scores).all():
            raise ValueError(f"Member {self.name!r} returned invalid scores")
        return np.clip(scores, 0.0, 1.0)


def torch_member(
    name: str,
    architecture: str,
    model: nn.Module,
    *,
    temperature: float = 1.0,
) -> EnsembleMember:
    """Wrap a differentiable PyTorch binary-logit module as an ``EnsembleMember``."""
    model.eval()
    return EnsembleMember(
        name=name,
        architecture=architecture,
        differentiable=True,
        predict_fn=lambda X, _m=model, _t=temperature: predict_probabilities(_m, X, temperature=_t),
        model=model,
        temperature=float(temperature),
    )


def sklearn_member(
    name: str,
    architecture: str,
    estimator: Any,
) -> EnsembleMember:
    """Wrap a non-differentiable scikit-learn binary classifier with ``predict_proba``."""
    return EnsembleMember(
        name=name,
        architecture=architecture,
        differentiable=False,
        predict_fn=lambda X, _est=estimator: np.asarray(
            _est.predict_proba(X)[:, 1], dtype=np.float64
        ),
        model=None,
        temperature=1.0,
    )


def _binary_metrics_from_preds(
    y: np.ndarray, scores: np.ndarray, predicted: np.ndarray, threshold: float
) -> dict[str, Any]:
    """Compute classification metrics using explicit discrete ``predicted`` labels.

    Preserves continuous ``scores`` for threshold-independent ``roc_auc`` while
    ensuring accuracy/FPR/confusion match ``predicted`` (e.g., strict-majority
    hard votes on even-sized ensembles or non-0.5 member thresholds).
    """
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        precision_recall_fscore_support,
        roc_auc_score,
    )

    precision, recall, f1, _ = precision_recall_fscore_support(
        y, predicted, average="binary", zero_division=0
    )
    matrix = confusion_matrix(y, predicted, labels=[0, 1])
    tn, fp, _, _ = matrix.ravel()
    two_classes = len(np.unique(y)) == 2
    return {
        "n_samples": len(y),
        "accuracy": float(accuracy_score(y, predicted)),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "roc_auc": float(roc_auc_score(y, scores)) if two_classes else None,
        "false_positive_rate": float(fp / (tn + fp)) if tn + fp else None,
        "confusion_matrix": matrix.tolist(),
        "confusion_matrix_labels": [0, 1],
        "threshold": threshold,
    }


class DiverseEnsemble:
    """Hard majority-vote and soft-mean combiner over heterogeneous members."""

    def __init__(self, members: list[EnsembleMember]) -> None:
        if len(members) < 2:
            raise ValueError("Ensemble requires at least 2 members")
        names = [m.name for m in members]
        if len(set(names)) != len(names):
            raise ValueError("Ensemble member names must be unique")
        self.members = list(members)

    @property
    def member_names(self) -> list[str]:
        return [m.name for m in self.members]

    def predict_members(
        self, X: np.ndarray, *, threshold: float = 0.5
    ) -> dict[str, dict[str, Any]]:
        """Return explicit per-member probabilities and discrete ``0``/``1`` votes."""
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be in [0, 1]")
        outputs: dict[str, dict[str, Any]] = {}
        for member in self.members:
            probs = member.predict_proba(X)
            votes = (probs >= threshold).astype(np.int64)
            outputs[member.name] = {
                "architecture": member.architecture,
                "differentiable": member.differentiable,
                "probabilities": probs,
                "votes": votes,
            }
        return outputs

    def soft_average(self, X: np.ndarray, *, weights: list[float] | None = None) -> np.ndarray:
        """Mean of member probabilities (not post-hoc calibrated across model families)."""
        per_member = self.predict_members(X)
        stacked = np.stack([per_member[m.name]["probabilities"] for m in self.members], axis=0)
        if weights is None:
            return np.mean(stacked, axis=0)
        w = np.asarray(weights, dtype=np.float64)
        if (
            w.shape != (len(self.members),)
            or not np.isfinite(w).all()
            or np.any(w < 0)
            or w.sum() <= 0
        ):
            raise ValueError("weights must be nonnegative finite values summing to > 0")
        w = w / w.sum()
        return np.tensordot(w, stacked, axes=(0, 0))

    def hard_vote(self, X: np.ndarray, *, threshold: float = 0.5) -> dict[str, Any]:
        """Return discrete majority votes separately from vote fractions and probabilities."""
        per_member = self.predict_members(X, threshold=threshold)
        member_votes = {name: info["votes"] for name, info in per_member.items()}
        member_probs = {name: info["probabilities"] for name, info in per_member.items()}
        vote_stack = np.stack([member_votes[m.name] for m in self.members], axis=0)
        vote_sum = np.sum(vote_stack, axis=0)
        vote_fraction = vote_sum.astype(np.float64) / float(len(self.members))
        majority_needed = (len(self.members) // 2) + 1
        votes = (vote_sum >= majority_needed).astype(np.int64)
        return {
            "votes": votes,
            "vote_fraction": vote_fraction,
            "vote_counts": vote_sum,
            "member_votes": member_votes,
            "member_probabilities": member_probs,
            "majority_threshold": majority_needed,
            "score_semantics": "discrete_vote_fraction_not_calibrated_probability",
        }

    def evaluate(
        self,
        X_clean: np.ndarray,
        y: np.ndarray,
        X_adv: np.ndarray | None = None,
        *,
        mode: str = "soft",
        threshold: float = 0.5,
    ) -> dict[str, Any]:
        """Evaluate clean (and optional paired adversarial) metrics for hard or soft mode."""
        if mode not in {"soft", "hard"}:
            raise ValueError("mode must be 'soft' or 'hard'")
        y_arr = np.asarray(y, dtype=np.int64)
        if mode == "soft":
            clean_scores = self.soft_average(X_clean)
            clean_preds = (clean_scores >= threshold).astype(np.int64)
            semantics = "uncalibrated_member_probability_mean"
            clean_cls = binary_metrics(y_arr, clean_scores, threshold)
        else:
            hv = self.hard_vote(X_clean, threshold=threshold)
            clean_scores = hv["vote_fraction"]
            clean_preds = hv["votes"]
            semantics = hv["score_semantics"]
            clean_cls = _binary_metrics_from_preds(y_arr, clean_scores, clean_preds, threshold)
        clean_cls["score_semantics"] = semantics
        if X_adv is None:
            return {"classification": clean_cls}

        if mode == "soft":
            adv_scores = self.soft_average(X_adv)
            adv_preds = (adv_scores >= threshold).astype(np.int64)
            adv_cls = binary_metrics(y_arr, adv_scores, threshold)
        else:
            hv_adv = self.hard_vote(X_adv, threshold=threshold)
            adv_scores = hv_adv["vote_fraction"]
            adv_preds = hv_adv["votes"]
            adv_cls = _binary_metrics_from_preds(y_arr, adv_scores, adv_preds, threshold)
        adv_cls["score_semantics"] = semantics
        paired = attack_metrics(y_arr, clean_preds, adv_preds, X_clean, X_adv)
        outcomes = directional_metrics(y_arr, clean_preds, adv_preds)
        return {
            "classification": adv_cls,
            "paired": paired,
            "outcomes": outcomes,
        }


def evaluate_member_on_arrays(
    member: EnsembleMember,
    X_clean: np.ndarray,
    y: np.ndarray,
    X_adv: np.ndarray | None = None,
    *,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Evaluate a single ``EnsembleMember`` (PyTorch or scikit-learn) uniformly."""
    y_arr = np.asarray(y, dtype=np.int64)
    clean_scores = member.predict_proba(X_clean)
    clean_preds = (clean_scores >= threshold).astype(np.int64)
    clean_cls = binary_metrics(y_arr, clean_scores, threshold)
    if X_adv is None:
        return {"classification": clean_cls}
    adv_scores = member.predict_proba(X_adv)
    adv_preds = (adv_scores >= threshold).astype(np.int64)
    adv_cls = binary_metrics(y_arr, adv_scores, threshold)
    paired = attack_metrics(y_arr, clean_preds, adv_preds, X_clean, X_adv)
    outcomes = directional_metrics(y_arr, clean_preds, adv_preds)
    return {"classification": adv_cls, "paired": paired, "outcomes": outcomes}


@dataclass(frozen=True)
class CNNTrainingConfig:
    """Hyperparameters for the Sprint 10 diverse ``TabularCNN`` member."""

    epochs: int = 4
    batch_size: int = 256
    learning_rate: float = 1e-3
    weight_decay: float = 1e-2
    dropout: float = 0.2
    grad_clip: float = 1.0
    seed: int = 101


def train_tabular_cnn(
    X_train: np.ndarray,
    y_train: np.ndarray,
    config: CNNTrainingConfig | None = None,
    *,
    X_val: np.ndarray | None = None,
    y_val: np.ndarray | None = None,
) -> tuple[TabularCNN, dict[str, Any]]:
    """Train a CPU ``TabularCNN`` member deterministically on standardized features."""
    cfg = config or CNNTrainingConfig()
    X_arr = np.asarray(X_train, dtype=np.float32)
    y_arr = np.asarray(y_train, dtype=np.float32)
    if (
        X_arr.ndim != 2
        or y_arr.ndim != 1
        or len(X_arr) != len(y_arr)
        or not np.isfinite(X_arr).all()
        or not np.isin(y_arr, [0.0, 1.0]).all()
    ):
        raise ValueError("Invalid CNN training arrays")

    set_seed(cfg.seed)
    model = TabularCNN(input_dim=X_arr.shape[1], dropout=cfg.dropout)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=cfg.learning_rate, weight_decay=cfg.weight_decay
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=cfg.epochs)
    criterion = nn.BCEWithLogitsLoss()
    rng = np.random.default_rng(cfg.seed)
    history: list[dict[str, Any]] = []
    started = time.perf_counter()

    for epoch in range(cfg.epochs):
        ep_start = time.perf_counter()
        order = rng.permutation(len(X_arr))
        losses: list[float] = []
        model.train()
        for start in range(0, len(order), cfg.batch_size):
            idx = order[start : start + cfg.batch_size]
            if len(idx) < 2:
                continue
            xb = torch.from_numpy(X_arr[idx])
            yb = torch.from_numpy(y_arr[idx])
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(xb), yb)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
            optimizer.step()
            losses.append(float(loss.item()))
        scheduler.step()
        entry: dict[str, Any] = {
            "epoch": epoch + 1,
            "train_loss": float(np.mean(losses)) if losses else 0.0,
            "lr": float(optimizer.param_groups[0]["lr"]),
            "epoch_seconds": float(time.perf_counter() - ep_start),
        }
        if X_val is not None and y_val is not None:
            probs = predict_probabilities(model, X_val)
            m = binary_metrics(np.asarray(y_val, dtype=np.int64), probs, 0.5)
            entry["val_accuracy"] = m["accuracy"]
            entry["val_f1"] = m["f1"]
            entry["val_fpr"] = m["false_positive_rate"]
        history.append(entry)

    model.eval()
    return model, {
        "config": asdict(cfg),
        "train_rows": int(len(X_arr)),
        "training_seconds": float(time.perf_counter() - started),
        "history": history,
    }


@dataclass(frozen=True)
class GBDTTrainingConfig:
    """Hyperparameters for the Sprint 10 non-differentiable ``HistGradientBoostingClassifier``."""

    max_iter: int = 150
    learning_rate: float = 0.08
    max_leaf_nodes: int = 31
    l2_regularization: float = 1.0
    seed: int = 202


def train_hist_gbdt(
    X_train: np.ndarray,
    y_train: np.ndarray,
    config: GBDTTrainingConfig | None = None,
) -> tuple[HistGradientBoostingClassifier, dict[str, Any]]:
    """Train a CPU scikit-learn ``HistGradientBoostingClassifier`` member."""
    cfg = config or GBDTTrainingConfig()
    X_arr = np.asarray(X_train, dtype=np.float32)
    y_arr = np.asarray(y_train, dtype=np.int64)
    if (
        X_arr.ndim != 2
        or y_arr.ndim != 1
        or len(X_arr) != len(y_arr)
        or not np.isfinite(X_arr).all()
        or not np.isin(y_arr, [0, 1]).all()
    ):
        raise ValueError("Invalid HistGBDT training arrays")

    started = time.perf_counter()
    clf = HistGradientBoostingClassifier(
        max_iter=cfg.max_iter,
        learning_rate=cfg.learning_rate,
        max_leaf_nodes=cfg.max_leaf_nodes,
        l2_regularization=cfg.l2_regularization,
        random_state=cfg.seed,
    )
    clf.fit(X_arr, y_arr)
    elapsed = float(time.perf_counter() - started)
    return clf, {
        "config": asdict(cfg),
        "train_rows": int(len(X_arr)),
        "n_iter": int(clf.n_iter_),
        "training_seconds": elapsed,
    }


def compute_transferability_matrix(
    members: list[EnsembleMember],
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    attack: str = "PGD",
    epsilon: float = 0.1,
    pgd_steps: int = 10,
    step_size: float = 0.01,
    scope: str = "unconstrained_linf_box",
    policy: FeaturePolicy | None = None,
    X_raw: np.ndarray | None = None,
    mean: np.ndarray | None = None,
    scale: np.ndarray | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute an ``N x N`` intra-ensemble adversarial transferability matrix.

    Differentiable source members craft white-box attacks (diagonal cells);
    those exact inputs are then replayed against every other member, including
    non-differentiable tree targets. Non-differentiable source rows are marked
    explicitly as ``"n/a_non_differentiable"`` with ``None`` metrics rather than
    fabricated zeroes.
    """
    if attack not in {"FGSM", "PGD"}:
        raise ValueError("attack must be 'FGSM' or 'PGD'")
    if scope not in {"unconstrained_linf_box", "policy_scalar"}:
        raise ValueError("scope must be 'unconstrained_linf_box' or 'policy_scalar'")
    if scope == "policy_scalar" and (
        policy is None or X_raw is None or mean is None or scale is None
    ):
        raise ValueError("scope='policy_scalar' requires policy, X_raw, mean, and scale")

    names = [m.name for m in members]
    y_arr = np.asarray(y, dtype=np.int64)
    steps = 1 if attack == "FGSM" else int(pgd_steps)
    matrix: list[list[dict[str, Any]]] = []
    source_meta: dict[str, dict[str, Any]] = {}

    for src in members:
        if not src.differentiable or src.model is None:
            source_meta[src.name] = {
                "differentiable": False,
                "status": NON_DIFFERENTIABLE_STATUS,
                "reason": (
                    f"{src.architecture} does not expose white-box input gradients; "
                    "evaluated as a transfer target only."
                ),
            }
            matrix.append(
                [
                    {
                        "source": src.name,
                        "target": tgt.name,
                        "is_white_box": src.name == tgt.name,
                        "status": NON_DIFFERENTIABLE_STATUS,
                        "attacked_accuracy": None,
                        "attack_success_rate": None,
                        "successful_attacks": None,
                        "asr_denominator": None,
                        "clean_accuracy": None,
                    }
                    for tgt in members
                ]
            )
            continue

        started = time.perf_counter()
        if scope == "policy_scalar":
            assert (
                policy is not None and X_raw is not None and mean is not None and scale is not None
            )
            wrapped = BinaryLogits(src.model, temperature=src.temperature).eval()
            acfg = AttackConfig(
                attack=attack,
                epsilon=float(epsilon),
                step_size=float(step_size),
                iterations=steps,
            )
            X_adv = generate(
                wrapped,
                X_raw,
                y_arr,
                mean,
                scale,
                policy,
                acfg,
                library="ART",
                seed=seed,
            )
        else:
            X_adv = _batched_linf_attack(
                src.model,
                X_clean,
                y_arr,
                epsilon=float(epsilon),
                steps=steps,
                step_size=float(step_size),
                temperature=src.temperature,
            )
        craft_seconds = float(time.perf_counter() - started)
        source_meta[src.name] = {
            "differentiable": True,
            "status": "measured",
            "craft_seconds": craft_seconds,
        }
        row: list[dict[str, Any]] = []
        for tgt in members:
            ev = evaluate_member_on_arrays(tgt, X_clean, y_arr, X_adv)
            paired = ev["paired"]
            row.append(
                {
                    "source": src.name,
                    "target": tgt.name,
                    "is_white_box": src.name == tgt.name,
                    "status": "measured",
                    "attacked_accuracy": paired["attacked_accuracy"],
                    "attack_success_rate": paired["attack_success_rate"],
                    "successful_attacks": paired["successful_attacks"],
                    "asr_denominator": paired["asr_denominator"],
                    "clean_accuracy": paired["clean_accuracy"],
                    "mean_norms": paired["mean_norms"],
                }
            )
        matrix.append(row)

    return {
        "attack": attack,
        "scope": scope,
        "epsilon": float(epsilon),
        "iterations": steps,
        "step_size": float(epsilon if steps == 1 else min(step_size, epsilon)),
        "sources": names,
        "targets": names,
        "source_status": source_meta,
        "matrix": matrix,
    }


def save_cnn_bundle(
    model: TabularCNN,
    output_dir: Path,
    *,
    baseline_bundle_dir: Path,
    manifest_sha256: str,
    input_dim: int,
    training_summary: dict[str, Any],
    model_version: str = "tabular_cnn_v1",
    evidence_stage: str = "candidate_exploratory",
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist a ``TabularCNN`` member bundle reusing baseline scaler/features."""
    out = Path(output_dir)
    base = Path(baseline_bundle_dir)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(base / BUNDLE_FILES["scaler"], out / BUNDLE_FILES["scaler"])
    shutil.copy2(base / BUNDLE_FILES["features"], out / BUNDLE_FILES["features"])
    torch.save(model.cpu().state_dict(), out / BUNDLE_FILES["weights"])
    artifacts = {key: artifact_entry(out, filename) for key, filename in BUNDLE_FILES.items()}
    preprocessing_sha = hashlib.sha256(
        (PREPROCESSING + artifacts["scaler"]["sha256"]).encode()
    ).hexdigest()
    record: dict[str, Any] = {
        "schema_version": 1,
        "model_version": model_version,
        "role": "ensemble_member_cnn",
        "evidence_stage": evidence_stage,
        "baseline_frozen": False,
        "dataset": "ember2018",
        "feature_count": int(input_dim),
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "feature_schema_sha256": artifacts["features"]["sha256"],
        "manifest_sha256": manifest_sha256,
        "baseline_bundle_sha256": sha256_file(base / "bundle.json"),
        "selected_config": {
            "architecture": "cnn",
            "dropout": float(training_summary["config"]["dropout"]),
        },
        "training_summary": training_summary,
        "temperature": 1.0,
        "operating_threshold": 0.5,
        "seed": int(training_summary["config"]["seed"]),
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "artifacts": artifacts,
    }
    if extra_metadata:
        record.update(extra_metadata)
    write_json_atomic(out / "bundle.json", record)
    return record


def load_cnn_bundle(bundle_dir: Path) -> tuple[TabularCNN, np.ndarray, np.ndarray, dict[str, Any]]:
    """Verify SHA-256 hashes and load a saved ``TabularCNN`` bundle safely."""
    root = Path(bundle_dir).resolve()
    record = load_bundle_manifest(root, label="bundle")
    paths = verify_artifacts(root, record.get("artifacts"), BUNDLE_FILES, label="bundle")
    with np.load(paths["scaler"], allow_pickle=False) as scaler:
        mean = scaler["mean"].copy()
        scale = scaler["scale"].copy()
    model = TabularCNN(
        input_dim=int(record["feature_count"]),
        dropout=float(record["selected_config"]["dropout"]),
    )
    model.load_state_dict(torch.load(paths["weights"], map_location="cpu", weights_only=True))
    model.eval()
    return model, mean, scale, record


def save_gbdt_bundle(
    estimator: HistGradientBoostingClassifier,
    output_dir: Path,
    *,
    baseline_bundle_dir: Path,
    manifest_sha256: str,
    input_dim: int,
    training_summary: dict[str, Any],
    model_version: str = "hist_gbdt_v1",
    evidence_stage: str = "candidate_exploratory",
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist a local hash-verified ``HistGradientBoostingClassifier`` bundle (ignored locally).

    Note: ``joblib`` uses pickle internally; this artifact stays strictly in
    gitignored ``models/sprint10/`` and is only loaded after SHA-256 verification.
    """
    out = Path(output_dir)
    base = Path(baseline_bundle_dir)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(base / BUNDLE_FILES["scaler"], out / BUNDLE_FILES["scaler"])
    shutil.copy2(base / BUNDLE_FILES["features"], out / BUNDLE_FILES["features"])
    model_path = out / GBDT_MODEL_FILENAME
    joblib.dump(estimator, model_path)
    artifact_map = {
        "scaler": BUNDLE_FILES["scaler"],
        "features": BUNDLE_FILES["features"],
        "model": GBDT_MODEL_FILENAME,
    }
    artifacts = {key: artifact_entry(out, filename) for key, filename in artifact_map.items()}
    record: dict[str, Any] = {
        "schema_version": 1,
        "model_version": model_version,
        "role": "ensemble_member_gbdt",
        "evidence_stage": evidence_stage,
        "baseline_frozen": False,
        "dataset": "ember2018",
        "feature_count": int(input_dim),
        "preprocessing": PREPROCESSING,
        "manifest_sha256": manifest_sha256,
        "baseline_bundle_sha256": sha256_file(base / "bundle.json"),
        "selected_config": {
            "architecture": "hist_gbdt",
            "differentiable": False,
            **training_summary["config"],
        },
        "training_summary": training_summary,
        "operating_threshold": 0.5,
        "seed": int(training_summary["config"]["seed"]),
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "artifacts": artifacts,
    }
    if extra_metadata:
        record.update(extra_metadata)
    write_json_atomic(out / "bundle.json", record)
    return record


def load_gbdt_bundle(
    bundle_dir: Path,
) -> tuple[HistGradientBoostingClassifier, np.ndarray, np.ndarray, dict[str, Any]]:
    """Verify SHA-256 hashes inside ``bundle_dir`` before loading the local joblib estimator."""
    root = Path(bundle_dir).resolve()
    record = load_bundle_manifest(root, label="gbdt bundle")
    paths = verify_artifacts(
        root,
        record.get("artifacts"),
        {
            "scaler": BUNDLE_FILES["scaler"],
            "features": BUNDLE_FILES["features"],
            "model": GBDT_MODEL_FILENAME,
        },
        label="gbdt bundle",
    )
    with np.load(paths["scaler"], allow_pickle=False) as scaler:
        mean = scaler["mean"].copy()
        scale = scaler["scale"].copy()
    estimator = joblib.load(paths["model"])
    return estimator, mean, scale, record

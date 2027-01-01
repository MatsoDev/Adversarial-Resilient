"""Papernot-style defensive distillation and gradient-masking diagnostics (Sprint 10).

Trains a teacher ``TabularMLP`` at elevated softmax temperature ``T`` (default
``20.0``), extracts soft probability targets ``sigmoid(z_teacher / T)``, trains
a student ``TabularMLP`` of identical architecture to match those soft targets
at temperature ``T``, and evaluates at inference temperature ``T=1.0``.

Also provides explicit gradient-norm diagnostics and a lightweight batched
logit-space CW-L2 probe so reports can directly verify whether defensive
distillation creates gradient masking against ``T=1`` cross-entropy attacks
while remaining vulnerable to margin/logit-based CW-L2 (Carlini & Wagner, 2017).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from src.config import SEED
from src.data.preprocessing import code_revision, sha256_file, write_json_atomic
from src.defenses.protocol import evaluate_classifier_on_arrays, predict_probabilities
from src.evaluation.binary import binary_metrics
from src.models.frozen import BUNDLE_FILES, PREPROCESSING
from src.models.tabular import TabularMLP
from src.utils.seed import set_seed


@dataclass(frozen=True)
class DistillationConfig:
    """Validated hyperparameters for binary Papernot defensive distillation."""

    temperature: float = 20.0
    teacher_epochs: int = 5
    student_epochs: int = 5
    batch_size: int = 256
    learning_rate: float = 5e-4
    weight_decay: float = 1e-2
    dropout: float = 0.2
    hidden: tuple[int, ...] = (1024, 512, 128)
    grad_clip: float = 1.0
    seed: int = SEED

    def __post_init__(self) -> None:
        if not np.isfinite(self.temperature) or self.temperature < 1.0:
            raise ValueError("temperature must be finite and >= 1.0")
        if type(self.teacher_epochs) is not int or not 1 <= self.teacher_epochs <= 200:
            raise ValueError("teacher_epochs must be an int in [1, 200]")
        if type(self.student_epochs) is not int or not 1 <= self.student_epochs <= 200:
            raise ValueError("student_epochs must be an int in [1, 200]")
        if type(self.batch_size) is not int or not 2 <= self.batch_size <= 4096:
            raise ValueError("batch_size must be an int in [2, 4096]")
        if not np.isfinite(self.learning_rate) or self.learning_rate <= 0:
            raise ValueError("learning_rate must be positive")
        if not np.isfinite(self.weight_decay) or self.weight_decay < 0:
            raise ValueError("weight_decay must be nonnegative")
        if not np.isfinite(self.dropout) or not 0.0 <= self.dropout < 1.0:
            raise ValueError("dropout must be in [0, 1)")
        if not self.hidden or any(type(w) is not int or w <= 0 for w in self.hidden):
            raise ValueError("hidden must contain positive integers")
        if not np.isfinite(self.grad_clip) or self.grad_clip <= 0:
            raise ValueError("grad_clip must be positive")


def _train_teacher_epoch_loop(
    model: TabularMLP,
    X_arr: np.ndarray,
    y_arr: np.ndarray,
    cfg: DistillationConfig,
    *,
    X_val: np.ndarray | None = None,
    y_val: np.ndarray | None = None,
) -> tuple[list[dict[str, Any]], float]:
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=cfg.learning_rate, weight_decay=cfg.weight_decay
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=cfg.teacher_epochs)
    criterion = nn.BCEWithLogitsLoss()
    rng = np.random.default_rng(cfg.seed)
    history: list[dict[str, Any]] = []
    started = time.perf_counter()

    for epoch in range(cfg.teacher_epochs):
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
            logits = model(xb)
            loss = criterion(logits, yb)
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
            probs = predict_probabilities(model, X_val, temperature=1.0)
            m = binary_metrics(np.asarray(y_val, dtype=np.int64), probs, 0.5)
            entry["val_accuracy"] = m["accuracy"]
            entry["val_f1"] = m["f1"]
            entry["val_fpr"] = m["false_positive_rate"]
        history.append(entry)
    return history, float(time.perf_counter() - started)


def _generate_soft_targets(
    teacher: TabularMLP,
    X_arr: np.ndarray,
    temperature: float,
    *,
    batch_size: int = 512,
) -> np.ndarray:
    """Compute teacher soft probability targets ``sigmoid(z / T)``."""
    teacher.eval()
    chunks: list[np.ndarray] = []
    with torch.inference_mode():
        for start in range(0, len(X_arr), batch_size):
            xb = torch.from_numpy(X_arr[start : start + batch_size])
            logits = teacher(xb)
            soft = torch.sigmoid(logits / float(temperature))
            chunks.append(soft.numpy().astype(np.float32))
    return np.concatenate(chunks, axis=0)


class DefensiveDistiller:
    """Teacher -> student binary defensive distillation at temperature ``T``."""

    def __init__(self, input_dim: int, config: DistillationConfig | None = None) -> None:
        self.input_dim = int(input_dim)
        self.config = config or DistillationConfig()
        set_seed(self.config.seed)
        self.teacher = TabularMLP(
            input_dim=self.input_dim,
            hidden=self.config.hidden,
            dropout=self.config.dropout,
        )
        set_seed(self.config.seed + 17)
        self.student = TabularMLP(
            input_dim=self.input_dim,
            hidden=self.config.hidden,
            dropout=self.config.dropout,
        )
        self.teacher_history: list[dict[str, Any]] = []
        self.student_history: list[dict[str, Any]] = []
        self.teacher_seconds: float = 0.0
        self.student_seconds: float = 0.0
        self.train_rows_used: int = 0
        self.soft_target_stats: dict[str, float] = {}

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        *,
        X_val: np.ndarray | None = None,
        y_val: np.ndarray | None = None,
    ) -> dict[str, Any]:
        """Train teacher, generate ``T``-softened labels, and train student at ``T``."""
        X_arr = np.asarray(X_train, dtype=np.float32)
        y_arr = np.asarray(y_train, dtype=np.float32)
        if (
            X_arr.ndim != 2
            or X_arr.shape[1] != self.input_dim
            or y_arr.ndim != 1
            or len(X_arr) != len(y_arr)
            or not np.isfinite(X_arr).all()
            or not np.isin(y_arr, [0.0, 1.0]).all()
        ):
            raise ValueError("Invalid distillation training arrays")

        self.train_rows_used = int(len(X_arr))
        set_seed(self.config.seed)
        self.teacher_history, self.teacher_seconds = _train_teacher_epoch_loop(
            self.teacher, X_arr, y_arr, self.config, X_val=X_val, y_val=y_val
        )
        self.teacher.eval()

        # Soft probability targets at temperature T (equivalent to softmax([0, z] / T)[:, 1]).
        T = float(self.config.temperature)
        soft_targets = _generate_soft_targets(self.teacher, X_arr, T)
        self.soft_target_stats = {
            "temperature": T,
            "mean": float(np.mean(soft_targets)),
            "std": float(np.std(soft_targets)),
            "min": float(np.min(soft_targets)),
            "max": float(np.max(soft_targets)),
            "mean_abs_distance_from_half": float(np.mean(np.abs(soft_targets - 0.5))),
        }

        # Train student to minimize T^2 * BCE(sigmoid(z_s / T), p_teacher_T).
        # The T^2 factor keeps gradient magnitude invariant across high T (Hinton/Papernot).
        set_seed(self.config.seed + 17)
        optimizer = torch.optim.AdamW(
            self.student.parameters(),
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay,
        )
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer, T_max=self.config.student_epochs
        )
        criterion = nn.BCEWithLogitsLoss()
        rng = np.random.default_rng(self.config.seed + 17)
        self.student_history = []
        s_start = time.perf_counter()

        for epoch in range(self.config.student_epochs):
            ep_start = time.perf_counter()
            order = rng.permutation(len(X_arr))
            losses: list[float] = []
            self.student.train()
            for start in range(0, len(order), self.config.batch_size):
                idx = order[start : start + self.config.batch_size]
                if len(idx) < 2:
                    continue
                xb = torch.from_numpy(X_arr[idx])
                tb = torch.from_numpy(soft_targets[idx])
                optimizer.zero_grad(set_to_none=True)
                loss = (T * T) * criterion(self.student(xb) / T, tb)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.student.parameters(), self.config.grad_clip)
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
                probs = predict_probabilities(self.student, X_val, temperature=1.0)
                m = binary_metrics(np.asarray(y_val, dtype=np.int64), probs, 0.5)
                entry["val_accuracy"] = m["accuracy"]
                entry["val_f1"] = m["f1"]
                entry["val_fpr"] = m["false_positive_rate"]
            self.student_history.append(entry)

        self.student_seconds = float(time.perf_counter() - s_start)
        self.student.eval()
        return {
            "config": {**asdict(self.config), "hidden": list(self.config.hidden)},
            "train_temperature": T,
            "inference_temperature": 1.0,
            "train_rows": self.train_rows_used,
            "teacher_seconds": self.teacher_seconds,
            "student_seconds": self.student_seconds,
            "total_seconds": float(self.teacher_seconds + self.student_seconds),
            "soft_target_stats": self.soft_target_stats,
            "teacher_history": self.teacher_history,
            "student_history": self.student_history,
        }

    def predict_teacher(self, X: np.ndarray, *, temperature: float = 1.0) -> np.ndarray:
        return predict_probabilities(self.teacher, X, temperature=temperature)

    def predict_student(self, X: np.ndarray, *, temperature: float = 1.0) -> np.ndarray:
        return predict_probabilities(self.student, X, temperature=temperature)

    def _save_one(
        self,
        model: TabularMLP,
        output_dir: Path,
        *,
        baseline_bundle_dir: Path,
        manifest_sha256: str,
        model_version: str,
        role: str,
        history: list[dict[str, Any]],
        training_seconds: float,
        evidence_stage: str,
        extra_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        out = Path(output_dir)
        base = Path(baseline_bundle_dir)
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base / BUNDLE_FILES["scaler"], out / BUNDLE_FILES["scaler"])
        shutil.copy2(base / BUNDLE_FILES["features"], out / BUNDLE_FILES["features"])
        torch.save(model.cpu().state_dict(), out / BUNDLE_FILES["weights"])
        artifacts = {}
        for key, filename in BUNDLE_FILES.items():
            fpath = out / filename
            artifacts[key] = {
                "file": filename,
                "size_bytes": fpath.stat().st_size,
                "sha256": sha256_file(fpath),
            }
        preprocessing_sha = hashlib.sha256(
            (PREPROCESSING + artifacts["scaler"]["sha256"]).encode()
        ).hexdigest()
        record: dict[str, Any] = {
            "schema_version": 1,
            "model_version": model_version,
            "defense": "defensive_distillation",
            "role": role,
            "status": "candidate_distilled",
            "evidence_stage": evidence_stage,
            "baseline_frozen": False,
            "dataset": "ember2018",
            "feature_count": self.input_dim,
            "preprocessing": PREPROCESSING,
            "preprocessing_sha256": preprocessing_sha,
            "feature_schema_sha256": artifacts["features"]["sha256"],
            "manifest_sha256": manifest_sha256,
            "baseline_bundle_sha256": sha256_file(base / "bundle.json"),
            "selected_config": {
                "architecture": "mlp",
                "hidden": list(self.config.hidden),
                "dropout": self.config.dropout,
            },
            "distillation": {
                "train_temperature": float(self.config.temperature),
                "inference_temperature": 1.0,
                "role": role,
            },
            "train_rows": self.train_rows_used,
            "training_seconds": float(training_seconds),
            "temperature": 1.0,
            "operating_threshold": 0.5,
            "seed": self.config.seed,
            "generated_at": datetime.now(UTC).isoformat(),
            "code_revision": code_revision(),
            "history": history,
            "artifacts": artifacts,
        }
        if extra_metadata:
            record.update(extra_metadata)
        write_json_atomic(out / "bundle.json", record)
        return record

    def save_bundles(
        self,
        teacher_dir: Path,
        student_dir: Path,
        *,
        baseline_bundle_dir: Path,
        manifest_sha256: str,
        evidence_stage: str = "candidate_exploratory",
        extra_metadata: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Save both teacher and student bundles with full SHA-256 provenance."""
        teacher_rec = self._save_one(
            self.teacher,
            teacher_dir,
            baseline_bundle_dir=baseline_bundle_dir,
            manifest_sha256=manifest_sha256,
            model_version="distilled_teacher_v1",
            role="distillation_teacher",
            history=self.teacher_history,
            training_seconds=self.teacher_seconds,
            evidence_stage=evidence_stage,
            extra_metadata=extra_metadata,
        )
        student_rec = self._save_one(
            self.student,
            student_dir,
            baseline_bundle_dir=baseline_bundle_dir,
            manifest_sha256=manifest_sha256,
            model_version="distilled_student_v1",
            role="distillation_student",
            history=self.student_history,
            training_seconds=self.student_seconds,
            evidence_stage=evidence_stage,
            extra_metadata={
                **(extra_metadata or {}),
                "teacher_bundle_sha256": sha256_file(Path(teacher_dir) / "bundle.json"),
                "soft_target_stats": self.soft_target_stats,
            },
        )
        return teacher_rec, student_rec


def load_distilled_bundle(
    bundle_dir: Path,
) -> tuple[TabularMLP, np.ndarray, np.ndarray, dict[str, Any]]:
    """Verify SHA-256 hashes and load a saved teacher or student ``TabularMLP`` bundle."""
    root = Path(bundle_dir).resolve()
    record = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    for key, filename in BUNDLE_FILES.items():
        entry = record["artifacts"][key]
        target = (root / filename).resolve()
        if (
            entry["file"] != filename
            or not target.is_relative_to(root)
            or not target.is_file()
            or sha256_file(target) != entry["sha256"]
        ):
            raise ValueError(f"Distilled bundle artifact verification failed: {filename}")
    with np.load(root / BUNDLE_FILES["scaler"], allow_pickle=False) as scaler:
        mean = scaler["mean"].copy()
        scale = scaler["scale"].copy()
    cfg = record["selected_config"]
    model = TabularMLP(
        input_dim=int(record["feature_count"]),
        hidden=tuple(cfg["hidden"]),
        dropout=float(cfg["dropout"]),
    )
    model.load_state_dict(
        torch.load(root / BUNDLE_FILES["weights"], map_location="cpu", weights_only=True)
    )
    model.eval()
    return model, mean, scale, record


def measure_gradient_stats(
    model: nn.Module,
    X: np.ndarray,
    y: np.ndarray,
    *,
    temperature: float = 1.0,
) -> dict[str, float]:
    """Measure input-gradient L2 norms of cross-entropy loss to detect vanishing gradients."""
    was_training = model.training
    model.eval()
    criterion = nn.BCEWithLogitsLoss(reduction="none")
    try:
        x_t = torch.from_numpy(np.asarray(X, dtype=np.float32)).detach().requires_grad_(True)
        y_t = torch.from_numpy(np.asarray(y, dtype=np.float32))
        loss = criterion(model(x_t).reshape(-1) / float(temperature), y_t).sum()
        grad = torch.autograd.grad(loss, x_t)[0].detach().numpy()
        norms = np.linalg.norm(grad, axis=1)
        return {
            "temperature": float(temperature),
            "mean_grad_l2": float(np.mean(norms)),
            "median_grad_l2": float(np.median(norms)),
            "max_grad_l2": float(np.max(norms)),
            "frac_below_1e6": float(np.mean(norms < 1e-6)),
            "frac_below_1e10": float(np.mean(norms < 1e-10)),
        }
    finally:
        if was_training:
            model.train()


def run_logit_cw_l2_probe(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    steps: int = 40,
    lr: float = 0.02,
    c: float = 1.0,
    confidence: float = 0.0,
    max_linf: float = 0.1,
    temperature: float = 1.0,
) -> dict[str, Any]:
    """Fast diagnostic unconstrained logit-margin CW-L2 probe (no softmax saturation).

    Optimizes ``||delta||_2^2 + c * relu(margin + confidence)`` directly on raw
    model logits (bypassing softmax/sigmoid saturation that masks gradients in
    high-temperature distillation), clipped softly to ``[-max_linf, +max_linf]``
    when ``max_linf`` is provided so norms stay comparable to L-inf checks.
    """
    was_training = model.training
    model.eval()
    started = time.perf_counter()
    try:
        x0 = torch.from_numpy(np.asarray(X_clean, dtype=np.float32))
        y_sign = torch.from_numpy(
            np.where(np.asarray(y, dtype=np.int64) == 1, 1.0, -1.0).astype(np.float32)
        )
        delta = torch.zeros_like(x0, requires_grad=True)
        opt = torch.optim.Adam([delta], lr=lr)
        for _ in range(steps):
            opt.zero_grad(set_to_none=True)
            eff_delta = torch.clamp(delta, -max_linf, max_linf) if max_linf is not None else delta
            logits = model(x0 + eff_delta).reshape(-1)
            # Signed margin > 0 means currently classified correctly; push <= -confidence.
            margin = y_sign * logits
            l2_sq = torch.sum(eff_delta * eff_delta, dim=1)
            cls_loss = torch.clamp(margin + confidence, min=0.0)
            loss = torch.mean(l2_sq + c * cls_loss)
            loss.backward()
            opt.step()
        with torch.no_grad():
            eff_delta = torch.clamp(delta, -max_linf, max_linf) if max_linf is not None else delta
            X_adv = (x0 + eff_delta).numpy().astype(np.float32)
    finally:
        if was_training:
            model.train()
    elapsed = float(time.perf_counter() - started)
    ev = evaluate_classifier_on_arrays(model, X_clean, y, X_adv, temperature=temperature)
    return {
        "probe": "unconstrained_logit_cw_l2_probe",
        "parameters": {
            "steps": int(steps),
            "lr": float(lr),
            "c": float(c),
            "confidence": float(confidence),
            "max_linf": None if max_linf is None else float(max_linf),
        },
        "metrics": ev["paired"],
        "classification": ev["classification"],
        "outcomes": ev["outcomes"],
        "runtime_seconds": elapsed,
    }

"""Madry-style adversarial training defense (Sprint 9: ``hardened_v1``).

Trains a ``TabularMLP`` on mixed clean + on-the-fly batched PGD perturbations
(plus optional precomputed train-split adversarial rows), reusing the exact
preprocessing/scaler coordinate space from the Phase 1 baseline bundle.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import torch
from torch import nn

from src.attacks.constraints import FeaturePolicy
from src.config import SEED
from src.data.preprocessing import code_revision, sha256_file, write_json_atomic
from src.defenses.protocol import predict_probabilities
from src.evaluation.binary import binary_metrics
from src.models.frozen import BUNDLE_FILES, PREPROCESSING
from src.models.tabular import TabularMLP
from src.utils.seed import set_seed


@dataclass(frozen=True)
class AdversarialTrainingConfig:
    """Validated hyperparameters for Madry-style adversarial training."""

    clean_ratio: float = 0.5
    eps_schedule: tuple[float, ...] = (0.01, 0.03, 0.05, 0.075, 0.1)
    pgd_steps: int = 5
    pgd_step_size: float | None = None
    random_start: bool = True
    constraint_mode: Literal["policy_scalar", "linf_box"] = "policy_scalar"
    epochs: int = 5
    batch_size: int = 256
    learning_rate: float = 3e-4
    weight_decay: float = 0.02
    dropout: float = 0.3
    hidden: tuple[int, ...] = (1024, 512, 128)
    grad_clip: float = 1.0
    seed: int = SEED

    def __post_init__(self) -> None:
        if not (0.0 <= self.clean_ratio <= 1.0) or not np.isfinite(self.clean_ratio):
            raise ValueError("clean_ratio must be finite in [0, 1]")
        if not self.eps_schedule or any(not np.isfinite(e) or e < 0 for e in self.eps_schedule):
            raise ValueError(
                "eps_schedule must be a nonempty sequence of finite nonnegative floats"
            )
        if type(self.pgd_steps) is not int or not 1 <= self.pgd_steps <= 100:
            raise ValueError("pgd_steps must be an int in [1, 100]")
        if self.pgd_step_size is not None and (
            not np.isfinite(self.pgd_step_size) or self.pgd_step_size <= 0
        ):
            raise ValueError("pgd_step_size must be positive and finite")
        if self.constraint_mode not in {"policy_scalar", "linf_box"}:
            raise ValueError("constraint_mode must be 'policy_scalar' or 'linf_box'")
        if type(self.epochs) is not int or not 1 <= self.epochs <= 200:
            raise ValueError("epochs must be an int in [1, 200]")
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

    def epsilon_for_epoch(self, epoch_index: int) -> float:
        """Return scheduled epsilon for zero-based ``epoch_index``."""
        if len(self.eps_schedule) == 1:
            return float(self.eps_schedule[0])
        if len(self.eps_schedule) == self.epochs:
            return float(self.eps_schedule[epoch_index])
        pos = epoch_index / max(self.epochs - 1, 1) * (len(self.eps_schedule) - 1)
        lo = int(np.floor(pos))
        hi = min(lo + 1, len(self.eps_schedule) - 1)
        frac = pos - lo
        return float((1.0 - frac) * self.eps_schedule[lo] + frac * self.eps_schedule[hi])


def policy_bounds_tensors(
    policy: FeaturePolicy,
    mean: np.ndarray,
    scale: np.ndarray,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Build standardized ``(mask, low, high)`` float32 tensors for fast batched PGD."""
    dim = len(mean)
    mask = torch.from_numpy(policy.mask.astype(np.float32)).reshape(1, dim)
    low = torch.full((1, dim), -1e6, dtype=torch.float32)
    high = torch.full((1, dim), 1e6, dtype=torch.float32)
    for feat in policy.record["features"]:
        idx = feat["index"]
        endpoints = np.array([feat["minimum"], feat["maximum"]], dtype=np.float64)
        z_ends = (np.sign(endpoints) * np.log1p(np.abs(endpoints)) - mean[idx]) / scale[idx]
        low[0, idx] = float(np.min(z_ends))
        high[0, idx] = float(np.max(z_ends))
    return mask, low, high


def pgd_batch(
    model: nn.Module,
    x_clean: torch.Tensor,
    y: torch.Tensor,
    *,
    epsilon: float,
    steps: int,
    step_size: float | None = None,
    random_start: bool = True,
    mask: torch.Tensor | None = None,
    low: torch.Tensor | None = None,
    high: torch.Tensor | None = None,
) -> torch.Tensor:
    """Fast batched PyTorch PGD in standardized model coordinates.

    When ``mask``/``low``/``high`` are supplied (``policy_scalar`` mode), every
    update is projected onto the modifiable feature mask, per-feature valid
    standardized bounds, and the ``[-epsilon, +epsilon]`` L-inf ball.
    """
    if epsilon <= 0 or len(x_clean) == 0:
        return x_clean.detach().clone()

    eff_step = (
        float(step_size) if step_size is not None else max(epsilon / max(steps, 1) * 1.5, 1e-4)
    )
    criterion = nn.BCEWithLogitsLoss()
    was_training = model.training
    model.eval()
    try:
        x0 = x_clean.detach()
        y_f = y.detach().float()
        if random_start:
            noise = torch.empty_like(x0).uniform_(-epsilon, epsilon)
            if mask is not None:
                noise = noise * mask
            x_adv = x0 + noise
        else:
            x_adv = x0.clone()
        if low is not None and high is not None:
            x_adv = torch.clamp(x_adv, min=low, max=high)
        delta0 = torch.clamp(x_adv - x0, -epsilon, epsilon)
        if mask is not None:
            delta0 = delta0 * mask
        x_adv = x0 + delta0

        for _ in range(steps):
            x_adv = x_adv.detach().requires_grad_(True)
            loss = criterion(model(x_adv).reshape(-1), y_f)
            grad = torch.autograd.grad(loss, x_adv)[0]
            step = eff_step * grad.sign()
            if mask is not None:
                step = step * mask
            x_next = x_adv.detach() + step
            delta = torch.clamp(x_next - x0, -epsilon, epsilon)
            if mask is not None:
                delta = delta * mask
            x_adv = x0 + delta
            if low is not None and high is not None:
                x_adv = torch.clamp(x_adv, min=low, max=high)
                # Ensure clamping preserves immutable coordinates and eps ball.
                delta = torch.clamp(x_adv - x0, -epsilon, epsilon)
                if mask is not None:
                    delta = delta * mask
                x_adv = x0 + delta
        return x_adv.detach()
    finally:
        if was_training:
            model.train()


class AdversarialTrainer:
    """``fit()`` / ``defend()`` wrapper for Madry-style adversarial training."""

    def __init__(
        self,
        input_dim: int,
        config: AdversarialTrainingConfig | None = None,
        *,
        policy: FeaturePolicy | None = None,
        scaler_mean: np.ndarray | None = None,
        scaler_scale: np.ndarray | None = None,
    ) -> None:
        self.input_dim = int(input_dim)
        self.config = config or AdversarialTrainingConfig()
        self.policy = policy
        self.mask: torch.Tensor | None = None
        self.low: torch.Tensor | None = None
        self.high: torch.Tensor | None = None
        if self.config.constraint_mode == "policy_scalar":
            if policy is None or scaler_mean is None or scaler_scale is None:
                raise ValueError(
                    "constraint_mode='policy_scalar' requires policy, scaler_mean, and scaler_scale"
                )
            self.mask, self.low, self.high = policy_bounds_tensors(
                policy, scaler_mean, scaler_scale
            )
        set_seed(self.config.seed)
        self.model = TabularMLP(
            input_dim=self.input_dim,
            hidden=self.config.hidden,
            dropout=self.config.dropout,
        )
        self.history: list[dict[str, Any]] = []
        self.training_seconds: float = 0.0
        self.precomputed_rows_used: int = 0
        self.train_rows_used: int = 0

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        *,
        X_val: np.ndarray | None = None,
        y_val: np.ndarray | None = None,
        precomputed_adv: np.ndarray | None = None,
        precomputed_y: np.ndarray | None = None,
        initial_state_dict: dict[str, torch.Tensor] | None = None,
    ) -> dict[str, Any]:
        """Train on mixed clean + on-the-fly PGD (+ optional train-split precomputed adv rows)."""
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
            raise ValueError("Invalid training arrays")

        pre_X: np.ndarray | None = None
        pre_y: np.ndarray | None = None
        if precomputed_adv is not None:
            if precomputed_y is None:
                raise ValueError("precomputed_y is required when precomputed_adv is supplied")
            pre_X = np.asarray(precomputed_adv, dtype=np.float32)
            pre_y = np.asarray(precomputed_y, dtype=np.float32)
            if (
                pre_X.ndim != 2
                or pre_X.shape[1] != self.input_dim
                or pre_y.ndim != 1
                or len(pre_X) != len(pre_y)
                or not np.isfinite(pre_X).all()
                or not np.isin(pre_y, [0.0, 1.0]).all()
            ):
                raise ValueError("Invalid precomputed adversarial arrays")
            self.precomputed_rows_used = int(len(pre_X))

        self.train_rows_used = int(len(X_arr))
        set_seed(self.config.seed)
        if initial_state_dict is not None:
            self.model.load_state_dict(initial_state_dict)

        rng = np.random.default_rng(self.config.seed)
        optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay,
        )
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=self.config.epochs)
        criterion = nn.BCEWithLogitsLoss()
        bs = self.config.batch_size
        started = time.perf_counter()
        self.history = []

        for epoch in range(self.config.epochs):
            epoch_start = time.perf_counter()
            eps = self.config.epsilon_for_epoch(epoch)
            order = rng.permutation(len(X_arr))
            losses: list[float] = []
            self.model.train()

            for start in range(0, len(order), bs):
                batch_idx = order[start : start + bs]
                if len(batch_idx) < 2:
                    continue
                xb = torch.from_numpy(X_arr[batch_idx])
                yb = torch.from_numpy(y_arr[batch_idx])
                n_clean = int(round(len(xb) * self.config.clean_ratio))
                n_adv = len(xb) - n_clean

                parts_x: list[torch.Tensor] = []
                parts_y: list[torch.Tensor] = []
                if n_clean > 0:
                    parts_x.append(xb[:n_clean])
                    parts_y.append(yb[:n_clean])
                if n_adv > 0:
                    x_adv = pgd_batch(
                        self.model,
                        xb[n_clean:],
                        yb[n_clean:],
                        epsilon=eps,
                        steps=self.config.pgd_steps,
                        step_size=self.config.pgd_step_size,
                        random_start=self.config.random_start,
                        mask=self.mask,
                        low=self.low,
                        high=self.high,
                    )
                    parts_x.append(x_adv)
                    parts_y.append(yb[n_clean:])
                if pre_X is not None and pre_y is not None and len(pre_X) > 0:
                    take = min(max(bs // 8, 1), len(pre_X))
                    pidx = rng.integers(0, len(pre_X), size=take)
                    parts_x.append(torch.from_numpy(pre_X[pidx]))
                    parts_y.append(torch.from_numpy(pre_y[pidx]))

                x_mix = torch.cat(parts_x, dim=0)
                y_mix = torch.cat(parts_y, dim=0)
                optimizer.zero_grad(set_to_none=True)
                loss = criterion(self.model(x_mix), y_mix)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), self.config.grad_clip)
                optimizer.step()
                losses.append(float(loss.item()))

            scheduler.step()
            entry: dict[str, Any] = {
                "epoch": epoch + 1,
                "epsilon": float(eps),
                "train_loss": float(np.mean(losses)) if losses else 0.0,
                "lr": float(optimizer.param_groups[0]["lr"]),
                "epoch_seconds": float(time.perf_counter() - epoch_start),
            }
            if X_val is not None and y_val is not None:
                val_probs = predict_probabilities(self.model, X_val)
                val_metrics = binary_metrics(np.asarray(y_val, dtype=np.int64), val_probs, 0.5)
                entry["val_accuracy"] = val_metrics["accuracy"]
                entry["val_f1"] = val_metrics["f1"]
                entry["val_fpr"] = val_metrics["false_positive_rate"]
            self.history.append(entry)

        self.training_seconds = float(time.perf_counter() - started)
        self.model.eval()
        return {
            "train_rows": self.train_rows_used,
            "precomputed_adv_rows": self.precomputed_rows_used,
            "training_seconds": self.training_seconds,
            "history": self.history,
        }

    def defend(self, X: np.ndarray) -> np.ndarray:
        """Predict malicious-class probabilities on standardized EMBER features."""
        return predict_probabilities(self.model, X, temperature=1.0)

    def save_bundle(
        self,
        output_dir: Path,
        *,
        baseline_bundle_dir: Path,
        manifest_sha256: str,
        model_version: str = "hardened_v1",
        evidence_stage: str = "candidate_exploratory",
        extra_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Persist weights, reused scaler/features, and SHA-256 provenance manifest."""
        out = Path(output_dir)
        base = Path(baseline_bundle_dir)
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base / BUNDLE_FILES["scaler"], out / BUNDLE_FILES["scaler"])
        shutil.copy2(base / BUNDLE_FILES["features"], out / BUNDLE_FILES["features"])
        weights_path = out / BUNDLE_FILES["weights"]
        torch.save(self.model.cpu().state_dict(), weights_path)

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
            "defense": "madry_adversarial_training",
            "status": "candidate_hardened",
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
            "training_config": {
                **asdict(self.config),
                "eps_schedule": [float(e) for e in self.config.eps_schedule],
                "hidden": list(self.config.hidden),
            },
            "train_rows": self.train_rows_used,
            "precomputed_adv_rows": self.precomputed_rows_used,
            "training_seconds": self.training_seconds,
            "temperature": 1.0,
            "operating_threshold": 0.5,
            "seed": self.config.seed,
            "generated_at": datetime.now(UTC).isoformat(),
            "code_revision": code_revision(),
            "history": self.history,
            "artifacts": artifacts,
        }
        if extra_metadata:
            record.update(extra_metadata)
        write_json_atomic(out / "bundle.json", record)
        return record


def load_hardened_bundle(
    bundle_dir: Path,
) -> tuple[nn.Module, np.ndarray, np.ndarray, dict[str, Any]]:
    """Verify SHA-256 hashes and load a Sprint 9+ hardened model bundle safely."""
    root = Path(bundle_dir).resolve()
    manifest_path = root / "bundle.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing bundle manifest: {manifest_path}")
    record = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key, filename in BUNDLE_FILES.items():
        entry = record["artifacts"][key]
        if entry["file"] != filename:
            raise ValueError(f"Unexpected bundle artifact path for {key}")
        target = (root / filename).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise ValueError(f"Missing bundle artifact: {filename}")
        if sha256_file(target) != entry["sha256"]:
            raise ValueError(f"SHA-256 mismatch for bundle artifact: {filename}")
    with np.load(root / BUNDLE_FILES["scaler"], allow_pickle=False) as scaler:
        mean = scaler["mean"].copy()
        scale = scaler["scale"].copy()
    cfg = record["selected_config"]
    model = TabularMLP(
        input_dim=record["feature_count"],
        hidden=tuple(cfg["hidden"]),
        dropout=cfg["dropout"],
    )
    model.load_state_dict(
        torch.load(root / BUNDLE_FILES["weights"], map_location="cpu", weights_only=True)
    )
    model.eval()
    return model, mean, scale, record

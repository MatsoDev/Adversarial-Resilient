"""Pickle-free adversarial input detector using sanitizer residuals (Sprint 11).

Trains a lightweight PyTorch ``DetectorMLP`` (persisted via JSON + NPZ with
``allow_pickle=False`` + ``weights_only=True`` `.pt`) to distinguish clean inputs
from adversarial perturbations using:

- Global residual statistics between raw standardized input ``x`` and sanitized
  output ``S(x)`` (L1, L2, L∞, L0 counts at multiple tolerances, quantiles,
  crest factor, adjacent-diff std).
- Bound-violation counts against train-fit percentile and IQR bounds.
- Per-stage residual norms for each configured stage (e.g., ``clip``,
  ``iqr_clamp``, ``squeeze``, ``dae``).
- Input vs sanitized distribution summaries (L2, L∞, mean, std, deltas).
- Optional classifier-assisted features (``p_raw``, ``p_san``, logit/entropy
  shifts, and feature-squeezing prediction discrepancy ``|p_raw - p_san|``) for
  offline ablation. The default standalone API detector uses ``sanitizer_only``
  so ``POST /detect`` remains completely independent of any frozen/candidate
  classifier weights.

An adversarial alert indicates unusual perturbation/residual structure — it
does **not** prove a sample is malware.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import torch
from sklearn.metrics import roc_auc_score, roc_curve
from torch import nn

from src.config import SEED
from src.data.preprocessing import code_revision, sha256_file, write_json_atomic
from src.defenses.sanitizer import InputSanitizer
from src.evaluation.binary import binary_metrics
from src.utils.seed import set_seed

DETECTOR_VERSION = "detector_v1"
DETECTOR_ADVISORY = "An adversarial alert does not prove malware."
MANIFEST_FILENAME = "detector.json"
SCALER_FILENAME = "detector_scaler.npz"
WEIGHTS_FILENAME = "detector_weights.pt"
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_BYTES = 32 * 1024 * 1024


class DetectorMLP(nn.Module):
    """Tiny CPU binary classifier outputting an adversarial-vs-clean logit."""

    def __init__(
        self,
        input_dim: int,
        hidden: tuple[int, ...] = (64, 32),
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        if input_dim <= 0 or not hidden or any(w <= 0 for w in hidden):
            raise ValueError("DetectorMLP requires positive input and hidden dimensions")
        layers: list[nn.Module] = []
        prev = input_dim
        for width in hidden:
            layers.extend([nn.Linear(prev, width), nn.LayerNorm(width), nn.ReLU()])
            if dropout > 0:
                layers.append(nn.Dropout(dropout))
            prev = width
        layers.append(nn.Linear(prev, 1))
        self.net = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)


@dataclass(frozen=True)
class DetectorConfig:
    """Validated hyperparameters for ``AdversarialDetector``."""

    feature_mode: Literal["sanitizer_only", "sanitizer_plus_classifier"] = "sanitizer_only"
    hidden: tuple[int, ...] = (64, 32)
    dropout: float = 0.1
    epochs: int = 25
    batch_size: int = 128
    learning_rate: float = 2e-3
    weight_decay: float = 1e-3
    target_fpr: float = 0.05
    seed: int = SEED
    version: str = DETECTOR_VERSION

    def __post_init__(self) -> None:
        if self.feature_mode not in {"sanitizer_only", "sanitizer_plus_classifier"}:
            raise ValueError("feature_mode must be 'sanitizer_only' or 'sanitizer_plus_classifier'")
        if not self.hidden or any(w <= 0 for w in self.hidden):
            raise ValueError("hidden must contain positive integers")
        if not np.isfinite(self.dropout) or not 0.0 <= self.dropout < 1.0:
            raise ValueError("dropout must be in [0, 1)")
        if self.epochs < 1 or self.epochs > 500:
            raise ValueError("epochs must be in [1, 500]")
        if self.batch_size < 2 or self.batch_size > 4096:
            raise ValueError("batch_size must be in [2, 4096]")
        if not np.isfinite(self.learning_rate) or self.learning_rate <= 0:
            raise ValueError("learning_rate must be positive")
        if not np.isfinite(self.weight_decay) or self.weight_decay < 0:
            raise ValueError("weight_decay must be nonnegative")
        if not np.isfinite(self.target_fpr) or not 0.0 < self.target_fpr < 1.0:
            raise ValueError("target_fpr must be in (0, 1)")


def _binary_entropy(probs: np.ndarray) -> np.ndarray:
    p = np.clip(probs, 1e-6, 1.0 - 1e-6)
    return -(p * np.log(p) + (1.0 - p) * np.log(1.0 - p))


def _safe_logit(probs: np.ndarray) -> np.ndarray:
    p = np.clip(probs, 1e-6, 1.0 - 1e-6)
    return np.log(p / (1.0 - p))


def extract_detector_features(
    X_raw: np.ndarray,
    sanitizer: InputSanitizer,
    *,
    feature_mode: Literal["sanitizer_only", "sanitizer_plus_classifier"] = "sanitizer_only",
    predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    batch_size: int = 512,
) -> tuple[np.ndarray, list[str], np.ndarray]:
    """Compute compact detector features and return ``(features, names, X_san)``."""
    arr = np.asarray(X_raw, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[0] == 0 or not np.isfinite(arr).all():
        raise ValueError("Expected nonempty finite 2D feature matrix")
    x_san, stage_deltas = sanitizer.transform_stages(arr, batch_size=batch_size)
    dim = float(arr.shape[1])

    x64 = arr.astype(np.float64)
    s64 = x_san.astype(np.float64)
    res = x64 - s64
    abs_res = np.abs(res)

    l1 = np.sum(abs_res, axis=1)
    l2 = np.linalg.norm(res, ord=2, axis=1)
    linf = np.max(abs_res, axis=1)
    mean_abs = np.mean(abs_res, axis=1)
    std_res = np.std(res, axis=1)
    median_abs = np.median(abs_res, axis=1)
    p90_abs = np.percentile(abs_res, 90.0, axis=1)
    p99_abs = np.percentile(abs_res, 99.0, axis=1)
    mse = np.mean(res * res, axis=1)
    crest = linf / (mean_abs + 1e-8)
    linf_to_l2 = linf / (l2 + 1e-8)
    diff_std = np.std(np.diff(res, axis=1), axis=1) if arr.shape[1] > 1 else np.zeros(len(arr))

    l0_1e6 = np.sum(abs_res > 1e-6, axis=1) / dim
    l0_1e3 = np.sum(abs_res > 1e-3, axis=1) / dim
    l0_1e2 = np.sum(abs_res > 1e-2, axis=1) / dim
    l0_5e2 = np.sum(abs_res > 0.05, axis=1) / dim
    l0_1e1 = np.sum(abs_res > 0.1, axis=1) / dim

    x_l2 = np.linalg.norm(x64, ord=2, axis=1)
    s_l2 = np.linalg.norm(s64, ord=2, axis=1)
    x_linf = np.max(np.abs(x64), axis=1)
    s_linf = np.max(np.abs(s64), axis=1)
    x_std = np.std(x64, axis=1)
    s_std = np.std(s64, axis=1)

    cols: list[np.ndarray] = [
        l1,
        l2,
        linf,
        mean_abs,
        std_res,
        median_abs,
        p90_abs,
        p99_abs,
        mse,
        crest,
        linf_to_l2,
        diff_std,
        l0_1e6,
        l0_1e3,
        l0_1e2,
        l0_5e2,
        l0_1e1,
        x_l2,
        s_l2,
        x_l2 - s_l2,
        x_linf,
        s_linf,
        x_linf - s_linf,
        x_std,
        s_std,
        x_std - s_std,
    ]
    names: list[str] = [
        "res_l1",
        "res_l2",
        "res_linf",
        "res_mean_abs",
        "res_std",
        "res_median_abs",
        "res_p90_abs",
        "res_p99_abs",
        "res_mse",
        "res_crest_factor",
        "res_linf_to_l2",
        "res_adj_diff_std",
        "res_l0_frac_1e6",
        "res_l0_frac_1e3",
        "res_l0_frac_1e2",
        "res_l0_frac_5e2",
        "res_l0_frac_1e1",
        "raw_l2",
        "san_l2",
        "delta_l2",
        "raw_linf",
        "san_linf",
        "delta_linf",
        "raw_std",
        "san_std",
        "delta_std",
    ]

    # Bound-violation fractions against clean train-fit bounds.
    if sanitizer.clip_low is not None and sanitizer.clip_high is not None:
        clip_viol = np.sum(
            (arr < sanitizer.clip_low.reshape(1, -1)) | (arr > sanitizer.clip_high.reshape(1, -1)),
            axis=1,
        )
        cols.append(clip_viol / dim)
        names.append("clip_violation_frac")
    if sanitizer.iqr_low is not None and sanitizer.iqr_high is not None:
        iqr_viol = np.sum(
            (arr < sanitizer.iqr_low.reshape(1, -1)) | (arr > sanitizer.iqr_high.reshape(1, -1)),
            axis=1,
        )
        cols.append(iqr_viol / dim)
        names.append("iqr_violation_frac")

    # Per-stage residual signatures (critical for separating squeeze vs clip vs DAE shifts).
    for stage in sanitizer.config.stages:
        d = stage_deltas[stage].astype(np.float64)
        ad = np.abs(d)
        cols.extend(
            [
                np.sum(ad, axis=1),
                np.linalg.norm(d, ord=2, axis=1),
                np.max(ad, axis=1),
                np.std(d, axis=1),
                np.sum(ad > 1e-6, axis=1) / dim,
                np.percentile(ad, 95.0, axis=1),
            ]
        )
        names.extend(
            [
                f"stage_{stage}_l1",
                f"stage_{stage}_l2",
                f"stage_{stage}_linf",
                f"stage_{stage}_std",
                f"stage_{stage}_l0_frac",
                f"stage_{stage}_p95_abs",
            ]
        )

    if feature_mode == "sanitizer_plus_classifier":
        if predict_proba_fn is None:
            raise ValueError(
                "predict_proba_fn is required when feature_mode='sanitizer_plus_classifier'"
            )
        p_raw = np.clip(np.asarray(predict_proba_fn(arr), dtype=np.float64).reshape(-1), 0.0, 1.0)
        p_san = np.clip(np.asarray(predict_proba_fn(x_san), dtype=np.float64).reshape(-1), 0.0, 1.0)
        if len(p_raw) != len(arr) or len(p_san) != len(arr):
            raise ValueError("predict_proba_fn returned unexpected length")
        if not (np.isfinite(p_raw).all() and np.isfinite(p_san).all()):
            raise ValueError("predict_proba_fn returned nonfinite probabilities")
        ent_raw = _binary_entropy(p_raw)
        ent_san = _binary_entropy(p_san)
        log_raw = _safe_logit(p_raw)
        log_san = _safe_logit(p_san)
        cols.extend(
            [
                p_raw,
                p_san,
                np.abs(p_raw - p_san),
                np.abs(p_raw - 0.5),
                np.abs(p_san - 0.5),
                ent_raw,
                ent_san,
                np.abs(ent_raw - ent_san),
                np.abs(log_raw),
                np.abs(log_san),
                np.abs(log_raw - log_san),
            ]
        )
        names.extend(
            [
                "clf_p_raw",
                "clf_p_san",
                "clf_p_diff_abs",
                "clf_margin_raw",
                "clf_margin_san",
                "clf_entropy_raw",
                "clf_entropy_san",
                "clf_entropy_diff_abs",
                "clf_abs_logit_raw",
                "clf_abs_logit_san",
                "clf_logit_diff_abs",
            ]
        )

    features = np.column_stack(cols).astype(np.float32)
    if not np.isfinite(features).all():
        raise ValueError("Detector feature extraction produced nonfinite values")
    return features, names, x_san


class AdversarialDetector:
    """Binary adversarial-input detector backed by a tiny pickle-free ``DetectorMLP``."""

    def __init__(self, config: DetectorConfig | None = None) -> None:
        self.config = config or DetectorConfig()
        self.model: DetectorMLP | None = None
        self.feature_names: list[str] = []
        self.feature_mean: np.ndarray | None = None
        self.feature_std: np.ndarray | None = None
        self.threshold: float = 0.5
        self.calibration_fpr: float | None = None
        self.calibration_tpr: float | None = None
        self.fit_seconds: float = 0.0
        self.train_clean_rows: int = 0
        self.train_adv_rows: int = 0
        self.history: list[dict[str, Any]] = []
        self.sanitizer_stages: tuple[str, ...] = ()
        self._fitted = False

    @property
    def version(self) -> str:
        return self.config.version

    @property
    def is_fitted(self) -> bool:
        return self._fitted

    def _require_fitted(self) -> None:
        if (
            not self._fitted
            or self.model is None
            or self.feature_mean is None
            or self.feature_std is None
        ):
            raise RuntimeError("AdversarialDetector must be fitted or loaded before use")

    def _standardize(self, feats: np.ndarray) -> np.ndarray:
        assert self.feature_mean is not None and self.feature_std is not None
        z = (feats - self.feature_mean) / self.feature_std
        return np.clip(z, -20.0, 20.0).astype(np.float32)

    def fit(
        self,
        X_clean_train: np.ndarray,
        X_adv_train: np.ndarray,
        *,
        sanitizer: InputSanitizer,
        X_clean_cal: np.ndarray | None = None,
        X_adv_cal: np.ndarray | None = None,
        predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
        target_fpr: float | None = None,
    ) -> AdversarialDetector:
        """Train on train-split clean + adversarial features and calibrate threshold."""
        set_seed(self.config.seed)
        started = time.perf_counter()
        eff_target_fpr = float(self.config.target_fpr if target_fpr is None else target_fpr)
        if not 0.0 < eff_target_fpr < 1.0:
            raise ValueError("target_fpr must be in (0, 1)")

        f_clean, names, _ = extract_detector_features(
            X_clean_train,
            sanitizer,
            feature_mode=self.config.feature_mode,
            predict_proba_fn=predict_proba_fn,
        )
        f_adv, adv_names, _ = extract_detector_features(
            X_adv_train,
            sanitizer,
            feature_mode=self.config.feature_mode,
            predict_proba_fn=predict_proba_fn,
        )
        if names != adv_names:
            raise ValueError("Detector feature mismatch between clean and adversarial inputs")
        self.feature_names = names
        self.sanitizer_stages = tuple(sanitizer.config.stages)
        self.train_clean_rows = int(len(f_clean))
        self.train_adv_rows = int(len(f_adv))

        X_all = np.concatenate([f_clean, f_adv], axis=0)
        y_all = np.concatenate(
            [np.zeros(len(f_clean), dtype=np.float32), np.ones(len(f_adv), dtype=np.float32)],
            axis=0,
        )
        mean = np.mean(X_all.astype(np.float64), axis=0)
        std = np.std(X_all.astype(np.float64), axis=0)
        safe_std = np.where(std > 1e-8, std, 1.0)
        self.feature_mean = mean.astype(np.float32)
        self.feature_std = safe_std.astype(np.float32)

        Z_all = self._standardize(X_all)
        in_dim = Z_all.shape[1]
        model = DetectorMLP(
            input_dim=in_dim,
            hidden=self.config.hidden,
            dropout=self.config.dropout,
        )
        # Class-balanced BCE so clean/adv ratio shifts do not distort threshold behavior.
        pos_weight = torch.tensor([len(f_clean) / max(len(f_adv), 1)], dtype=torch.float32)
        criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay,
        )
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=self.config.epochs)
        rng = np.random.default_rng(self.config.seed)
        history: list[dict[str, Any]] = []

        for epoch in range(self.config.epochs):
            order = rng.permutation(len(Z_all))
            losses: list[float] = []
            model.train()
            for start in range(0, len(order), self.config.batch_size):
                idx = order[start : start + self.config.batch_size]
                if len(idx) < 2:
                    continue
                xb = torch.from_numpy(Z_all[idx])
                yb = torch.from_numpy(y_all[idx])
                optimizer.zero_grad(set_to_none=True)
                loss = criterion(model(xb), yb)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                losses.append(float(loss.item()))
            scheduler.step()
            history.append({"epoch": epoch + 1, "loss": float(np.mean(losses)) if losses else 0.0})

        model.eval()
        self.model = model
        self.history = history
        self._fitted = True

        # Calibrate operating threshold on a dedicated train-derived slice (never val cohort!).
        cal_clean = X_clean_cal if X_clean_cal is not None else X_clean_train
        cal_clean_scores = self.predict_score(
            cal_clean, sanitizer=sanitizer, predict_proba_fn=predict_proba_fn
        )
        # Strict upper-tail quantile targeting FPR <= target_fpr without peeking at attacks.
        thresh = float(np.quantile(cal_clean_scores, 1.0 - eff_target_fpr))
        thresh = float(np.clip(thresh, 1e-6, 1.0 - 1e-6))
        self.threshold = thresh
        self.calibration_fpr = float(np.mean(cal_clean_scores >= thresh))
        if X_adv_cal is not None:
            cal_adv_scores = self.predict_score(
                X_adv_cal, sanitizer=sanitizer, predict_proba_fn=predict_proba_fn
            )
            self.calibration_tpr = float(np.mean(cal_adv_scores >= thresh))
        else:
            self.calibration_tpr = None

        self.fit_seconds = float(time.perf_counter() - started)
        return self

    def predict_score(
        self,
        X: np.ndarray,
        *,
        sanitizer: InputSanitizer,
        predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
        batch_size: int = 512,
    ) -> np.ndarray:
        """Return continuous adversarial scores in ``[0, 1]``."""
        self._require_fitted()
        assert self.model is not None
        feats, names, _ = extract_detector_features(
            X,
            sanitizer,
            feature_mode=self.config.feature_mode,
            predict_proba_fn=predict_proba_fn,
            batch_size=batch_size,
        )
        if names != self.feature_names:
            raise ValueError("Sanitizer stages do not match detector training features")
        Z = self._standardize(feats)
        was_training = self.model.training
        self.model.eval()
        chunks: list[np.ndarray] = []
        try:
            with torch.inference_mode():
                for start in range(0, len(Z), batch_size):
                    xb = torch.from_numpy(Z[start : start + batch_size])
                    probs = torch.sigmoid(self.model(xb))
                    chunks.append(probs.numpy().astype(np.float64))
        finally:
            if was_training:
                self.model.train()
        scores = np.concatenate(chunks, axis=0)
        if not np.isfinite(scores).all():
            raise ValueError("Detector produced nonfinite scores")
        return scores

    def detect(
        self,
        X: np.ndarray,
        *,
        sanitizer: InputSanitizer,
        predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    ) -> dict[str, Any]:
        """Run sanitizer + detector and return explicit alert/advisory payload."""
        scores = self.predict_score(X, sanitizer=sanitizer, predict_proba_fn=predict_proba_fn)
        alerts = scores >= self.threshold
        return {
            "detector_version": self.version,
            "detector_status": "available",
            "detector_threshold": float(self.threshold),
            "detector_score": float(np.max(scores)),
            "detector_alert": bool(np.any(alerts)),
            "detections": [
                {"score": float(s), "alert": bool(a)} for s, a in zip(scores, alerts, strict=True)
            ],
            "advisory": DETECTOR_ADVISORY,
        }

    def evaluate(
        self,
        X_clean: np.ndarray,
        X_adv: np.ndarray,
        *,
        sanitizer: InputSanitizer,
        predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
        max_roc_points: int = 80,
    ) -> dict[str, Any]:
        """Evaluate detector ROC-AUC, TPR, clean FPR, and sampled ROC curve points."""
        clean_scores = self.predict_score(
            X_clean, sanitizer=sanitizer, predict_proba_fn=predict_proba_fn
        )
        adv_scores = self.predict_score(
            X_adv, sanitizer=sanitizer, predict_proba_fn=predict_proba_fn
        )
        y = np.concatenate(
            [np.zeros(len(clean_scores), dtype=np.int64), np.ones(len(adv_scores), dtype=np.int64)]
        )
        scores = np.concatenate([clean_scores, adv_scores])
        cls = binary_metrics(y, scores, self.threshold)
        auc = float(roc_auc_score(y, scores))
        fpr_arr, tpr_arr, _ = roc_curve(y, scores, drop_intermediate=True)
        # Always preserve exact endpoints and the last point of each constant-FPR segment
        # (e.g. (0.0, 1.0) on perfect-AUC curves) before uniform downsampling.
        must_keep = {0, len(fpr_arr) - 1}
        for i in range(1, len(fpr_arr)):
            if fpr_arr[i] != fpr_arr[i - 1]:
                must_keep.add(i - 1)
                must_keep.add(i)
        if len(fpr_arr) > max_roc_points:
            sampled = set(np.linspace(0, len(fpr_arr) - 1, max_roc_points).astype(int).tolist())
            keep_idx = np.array(sorted(must_keep | sampled), dtype=int)
            if len(keep_idx) > max_roc_points and len(must_keep) <= max_roc_points:
                # Prioritize exact corner transitions if union exceeds budget slightly.
                extra = sorted(sampled - must_keep)
                n_extra = max_roc_points - len(must_keep)
                if n_extra > 0 and extra:
                    pick = np.linspace(0, len(extra) - 1, n_extra).astype(int)
                    keep_idx = np.array(sorted(must_keep | {extra[j] for j in pick}), dtype=int)
                else:
                    keep_idx = np.array(sorted(must_keep), dtype=int)
            fpr_pts = fpr_arr[keep_idx]
            tpr_pts = tpr_arr[keep_idx]
        else:
            fpr_pts = fpr_arr
            tpr_pts = tpr_arr
        return {
            "n_clean": int(len(clean_scores)),
            "n_adv": int(len(adv_scores)),
            "threshold": float(self.threshold),
            "roc_auc": auc,
            "tpr": float(np.mean(adv_scores >= self.threshold)),
            "fpr": float(np.mean(clean_scores >= self.threshold)),
            "precision": cls["precision"],
            "f1": cls["f1"],
            "accuracy": cls["accuracy"],
            "confusion_matrix": cls["confusion_matrix"],
            "clean_score_mean": float(np.mean(clean_scores)),
            "clean_score_p95": float(np.percentile(clean_scores, 95)),
            "adv_score_mean": float(np.mean(adv_scores)),
            "adv_score_median": float(np.median(adv_scores)),
            "roc_curve": {
                "fpr": [float(v) for v in fpr_pts],
                "tpr": [float(v) for v in tpr_pts],
            },
        }

    def save(
        self,
        output_dir: Path,
        *,
        sanitizer_manifest_sha256: str | None = None,
        preprocessing_sha256: str | None = None,
        feature_schema_sha256: str | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Persist detector manifest, scaler NPZ, and ``weights_only=True`` state dict."""
        self._require_fitted()
        assert (
            self.model is not None
            and self.feature_mean is not None
            and self.feature_std is not None
        )
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        scaler_path = out / SCALER_FILENAME
        weights_path = out / WEIGHTS_FILENAME
        np.savez(
            scaler_path,
            mean=self.feature_mean,
            scale=self.feature_std,
        )
        torch.save(self.model.cpu().state_dict(), weights_path)

        artifacts = {
            "scaler": {
                "file": SCALER_FILENAME,
                "size_bytes": scaler_path.stat().st_size,
                "sha256": sha256_file(scaler_path),
            },
            "weights": {
                "file": WEIGHTS_FILENAME,
                "size_bytes": weights_path.stat().st_size,
                "sha256": sha256_file(weights_path),
            },
        }
        record: dict[str, Any] = {
            "schema_version": 1,
            "detector_version": self.config.version,
            "architecture": "detector_mlp",
            "feature_mode": self.config.feature_mode,
            "feature_count": int(len(self.feature_names)),
            "feature_names": list(self.feature_names),
            "sanitizer_stages": list(self.sanitizer_stages),
            "sanitizer_manifest_sha256": sanitizer_manifest_sha256,
            "preprocessing_sha256": preprocessing_sha256,
            "feature_schema_sha256": feature_schema_sha256,
            "threshold": float(self.threshold),
            "target_fpr": float(self.config.target_fpr),
            "calibration_fpr": self.calibration_fpr,
            "calibration_tpr": self.calibration_tpr,
            "train_clean_rows": int(self.train_clean_rows),
            "train_adv_rows": int(self.train_adv_rows),
            "fit_seconds": float(self.fit_seconds),
            "advisory": DETECTOR_ADVISORY,
            "config": {
                **asdict(self.config),
                "hidden": list(self.config.hidden),
            },
            "generated_at": datetime.now(UTC).isoformat(),
            "code_revision": code_revision(),
            "artifacts": artifacts,
        }
        if extra_metadata:
            record.update(extra_metadata)
        write_json_atomic(out / MANIFEST_FILENAME, record)
        return record

    @classmethod
    def load(cls, bundle_dir: Path) -> tuple[AdversarialDetector, dict[str, Any]]:
        """Verify SHA-256 hashes and safely load a persisted ``AdversarialDetector``."""
        root = Path(bundle_dir).resolve()
        manifest_path = (root / MANIFEST_FILENAME).resolve()
        if not manifest_path.is_relative_to(root) or not manifest_path.is_file():
            raise FileNotFoundError(f"Missing detector manifest in {bundle_dir}")
        if manifest_path.stat().st_size > MAX_MANIFEST_BYTES:
            raise ValueError("Oversized detector manifest")
        record = json.loads(manifest_path.read_text(encoding="utf-8"))
        if record.get("schema_version") != 1:
            raise ValueError("Unsupported detector manifest schema_version")
        threshold = record.get("threshold")
        if (
            not isinstance(threshold, int | float)
            or isinstance(threshold, bool)
            or not np.isfinite(threshold)
            or not 0.0 <= float(threshold) <= 1.0
        ):
            raise ValueError("Invalid detector threshold")
        feature_names = record.get("feature_names")
        if (
            not isinstance(feature_names, list)
            or not feature_names
            or not all(isinstance(n, str) and n for n in feature_names)
        ):
            raise ValueError("Invalid detector feature_names")

        artifacts = record.get("artifacts", {})
        for key, filename in (("scaler", SCALER_FILENAME), ("weights", WEIGHTS_FILENAME)):
            entry = artifacts.get(key)
            if not entry or entry.get("file") != filename:
                raise ValueError(f"Invalid detector artifact entry: {key}")
            fpath = (root / filename).resolve()
            if not fpath.is_relative_to(root) or not fpath.is_file():
                raise ValueError(f"Missing detector artifact: {filename}")
            if fpath.stat().st_size > MAX_ARTIFACT_BYTES:
                raise ValueError(f"Oversized detector artifact: {filename}")
            if sha256_file(fpath) != entry.get("sha256"):
                raise ValueError(f"SHA-256 mismatch for detector artifact: {filename}")

        cfg_raw = dict(record["config"])
        cfg_raw["hidden"] = tuple(cfg_raw["hidden"])
        cfg = DetectorConfig(**cfg_raw)
        det = cls(cfg)
        det.feature_names = list(feature_names)
        det.sanitizer_stages = tuple(record.get("sanitizer_stages", ()))
        det.threshold = float(threshold)
        det.calibration_fpr = record.get("calibration_fpr")
        det.calibration_tpr = record.get("calibration_tpr")
        det.fit_seconds = float(record.get("fit_seconds", 0.0))
        det.train_clean_rows = int(record.get("train_clean_rows", 0))
        det.train_adv_rows = int(record.get("train_adv_rows", 0))

        with np.load(root / SCALER_FILENAME, allow_pickle=False) as scaler:
            mean = np.asarray(scaler["mean"], dtype=np.float32)
            scale = np.asarray(scaler["scale"], dtype=np.float32)
            expected = (len(feature_names),)
            if (
                mean.shape != expected
                or scale.shape != expected
                or not np.isfinite(mean).all()
                or not np.isfinite(scale).all()
                or np.any(scale <= 0)
            ):
                raise ValueError("Invalid detector feature scaler")
            det.feature_mean = mean.copy()
            det.feature_std = scale.copy()

        model = DetectorMLP(
            input_dim=len(feature_names),
            hidden=cfg.hidden,
            dropout=cfg.dropout,
        )
        state = torch.load(root / WEIGHTS_FILENAME, map_location="cpu", weights_only=True)
        model.load_state_dict(state)
        for param in model.parameters():
            if not torch.isfinite(param).all():
                raise ValueError("Nonfinite detector weights")
        model.eval()
        det.model = model
        det._fitted = True
        return det, record

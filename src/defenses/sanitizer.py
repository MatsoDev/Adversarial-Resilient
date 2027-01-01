"""Composable, versioned input sanitizer for standardized EMBER features (Sprint 11).

Provides lightweight CPU-compatible feature-space sanitization stages:
- ``clip``: per-feature percentile bounds learned strictly from clean train rows.
- ``iqr_clamp``: per-feature IQR fence clamping (falling back to z-score bounds
  for near-constant features where IQR is zero).
- ``zscore_clamp``: per-feature z-score clamping ``[mean - k*std, mean + k*std]``.
- ``squeeze``: uniform step quantization (feature squeezing) ``round(x/step)*step``.
- ``dae`` (optional): lightweight PyTorch ``DenoisingAutoencoder`` trained with
  Gaussian noise on clean train rows.

Persistence uses JSON metadata with SHA-256 verification, NPZ arrays loaded with
``allow_pickle=False``, and optional ``weights_only=True`` PyTorch state dicts.
"""

from __future__ import annotations

import json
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
from src.utils.seed import set_seed

VALID_STAGES = frozenset({"clip", "iqr_clamp", "zscore_clamp", "squeeze", "dae"})
DEFAULT_STAGES: tuple[str, ...] = ("clip", "iqr_clamp", "squeeze")
SANITIZER_VERSION = "sanitizer_v1"
STATS_FILENAME = "stats.npz"
DAE_WEIGHTS_FILENAME = "dae_weights.pt"
MANIFEST_FILENAME = "sanitizer.json"
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


class DenoisingAutoencoder(nn.Module):
    """Lightweight CPU denoising autoencoder for tabular standardized features."""

    def __init__(self, input_dim: int, hidden_dim: int = 128, bottleneck_dim: int = 64) -> None:
        super().__init__()
        if input_dim <= 0 or hidden_dim <= 0 or bottleneck_dim <= 0:
            raise ValueError("Autoencoder dimensions must be positive integers")
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, bottleneck_dim),
            nn.ReLU(),
        )
        self.decoder = nn.Sequential(
            nn.Linear(bottleneck_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, input_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.decoder(self.encoder(x))


@dataclass(frozen=True)
class SanitizerConfig:
    """Validated configuration for ``InputSanitizer``."""

    stages: tuple[str, ...] = DEFAULT_STAGES
    clip_low_pct: float = 0.5
    clip_high_pct: float = 99.5
    iqr_factor: float = 3.0
    zscore_limit: float = 4.0
    squeeze_step: float = 0.05
    dae_hidden_dim: int = 128
    dae_bottleneck_dim: int = 64
    dae_epochs: int = 4
    dae_batch_size: int = 256
    dae_lr: float = 1e-3
    dae_noise_std: float = 0.08
    seed: int = SEED
    version: str = SANITIZER_VERSION

    def __post_init__(self) -> None:
        if not self.stages:
            raise ValueError("At least one sanitization stage is required")
        unknown = [s for s in self.stages if s not in VALID_STAGES]
        if unknown:
            raise ValueError(f"Unknown sanitization stages: {unknown}")
        if not (0.0 <= self.clip_low_pct < self.clip_high_pct <= 100.0):
            raise ValueError("clip percentiles must satisfy 0 <= low < high <= 100")
        if not np.isfinite(self.iqr_factor) or self.iqr_factor <= 0:
            raise ValueError("iqr_factor must be finite and positive")
        if not np.isfinite(self.zscore_limit) or self.zscore_limit <= 0:
            raise ValueError("zscore_limit must be finite and positive")
        if not np.isfinite(self.squeeze_step) or self.squeeze_step <= 0:
            raise ValueError("squeeze_step must be finite and positive")
        if self.dae_hidden_dim <= 0 or self.dae_bottleneck_dim <= 0:
            raise ValueError("DAE hidden/bottleneck dims must be positive")
        if self.dae_epochs < 1 or self.dae_epochs > 100:
            raise ValueError("dae_epochs must be in [1, 100]")
        if self.dae_batch_size < 2 or self.dae_batch_size > 4096:
            raise ValueError("dae_batch_size must be in [2, 4096]")
        if not np.isfinite(self.dae_lr) or self.dae_lr <= 0:
            raise ValueError("dae_lr must be positive")
        if not np.isfinite(self.dae_noise_std) or self.dae_noise_std < 0:
            raise ValueError("dae_noise_std must be nonnegative")


def _validate_matrix(X: np.ndarray, *, expected_dim: int | None = None) -> np.ndarray:
    arr = np.asarray(X, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        raise ValueError("Expected nonempty 2D feature matrix")
    if expected_dim is not None and arr.shape[1] != expected_dim:
        raise ValueError(f"Expected {expected_dim} features, got {arr.shape[1]}")
    if not np.isfinite(arr).all():
        raise ValueError("Feature matrix must contain only finite values")
    return arr


class InputSanitizer:
    """Composable, SHA-256 verifiable feature-space sanitizer."""

    def __init__(self, config: SanitizerConfig | None = None) -> None:
        self.config = config or SanitizerConfig()
        self.feature_count: int | None = None
        self.fit_rows: int = 0
        self.fit_seconds: float = 0.0
        self.clip_low: np.ndarray | None = None
        self.clip_high: np.ndarray | None = None
        self.iqr_low: np.ndarray | None = None
        self.iqr_high: np.ndarray | None = None
        self.z_low: np.ndarray | None = None
        self.z_high: np.ndarray | None = None
        self.dae: DenoisingAutoencoder | None = None
        self.dae_history: list[dict[str, Any]] = []
        self._fitted = False

    @property
    def version(self) -> str:
        return self.config.version

    @property
    def is_fitted(self) -> bool:
        return self._fitted

    def _require_fitted(self) -> None:
        if not self._fitted or self.feature_count is None:
            raise RuntimeError("InputSanitizer must be fitted or loaded before use")

    def fit(self, X_clean: np.ndarray, *, train_dae: bool = True) -> InputSanitizer:
        """Fit per-feature bounds (and optional DAE) strictly on clean train rows."""
        arr = _validate_matrix(X_clean)
        started = time.perf_counter()
        n_rows, dim = arr.shape
        self.feature_count = dim
        self.fit_rows = n_rows

        arr64 = arr.astype(np.float64)
        self.clip_low = np.percentile(arr64, self.config.clip_low_pct, axis=0).astype(np.float32)
        self.clip_high = np.percentile(arr64, self.config.clip_high_pct, axis=0).astype(np.float32)

        q1 = np.percentile(arr64, 25.0, axis=0)
        q3 = np.percentile(arr64, 75.0, axis=0)
        iqr = q3 - q1
        mean = np.mean(arr64, axis=0)
        std = np.std(arr64, axis=0)
        safe_std = np.where(std > 1e-8, std, 1.0)
        z_low = mean - self.config.zscore_limit * safe_std
        z_high = mean + self.config.zscore_limit * safe_std
        # For constant/zero-IQR features (e.g., sparse binary indicators), fall back to z-score
        # or percentile bounds so we do not collapse legitimate rare activations to a point.
        iqr_low = np.where(
            iqr > 1e-8,
            q1 - self.config.iqr_factor * iqr,
            np.minimum(self.clip_low.astype(np.float64), z_low),
        )
        iqr_high = np.where(
            iqr > 1e-8,
            q3 + self.config.iqr_factor * iqr,
            np.maximum(self.clip_high.astype(np.float64), z_high),
        )
        self.iqr_low = np.minimum(iqr_low, self.clip_low.astype(np.float64)).astype(np.float32)
        self.iqr_high = np.maximum(iqr_high, self.clip_high.astype(np.float64)).astype(np.float32)
        self.z_low = z_low.astype(np.float32)
        self.z_high = z_high.astype(np.float32)

        self.dae = None
        self.dae_history = []
        if "dae" in self.config.stages and train_dae:
            self._fit_dae(arr)

        self._fitted = True
        self.fit_seconds = float(time.perf_counter() - started)
        return self

    def _fit_dae(self, arr: np.ndarray) -> None:
        set_seed(self.config.seed)
        dim = arr.shape[1]
        # Train DAE on pre-clipped inputs so rare extreme outliers do not dominate MSE.
        assert self.clip_low is not None and self.clip_high is not None
        x_base = np.clip(arr, self.clip_low, self.clip_high).astype(np.float32)
        model = DenoisingAutoencoder(
            input_dim=dim,
            hidden_dim=self.config.dae_hidden_dim,
            bottleneck_dim=self.config.dae_bottleneck_dim,
        )
        optimizer = torch.optim.AdamW(model.parameters(), lr=self.config.dae_lr, weight_decay=1e-4)
        criterion = nn.MSELoss()
        rng = np.random.default_rng(self.config.seed)
        history: list[dict[str, Any]] = []

        for epoch in range(self.config.dae_epochs):
            ep_start = time.perf_counter()
            order = rng.permutation(len(x_base))
            losses: list[float] = []
            model.train()
            for start in range(0, len(order), self.config.dae_batch_size):
                idx = order[start : start + self.config.dae_batch_size]
                if len(idx) < 2:
                    continue
                clean = torch.from_numpy(x_base[idx])
                if self.config.dae_noise_std > 0:
                    noisy = clean + torch.randn_like(clean) * self.config.dae_noise_std
                else:
                    noisy = clean
                optimizer.zero_grad(set_to_none=True)
                recon = model(noisy)
                loss = criterion(recon, clean)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                losses.append(float(loss.item()))
            history.append(
                {
                    "epoch": epoch + 1,
                    "mse_loss": float(np.mean(losses)) if losses else 0.0,
                    "epoch_seconds": float(time.perf_counter() - ep_start),
                }
            )
        model.eval()
        self.dae = model
        self.dae_history = history

    def transform_stages(
        self,
        X: np.ndarray,
        *,
        stages: tuple[str, ...] | None = None,
        batch_size: int = 512,
    ) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """Apply selected stages and return ``(sanitized, per_stage_deltas)``."""
        self._require_fitted()
        arr = _validate_matrix(X, expected_dim=self.feature_count)
        use_stages = stages if stages is not None else self.config.stages
        unknown = [s for s in use_stages if s not in VALID_STAGES]
        if unknown:
            raise ValueError(f"Unknown sanitization stages: {unknown}")

        cur = arr.copy()
        deltas: dict[str, np.ndarray] = {}
        for stage in use_stages:
            prev = cur
            if stage == "clip":
                assert self.clip_low is not None and self.clip_high is not None
                cur = np.clip(prev, self.clip_low, self.clip_high)
            elif stage == "iqr_clamp":
                assert self.iqr_low is not None and self.iqr_high is not None
                cur = np.clip(prev, self.iqr_low, self.iqr_high)
            elif stage == "zscore_clamp":
                assert self.z_low is not None and self.z_high is not None
                cur = np.clip(prev, self.z_low, self.z_high)
            elif stage == "squeeze":
                step = np.float32(self.config.squeeze_step)
                cur = (np.rint(prev / step) * step).astype(np.float32)
            elif stage == "dae":
                if self.dae is None:
                    raise RuntimeError("DAE stage requested but no autoencoder is fitted/loaded")
                cur = self._apply_dae(prev, batch_size=batch_size)
            deltas[stage] = (prev - cur).astype(np.float32)
        if not np.isfinite(cur).all():
            raise ValueError("Sanitizer produced nonfinite features")
        return cur, deltas

    def _apply_dae(self, arr: np.ndarray, *, batch_size: int = 512) -> np.ndarray:
        assert self.dae is not None
        was_training = self.dae.training
        self.dae.eval()
        chunks: list[np.ndarray] = []
        try:
            with torch.inference_mode():
                for start in range(0, len(arr), batch_size):
                    batch = torch.from_numpy(arr[start : start + batch_size])
                    chunks.append(self.dae(batch).numpy().astype(np.float32))
        finally:
            if was_training:
                self.dae.train()
        return np.concatenate(chunks, axis=0)

    def transform(
        self,
        X: np.ndarray,
        *,
        stages: tuple[str, ...] | None = None,
        batch_size: int = 512,
    ) -> np.ndarray:
        """Return sanitized float32 features matching the input shape."""
        sanitized, _ = self.transform_stages(X, stages=stages, batch_size=batch_size)
        return sanitized

    def without_dae(self) -> InputSanitizer:
        """Return a shallow view configured without the ``dae`` stage."""
        self._require_fitted()
        non_dae = tuple(s for s in self.config.stages if s != "dae")
        if not non_dae:
            raise ValueError("Cannot drop DAE when it is the only stage")
        clone = InputSanitizer(
            SanitizerConfig(
                **{
                    **asdict(self.config),
                    "stages": non_dae,
                    "version": f"{self.config.version}_nodae",
                }
            )
        )
        clone.feature_count = self.feature_count
        clone.fit_rows = self.fit_rows
        clone.clip_low = self.clip_low
        clone.clip_high = self.clip_high
        clone.iqr_low = self.iqr_low
        clone.iqr_high = self.iqr_high
        clone.z_low = self.z_low
        clone.z_high = self.z_high
        clone.dae = None
        clone._fitted = True
        return clone

    def sanitize_tensor_bpda(
        self,
        x: torch.Tensor,
        *,
        stages: tuple[str, ...] | None = None,
    ) -> torch.Tensor:
        """Apply exact forward sanitization with straight-through gradients (BPDA).

        Forward pass evaluates the exact numpy/PyTorch sanitizer ``S(x)``; backward
        pass uses the identity Jacobian ``dS/dx ≈ I`` (Athalye et al., 2018).
        """
        self._require_fitted()
        x_np = x.detach().cpu().numpy().astype(np.float32)
        x_san_np = self.transform(x_np, stages=stages)
        x_san = torch.from_numpy(x_san_np).to(device=x.device, dtype=x.dtype)
        return x + (x_san - x).detach()

    @staticmethod
    def summary(
        X_before: np.ndarray,
        X_after: np.ndarray,
        *,
        tol: float = 1e-6,
    ) -> dict[str, Any]:
        """Compute changed-feature counts and L2/L∞ shift statistics."""
        before = _validate_matrix(X_before)
        after = _validate_matrix(X_after, expected_dim=before.shape[1])
        if before.shape != after.shape:
            raise ValueError("Before/after matrices must have identical shape")
        diff = after.astype(np.float64) - before.astype(np.float64)
        changed = np.sum(np.abs(diff) > tol, axis=1)
        l2 = np.linalg.norm(diff, ord=2, axis=1)
        linf = np.max(np.abs(diff), axis=1)
        return {
            "n_samples": int(before.shape[0]),
            "feature_count": int(before.shape[1]),
            "tolerance": float(tol),
            "changed_feature_count_mean": float(np.mean(changed)),
            "changed_feature_count_max": int(np.max(changed)),
            "changed_feature_fraction_mean": float(np.mean(changed) / before.shape[1]),
            "l2_shift_mean": float(np.mean(l2)),
            "l2_shift_p95": float(np.percentile(l2, 95)),
            "l2_shift_max": float(np.max(l2)),
            "linf_shift_mean": float(np.mean(linf)),
            "linf_shift_max": float(np.max(linf)),
        }

    def save(
        self,
        output_dir: Path,
        *,
        extra_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Persist sanitizer parameters with SHA-256 manifest (no unsafe pickle)."""
        self._require_fitted()
        assert (
            self.clip_low is not None
            and self.clip_high is not None
            and self.iqr_low is not None
            and self.iqr_high is not None
            and self.z_low is not None
            and self.z_high is not None
        )
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        stats_path = out / STATS_FILENAME
        np.savez(
            stats_path,
            clip_low=self.clip_low,
            clip_high=self.clip_high,
            iqr_low=self.iqr_low,
            iqr_high=self.iqr_high,
            z_low=self.z_low,
            z_high=self.z_high,
        )
        artifacts: dict[str, dict[str, Any]] = {
            "stats": {
                "file": STATS_FILENAME,
                "size_bytes": stats_path.stat().st_size,
                "sha256": sha256_file(stats_path),
            }
        }
        if self.dae is not None:
            dae_path = out / DAE_WEIGHTS_FILENAME
            torch.save(self.dae.cpu().state_dict(), dae_path)
            artifacts["dae_weights"] = {
                "file": DAE_WEIGHTS_FILENAME,
                "size_bytes": dae_path.stat().st_size,
                "sha256": sha256_file(dae_path),
            }

        record: dict[str, Any] = {
            "schema_version": 1,
            "sanitizer_version": self.config.version,
            "feature_count": int(self.feature_count),
            "fit_rows": int(self.fit_rows),
            "fit_seconds": float(self.fit_seconds),
            "config": {
                **asdict(self.config),
                "stages": list(self.config.stages),
            },
            "has_dae": self.dae is not None,
            "dae_history": list(self.dae_history),
            "generated_at": datetime.now(UTC).isoformat(),
            "code_revision": code_revision(),
            "artifacts": artifacts,
        }
        if extra_metadata:
            record.update(extra_metadata)
        write_json_atomic(out / MANIFEST_FILENAME, record)
        return record

    @classmethod
    def load(cls, bundle_dir: Path) -> tuple[InputSanitizer, dict[str, Any]]:
        """Verify SHA-256 hashes and safely load a persisted ``InputSanitizer``."""
        root = Path(bundle_dir).resolve()
        manifest_path = (root / MANIFEST_FILENAME).resolve()
        if not manifest_path.is_relative_to(root) or not manifest_path.is_file():
            raise FileNotFoundError(f"Missing sanitizer manifest in {bundle_dir}")
        if manifest_path.stat().st_size > MAX_MANIFEST_BYTES:
            raise ValueError("Oversized sanitizer manifest")
        record = json.loads(manifest_path.read_text(encoding="utf-8"))
        if record.get("schema_version") != 1:
            raise ValueError("Unsupported sanitizer manifest schema_version")
        feature_count = record.get("feature_count")
        if type(feature_count) is not int or feature_count <= 0:
            raise ValueError("Invalid sanitizer feature_count")

        artifacts = record.get("artifacts", {})
        if "stats" not in artifacts or artifacts["stats"].get("file") != STATS_FILENAME:
            raise ValueError("Invalid sanitizer stats artifact entry")
        stats_path = (root / STATS_FILENAME).resolve()
        if not stats_path.is_relative_to(root) or not stats_path.is_file():
            raise ValueError("Missing sanitizer stats archive")
        if stats_path.stat().st_size > MAX_ARTIFACT_BYTES:
            raise ValueError("Oversized sanitizer stats archive")
        if sha256_file(stats_path) != artifacts["stats"].get("sha256"):
            raise ValueError("SHA-256 mismatch for sanitizer stats archive")

        cfg_raw = dict(record["config"])
        cfg_raw["stages"] = tuple(cfg_raw["stages"])
        cfg = SanitizerConfig(**cfg_raw)
        sanitizer = cls(cfg)
        sanitizer.feature_count = feature_count
        sanitizer.fit_rows = int(record.get("fit_rows", 0))
        sanitizer.fit_seconds = float(record.get("fit_seconds", 0.0))
        sanitizer.dae_history = list(record.get("dae_history", []))

        with np.load(stats_path, allow_pickle=False) as data:
            for attr in ("clip_low", "clip_high", "iqr_low", "iqr_high", "z_low", "z_high"):
                arr = np.asarray(data[attr], dtype=np.float32)
                if arr.shape != (feature_count,) or not np.isfinite(arr).all():
                    raise ValueError(f"Invalid sanitizer array: {attr}")
                setattr(sanitizer, attr, arr.copy())

        if record.get("has_dae") or "dae" in cfg.stages:
            entry = artifacts.get("dae_weights")
            if not entry or entry.get("file") != DAE_WEIGHTS_FILENAME:
                raise ValueError("Missing sanitizer DAE weights manifest entry")
            dae_path = (root / DAE_WEIGHTS_FILENAME).resolve()
            if not dae_path.is_relative_to(root) or not dae_path.is_file():
                raise ValueError("Missing sanitizer DAE weights file")
            if dae_path.stat().st_size > MAX_ARTIFACT_BYTES:
                raise ValueError("Oversized sanitizer DAE weights file")
            if sha256_file(dae_path) != entry.get("sha256"):
                raise ValueError("SHA-256 mismatch for sanitizer DAE weights")
            state = torch.load(dae_path, map_location="cpu", weights_only=True)
            dae = DenoisingAutoencoder(
                input_dim=feature_count,
                hidden_dim=cfg.dae_hidden_dim,
                bottleneck_dim=cfg.dae_bottleneck_dim,
            )
            dae.load_state_dict(state)
            for param in dae.parameters():
                if not torch.isfinite(param).all():
                    raise ValueError("Nonfinite sanitizer DAE weights")
            dae.eval()
            sanitizer.dae = dae

        sanitizer._fitted = True
        return sanitizer, record

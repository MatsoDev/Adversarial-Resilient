"""Integrated Phase 2 defense pipeline (Sprint 12).

Executes the ordered defense stack::

    Sanitizer -> Detector -> Classifier -> Ensemble vote -> Result engine

Design invariants:
- Fail-closed stage integrity: if any enabled/required stage raises or is
  unavailable, the pipeline returns ``status="error"`` and
  ``final_label="Unavailable"`` — it NEVER silently emits ``"Benign"``.
- Explicit verdict separation: ``classifier_verdict``, ``ensemble_vote``
  (discrete ``{0,1}`` votes and ``vote_fraction``, never conflated with
  probabilities), ``detector_alert``, and ``final_label`` are always recorded
  separately alongside ``advisory="An adversarial alert does not prove malware."``.
- Clean sanitized error reasons: exception messages and filesystem paths are
  never leaked into serialized pipeline responses.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any, Literal

import numpy as np

from src.defenses.detector import DETECTOR_ADVISORY, AdversarialDetector
from src.defenses.ensemble import DiverseEnsemble, EnsembleMember
from src.defenses.sanitizer import InputSanitizer

StageState = Literal["ok", "disabled", "unavailable", "error"]
FinalLabel = Literal["Malware", "Benign", "Suspicious", "Unavailable"]

PIPELINE_STAGES: tuple[str, ...] = (
    "sanitizer",
    "detector",
    "classifier",
    "ensemble",
    "result_engine",
)
VALID_FINAL_LABELS: frozenset[str] = frozenset({"Malware", "Benign", "Suspicious", "Unavailable"})
UNAVAILABLE_ADVISORY = "Pipeline stage unavailable or failed; no clean/malware verdict emitted."


def _safe_error_code(exc: BaseException) -> str:
    """Return a short, path-free error descriptor without stack traces."""
    name = type(exc).__name__
    if isinstance(exc, ValueError):
        return f"invalid_input:{name}"
    if isinstance(exc, RuntimeError):
        return f"stage_runtime_error:{name}"
    if isinstance(exc, FileNotFoundError):
        return f"artifact_missing:{name}"
    return f"stage_error:{name}"


@dataclass(frozen=True)
class StageStatus:
    """Telemetry record for one stage execution inside ``DefensePipeline``."""

    stage: str
    status: StageState
    version: str | None
    duration_ms: float
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PipelineResult:
    """Structured result emitted by ``DefensePipeline.run()``."""

    status: Literal["ok", "error"]
    final_labels: tuple[FinalLabel, ...]
    samples: tuple[dict[str, Any], ...]
    stage_statuses: tuple[StageStatus, ...]
    total_duration_ms: float
    versions: dict[str, str | None]
    advisory: str
    error_reason: str | None = None
    sanitizer_summary: dict[str, Any] | None = None

    @property
    def is_ok(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "final_labels": list(self.final_labels),
            "samples": list(self.samples),
            "stage_statuses": [s.to_dict() for s in self.stage_statuses],
            "total_duration_ms": float(self.total_duration_ms),
            "versions": dict(self.versions),
            "advisory": self.advisory,
            "error_reason": self.error_reason,
            "sanitizer_summary": self.sanitizer_summary,
        }


def _validate_input_matrix(X: np.ndarray) -> np.ndarray:
    arr = np.asarray(X, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        raise ValueError("Expected nonempty 1D or 2D feature array")
    if not np.isfinite(arr).all():
        raise ValueError("Input features must contain only finite values")
    return arr


def _error_row_count(X: Any) -> int:
    """Best-effort row count so fail-closed error results preserve batch cardinality."""
    try:
        arr = np.asarray(X)
    except Exception:
        return 1
    if arr.ndim == 2 and arr.shape[0] > 0:
        return int(arr.shape[0])
    return 1


class DefensePipeline:
    """Composable ``Sanitizer -> Detector -> Classifier -> Ensemble -> Result`` pipeline.

    Parameters
    ----------
    classifier:
        Primary ``EnsembleMember`` classifier (e.g., ``hardened_v1`` or ``cpu_candidate_v1``).
    sanitizer:
        Optional ``InputSanitizer`` applied before classification.
    detector:
        Optional ``AdversarialDetector`` consuming sanitizer residuals.
    detector_sanitizer:
        Optional separate ``InputSanitizer`` used strictly to extract residual features
        for ``detector`` when the classifier runs on raw or no-DAE features while
        reusing a detector trained on full 4-stage sanitizer residuals.
    ensemble:
        Optional ``DiverseEnsemble`` combining heterogeneous member votes.
    threshold:
        Decision threshold applied to primary classifier probabilities (default ``0.5``).
    enable_sanitizer / enable_detector / enable_ensemble:
        Explicit toggles for ablation experiments. When enabled=True but the
        corresponding component is ``None``, the stage fails closed with
        ``status="unavailable"`` and ``final_label="Unavailable"``.
    use_ensemble_for_label:
        If ``True`` and ensemble is enabled, the discrete ensemble majority vote
        drives the malware/benign branch of ``final_label``; otherwise the primary
        classifier verdict drives it while ``ensemble_vote`` is still recorded.
    """

    def __init__(
        self,
        *,
        classifier: EnsembleMember | None,
        sanitizer: InputSanitizer | None = None,
        detector: AdversarialDetector | None = None,
        detector_sanitizer: InputSanitizer | None = None,
        ensemble: DiverseEnsemble | None = None,
        threshold: float = 0.5,
        enable_sanitizer: bool = True,
        enable_detector: bool = True,
        enable_ensemble: bool = False,
        use_ensemble_for_label: bool = True,
        pipeline_id: str = "full_pipeline_v1",
        require_classifier: bool = True,
        classifier_uses_sanitized: bool = True,
    ) -> None:
        if not np.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be finite and in [0, 1]")
        self.classifier = classifier
        self.sanitizer = sanitizer
        self.detector = detector
        self.detector_sanitizer = detector_sanitizer
        self.ensemble = ensemble
        self.threshold = float(threshold)
        self.enable_sanitizer = bool(enable_sanitizer)
        self.enable_detector = bool(enable_detector)
        self.enable_ensemble = bool(enable_ensemble)
        self.use_ensemble_for_label = bool(use_ensemble_for_label)
        self.pipeline_id = str(pipeline_id)
        self.require_classifier = bool(require_classifier)
        self.classifier_uses_sanitized = bool(classifier_uses_sanitized)

    def _error_result(
        self,
        n_rows: int,
        stages: list[StageStatus],
        versions: dict[str, str | None],
        started: float,
        reason: str,
        detector_status: str = "unavailable",
        detector_alerts: np.ndarray | None = None,
        detector_scores: np.ndarray | None = None,
        sanitizer_summary: dict[str, Any] | None = None,
    ) -> PipelineResult:
        labels: tuple[FinalLabel, ...] = tuple("Unavailable" for _ in range(n_rows))
        samples: list[dict[str, Any]] = []
        for i in range(n_rows):
            det_alert: bool | None = None if detector_alerts is None else bool(detector_alerts[i])
            det_score: float | None = None if detector_scores is None else float(detector_scores[i])
            samples.append(
                {
                    "index": i,
                    "final_label": "Unavailable",
                    "classifier_verdict": None,
                    "malware_probability": None,
                    "ensemble_vote": None,
                    "detector_status": detector_status,
                    "detector_score": det_score,
                    "detector_alert": det_alert,
                    "advisory": UNAVAILABLE_ADVISORY,
                    "error_reason": reason,
                }
            )
        re_t0 = time.perf_counter()
        stages.append(
            StageStatus(
                stage="result_engine",
                status="error",
                version=self.pipeline_id,
                duration_ms=(time.perf_counter() - re_t0) * 1000.0,
                error=reason,
            )
        )
        return PipelineResult(
            status="error",
            final_labels=labels,
            samples=tuple(samples),
            stage_statuses=tuple(stages),
            total_duration_ms=(time.perf_counter() - started) * 1000.0,
            versions=versions,
            advisory=UNAVAILABLE_ADVISORY,
            error_reason=reason,
            sanitizer_summary=sanitizer_summary,
        )

    def run(self, X: np.ndarray) -> PipelineResult:
        """Execute all configured stages on a 1D sample or 2D batch."""
        started = time.perf_counter()
        stages: list[StageStatus] = []
        versions: dict[str, str | None] = {
            "pipeline": self.pipeline_id,
            "sanitizer": (
                self.sanitizer.version
                if self.enable_sanitizer and self.sanitizer is not None
                else None
            ),
            "detector": (
                self.detector.version
                if self.enable_detector and self.detector is not None
                else None
            ),
            "classifier": self.classifier.name if self.classifier is not None else None,
            "ensemble": (
                "+".join(self.ensemble.member_names)
                if self.enable_ensemble and self.ensemble is not None
                else None
            ),
        }

        try:
            X_raw = _validate_input_matrix(X)
        except Exception as exc:
            err = _safe_error_code(exc)
            stages.append(
                StageStatus(
                    stage="input_validation",
                    status="error",
                    version=self.pipeline_id,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                    error=err,
                )
            )
            return self._error_result(_error_row_count(X), stages, versions, started, reason=err)

        n_rows = len(X_raw)
        X_model = X_raw
        san_summary: dict[str, Any] | None = None

        # Stage 1: Sanitizer
        t0 = time.perf_counter()
        if not self.enable_sanitizer:
            stages.append(
                StageStatus(
                    stage="sanitizer",
                    status="disabled",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            )
        elif self.sanitizer is None or not self.sanitizer.is_fitted:
            err = "sanitizer_unavailable"
            stages.append(
                StageStatus(
                    stage="sanitizer",
                    status="unavailable",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error=err,
                )
            )
            return self._error_result(n_rows, stages, versions, started, reason=err)
        else:
            try:
                X_san = self.sanitizer.transform(X_raw)
                san_summary = InputSanitizer.summary(X_raw, X_san)
                if self.classifier_uses_sanitized:
                    X_model = X_san
                stages.append(
                    StageStatus(
                        stage="sanitizer",
                        status="ok",
                        version=self.sanitizer.version,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                )
            except Exception as exc:
                err = _safe_error_code(exc)
                stages.append(
                    StageStatus(
                        stage="sanitizer",
                        status="error",
                        version=self.sanitizer.version,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                        error=err,
                    )
                )
                return self._error_result(n_rows, stages, versions, started, reason=err)

        # Stage 2: Detector (never defaults unavailable/error to clean/false!)
        t0 = time.perf_counter()
        detector_status = "disabled"
        det_scores: np.ndarray | None = None
        det_alerts: np.ndarray | None = None
        det_threshold: float | None = None
        det_san = self.detector_sanitizer if self.detector_sanitizer is not None else self.sanitizer
        if not self.enable_detector:
            stages.append(
                StageStatus(
                    stage="detector",
                    status="disabled",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            )
        elif (
            self.detector is None
            or not self.detector.is_fitted
            or det_san is None
            or not det_san.is_fitted
        ):
            err = "detector_unavailable"
            stages.append(
                StageStatus(
                    stage="detector",
                    status="unavailable",
                    version=self.detector.version if self.detector is not None else None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error=err,
                )
            )
            return self._error_result(
                n_rows,
                stages,
                versions,
                started,
                reason=err,
                detector_status="unavailable",
                sanitizer_summary=san_summary,
            )
        else:
            try:
                det_scores = self.detector.predict_score(X_raw, sanitizer=det_san)
                det_threshold = float(self.detector.threshold)
                det_alerts = det_scores >= det_threshold
                detector_status = "available"
                stages.append(
                    StageStatus(
                        stage="detector",
                        status="ok",
                        version=self.detector.version,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                )
            except Exception as exc:
                err = _safe_error_code(exc)
                stages.append(
                    StageStatus(
                        stage="detector",
                        status="error",
                        version=self.detector.version,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                        error=err,
                    )
                )
                return self._error_result(
                    n_rows,
                    stages,
                    versions,
                    started,
                    reason=err,
                    detector_status="error",
                    sanitizer_summary=san_summary,
                )

        # Stage 3: Primary classifier
        t0 = time.perf_counter()
        clf_probs: np.ndarray | None = None
        clf_preds: np.ndarray | None = None
        if not self.require_classifier and self.classifier is None:
            stages.append(
                StageStatus(
                    stage="classifier",
                    status="disabled",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            )
        elif self.classifier is None:
            err = "classifier_unavailable"
            stages.append(
                StageStatus(
                    stage="classifier",
                    status="unavailable",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error=err,
                )
            )
            return self._error_result(
                n_rows,
                stages,
                versions,
                started,
                reason=err,
                detector_status=detector_status,
                detector_alerts=det_alerts,
                detector_scores=det_scores,
                sanitizer_summary=san_summary,
            )
        else:
            try:
                clf_probs = self.classifier.predict_proba(X_model)
                clf_preds = (clf_probs >= self.threshold).astype(np.int64)
                stages.append(
                    StageStatus(
                        stage="classifier",
                        status="ok",
                        version=self.classifier.name,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                )
            except Exception as exc:
                err = _safe_error_code(exc)
                stages.append(
                    StageStatus(
                        stage="classifier",
                        status="error",
                        version=self.classifier.name,
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                        error=err,
                    )
                )
                return self._error_result(
                    n_rows,
                    stages,
                    versions,
                    started,
                    reason=err,
                    detector_status=detector_status,
                    detector_alerts=det_alerts,
                    detector_scores=det_scores,
                    sanitizer_summary=san_summary,
                )

        # Stage 4: Optional diverse ensemble vote (discrete vote separated from probabilities)
        t0 = time.perf_counter()
        hv: dict[str, Any] | None = None
        if not self.enable_ensemble:
            stages.append(
                StageStatus(
                    stage="ensemble",
                    status="disabled",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            )
        elif self.ensemble is None:
            err = "ensemble_unavailable"
            stages.append(
                StageStatus(
                    stage="ensemble",
                    status="unavailable",
                    version=None,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error=err,
                )
            )
            return self._error_result(
                n_rows,
                stages,
                versions,
                started,
                reason=err,
                detector_status=detector_status,
                detector_alerts=det_alerts,
                detector_scores=det_scores,
                sanitizer_summary=san_summary,
            )
        else:
            try:
                hv = self.ensemble.hard_vote(X_model, threshold=self.threshold)
                stages.append(
                    StageStatus(
                        stage="ensemble",
                        status="ok",
                        version="+".join(self.ensemble.member_names),
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                )
            except Exception as exc:
                err = _safe_error_code(exc)
                stages.append(
                    StageStatus(
                        stage="ensemble",
                        status="error",
                        version="+".join(self.ensemble.member_names),
                        duration_ms=(time.perf_counter() - t0) * 1000.0,
                        error=err,
                    )
                )
                return self._error_result(
                    n_rows,
                    stages,
                    versions,
                    started,
                    reason=err,
                    detector_status=detector_status,
                    detector_alerts=det_alerts,
                    detector_scores=det_scores,
                    sanitizer_summary=san_summary,
                )

        # Stage 5: Result engine — explicit verdict separation
        t0 = time.perf_counter()
        if clf_preds is None and hv is None:
            return self._error_result(
                n_rows,
                stages,
                versions,
                started,
                reason="no_decision_source",
                detector_status=detector_status,
                detector_alerts=det_alerts,
                detector_scores=det_scores,
                sanitizer_summary=san_summary,
            )

        decision_preds = (
            hv["votes"]
            if (hv is not None and self.use_ensemble_for_label) or clf_preds is None
            else clf_preds
        )
        final_labels: list[FinalLabel] = []
        samples: list[dict[str, Any]] = []
        for i in range(n_rows):
            cls_verdict: str | None = (
                None if clf_preds is None else ("Malware" if int(clf_preds[i]) == 1 else "Benign")
            )
            det_alert: bool | None = None if det_alerts is None else bool(det_alerts[i])
            det_score: float | None = None if det_scores is None else float(det_scores[i])
            is_malware = int(decision_preds[i]) == 1
            if is_malware:
                final_label: FinalLabel = "Malware"
            elif det_alert is True:
                # Alert on a benign-classified sample surfaces Suspicious WITHOUT
                # mutating classifier_verdict to Malware.
                final_label = "Suspicious"
            else:
                final_label = "Benign"
            final_labels.append(final_label)

            ens_payload: dict[str, Any] | None = None
            if hv is not None:
                ens_payload = {
                    "vote": int(hv["votes"][i]),
                    "vote_count": int(hv["vote_counts"][i]),
                    "vote_fraction": float(hv["vote_fraction"][i]),
                    "majority_threshold": int(hv["majority_threshold"]),
                    "member_votes": {name: int(arr[i]) for name, arr in hv["member_votes"].items()},
                    "member_probabilities": {
                        name: float(arr[i]) for name, arr in hv["member_probabilities"].items()
                    },
                    "score_semantics": hv["score_semantics"],
                }

            samples.append(
                {
                    "index": i,
                    "final_label": final_label,
                    "classifier_verdict": cls_verdict,
                    "malware_probability": None if clf_probs is None else float(clf_probs[i]),
                    "ensemble_vote": ens_payload,
                    "detector_status": detector_status,
                    "detector_score": det_score,
                    "detector_threshold": det_threshold,
                    "detector_alert": det_alert,
                    "advisory": DETECTOR_ADVISORY,
                }
            )

        stages.append(
            StageStatus(
                stage="result_engine",
                status="ok",
                version=self.pipeline_id,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
        )
        return PipelineResult(
            status="ok",
            final_labels=tuple(final_labels),
            samples=tuple(samples),
            stage_statuses=tuple(stages),
            total_duration_ms=(time.perf_counter() - started) * 1000.0,
            versions=versions,
            advisory=DETECTOR_ADVISORY,
            sanitizer_summary=san_summary,
        )

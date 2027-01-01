"""Unit and contract tests for Sprint 12 DefensePipeline, validator, and API routes."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from api.main import create_app
from fastapi.testclient import TestClient
from src.defenses.detector import DETECTOR_ADVISORY, AdversarialDetector, DetectorConfig
from src.defenses.ensemble import DiverseEnsemble, EnsembleMember
from src.defenses.pipeline import (
    PIPELINE_STAGES,
    VALID_FINAL_LABELS,
    DefensePipeline,
)
from src.defenses.protocol import build_defense_report
from src.defenses.sanitizer import InputSanitizer, SanitizerConfig
from src.evaluation.artifacts import FIGURES, REPORTS, ArtifactStore
from src.evaluation.defense_results import validate_defense_report


def _const_member(name: str, prob: float, *, arch: str = "dummy") -> EnsembleMember:
    return EnsembleMember(
        name=name,
        architecture=arch,
        differentiable=False,
        predict_fn=lambda X, _p=prob: np.full(len(X), _p, dtype=np.float64),
    )


def _failing_member(name: str, exc: Exception) -> EnsembleMember:
    def _boom(X: np.ndarray) -> np.ndarray:
        raise exc

    return EnsembleMember(name=name, architecture="dummy", differentiable=False, predict_fn=_boom)


class _StubDetector:
    """Minimal detector double returning controlled scores or raising."""

    def __init__(
        self,
        scores: list[float] | None = None,
        *,
        threshold: float = 0.5,
        exc: Exception | None = None,
        version: str = "detector_stub_v1",
        fitted: bool = True,
    ) -> None:
        self._scores = scores or [0.1]
        self.threshold = threshold
        self._exc = exc
        self.version = version
        self.is_fitted = fitted

    def predict_score(self, X: np.ndarray, *, sanitizer: Any = None) -> np.ndarray:
        if self._exc is not None:
            raise self._exc
        arr = np.asarray(self._scores, dtype=np.float64)
        if len(arr) != len(X):
            return np.full(len(X), arr[0], dtype=np.float64)
        return arr


def _fit_tiny_sanitizer(seed: int = 7) -> InputSanitizer:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(32, 6)).astype(np.float32)
    san = InputSanitizer(SanitizerConfig(stages=("clip", "iqr_clamp", "squeeze")))
    return san.fit(X, train_dae=False)


def test_pipeline_stage_ordering_and_verdict_separation() -> None:
    san = _fit_tiny_sanitizer()
    # Benign primary classifier (0.2), detector triggers alert on sample 1 only.
    clf = _const_member("primary_clf", 0.2)
    det = _StubDetector(scores=[0.1, 0.9, 0.2], threshold=0.5)
    ens = DiverseEnsemble([_const_member("m1", 0.2), _const_member("m2", 0.1)])

    pipe = DefensePipeline(
        classifier=clf,
        sanitizer=san,
        detector=det,  # type: ignore[arg-type]
        ensemble=ens,
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=True,
        use_ensemble_for_label=True,
        pipeline_id="test_pipe",
    )
    X = np.zeros((3, 6), dtype=np.float32)
    res = pipe.run(X)

    assert res.is_ok
    assert res.status == "ok"
    assert tuple(s.stage for s in res.stage_statuses) == PIPELINE_STAGES
    assert all(s.status == "ok" for s in res.stage_statuses)
    assert all(s.duration_ms >= 0.0 for s in res.stage_statuses)
    assert res.final_labels == ("Benign", "Suspicious", "Benign")

    # Alert on sample 1 MUST NOT flip classifier_verdict to Malware.
    s1 = res.samples[1]
    assert s1["final_label"] == "Suspicious"
    assert s1["classifier_verdict"] == "Benign"
    assert s1["detector_alert"] is True
    assert s1["detector_status"] == "available"
    assert s1["advisory"] == DETECTOR_ADVISORY
    assert s1["ensemble_vote"]["vote"] == 0
    assert s1["ensemble_vote"]["vote_fraction"] == 0.0
    assert (
        s1["ensemble_vote"]["score_semantics"]
        == "discrete_vote_fraction_not_calibrated_probability"
    )
    assert res.versions["sanitizer"] == san.version
    assert res.versions["detector"] == "detector_stub_v1"
    assert res.versions["classifier"] == "primary_clf"
    assert res.versions["ensemble"] == "m1+m2"


def test_pipeline_malware_preserves_separate_detector_flag() -> None:
    san = _fit_tiny_sanitizer()
    clf = _const_member("primary_clf", 0.85)
    det = _StubDetector(scores=[0.1, 0.95], threshold=0.5)
    pipe = DefensePipeline(
        classifier=clf,
        sanitizer=san,
        detector=det,  # type: ignore[arg-type]
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=False,
    )
    res = pipe.run(np.zeros((2, 6), dtype=np.float32))
    assert res.is_ok
    assert res.final_labels == ("Malware", "Malware")
    assert res.samples[0]["detector_alert"] is False
    assert res.samples[1]["detector_alert"] is True
    assert res.samples[0]["classifier_verdict"] == "Malware"
    assert res.samples[1]["advisory"] == DETECTOR_ADVISORY


def test_pipeline_fails_closed_when_required_stages_missing_or_error() -> None:
    san = _fit_tiny_sanitizer()
    clf = _const_member("primary_clf", 0.1)
    det = _StubDetector(scores=[0.1])
    X = np.zeros((2, 6), dtype=np.float32)

    # 1. Missing enabled sanitizer
    r1 = DefensePipeline(
        classifier=clf, sanitizer=None, enable_sanitizer=True, enable_detector=False
    ).run(X)
    assert not r1.is_ok
    assert r1.final_labels == ("Unavailable", "Unavailable")
    assert r1.error_reason == "sanitizer_unavailable"

    # 2. Missing enabled detector -> NEVER clean/false!
    r2 = DefensePipeline(
        classifier=clf, sanitizer=san, detector=None, enable_sanitizer=True, enable_detector=True
    ).run(X)
    assert not r2.is_ok
    assert r2.final_labels == ("Unavailable", "Unavailable")
    assert all(s["detector_alert"] is None for s in r2.samples)
    assert all(s["detector_status"] == "unavailable" for s in r2.samples)

    # 3. Detector throws exception containing secret path -> sanitized code, no leak!
    r3 = DefensePipeline(
        classifier=clf,
        sanitizer=san,
        detector=_StubDetector(exc=RuntimeError("/etc/secret/weights.pt")),  # type: ignore[arg-type]
        enable_sanitizer=True,
        enable_detector=True,
    ).run(X)
    assert not r3.is_ok
    assert r3.final_labels == ("Unavailable", "Unavailable")
    assert "/etc/secret" not in (r3.error_reason or "")
    assert r3.error_reason == "stage_runtime_error:RuntimeError"
    assert all(s["detector_alert"] is None for s in r3.samples)

    # 4. Classifier throws exception -> fail closed
    r4 = DefensePipeline(
        classifier=_failing_member("bad_clf", RuntimeError("/var/private")),
        sanitizer=san,
        detector=det,  # type: ignore[arg-type]
        enable_sanitizer=True,
        enable_detector=True,
    ).run(X)
    assert not r4.is_ok
    assert r4.final_labels == ("Unavailable", "Unavailable")
    assert "/var/private" not in json.dumps(r4.to_dict())

    # 5. Missing enabled ensemble -> fail closed
    r5 = DefensePipeline(
        classifier=clf,
        sanitizer=san,
        enable_sanitizer=True,
        enable_detector=False,
        enable_ensemble=True,
        ensemble=None,
    ).run(X)
    assert not r5.is_ok
    assert r5.final_labels == ("Unavailable", "Unavailable")
    assert r5.error_reason == "ensemble_unavailable"

    # 6. Nonfinite input -> fail closed with batch cardinality preserved
    X_nan = np.array([[np.nan, 0.0, 0.0, 0.0, 0.0, 0.0]], dtype=np.float32)
    r6 = DefensePipeline(classifier=clf, enable_sanitizer=False, enable_detector=False).run(X_nan)
    assert not r6.is_ok
    assert r6.final_labels == ("Unavailable",)
    assert r6.error_reason == "invalid_input:ValueError"

    X_nan_batch = np.full((3, 6), np.nan, dtype=np.float32)
    r7 = DefensePipeline(classifier=clf, enable_sanitizer=False, enable_detector=False).run(
        X_nan_batch
    )
    assert not r7.is_ok
    assert len(r7.samples) == 3
    assert r7.final_labels == ("Unavailable", "Unavailable", "Unavailable")
    assert r7.error_reason == "invalid_input:ValueError"
    assert all(s["final_label"] == "Unavailable" for s in r7.samples)

    r8 = DefensePipeline(classifier=clf, enable_sanitizer=False, enable_detector=False).run(
        np.zeros(6, dtype=np.float32)
    )
    assert r8.is_ok
    assert len(r8.samples) == 1
    assert r8.final_labels == ("Benign",)


def test_pipeline_runs_with_real_detector_instance() -> None:
    rng = np.random.default_rng(12)
    X_clean = rng.normal(scale=0.5, size=(40, 6)).astype(np.float32)
    X_adv = X_clean + rng.normal(scale=1.5, size=(40, 6)).astype(np.float32)
    san = InputSanitizer(SanitizerConfig(stages=("clip", "iqr_clamp", "squeeze"))).fit(
        X_clean, train_dae=False
    )
    det = AdversarialDetector(DetectorConfig(epochs=3, batch_size=16, target_fpr=0.1)).fit(
        X_clean[:24], X_adv[:24], sanitizer=san, X_clean_cal=X_clean[24:], X_adv_cal=X_adv[24:]
    )
    pipe = DefensePipeline(
        classifier=_const_member("mlp", 0.3),
        sanitizer=san,
        detector=det,
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=False,
    )
    out = pipe.run(X_clean[:3])
    assert out.is_ok
    assert all(lbl in VALID_FINAL_LABELS for lbl in out.final_labels)
    assert out.sanitizer_summary is not None


def _sample_sprint12_report() -> dict[str, Any]:
    cm = [[4, 1], [1, 4]]
    cls = {
        "n_samples": 10,
        "accuracy": 0.8,
        "precision": 0.8,
        "recall": 0.8,
        "f1": 0.8,
        "false_positive_rate": 0.2,
        "confusion_matrix": cm,
    }
    report = build_defense_report(
        sprint=12,
        defense_name="full_pipeline_ablation",
        title="Test S12",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="M1 blocked",
        cohort_size=10,
        cohort_indices_sha256="a" * 64,
        policy_sha256="b" * 64,
        policy_feature_count=18,
        source_manifest_sha256="c" * 64,
        models={
            "undefended_baseline": {
                "model_version": "base_v1",
                "architecture": "mlp",
                "clean_metrics": cls,
            }
        },
        evaluations=[
            {
                "id": "base_clean",
                "model": "undefended_baseline",
                "attack": "clean",
                "evaluation_type": "clean",
                "norm": "none",
                "classification": cls,
                "runtime_seconds": 0.01,
            }
        ],
    )
    report["pipeline"] = {
        "stages": list(PIPELINE_STAGES),
        "final_labels": sorted(VALID_FINAL_LABELS),
        "advisory": DETECTOR_ADVISORY,
        "failure_mode": "fail_closed_unavailable",
    }
    report["ablation"] = [
        {
            "id": "undefended_baseline",
            "label": "Undefended baseline",
            "clean_accuracy": 0.8,
            "benign_fpr": 0.2,
            "adaptive_policy_pgd10_acc": 0.8,
            "adaptive_linf_pgd10_acc": 0.1,
            "deltas": {"clean_acc_pp": 0.0},
        }
    ]
    report["checkpoint_m4"] = {
        "target_robust_accuracy": 0.91,
        "primary_policy_met": False,
        "diagnostic_linf_met": False,
        "status": "below_target",
    }
    return report


def test_validator_handles_sprint12_sections_and_rejects_bad_payloads() -> None:
    good = _sample_sprint12_report()
    validate_defense_report(good)

    bad_dup = copy.deepcopy(good)
    bad_dup["ablation"].append(copy.deepcopy(bad_dup["ablation"][0]))
    with pytest.raises(ValueError, match="duplicate ablation id"):
        validate_defense_report(bad_dup)

    bad_rate = copy.deepcopy(good)
    bad_rate["ablation"][0]["clean_accuracy"] = 1.5
    with pytest.raises(ValueError, match="Out-of-range ablation.clean_accuracy"):
        validate_defense_report(bad_rate)

    bad_label = copy.deepcopy(good)
    bad_label["pipeline"]["final_labels"] = ["Benign", "CleanOverride"]
    with pytest.raises(ValueError, match="Invalid pipeline.final_labels"):
        validate_defense_report(bad_label)

    bad_ckpt = copy.deepcopy(good)
    bad_ckpt["checkpoint_m4"]["primary_policy_met"] = "yes"
    with pytest.raises(ValueError, match="Invalid checkpoint_m4.primary_policy_met"):
        validate_defense_report(bad_ckpt)

    bad_policy_file = copy.deepcopy(good)
    bad_policy_file["protocol"]["policy_file_sha256"] = "not-a-sha256"
    with pytest.raises(ValueError, match="Invalid policy_file_sha256"):
        validate_defense_report(bad_policy_file)


def test_artifacts_registry_and_api_routes_for_sprint12(tmp_path: Path) -> None:
    assert "comparison-v1" in REPORTS
    assert "sprint12" in REPORTS
    assert "sprint12_ablation" in FIGURES
    assert "sprint12_adaptive_vs_nonadaptive" in FIGURES

    docs = tmp_path / "docs"
    (docs / "results").mkdir(parents=True)
    report = _sample_sprint12_report()
    (docs / "results" / "defense_sprint12_comparison_v1.json").write_text(
        json.dumps(report), encoding="utf-8"
    )
    (docs / "comparison_report_v1.md").write_text("# Comparison Report v1\n", encoding="utf-8")
    (docs / "sprint12_report.md").write_text("# Sprint 12 report\n", encoding="utf-8")

    app = create_app(store=ArtifactStore(docs))
    client = TestClient(app)

    r_def = client.get("/v1/defenses")
    assert r_def.status_code == 200
    body = r_def.json()
    assert len(body["defenses"]) == 1
    assert body["defenses"][0]["sprint"] == 12
    assert body["defenses"][0]["ablation"][0]["id"] == "undefended_baseline"

    r_cmp = client.get("/v1/reports/comparison-v1")
    assert r_cmp.status_code == 200
    assert "Comparison Report v1" in r_cmp.json()["content"]

    r_s12 = client.get("/v1/reports/sprint12")
    assert r_s12.status_code == 200
    assert "Sprint 12 report" in r_s12.json()["content"]

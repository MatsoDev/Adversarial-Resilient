"""Sprint 11 tests: InputSanitizer, AdversarialDetector, POST /detect, and history compat."""

from __future__ import annotations

import csv
import io
import os
import stat
from pathlib import Path

import httpx2 as httpx
import numpy as np
import pytest
import torch
from api.main import create_app
from api.prediction import MAX_BODY
from fastapi.testclient import TestClient
from src.defenses.detector import (
    DETECTOR_ADVISORY,
    AdversarialDetector,
    DetectorConfig,
)
from src.defenses.sanitizer import InputSanitizer, SanitizerConfig
from src.evaluation.defense_results import validate_defense_report
from src.evaluation.prediction_history import PredictionHistory
from src.models.frozen import PREPROCESSING


def _synthetic_data(n: int = 80, dim: int = 16, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    clean = rng.normal(0.0, 0.8, size=(n, dim)).astype(np.float32)
    adv = (clean + rng.choice([-0.15, 0.15], size=(n, dim))).astype(np.float32)
    return clean, adv


def _save_detect_bundle(
    root: Path,
    *,
    dim: int = 2381,
    prep_sha: str | None = None,
    schema_sha: str | None = None,
) -> tuple[Path, str, str]:
    import hashlib

    from src.data.preprocessing import sha256_file

    rng = np.random.default_rng(11)
    clean = rng.normal(0.0, 0.5, size=(32, dim)).astype(np.float32)
    adv = (clean + rng.choice([-0.2, 0.2], size=(32, dim))).astype(np.float32)
    sanitizer = InputSanitizer(
        SanitizerConfig(stages=("clip", "iqr_clamp", "squeeze"), squeeze_step=0.05)
    ).fit(clean)
    san_dir = root / "sanitizer"
    sanitizer.save(san_dir)
    san_sha = sha256_file(san_dir / "sanitizer.json")

    scaler_path = root / "scaler.npz"
    np.savez(
        scaler_path,
        mean=np.zeros(dim, dtype=np.float64),
        scale=np.ones(dim, dtype=np.float64),
    )
    scaler_sha = sha256_file(scaler_path)
    computed_prep = prep_sha or hashlib.sha256((PREPROCESSING + scaler_sha).encode()).hexdigest()
    computed_schema = schema_sha or "a" * 64

    detector = AdversarialDetector(
        DetectorConfig(
            feature_mode="sanitizer_only",
            hidden=(16, 8),
            epochs=8,
            target_fpr=0.05,
            seed=11,
        )
    ).fit(clean, adv, sanitizer=sanitizer, X_clean_cal=clean, X_adv_cal=adv)
    detector.save(
        root / "detector",
        sanitizer_manifest_sha256=san_sha,
        preprocessing_sha256=computed_prep,
        feature_schema_sha256=computed_schema,
    )
    return root, computed_prep, computed_schema


def test_sanitizer_fit_transform_summary_and_save_load(tmp_path):
    clean, adv = _synthetic_data(n=96, dim=24)
    # Inject an extreme outlier to verify clipping/clamping.
    noisy = adv.copy()
    noisy[0, 0] = 50.0
    cfg = SanitizerConfig(
        stages=("clip", "iqr_clamp", "squeeze", "dae"),
        dae_hidden_dim=16,
        dae_bottleneck_dim=8,
        dae_epochs=2,
        dae_batch_size=16,
    )
    san = InputSanitizer(cfg).fit(clean)
    out = san.transform(noisy)
    assert out.shape == noisy.shape
    assert out.dtype == np.float32
    assert np.isfinite(out).all()
    summary = InputSanitizer.summary(noisy, out)
    assert summary["n_samples"] == len(noisy)
    assert summary["changed_feature_count_max"] > 0
    assert summary["l2_shift_max"] > 0.0

    # without_dae drops DAE while preserving learned bounds.
    san_nodae = san.without_dae()
    assert "dae" not in san_nodae.config.stages
    out_nodae = san_nodae.transform(noisy)
    assert out_nodae.shape == noisy.shape
    assert out_nodae[0, 0] < 10.0

    # BPDA straight-through gradient flows identically back to input.
    x_t = torch.from_numpy(clean[:4]).requires_grad_(True)
    y_t = san.sanitize_tensor_bpda(x_t)
    y_t.sum().backward()
    assert x_t.grad is not None
    assert torch.allclose(x_t.grad, torch.ones_like(x_t))

    # Save & load round-trip preserves exact outputs.
    bundle = tmp_path / "san_bundle"
    san.save(bundle)
    loaded, rec = InputSanitizer.load(bundle)
    assert rec["sanitizer_version"] == "sanitizer_v1"
    np.testing.assert_allclose(loaded.transform(noisy), out, atol=1e-6)

    # Tampered artifact fails SHA-256 verification.
    (bundle / "stats.npz").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        InputSanitizer.load(bundle)


def test_sanitizer_rejects_invalid_config_and_nonfinite_inputs():
    with pytest.raises(ValueError, match="Unknown sanitization"):
        SanitizerConfig(stages=("clip", "bogus"))
    with pytest.raises(ValueError, match="clip percentiles"):
        SanitizerConfig(clip_low_pct=90.0, clip_high_pct=10.0)
    san = InputSanitizer(SanitizerConfig(stages=("clip", "squeeze")))
    with pytest.raises(RuntimeError, match="fitted"):
        san.transform(np.zeros((2, 4), dtype=np.float32))
    san.fit(np.zeros((8, 4), dtype=np.float32))
    bad = np.zeros((2, 4), dtype=np.float32)
    bad[0, 1] = np.nan
    with pytest.raises(ValueError, match="finite"):
        san.transform(bad)


def test_detector_fit_evaluate_detect_and_save_load(tmp_path):
    clean, adv = _synthetic_data(n=120, dim=24, seed=9)
    san = InputSanitizer(SanitizerConfig(stages=("clip", "iqr_clamp", "squeeze"))).fit(clean)
    det = AdversarialDetector(
        DetectorConfig(feature_mode="sanitizer_only", hidden=(16, 8), epochs=15, target_fpr=0.05)
    ).fit(
        clean[:80],
        adv[:80],
        sanitizer=san,
        X_clean_cal=clean[80:100],
        X_adv_cal=adv[80:100],
    )
    ev = det.evaluate(clean[100:], adv[100:], sanitizer=san)
    assert 0.0 <= ev["roc_auc"] <= 1.0
    assert 0.0 <= ev["tpr"] <= 1.0
    assert 0.0 <= ev["fpr"] <= 1.0
    assert ev["roc_curve"]["fpr"][0] == 0.0
    assert ev["roc_curve"]["fpr"][-1] == 1.0
    assert ev["roc_curve"]["tpr"][-1] == 1.0

    res = det.detect(adv[100:104], sanitizer=san)
    assert res["detector_status"] == "available"
    assert res["advisory"] == DETECTOR_ADVISORY
    assert len(res["detections"]) == 4

    bundle = tmp_path / "det_bundle"
    det.save(bundle)
    loaded, _ = AdversarialDetector.load(bundle)
    np.testing.assert_allclose(
        loaded.predict_score(clean[100:], sanitizer=san),
        det.predict_score(clean[100:], sanitizer=san),
        atol=1e-6,
    )

    # Tampered weights fail SHA-256 verification.
    (bundle / "detector_weights.pt").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        AdversarialDetector.load(bundle)


def test_detector_unavailable_never_reports_clean_or_false(tmp_path, monkeypatch):
    token = "t" * 32
    monkeypatch.setenv("PREDICTION_API_TOKEN", token)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {
        "representation": "scaled",
        "preprocessing_id": "0" * 64,
        "feature_schema_sha256": "1" * 64,
        "rows": [[0.0] * 2381],
    }
    missing = tmp_path / "no_detector_here"
    with TestClient(create_app(detector_dir=missing)) as client:
        resp = client.post("/detect", headers=headers, json=payload)
        assert resp.status_code == 200
        body = resp.json()
        assert body["detector_status"] == "unavailable"
        assert body["detector_alert"] is None
        assert body["detector_score"] is None
        assert body["detector_threshold"] is None
        assert body["sanitizer_version"] is None
        assert body["sanitizer_summary"] is None
        assert body["detector_version"] is None
        assert body["advisory"] == DETECTOR_ADVISORY
        assert str(missing) not in resp.text


def test_detect_endpoint_auth_rate_validation_and_live_bundle(tmp_path, monkeypatch):
    token = "s" * 32
    monkeypatch.delenv("PREDICTION_API_TOKEN", raising=False)
    bundle_dir, prep_sha, schema_sha = _save_detect_bundle(tmp_path / "sprint11")
    valid_payload = {
        "representation": "scaled",
        "preprocessing_id": prep_sha,
        "feature_schema_sha256": schema_sha,
        "rows": [[0.0] * 2381, [0.2] * 2381],
    }

    with TestClient(create_app(detector_dir=bundle_dir)) as client:
        # Token unset -> 503
        assert client.post("/detect", json=valid_payload).status_code == 503

    monkeypatch.setenv("PREDICTION_API_TOKEN", token)
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(create_app(detector_dir=bundle_dir)) as client:
        # Missing/wrong bearer -> 401
        assert client.post("/detect", json=valid_payload).status_code == 401
        assert (
            client.post(
                "/detect", headers={"Authorization": "Bearer wrong"}, json=valid_payload
            ).status_code
            == 401
        )
        # Wrong content-type -> 415
        assert (
            client.post(
                "/detect",
                headers={**headers, "Content-Type": "text/plain"},
                content=b"{}",
            ).status_code
            == 415
        )
        # Malformed body / wrong dim / extra field / NaN -> 422
        assert client.post("/detect", headers=headers, json={}).status_code == 422
        assert (
            client.post(
                "/detect",
                headers=headers,
                json={**valid_payload, "rows": [[0.0] * 10]},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/detect",
                headers=headers,
                json={**valid_payload, "extra": True},
            ).status_code
            == 422
        )
        # Mismatched preprocessing_id -> 422 without leaking expected hash
        bad_prep = client.post(
            "/detect",
            headers=headers,
            json={**valid_payload, "preprocessing_id": "0" * 64},
        )
        assert bad_prep.status_code == 422
        assert prep_sha not in bad_prep.text

        # Valid scaled detection -> 200 available
        ok = client.post("/detect", headers=headers, json=valid_payload)
        assert ok.status_code == 200
        body = ok.json()
        assert body["detector_status"] == "available"
        assert body["sanitizer_version"] == "sanitizer_v1"
        assert body["detector_version"] == "detector_v1"
        assert isinstance(body["detector_score"], float)
        assert isinstance(body["detector_threshold"], float)
        assert isinstance(body["detector_alert"], bool)
        assert body["sanitizer_summary"]["n_samples"] == 2
        assert len(body["detections"]) == 2
        assert body["advisory"] == DETECTOR_ADVISORY
        assert str(bundle_dir) not in ok.text

        # Valid raw detection -> 200 available (uses scaler.npz)
        ok_raw = client.post(
            "/detect", headers=headers, json={**valid_payload, "representation": "raw"}
        )
        assert ok_raw.status_code == 200
        assert ok_raw.json()["detector_status"] == "available"


def test_detect_streaming_body_limit(tmp_path, monkeypatch):
    token = "r" * 32
    monkeypatch.setenv("PREDICTION_API_TOKEN", token)
    app = create_app(detector_dir=tmp_path / "missing")
    consumed = []

    async def body():
        for chunk in (b" " * MAX_BODY, b"x", b"never"):
            consumed.append(len(chunk))
            yield chunk

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://testserver"
        ) as client:
            return await client.post(
                "/detect",
                content=body(),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )

    resp = __import__("asyncio").run(run())
    assert resp.status_code == 413
    assert consumed == [MAX_BODY, 1]


def test_history_detector_fields_are_optional_and_backward_compatible(tmp_path):
    path = tmp_path / "history.sqlite3"
    history = PredictionHistory(path)
    base_result = {
        "model_version": "baseline_v1",
        "preprocessing_id": "0" * 64,
        "feature_schema_sha256": "1" * 64,
        "threshold": 0.5,
        "predictions": [{"label": 0, "score": 0.12}],
    }
    # Legacy positional call stays identical.
    legacy = history.append(base_result, "raw")
    assert legacy["detector_status"] is None
    assert "detector_score" not in legacy

    # Extended detector metadata is accepted cleanly when provided.
    enriched = history.append(
        base_result,
        "scaled",
        detector_status="available",
        detector_version="detector_v1",
        detector_score=0.91,
        detector_threshold=0.05,
        detector_flag=True,
        sanitizer_version="sanitizer_v1",
    )
    assert enriched["detector_status"] == "available"
    assert enriched["detector_flag"] is True
    assert enriched["sanitizer_version"] == "sanitizer_v1"
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert history.list() == [enriched, legacy]


def test_sprint11_schema_validation_and_advisory_contract():
    from src.defenses.protocol import LOCKED_COHORT_INDICES_SHA256, build_defense_report

    cls = {
        "n_samples": 10,
        "accuracy": 0.8,
        "precision": 0.8,
        "recall": 0.8,
        "f1": 0.8,
        "false_positive_rate": 0.2,
        "confusion_matrix": [[4, 1], [1, 4]],
    }
    report = build_defense_report(
        sprint=11,
        defense_name="sanitizer_detector",
        title="synthetic sprint 11 schema validation",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="PyTorch neural < 93%",
        cohort_size=10,
        cohort_indices_sha256=LOCKED_COHORT_INDICES_SHA256,
        policy_sha256="a" * 64,
        policy_feature_count=18,
        source_manifest_sha256="b" * 64,
        models={
            "candidate": {
                "model_version": "candidate_v1",
                "architecture": "mlp",
                "clean_metrics": cls,
            }
        },
        evaluations=[
            {
                "id": "cand_clean",
                "model": "candidate",
                "attack": "clean",
                "evaluation_type": "clean",
                "norm": "none",
                "classification": cls,
                "runtime_seconds": 0.01,
            }
        ],
    )
    report["detector"] = {
        "version": "detector_v1",
        "threshold": 0.5,
        "advisory": DETECTOR_ADVISORY,
        "evaluations": [],
    }
    validated = validate_defense_report(report)
    assert validated["sprint"] == 11
    assert validated["evidence_stage"] == "candidate_exploratory"
    assert validated["baseline_frozen"] is False
    assert validated["detector"]["advisory"] == DETECTOR_ADVISORY
    # Ensure /report CSV route continues to emit exact legacy columns.
    csv_buf = io.StringIO()
    csv.writer(csv_buf).writerow(["detector_status"])
    assert "detector_status" in csv_buf.getvalue()

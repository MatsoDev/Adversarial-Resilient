"""Regression tests for Sprint 16 remediation fixes (P0–P3)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest
import torch
from api.main import create_app
from fastapi.testclient import TestClient
from scripts import art_quickstart
from scripts.run_sprint12_ablation import _masked_policy_pgd
from src.attacks.constraints import FeaturePolicy
from src.attacks.dataset import verify_adversarial_dataset
from src.data.preprocessing import sha256_file
from src.defenses.adversarial_training import policy_bounds_tensors
from src.defenses.ensemble import DiverseEnsemble, EnsembleMember
from src.defenses.integrity import load_bundle_manifest
from src.defenses.protocol import load_locked_cohort
from src.evaluation.pdf_report import DEFAULT_RELEASE, DEFAULT_SPRINT
from src.evaluation.prediction_history import PredictionHistory
from src.models.frozen import FrozenBaseline, transform
from src.models.sampling import index_hash
from torch import nn


def test_prediction_api_token_rejects_internal_whitespace(tmp_path: Path, monkeypatch):
    bad_token = "a" + (" " * 30) + "b"
    monkeypatch.setenv("PREDICTION_API_TOKEN", bad_token)
    app = create_app(
        baseline_dir=tmp_path / "missing_bundle",
        history_path=tmp_path / "history.sqlite3",
        detector_dir=tmp_path / "missing_detector",
    )
    with TestClient(app) as client:
        resp = client.get("/v1/baseline", headers={"Authorization": f"Bearer {bad_token}"})
        assert resp.status_code == 503


def test_disabled_docs_404_retains_csp_and_no_store(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("API_DOCS_ENABLED", "false")
    app = create_app(
        baseline_dir=tmp_path / "missing_bundle",
        history_path=tmp_path / "history.sqlite3",
        detector_dir=tmp_path / "missing_detector",
    )
    with TestClient(app) as client:
        for path in ("/docs", "/redoc"):
            resp = client.get(path)
            assert resp.status_code == 404
            assert resp.headers.get("cache-control") == "no-store"
            assert "default-src 'none'" in resp.headers.get("content-security-policy", "")


def test_history_and_report_authorize_before_query_validation(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PREDICTION_API_TOKEN", "t" * 32)
    app = create_app(
        baseline_dir=tmp_path / "missing_bundle",
        history_path=tmp_path / "history.sqlite3",
        detector_dir=tmp_path / "missing_detector",
    )
    with TestClient(app) as client:
        assert client.get("/history?limit=0").status_code == 401
        assert client.get("/report?format=xml").status_code == 401


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink semantics")
def test_prediction_history_rejects_symlink_before_opening(tmp_path: Path):
    target = tmp_path / "real.sqlite3"
    target.write_bytes(b"")
    link = tmp_path / "link.sqlite3"
    link.symlink_to(target)
    hist = PredictionHistory(link)
    with pytest.raises(ValueError, match="symlink"):
        hist.list()
    with pytest.raises(ValueError, match="symlink"):
        hist.schema_version()


def test_load_bundle_manifest_rejects_escape_oversize_and_nonfinite(tmp_path: Path):
    (tmp_path / "bundle.json").write_text('{"x": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="Nonfinite"):
        load_bundle_manifest(tmp_path)

    (tmp_path / "big.json").write_text("{" + '"a":"' + ("x" * 64) + '"}', encoding="utf-8")
    with pytest.raises(ValueError, match="oversized"):
        load_bundle_manifest(tmp_path, filename="big.json", max_bytes=32)

    outside = tmp_path.parent / f"{tmp_path.name}_outside.json"
    outside.write_text("{}", encoding="utf-8")
    try:
        with pytest.raises(ValueError, match="escapes"):
            load_bundle_manifest(tmp_path, filename=f"../{outside.name}")
    finally:
        outside.unlink(missing_ok=True)


def test_frozen_baseline_rejects_nonfinite_and_bool_fields(tmp_path: Path):
    (tmp_path / "bundle.json").write_text('{"schema_version": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="Nonfinite"):
        FrozenBaseline(tmp_path, require_frozen=False)

    (tmp_path / "bundle.json").write_text(
        json.dumps(
            {
                "schema_version": True,
                "preprocessing": "signed-log1p-standardize-v1",
                "manifest_sha256": "0" * 64,
                "generated_at": "2027-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Incompatible bundle"):
        FrozenBaseline(tmp_path, require_frozen=False)


def test_verify_adversarial_dataset_rejects_empty_artifacts(tmp_path: Path):
    (tmp_path / "metadata.json").write_text(json.dumps({"artifacts": {}}), encoding="utf-8")
    failures = verify_adversarial_dataset(tmp_path)
    assert failures == ["missing or empty artifacts manifest"]


def test_load_locked_cohort_detects_clean_npz_tampering(tmp_path: Path):
    X_clean = np.zeros((2, 4), dtype=np.float32)
    X_raw = np.zeros((2, 4), dtype=np.float32)
    y = np.array([0, 1], dtype=np.int64)
    idx = np.array([0, 1], dtype=np.int64)
    clean_path = tmp_path / "clean.npz"
    np.savez_compressed(clean_path, X_clean=X_clean, X_raw=X_raw, y=y, split_indices=idx)
    meta = {
        "cohort_indices_sha256": index_hash(idx),
        "artifacts": {
            "clean": {
                "file": "clean.npz",
                "size_bytes": clean_path.stat().st_size,
                "sha256": "0" * 64,
            }
        },
        "configurations": [],
    }
    (tmp_path / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_locked_cohort(
            tmp_path, expected_indices_sha256=index_hash(idx), require_replayed=False
        )

    meta["artifacts"]["clean"]["sha256"] = sha256_file(clean_path)
    (tmp_path / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    loaded = load_locked_cohort(
        tmp_path, expected_indices_sha256=index_hash(idx), require_replayed=False
    )
    assert loaded.X_clean.shape == (2, 4)


def test_ensemble_hard_vote_evaluate_matches_strict_majority():
    # Two-member tie: vote_fraction = 0.5, strict majority votes = 0.
    m1 = EnsembleMember("a", "mlp", False, lambda X: np.array([0.9, 0.1]))
    m2 = EnsembleMember("b", "mlp", False, lambda X: np.array([0.1, 0.1]))
    ens = DiverseEnsemble([m1, m2])
    y = np.array([1, 0], dtype=np.int64)
    X = np.zeros((2, 3), dtype=np.float32)

    hv = ens.hard_vote(X, threshold=0.5)
    assert hv["votes"].tolist() == [0, 0]
    ev = ens.evaluate(X, y, mode="hard", threshold=0.5)
    # Must reflect strict-majority [0, 0] (accuracy 0.5), NOT vote_fraction >= 0.5 (accuracy 1.0).
    assert ev["classification"]["accuracy"] == 0.5
    assert ev["classification"]["confusion_matrix"] == [[1, 0], [1, 0]]


def test_masked_policy_pgd_enforces_feature_policy_projection():
    policy = FeaturePolicy(
        {
            "schema_version": 1,
            "status": "reviewed_feature_space",
            "reviewer": "test",
            "features": [
                {
                    "index": 0,
                    "minimum": 0,
                    "maximum": 100,
                    "integer": True,
                    "nondecreasing": True,
                    "max_increase": 5,
                    "operation": "test integer nondecreasing",
                },
                {
                    "index": 1,
                    "minimum": 0.0,
                    "maximum": 10.0,
                    "integer": False,
                    "nondecreasing": False,
                    "operation": "test float",
                },
            ],
        },
        dimension=4,
    )
    X_raw = np.array([[10.0, 2.0, 5.0, 1.0], [20.0, 3.0, 6.0, 2.0]], dtype=np.float32)
    mean = np.zeros(4, dtype=np.float64)
    scale = np.ones(4, dtype=np.float64)
    X_clean = transform(X_raw, mean, scale)
    y = np.array([0, 1], dtype=np.int64)

    model = nn.Linear(4, 1)
    with torch.no_grad():
        model.weight.copy_(torch.tensor([[2.0, -3.0, 4.0, -1.0]]))
        model.bias.zero_()

    mask_t, low_t, high_t = policy_bounds_tensors(policy, mean, scale)
    X_adv = _masked_policy_pgd(
        model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.25,
        steps=10,
        step_size=0.05,
        policy=policy,
        original_raw=X_raw,
        mean=mean,
        scale=scale,
    )
    reprojected = policy.project(X_adv, X_raw, mean, scale, epsilon=0.25)
    assert np.array_equal(reprojected, X_adv)
    # Immutable coords (2, 3) stay bit-identical.
    assert np.array_equal(X_adv[:, 2:], X_clean[:, 2:])
    # Nondecreasing coordinate 0 never drops below clean.
    assert np.all(X_adv[:, 0] >= X_clean[:, 0])


def test_pdf_report_defaults_match_v1_release():
    assert DEFAULT_RELEASE == "v1.0.0"
    assert DEFAULT_SPRINT == "Sprint 16"


def test_art_quickstart_output_dir_skips_ensure_dirs(tmp_path: Path, monkeypatch):
    called = False

    def _boom():
        nonlocal called
        called = True
        raise AssertionError("ensure_dirs must not run when output_dir is specified")

    monkeypatch.setattr(art_quickstart, "ensure_dirs", _boom)
    args = art_quickstart.parse_args(
        ["--synthetic", "--epochs", "1", "--eps", "0.1", "--seed", "0", "--cw-samples", "2"]
    )
    art_quickstart.run_demo(args, output_dir=tmp_path)
    assert not called

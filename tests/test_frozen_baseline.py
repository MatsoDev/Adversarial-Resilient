"""Focused contract and branch-coverage tests for src.models.frozen."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from src.data.preprocessing import sha256_file, write_json_atomic
from src.models.frozen import BUNDLE_FILES, PREPROCESSING, FrozenBaseline, make_model, transform
from src.models.tabular import TabularCNN, TabularMLP

DIM = 2381


def _build_bundle(
    root: Path,
    *,
    architecture: str = "mlp",
    require_frozen: bool = True,
    constant_logit: float | None = None,
) -> tuple[Path, dict]:
    root.mkdir(parents=True, exist_ok=True)
    if architecture == "mlp":
        config = {"architecture": "mlp", "hidden": [8], "dropout": 0.0}
    else:
        config = {"architecture": "cnn", "dropout": 0.0}
    model = make_model(config, DIM)
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        if constant_logit is not None:
            model.net[-1].bias.fill_(constant_logit)
    torch.save(model.state_dict(), root / "weights.pt")
    np.savez(
        root / "scaler.npz",
        mean=np.zeros(DIM, dtype=np.float64),
        scale=np.ones(DIM, dtype=np.float64),
    )
    write_json_atomic(root / "features.json", [f"f{i}" for i in range(DIM)])
    artifacts = {
        key: {
            "file": filename,
            "size_bytes": (root / filename).stat().st_size,
            "sha256": sha256_file(root / filename),
        }
        for key, filename in BUNDLE_FILES.items()
    }
    preprocessing_sha = hashlib.sha256(
        (PREPROCESSING + artifacts["scaler"]["sha256"]).encode()
    ).hexdigest()
    record = {
        "schema_version": 1,
        "dataset": "ember2018",
        "feature_count": DIM,
        "generated_at": "2026-01-01T00:00:00+00:00",
        "manifest_sha256": "a" * 64,
        "feature_schema_sha256": artifacts["features"]["sha256"],
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "selected_config": config,
        "temperature": 1.0,
        "operating_threshold": 0.5,
        "subset": False if require_frozen else True,
        "test_evaluated": require_frozen,
        "status": "frozen" if require_frozen else "blocked_subset",
        "model_version": "baseline_v1" if require_frozen else "sprint4_candidate",
        "validation_metrics": {"accuracy": 0.95},
        "test_metrics": {"accuracy": 0.96} if require_frozen else None,
        "test_operating_point": {"threshold": 0.5, "recall": 0.95} if require_frozen else None,
        "artifacts": artifacts,
    }
    write_json_atomic(root / "bundle.json", record)
    return root, record


def _rewrite_bundle(root: Path, record: dict) -> dict:
    write_json_atomic(root / "bundle.json", record)
    return record


def test_make_model_supports_mlp_cnn_and_rejects_unknown():
    assert isinstance(
        make_model({"architecture": "mlp", "hidden": [8], "dropout": 0.1}, DIM), TabularMLP
    )
    assert isinstance(make_model({"architecture": "cnn", "dropout": 0.1}, DIM), TabularCNN)
    with pytest.raises(ValueError, match="Unknown architecture"):
        make_model({"architecture": "transformer"}, DIM)


def test_transform_rejects_nonfinite_inputs_and_outputs():
    mean = np.zeros(2, dtype=np.float64)
    scale = np.ones(2, dtype=np.float64)
    with pytest.raises(ValueError, match="Features must be finite"):
        transform([[1.0, np.nan]], mean, scale)
    with pytest.raises(ValueError, match="Features must be finite"):
        transform([[1.0, np.inf]], mean, scale)
    with pytest.raises(ValueError, match="Nonfinite transformed features"):
        transform([[1.0, 1.0]], mean, np.array([1e-300, 1.0], dtype=np.float64))


def test_bundle_manifest_escape_and_oversized_manifest(tmp_path):
    root, _ = _build_bundle(tmp_path / "bundle")
    outside = tmp_path / "outside.json"
    outside.write_bytes((root / "bundle.json").read_bytes())
    (root / "bundle.json").unlink()
    try:
        (root / "bundle.json").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError, match="escapes model root"):
        FrozenBaseline(root)

    big_root = tmp_path / "big"
    big_root.mkdir()
    (big_root / "bundle.json").write_bytes(b" " * (2 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="Oversized bundle"):
        FrozenBaseline(big_root)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"schema_version": 2}, "Incompatible bundle"),
        ({"preprocessing": "other"}, "Incompatible bundle"),
        ({"manifest_sha256": None}, "Invalid manifest identity"),
        ({"manifest_sha256": "A" * 64}, "Invalid manifest identity"),
        ({"manifest_sha256": "a" * 63}, "Invalid manifest identity"),
        ({"manifest_sha256": "z" * 64}, "Invalid manifest identity"),
        ({"generated_at": None}, "Invalid bundle timestamp"),
        ({"generated_at": ""}, "Invalid bundle timestamp"),
        ({"generated_at": "   "}, "Invalid bundle timestamp"),
        ({"test_operating_point": None}, "No frozen baseline"),
        ({"test_operating_point": []}, "No frozen baseline"),
        ({"dataset": "cicids2017"}, "Incompatible feature schema"),
        ({"feature_count": 10}, "Incompatible feature schema"),
        ({"preprocessing_sha256": "0" * 64}, "Invalid preprocessing identity"),
        ({"temperature": 0.0}, "Invalid calibration"),
        ({"temperature": -1.0}, "Invalid calibration"),
        ({"temperature": float("nan")}, "Invalid calibration"),
        ({"temperature": float("inf")}, "Invalid calibration"),
        ({"operating_threshold": float("nan")}, "Invalid threshold"),
        ({"operating_threshold": float("inf")}, "Invalid threshold"),
    ],
)
def test_bundle_metadata_validation(tmp_path, change, message):
    root, record = _build_bundle(tmp_path / "bundle")
    _rewrite_bundle(root, {**record, **change})
    with pytest.raises(ValueError, match=message):
        FrozenBaseline(root)


def test_bundle_artifacts_and_oversized_weight_guard(tmp_path, monkeypatch):
    root, record = _build_bundle(tmp_path / "bundle")
    bad_keys = deepcopy(record)
    bad_keys["artifacts"].pop("features")
    _rewrite_bundle(root, bad_keys)
    with pytest.raises(ValueError, match="Invalid bundle artifacts"):
        FrozenBaseline(root)

    bad_path = deepcopy(record)
    bad_path["artifacts"]["weights"]["file"] = "evil.pt"
    _rewrite_bundle(root, bad_path)
    with pytest.raises(ValueError, match="Invalid bundle path"):
        FrozenBaseline(root)

    _rewrite_bundle(root, record)
    real_stat = Path.stat

    def fake_stat(self, *args, **kwargs):
        if self.name == "weights.pt":
            return SimpleNamespace(st_size=128 * 1024 * 1024 + 1)
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", fake_stat)
    with pytest.raises(ValueError, match="Oversized model artifact"):
        FrozenBaseline(root)


@pytest.mark.parametrize(
    ("features", "rehash"),
    [
        (["f0"] * 10, True),
        (["dup"] * DIM, True),
        ([i for i in range(DIM)], True),
        ([f"g{i}" for i in range(DIM)], False),
    ],
)
def test_bundle_rejects_invalid_feature_schema(tmp_path, features, rehash):
    root, record = _build_bundle(tmp_path / "bundle")
    write_json_atomic(root / "features.json", features)
    digest = sha256_file(root / "features.json")
    record = deepcopy(record)
    record["artifacts"]["features"].update(
        sha256=digest, size_bytes=(root / "features.json").stat().st_size
    )
    if rehash:
        record["feature_schema_sha256"] = digest
    _rewrite_bundle(root, record)
    with pytest.raises(ValueError, match="Invalid feature schema"):
        FrozenBaseline(root)


@pytest.mark.parametrize(
    ("mean", "scale"),
    [
        (np.zeros(DIM - 1), np.ones(DIM)),
        (np.zeros(DIM), np.ones(DIM - 1)),
        (np.full(DIM, np.nan), np.ones(DIM)),
        (np.zeros(DIM), np.full(DIM, np.inf)),
        (np.zeros(DIM), np.zeros(DIM)),
        (np.zeros(DIM), np.full(DIM, -1.0)),
    ],
)
def test_bundle_rejects_invalid_scaler(tmp_path, mean, scale):
    root, record = _build_bundle(tmp_path / "bundle")
    np.savez(root / "scaler.npz", mean=mean, scale=scale)
    digest = sha256_file(root / "scaler.npz")
    record = deepcopy(record)
    record["artifacts"]["scaler"].update(
        sha256=digest, size_bytes=(root / "scaler.npz").stat().st_size
    )
    record["preprocessing_sha256"] = hashlib.sha256((PREPROCESSING + digest).encode()).hexdigest()
    _rewrite_bundle(root, record)
    with pytest.raises(ValueError, match="Invalid scaler"):
        FrozenBaseline(root)


def test_bundle_rejects_nonfinite_weights(tmp_path):
    root, record = _build_bundle(tmp_path / "bundle")
    state = torch.load(root / "weights.pt", map_location="cpu", weights_only=True)
    first_key = next(iter(state))
    state[first_key].fill_(float("nan"))
    torch.save(state, root / "weights.pt")
    record = deepcopy(record)
    record["artifacts"]["weights"].update(
        sha256=sha256_file(root / "weights.pt"),
        size_bytes=(root / "weights.pt").stat().st_size,
    )
    _rewrite_bundle(root, record)
    with pytest.raises(ValueError, match="Nonfinite weights"):
        FrozenBaseline(root)


def test_cnn_bundle_and_predict_validation(tmp_path):
    root, record = _build_bundle(tmp_path / "cnn_bundle", architecture="cnn", constant_logit=0.0)
    baseline = FrozenBaseline(root)
    valid = dict(
        preprocessing_id=record["preprocessing_sha256"],
        schema_id=record["feature_schema_sha256"],
    )
    raw_out = baseline.predict([[0.0] * DIM], representation="raw", **valid)
    scaled_out = baseline.predict([[0.0] * DIM], representation="scaled", **valid)
    assert raw_out["predictions"] == [{"label": 1, "score": 0.5}]
    assert scaled_out["predictions"] == [{"label": 1, "score": 0.5}]

    with pytest.raises(ValueError, match="Feature schema mismatch"):
        baseline.predict(
            [[0.0] * DIM],
            representation="raw",
            preprocessing_id=record["preprocessing_sha256"],
            schema_id="0" * 64,
        )
    with pytest.raises(ValueError, match="Preprocessing identity mismatch"):
        baseline.predict(
            [[0.0] * DIM],
            representation="raw",
            preprocessing_id="0" * 64,
            schema_id=record["feature_schema_sha256"],
        )
    for bad_rows in (
        [0.0] * DIM,
        np.zeros((0, DIM)),
        np.zeros((33, DIM)),
        np.zeros((1, DIM - 1)),
    ):
        with pytest.raises(ValueError, match="ordered 2381-dimensional"):
            baseline.predict(bad_rows, representation="raw", **valid)
    with pytest.raises(ValueError, match="finite numerical bounds"):
        baseline.predict([[1e31] * DIM], representation="raw", **valid)
    with pytest.raises(ValueError, match="finite numerical bounds"):
        baseline.predict([[1e7] * DIM], representation="scaled", **valid)
    with pytest.raises(ValueError, match="Unknown representation"):
        baseline.predict([[0.0] * DIM], representation="bogus", **valid)

    with torch.no_grad():
        baseline.model.net[-1].bias.fill_(float("nan"))
    with pytest.raises(ValueError, match="Nonfinite prediction"):
        baseline.predict([[0.0] * DIM], representation="scaled", **valid)


def test_candidate_bundle_allows_missing_test_operating_point(tmp_path):
    root, record = _build_bundle(tmp_path / "candidate", require_frozen=False)
    candidate = FrozenBaseline(root, require_frozen=False)
    assert candidate.record["model_version"] == "sprint4_candidate"
    assert json.loads((root / "bundle.json").read_text())["test_operating_point"] is None
    with pytest.raises(ValueError, match="No frozen baseline"):
        FrozenBaseline(root, require_frozen=True)

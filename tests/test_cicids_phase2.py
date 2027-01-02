"""Synthetic unit tests for Stage 3 CIC-IDS-2017 splits, policy, protocol, and runners."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scripts import run_cicids_phase2
from src.data.cicids2017 import DAY_HOLDOUT_FILES, cicids_split_indices, run_cicids_preprocessing
from src.data.preprocessing import sha256_file, write_json_atomic
from src.defenses.cicids_protocol import (
    CICIDS_FEATURE_DIM,
    CICIDS_POLICY_RELPATH,
    fit_signed_log_scaler,
    load_cicids_cohort,
    load_cicids_policy,
    scale_in_chunks,
    verify_cicids_splits_manifest,
)

ROOT = Path(__file__).resolve().parents[1]


def _make_synthetic_cicids_processed(root: Path, *, rows: tuple[int, int, int] = (48, 36, 36)):
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    policy = json.loads((ROOT / CICIDS_POLICY_RELPATH).read_text(encoding="utf-8"))
    names = [f"f{i}" for i in range(CICIDS_FEATURE_DIM)]
    for f in policy["features"]:
        names[f["index"]] = f["name"]

    artifacts = {}
    for split, n in zip(("train", "val", "test"), rows, strict=True):
        y = np.tile([0, 1], n // 2).astype(np.int8)
        X = np.abs(rng.normal(loc=10.0, scale=2.0, size=(n, CICIDS_FEATURE_DIM))).astype(np.float32)
        for f in policy["features"]:
            idx = f["index"]
            lo = max(float(f["minimum"]), 1.0 if f["integer"] else 0.0)
            hi = min(float(f["maximum"]), 100.0)
            vals = rng.uniform(lo, hi, size=n)
            X[:, idx] = (
                np.rint(vals).astype(np.float32) if f["integer"] else vals.astype(np.float32)
            )
        X[:, 0] = (y * 2 - 1).astype(np.float32) * 5.0
        np.save(root / f"{split}_X.npy", X)
        np.save(root / f"{split}_y_binary.npy", y)
        artifacts[f"{split}_X"] = {
            "file": f"{split}_X.npy",
            "sha256": sha256_file(root / f"{split}_X.npy"),
            "size_bytes": (root / f"{split}_X.npy").stat().st_size,
        }
        artifacts[f"{split}_y_binary"] = {
            "file": f"{split}_y_binary.npy",
            "sha256": sha256_file(root / f"{split}_y_binary.npy"),
            "size_bytes": (root / f"{split}_y_binary.npy").stat().st_size,
        }

    write_json_atomic(root / "feature_names.json", names)
    write_json_atomic(root / "label_mapping.json", {"binary": {"BENIGN": 0, "ATTACK": 1}})
    for key, fname in (
        ("feature_names", "feature_names.json"),
        ("label_mapping", "label_mapping.json"),
    ):
        artifacts[key] = {
            "file": fname,
            "sha256": sha256_file(root / fname),
            "size_bytes": (root / fname).stat().st_size,
        }
    manifest = {
        "dataset": "cicids2017",
        "subset": True,
        "split_strategy": {"type": "stratified_on_binary_target"},
        "artifacts": artifacts,
    }
    write_json_atomic(root / "manifest.json", manifest)
    return root


def test_cicids_policy_schema_and_rate_coupling_disclosure():
    policy, record, hashes = load_cicids_policy(ROOT / CICIDS_POLICY_RELPATH)
    assert record["dataset"] == "cicids2017"
    assert record["problem_space_validated"] is False
    assert record["feature_dim"] == CICIDS_FEATURE_DIM
    assert len(record["features"]) == 26
    assert "NOT coupled" in record["rate_coupling_note"]
    assert len(hashes["policy_sha256"]) == 64
    assert len(hashes["policy_file_sha256"]) == 64
    assert policy.mask.sum() == 26


def test_cicids_chronological_and_day_holdout_splits(tmp_path):
    rows = []
    for fname in (
        "Monday-WorkingHours.pcap_ISCX.csv",
        "Tuesday-WorkingHours.pcap_ISCX.csv",
        "Wednesday-workingHours.pcap_ISCX.csv",
        "Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv",
        "Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv",
        "Friday-WorkingHours-Morning.pcap_ISCX.csv",
        "Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv",
        "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv",
    ):
        for i in range(10):
            rows.append({"source_file": fname, "source_row": i, "label_binary": i % 2})
    meta = pd.DataFrame(rows)
    binary = meta["label_binary"].to_numpy(dtype=np.int8)

    chrono = cicids_split_indices(binary, meta, strategy="chronological_per_file", seed=42)
    assert set(chrono.keys()) == {"train", "val", "test"}
    assert len(np.concatenate(list(chrono.values()))) == len(meta)
    assert len(set(np.concatenate(list(chrono.values())))) == len(meta)
    for fname in meta["source_file"].unique():
        file_idx = meta.index[meta["source_file"] == fname].to_numpy()
        tr = np.intersect1d(chrono["train"], file_idx)
        va = np.intersect1d(chrono["val"], file_idx)
        te = np.intersect1d(chrono["test"], file_idx)
        assert tr.max() < va.min() < te.min()

    holdout = cicids_split_indices(binary, meta, strategy="day_holdout", seed=42)
    for split_name, expected_files in DAY_HOLDOUT_FILES.items():
        actual_files = set(meta.iloc[holdout[split_name]]["source_file"])
        assert actual_files == expected_files

    with pytest.raises(ValueError, match="Unknown split strategy"):
        cicids_split_indices(binary, meta, strategy="bad")

    # End-to-end preprocessing check with chronological_per_file on synthetic CSVs
    from tests.data_fixtures import standard_cicids_source

    src = standard_cicids_source(tmp_path / "src")
    out = tmp_path / "out_chrono"
    manifest = run_cicids_preprocessing(
        src,
        out,
        verify_source=False,
        force=True,
        split_strategy="chronological_per_file",
    )
    assert manifest["split_strategy"]["type"] == "chronological_per_file"


def test_cicids_protocol_manifest_and_scaler(tmp_path):
    data_dir = _make_synthetic_cicids_processed(tmp_path / "cicids")
    manifest = verify_cicids_splits_manifest(data_dir)
    assert manifest["dataset"] == "cicids2017"
    X_train = np.load(data_dir / "train_X.npy", allow_pickle=False)
    mean, scale = fit_signed_log_scaler(X_train)
    scaled = scale_in_chunks(X_train, mean, scale)
    assert scaled.shape == X_train.shape and np.isfinite(scaled).all()
    cohort = load_cicids_cohort(data_dir, mean, scale, split="test", cohort_size=12, seed=42)
    assert len(cohort.y) == 12
    assert len(cohort.indices_sha256) == 64

    with (data_dir / "test_X.npy").open("ab") as fh:
        fh.write(b"corrupt")
    with pytest.raises(ValueError, match="verification failed"):
        verify_cicids_splits_manifest(data_dir)


def test_run_cicids_phase2_all_five_stages_end_to_end(tmp_path):
    data_dir = _make_synthetic_cicids_processed(tmp_path / "cicids", rows=(48, 36, 36))
    models_dir = tmp_path / "models"
    results_dir = tmp_path / "results"
    common = [
        "--data-dir",
        str(data_dir),
        "--models-dir",
        str(models_dir),
        "--results-dir",
        str(results_dir),
        "--policy",
        str(ROOT / CICIDS_POLICY_RELPATH),
        "--device",
        "cpu",
        "--threads",
        "1",
        "--cohort-size",
        "12",
        "--batch-size",
        "16",
        "--epochs",
        "1",
        "--at-epochs",
        "1",
        "--at-pgd-steps",
        "2",
        "--distill-epochs",
        "1",
        "--dae-epochs",
        "1",
        "--gbdt-max-iter",
        "10",
        "--lgbm-estimators",
        "10",
        "--cw-iterations",
        "3",
        "--seeds",
        "42",
        "--max-sanitizer-fit",
        "48",
        "--max-detector-train",
        "24",
    ]
    for stage in run_cicids_phase2.STAGES:
        assert run_cicids_phase2.main(["--stage", stage, *common]) == 0

    for fn in (
        "cicids_baselines_stratified.json",
        "cicids_at.json",
        "cicids_ensemble_distill.json",
        "cicids_sanitizer_detector.json",
        "cicids_ablation_and_latency.json",
    ):
        payload = json.loads((results_dir / fn).read_text(encoding="utf-8"))
        assert payload["dataset"] == "cicids2017"
        assert payload["problem_space_validated"] is False
        assert payload["coupled_rate_features_enforced"] is False

    ablation = json.loads(
        (results_dir / "cicids_ablation_and_latency.json").read_text(encoding="utf-8")
    )
    assert ablation["fail_closed_missing_detector_passed"] is True
    assert len(ablation["ablation"]) == 8


def test_predict_logits_moves_and_restores_model_device(monkeypatch):
    import torch

    linear = torch.nn.Linear(4, 1)
    calls = []
    orig_to = linear.to

    def spy_to(dev):
        calls.append(str(dev))
        return orig_to(torch.device("cpu"))

    monkeypatch.setattr(linear, "to", spy_to)
    # Simulate a CUDA-tagged input transfer failure avoided by moving model -> target -> original
    orig_from_numpy = torch.from_numpy

    def fake_to_tensor(arr):
        t = orig_from_numpy(arr)
        monkeypatch.setattr(t, "to", lambda _dev: t)
        return t

    monkeypatch.setattr(torch, "from_numpy", fake_to_tensor)
    out = run_cicids_phase2._predict_logits(
        linear, np.zeros((3, 4), dtype=np.float32), device="cuda"
    )
    assert out.shape == (3,)
    assert calls == ["cuda", "cpu"]

"""Synthetic tests for Phase 1 Colab readiness helpers (no real data, no docs writes)."""

from __future__ import annotations

import json
from unittest.mock import Mock

import numpy as np
import pytest
import torch
from scripts import (
    colab_setup,
    generate_adversarial_dataset,
    train_ember_gbdt,
    train_ember_surrogate,
)
from src.attacks import runner as attack_runner
from src.attacks.runner import AttackConfig, BinaryLogits
from src.data.preprocessing import sha256_file, write_json_atomic
from src.models.frozen import FrozenBaseline
from src.models.tuning import Trial, tune_baseline
from src.utils.provenance import resolve_device, runtime_provenance

from tests import test_attacks, test_sprint4

ember = test_sprint4.ember


def test_provenance_and_device_validation(monkeypatch):
    assert resolve_device("cpu") == "cpu"
    with pytest.raises(ValueError, match="cpu or cuda"):
        resolve_device("mps")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(ValueError, match="no usable GPU"):
        resolve_device("cuda")
    info = runtime_provenance("cpu", wall_time_seconds=1.25, art_version="1.20.1")
    assert info["device"] == "cpu"
    assert info["gpu_name"] == "CPU"
    assert info["art_version"] == "1.20.1"
    assert info["wall_time_seconds"] == pytest.approx(1.25)
    for key in ("python_version", "torch_version", "numpy_version", "code_revision"):
        assert key in info


def test_runner_rejects_unavailable_cuda_and_preserves_cpu_device(monkeypatch):
    model = BinaryLogits(torch.nn.Linear(2, 1))
    raw = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    y = np.array([1, 0], dtype=np.int64)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(ValueError, match="no usable GPU"):
        attack_runner.generate(
            model,
            raw,
            y,
            np.zeros(2),
            np.ones(2),
            test_attacks.policy(),
            AttackConfig("FGSM", 0.1),
            device="cuda",
        )
    out = attack_runner.generate(
        model,
        raw,
        y,
        np.zeros(2),
        np.ones(2),
        test_attacks.policy(),
        AttackConfig("FGSM", 0.1),
        device="cpu",
    )
    assert out.shape == raw.shape
    assert next(model.parameters()).device.type == "cpu"


def test_tune_baseline_skip_test_locks_validation_without_opening_test(
    ember, tmp_path, monkeypatch
):
    import src.models.tuning as tuning

    manifest = json.loads((ember / "manifest.json").read_text(encoding="utf-8"))
    manifest["subset"] = False
    write_json_atomic(ember / "manifest.json", manifest)
    (ember / "test_X.npy").unlink()
    monkeypatch.setattr(
        tuning, "logits_for", lambda model, X, indices, mean, scale: np.asarray(X[indices, 0]) * 5
    )
    out = tmp_path / "pending"
    report = tune_baseline(
        ember,
        out,
        trials=(Trial(hidden=(8,), epochs=1, batch_size=16),),
        log_mlflow=False,
        allow_test=False,
    )
    assert report["status"] == "qualified_validation_pending_test"
    assert report["test_evaluated"] is False
    assert report["model_version"] == "sprint4_candidate"
    assert report["wall_time_seconds"] >= 0
    assert "cuda_version" in report and "sklearn_version" in report
    with pytest.raises(ValueError, match="No frozen"):
        FrozenBaseline(out)


def test_train_surrogate_matches_target_contract_without_opening_test(ember, tmp_path):
    (ember / "test_X.npy").unlink()
    target_dir = tmp_path / "target"
    tune_baseline(
        ember,
        target_dir,
        trials=(Trial(hidden=(8,), epochs=1, batch_size=16),),
        log_mlflow=False,
    )
    surrogate_dir = tmp_path / "surrogate"
    report_path = tmp_path / "surrogate_report.json"
    exit_code = train_ember_surrogate.main(
        [
            "--data-dir",
            str(ember),
            "--target-bundle",
            str(target_dir),
            "--output-dir",
            str(surrogate_dir),
            "--architecture",
            "cnn",
            "--epochs",
            "2",
            "--batch-size",
            "16",
            "--patience",
            "2",
            "--no-mlflow",
            "--report",
            str(report_path),
        ]
    )
    assert exit_code == 0
    assert report_path.is_file()
    target = FrozenBaseline(target_dir, require_frozen=False)
    surrogate = FrozenBaseline(surrogate_dir, require_frozen=False)
    assert surrogate.record["model_version"] == "sprint4_candidate"
    assert surrogate.record["test_evaluated"] is False
    assert surrogate.record["surrogate_role"] == "transfer_source"
    assert surrogate.record["preprocessing_sha256"] == target.record["preprocessing_sha256"]
    assert surrogate.record["partitions"] == target.record["partitions"]
    assert (
        surrogate.record["artifacts"]["weights"]["sha256"]
        != target.record["artifacts"]["weights"]["sha256"]
    )
    np.testing.assert_array_equal(surrogate.mean, target.mean)
    np.testing.assert_array_equal(surrogate.scale, target.scale)
    assert len(surrogate.record["history"]) >= 1
    assert surrogate.record["best_epoch"] >= 1


def test_train_ember_gbdt_hist_and_single_shot_gate(ember, tmp_path):
    # Subset run must never open test and handles optional lightgbm cleanly.
    (ember / "test_X.npy").unlink()
    out_subset = tmp_path / "gbdt_subset"
    cfg_path = tmp_path / "gbdt_cfg.json"
    write_json_atomic(
        cfg_path,
        {
            "hist_gbdt": [
                {"max_iter": 10, "learning_rate": 0.1, "max_leaf_nodes": 8, "min_samples_leaf": 2}
            ]
        },
    )
    rc = train_ember_gbdt.main(
        [
            "--data-dir",
            str(ember),
            "--output-dir",
            str(out_subset),
            "--models",
            "hist_gbdt",
            "lightgbm",
            "--configs-json",
            str(cfg_path),
            "--threads",
            "1",
        ]
    )
    assert rc == 2
    report = json.loads((out_subset / "report.json").read_text(encoding="utf-8"))
    assert report["status"] == "blocked_subset"
    assert report["test_evaluated"] is False
    assert report["results"]["hist_gbdt"]["status"] == "completed"
    assert (out_subset / "hist_gbdt.joblib").is_file()
    assert (
        sha256_file(out_subset / "hist_gbdt.joblib")
        == report["results"]["hist_gbdt"]["checkpoint"]["sha256"]
    )
    assert report["results"]["lightgbm"]["status"] in {"completed", "skipped_not_installed"}


def test_train_ember_gbdt_full_pending_test_then_test_once(tmp_path):
    root = tmp_path / "ember_full"
    root.mkdir()
    rng = np.random.default_rng(7)
    for name, count in (("train", 80), ("val", 64), ("test", 40)):
        y = np.tile([0, 1], count // 2).astype(np.int8)
        X = rng.normal(scale=0.1, size=(count, 8)).astype(np.float32)
        X[:, 0] = (y * 2 - 1).astype(np.float32) * 3.0
        np.save(root / f"{name}_X.npy", X)
        np.save(root / f"{name}_y.npy", y)
    write_json_atomic(root / "feature_names.json", [f"f{i}" for i in range(8)])
    write_json_atomic(root / "label_mapping.json", {"0": "benign", "1": "malicious"})
    manifest = {
        "dataset": "ember2018",
        "subset": False,
        "artifacts": {
            p.stem: {"file": p.name, "sha256": sha256_file(p), "size_bytes": p.stat().st_size}
            for p in root.iterdir()
        },
    }
    write_json_atomic(root / "manifest.json", manifest)
    cfg = {
        "hist_gbdt": [
            {"max_iter": 15, "learning_rate": 0.1, "max_leaf_nodes": 8, "min_samples_leaf": 2}
        ]
    }

    pending = train_ember_gbdt.benchmark_gbdt(
        root,
        tmp_path / "gbdt_pending",
        models=("hist_gbdt",),
        configs_override=cfg,
        threads=1,
        allow_test_once=False,
    )
    assert pending["status"] == "qualified_validation_pending_test"
    assert pending["test_evaluated"] is False

    tested = train_ember_gbdt.benchmark_gbdt(
        root,
        tmp_path / "gbdt_tested",
        models=("hist_gbdt",),
        configs_override=cfg,
        threads=1,
        allow_test_once=True,
    )
    assert tested["status"] == "passed_test_gate"
    assert tested["test_evaluated"] is True
    assert tested["results"]["hist_gbdt"]["test_metrics"]["accuracy"] >= 0.93


def test_generate_adversarial_dataset_cli_forwards_device(tmp_path, monkeypatch):
    gen = Mock(return_value=({"configurations": [], "cohort_size": 4}, {}))
    monkeypatch.setattr(generate_adversarial_dataset, "generate_adversarial_dataset", gen)
    rc = generate_adversarial_dataset.main(
        [
            "--policy",
            str(tmp_path / "policy.json"),
            "--output-dir",
            str(tmp_path / "adv"),
            "--manifest-out",
            str(tmp_path / "m.json"),
            "--device",
            "cuda",
            "--skip-cw",
        ]
    )
    assert rc == 0
    assert gen.call_args.kwargs["device"] == "cuda"


def test_colab_setup_initializes_drive_dirs_and_writes_json(tmp_path):
    drive = tmp_path / "drive_arsm"
    out = tmp_path / "env.json"
    rc = colab_setup.main(["--drive-root", str(drive), "--init-drive-dirs", "--output", str(out)])
    assert rc == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["drive"]["exists"] is True
    assert all(payload["drive"]["subdirs"].values())
    assert set(colab_setup.DRIVE_SUBDIRS) == set(payload["drive"]["subdirs"])
    assert "numpy_lt_2" in payload and "cuda_available" in payload


def test_preload_ram_matches_streaming_and_validates_args(ember, tmp_path):
    trial = (Trial(hidden=(8,), epochs=2, batch_size=16),)
    stream = tune_baseline(
        ember, tmp_path / "stream", trials=trial, log_mlflow=False, preload="none"
    )
    ram = tune_baseline(ember, tmp_path / "ram", trials=trial, log_mlflow=False, preload="ram")
    assert stream["trials"][0]["history"] == ram["trials"][0]["history"]
    assert "selection_accuracy" in ram["trials"][0]["history"][0]
    assert stream["validation_metrics"] == ram["validation_metrics"]
    with pytest.raises(ValueError, match="preload"):
        tune_baseline(ember, tmp_path / "bad", trials=trial, log_mlflow=False, preload="disk")
    with pytest.raises(ValueError, match="device='cuda'"):
        tune_baseline(ember, tmp_path / "bad2", trials=trial, log_mlflow=False, preload="cuda")

    surrogate_dir = tmp_path / "surrogate_ram"
    rc = train_ember_surrogate.main(
        [
            "--data-dir",
            str(ember),
            "--target-bundle",
            str(tmp_path / "stream"),
            "--output-dir",
            str(surrogate_dir),
            "--architecture",
            "cnn",
            "--epochs",
            "2",
            "--batch-size",
            "16",
            "--preload",
            "ram",
            "--no-mlflow",
        ]
    )
    assert rc == 0

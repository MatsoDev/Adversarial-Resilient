"""Ensure compact reports never imply class-level counts they cannot determine."""

from __future__ import annotations

import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
import torch
from scripts import analyze_recorded_cohort as cohort
from scripts.analyze_recorded_cohort import (
    analyze,
    main,
    one_coordinate_histogram,
    plot_example,
    recover_after,
)
from src.data.preprocessing import sha256_file, write_json_atomic
from src.models.frozen import BUNDLE_FILES, PREPROCESSING, make_model
from src.models.sampling import index_hash, sample_indices, validation_partitions

DIM = 2381


def _signed_report_fields(report: dict) -> dict:
    report["compatibility_id"] = hashlib.sha256(
        json.dumps(report["identity"], sort_keys=True).encode()
    ).hexdigest()
    return report


@pytest.fixture
def synthetic_cohort(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    y = np.tile([0, 1], 16).astype(np.int8)
    X = np.zeros((32, DIM), dtype=np.float32)
    X[:, 0] = np.where(y == 1, 1.0, -1.0)
    np.save(data_dir / "val_X.npy", X)
    np.save(data_dir / "val_y.npy", y)
    write_json_atomic(data_dir / "feature_names.json", [f"f{i}" for i in range(DIM)])
    write_json_atomic(data_dir / "label_mapping.json", {"0": "benign", "1": "malicious"})
    manifest = {
        "dataset": "ember2018",
        "subset": False,
        "artifacts": {
            p.stem: {"file": p.name, "sha256": sha256_file(p), "size_bytes": p.stat().st_size}
            for p in data_dir.iterdir()
        },
    }
    manifest_path = data_dir / "manifest.json"
    write_json_atomic(manifest_path, manifest)

    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    config = {"architecture": "mlp", "hidden": [4], "dropout": 0.0}
    model = make_model(config, DIM)
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        # Logit equals ReLU(x0) - ReLU(-x0) = x0, cleanly separating labels 0 and 1.
        model.net[0].weight[0, 0] = 1.0
        model.net[0].weight[1, 0] = -1.0
        model.net[1].running_mean.zero_()
        model.net[1].running_var.fill_(1.0)
        model.net[1].weight.fill_(1.0)
        model.net[1].bias.zero_()
        model.net[4].weight[0, 0] = 1.0
        model.net[4].weight[0, 1] = -1.0
        model.net[4].bias.zero_()
    torch.save(model.state_dict(), bundle_dir / "weights.pt")
    np.savez(
        bundle_dir / "scaler.npz",
        mean=np.zeros(DIM, dtype=np.float64),
        scale=np.ones(DIM, dtype=np.float64),
    )
    (bundle_dir / "features.json").write_bytes((data_dir / "feature_names.json").read_bytes())
    artifacts = {
        key: {
            "file": filename,
            "size_bytes": (bundle_dir / filename).stat().st_size,
            "sha256": sha256_file(bundle_dir / filename),
        }
        for key, filename in BUNDLE_FILES.items()
    }
    preprocessing_sha = hashlib.sha256(
        (PREPROCESSING + artifacts["scaler"]["sha256"]).encode()
    ).hexdigest()
    _, _, pool = validation_partitions(y, 42)
    sample_count = 4
    indices = pool[sample_indices(y[pool], sample_count, 42)]
    bundle_record = {
        "schema_version": 1,
        "dataset": "ember2018",
        "feature_count": DIM,
        "seed": 42,
        "generated_at": "2026-01-01T00:00:00+00:00",
        "manifest_sha256": sha256_file(manifest_path),
        "feature_schema_sha256": sha256_file(data_dir / "feature_names.json"),
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": preprocessing_sha,
        "selected_config": config,
        "temperature": 1.0,
        "operating_threshold": 0.5,
        "subset": False,
        "test_evaluated": False,
        "status": "blocked_validation_accuracy",
        "model_version": "sprint4_candidate",
        "validation_metrics": {"accuracy": 1.0},
        "partitions": {"operating": {"rows": len(pool), "indices_sha256": index_hash(pool)}},
        "artifacts": artifacts,
    }
    bundle_path = bundle_dir / "bundle.json"
    write_json_atomic(bundle_path, bundle_record)

    policy = {
        "status": "reviewed_feature_space",
        "reviewer": "synthetic",
        "features": [{"index": 0, "operation": "synthetic"}],
    }
    constraint_sha = hashlib.sha256(
        json.dumps(policy, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()
    # Find the first positive row in the ordered cohort so our example flips 1 -> 0.
    flip_pos = next(pos for pos, idx in enumerate(indices) if y[idx] == 1)
    report = _signed_report_fields(
        {
            "schema_version": 1,
            "status": "completed",
            "experiment_stage": "development_candidate_not_frozen",
            "candidate_reason": "synthetic cohort test",
            "baseline_qualification": {"status": "blocked_validation_accuracy"},
            "generated_at": "2026-01-01T00:00:00+00:00",
            "identity": {
                "dataset": "ember2018",
                "model_version": "sprint4_candidate",
                "model_status": "blocked_validation_accuracy",
                "split": "val",
                "cohort": "operating_validation",
                "threshold": 0.5,
                "targeted": False,
                "representation": "signed-log1p-standardized",
                "norm_l0_tolerance": 1e-6,
                "samples": sample_count,
                "seed": 42,
                "manifest_sha256": bundle_record["manifest_sha256"],
                "model_sha256": sha256_file(bundle_path),
                "indices_sha256": index_hash(indices),
                "constraint_sha256": constraint_sha,
                "feature_schema_sha256": bundle_record["feature_schema_sha256"],
                "preprocessing_sha256": preprocessing_sha,
            },
            "constraint": {
                "status": "reviewed_feature_space",
                "problem_space_validated": False,
                "reviewer": "synthetic",
                "policy": policy,
            },
            "results": [
                {
                    "library": "ART",
                    "library_version": "1.0",
                    "attack": "FGSM",
                    "norm": "Linf",
                    "projection": "each_step",
                    "parameters": {"epsilon": 0.5, "random_start": False},
                    "metrics": {
                        "samples": sample_count,
                        "clean_correct": sample_count,
                        "attacked_correct": sample_count - 1,
                        "successful_attacks": 1,
                        "asr_denominator": sample_count,
                        "clean_accuracy": 1.0,
                        "attacked_accuracy": (sample_count - 1) / sample_count,
                        "attack_success_rate": 1 / sample_count,
                        "mean_norms": {"L0": 1 / sample_count, "L2": 0.25, "Linf": 0.25},
                    },
                    "examples": [
                        {
                            "cohort_position": flip_pos,
                            "split_row_index": int(indices[flip_pos]),
                            "true_label": 1,
                            "clean_prediction": 1,
                            "attacked_prediction": 0,
                            "clean_malicious_score": 0.73,
                            "attacked_malicious_score": 0.27,
                            "outcome": "successful_attack",
                            "changes": [
                                {
                                    "index": 0,
                                    "operation": "synthetic",
                                    "raw_before": 1.0,
                                    "raw_after_approx": -1.0,
                                    "model_before": 0.69,
                                    "model_after": -0.31,
                                }
                            ],
                            "norms": {"L0": 1, "L2": 1.0, "Linf": 1.0},
                        }
                    ],
                    "cross_check": {"status": "not_run", "reason": "synthetic"},
                }
            ],
        }
    )
    report_path = tmp_path / "report.json"
    write_json_atomic(report_path, report)
    return report_path, report, bundle_dir, bundle_record, data_dir, manifest


def test_post_change_matrix_requires_evidence_for_all_flips():
    indices = np.array([2, 5, 7])
    truth = np.array([0, 1, 1])
    before = np.array([0, 1, 0])
    result = {
        "metrics": {
            "samples": 3,
            "clean_correct": 2,
            "attacked_correct": 1,
            "successful_attacks": 1,
        }
    }
    assert recover_after(indices, truth, before, result) is None
    result["examples"] = [
        {
            "cohort_position": 1,
            "split_row_index": 5,
            "true_label": 1,
            "clean_prediction": 1,
            "attacked_prediction": 0,
        }
    ]
    assert recover_after(indices, truth, before, result) == [[1, 0], [2, 0]]
    result["examples"][0]["split_row_index"] = 7
    with pytest.raises(ValueError, match="disagrees"):
        recover_after(indices, truth, before, result)

    # Clean count mismatch
    bad_clean = deepcopy(result)
    bad_clean["metrics"]["clean_correct"] = 3
    with pytest.raises(ValueError, match="Clean inference does not match"):
        recover_after(indices, truth, before, bad_clean)

    # Recorded case contradicts decision counts
    bad_counts = {
        "metrics": {
            "samples": 3,
            "clean_correct": 2,
            "attacked_correct": 2,
            "successful_attacks": 0,
        },
        "examples": [
            {
                "cohort_position": 1,
                "split_row_index": 5,
                "true_label": 1,
                "clean_prediction": 1,
                "attacked_prediction": 0,
            }
        ],
    }
    with pytest.raises(ValueError, match="contradict"):
        recover_after(indices, truth, before, bad_counts)


def test_one_coordinate_l0_histogram_recovers_integer_counts():
    assert one_coordinate_histogram({"samples": 128, "mean_norms": {"L0": 85 / 128}}) == [43, 85]
    with pytest.raises(ValueError, match="incompatible"):
        one_coordinate_histogram({"samples": 128, "mean_norms": {"L0": 0.4}})


def test_analyze_happy_path_and_plot_example(synthetic_cohort, tmp_path):
    report_path, _, bundle_dir, _, data_dir, _ = synthetic_cohort
    summary = analyze(report_path, bundle_dir, data_dir)
    assert summary["class_order"] == ["benign", "malicious"]
    assert summary["l0_bins"] == [0, 1]
    assert summary["before"] == [[2, 0], [0, 2]]
    assert summary["results"][0]["after"] == [[2, 0], [1, 1]]
    assert summary["results"][0]["l0_counts"] == [3, 1]

    png_path = tmp_path / "cohort_example.png"
    assert plot_example(summary, png_path) is True
    assert png_path.is_file() and png_path.stat().st_size > 0

    unchanged = deepcopy(summary)
    unchanged["results"][0]["after"] = unchanged["before"]
    assert plot_example(unchanged, tmp_path / "unchanged.png") is False

    missing_l0 = deepcopy(summary)
    missing_l0["results"][0]["l0_counts"] = None
    assert plot_example(missing_l0, tmp_path / "missing_l0.png") is False


def test_analyze_rejects_mismatched_split_bundle_and_provenance(synthetic_cohort, tmp_path):
    report_path, report, bundle_dir, bundle_record, data_dir, _ = synthetic_cohort

    # Non-operating-validation split (use frozen baseline identity to satisfy validator).
    bad_split = deepcopy(report)
    bad_split["experiment_stage"] = "frozen_baseline"
    bad_split["identity"]["model_version"] = "baseline_v1"
    bad_split["identity"]["cohort"] = "stratified_all_classes"
    bad_split["identity"]["split"] = "test"
    _signed_report_fields(bad_split)
    bad_split_path = tmp_path / "bad_split.json"
    write_json_atomic(bad_split_path, bad_split)
    with pytest.raises(ValueError, match="operating-validation"):
        analyze(bad_split_path, bundle_dir, data_dir)

    # Bundle hash mismatch.
    wrong_hash = deepcopy(report)
    wrong_hash["identity"]["model_sha256"] = "0" * 64
    _signed_report_fields(wrong_hash)
    wrong_hash_path = tmp_path / "wrong_hash.json"
    write_json_atomic(wrong_hash_path, wrong_hash)
    with pytest.raises(ValueError, match="selected bundle does not match"):
        analyze(wrong_hash_path, bundle_dir, data_dir)

    # Model provenance mismatch.
    bad_prov = deepcopy(bundle_record)
    bad_prov["manifest_sha256"] = "f" * 64
    bad_prov_bundle = tmp_path / "bad_prov_bundle"
    bad_prov_bundle.mkdir()
    for fname in ("weights.pt", "scaler.npz", "features.json"):
        (bad_prov_bundle / fname).write_bytes((bundle_dir / fname).read_bytes())
    write_json_atomic(bad_prov_bundle / "bundle.json", bad_prov)
    bad_prov_report = deepcopy(report)
    bad_prov_report["identity"]["model_sha256"] = sha256_file(bad_prov_bundle / "bundle.json")
    _signed_report_fields(bad_prov_report)
    bad_prov_report_path = tmp_path / "bad_prov_report.json"
    write_json_atomic(bad_prov_report_path, bad_prov_report)
    with pytest.raises(ValueError, match="Model provenance mismatch: manifest_sha256"):
        analyze(bad_prov_report_path, bad_prov_bundle, data_dir)

    # Subset bundle rejected.
    subset_bundle = tmp_path / "subset_bundle"
    subset_bundle.mkdir()
    for fname in ("weights.pt", "scaler.npz", "features.json"):
        (subset_bundle / fname).write_bytes((bundle_dir / fname).read_bytes())
    subset_rec = deepcopy(bundle_record)
    subset_rec["subset"] = True
    write_json_atomic(subset_bundle / "bundle.json", subset_rec)
    subset_report = deepcopy(report)
    subset_report["identity"]["model_sha256"] = sha256_file(subset_bundle / "bundle.json")
    _signed_report_fields(subset_report)
    subset_report_path = tmp_path / "subset_report.json"
    write_json_atomic(subset_report_path, subset_report)
    with pytest.raises(ValueError, match="original full EMBER manifest"):
        analyze(subset_report_path, subset_bundle, data_dir)


def test_analyze_rejects_bad_manifest_schema_partition_and_cohort(synthetic_cohort, tmp_path):
    report_path, report, bundle_dir, bundle_record, data_dir, manifest = synthetic_cohort

    def _with_updated_bundle(new_manifest: dict, *, new_bundle_rec: dict | None = None):
        write_json_atomic(data_dir / "manifest.json", new_manifest)
        new_manifest_sha = sha256_file(data_dir / "manifest.json")
        rec = deepcopy(new_bundle_rec or bundle_record)
        rec["manifest_sha256"] = new_manifest_sha
        write_json_atomic(bundle_dir / "bundle.json", rec)
        rep = deepcopy(report)
        rep["identity"]["manifest_sha256"] = new_manifest_sha
        rep["identity"]["model_sha256"] = sha256_file(bundle_dir / "bundle.json")
        _signed_report_fields(rep)
        write_json_atomic(report_path, rep)

    # Unexpected validation artifact filename.
    bad_file_manifest = deepcopy(manifest)
    bad_file_manifest["artifacts"]["val_X"]["file"] = "other_X.npy"
    _with_updated_bundle(bad_file_manifest)
    with pytest.raises(ValueError, match="Unexpected validation artifact filenames"):
        analyze(report_path, bundle_dir, data_dir)

    # Tampered artifact verification failure.
    tampered_manifest = deepcopy(manifest)
    tampered_manifest["artifacts"]["val_y"]["sha256"] = "0" * 64
    _with_updated_bundle(tampered_manifest)
    with pytest.raises(ValueError, match="Validation artifact verification failed"):
        analyze(report_path, bundle_dir, data_dir)

    # Operating partition mismatch.
    bad_part_rec = deepcopy(bundle_record)
    bad_part_rec["partitions"]["operating"] = {"rows": 1, "indices_sha256": "0" * 64}
    _with_updated_bundle(manifest, new_bundle_rec=bad_part_rec)
    with pytest.raises(ValueError, match="Operating partition mismatch"):
        analyze(report_path, bundle_dir, data_dir)

    # Restore valid bundle & manifest, then test ordered cohort mismatch.
    _with_updated_bundle(manifest)
    bad_cohort = deepcopy(report)
    bad_cohort["identity"]["manifest_sha256"] = sha256_file(data_dir / "manifest.json")
    bad_cohort["identity"]["model_sha256"] = sha256_file(bundle_dir / "bundle.json")
    bad_cohort["identity"]["indices_sha256"] = "0" * 64
    _signed_report_fields(bad_cohort)
    bad_cohort_path = tmp_path / "bad_cohort.json"
    write_json_atomic(bad_cohort_path, bad_cohort)
    with pytest.raises(ValueError, match="Ordered cohort mismatch"):
        analyze(bad_cohort_path, bundle_dir, data_dir)


def test_analyze_rejects_feature_schema_mismatch_after_manifest_check(
    synthetic_cohort, monkeypatch
):
    report_path, _, bundle_dir, _, data_dir, _ = synthetic_cohort
    real_sha = cohort.sha256_file
    calls = {"feature_names.json": 0}

    def fake_sha(path):
        name = Path(path).name
        if name == "feature_names.json":
            calls[name] += 1
            if calls[name] == 1:
                return "0" * 64
        return real_sha(path)

    monkeypatch.setattr(cohort, "sha256_file", fake_sha)
    with pytest.raises(ValueError, match="Validation feature schema mismatch"):
        analyze(report_path, bundle_dir, data_dir)


def test_main_cli_writes_summary_and_plot(synthetic_cohort, tmp_path, monkeypatch, capsys):
    report_path, _, bundle_dir, _, data_dir, _ = synthetic_cohort
    out_dir = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "analyze_recorded_cohort.py",
            "--report",
            str(report_path),
            "--bundle-dir",
            str(bundle_dir),
            "--data-dir",
            str(data_dir),
            "--output-dir",
            str(out_dir),
        ],
    )
    main()
    summary_file = out_dir / "cohort_summary.json"
    plot_file = out_dir / "cohort_example.png"
    assert summary_file.is_file()
    assert plot_file.is_file()
    assert json.loads(summary_file.read_text())["before"] == [[2, 0], [0, 2]]
    assert "Recovered 1 of 1 post-change matrices" in capsys.readouterr().out

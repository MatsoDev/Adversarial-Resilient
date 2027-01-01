"""Fast synthetic end-to-end tests for Sprint 8-13 offline CLI runner scripts.

All outputs are written strictly inside pytest's ``tmp_path``; nothing under
``docs/``, ``data/``, or ``models/`` is ever read or modified.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import scripts.benchmark_inference as benchmark_cli
import scripts.generate_adversarial_dataset as gen_adv_cli
import scripts.run_defense_pipeline as s9_cli
import scripts.run_sprint10_defenses as s10_cli
import scripts.run_sprint11_defenses as s11_cli
import scripts.run_sprint12_ablation as s12_cli
import src.defenses.protocol as defense_protocol
import torch
from src.attacks.dataset import (
    generate_adversarial_dataset,
    load_adversarial_array,
    verify_adversarial_dataset,
)
from src.attacks.runner import AttackConfig
from src.data.preprocessing import sha256_file, write_json_atomic
from src.evaluation.defense_results import validate_defense_report
from src.models.frozen import PREPROCESSING, FrozenBaseline
from src.models.sampling import index_hash, validation_partitions
from src.models.tabular import TabularMLP
from src.utils.seed import set_seed

FEATURE_DIM = 2381
SEED = 42


@dataclass
class SyntheticWorkspace:
    """Chained synthetic EMBER/bundle/cohort workspace under ``tmp_path``."""

    root: Path
    data_dir: Path
    baseline_dir: Path
    policy_path: Path
    adv_dir: Path
    cohort_indices_sha256: str
    hardened_dir: Path
    s10_models_dir: Path
    s11_models_dir: Path


def _expected_policy_hashes(policy_path: Path) -> tuple[str, str]:
    raw = policy_path.read_bytes()
    record = json.loads(raw.decode("utf-8"))
    canonical = json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest(), hashlib.sha256(raw).hexdigest()


def _assert_policy_provenance(report: dict[str, Any], policy_path: Path) -> None:
    canonical, file_sha = _expected_policy_hashes(policy_path)
    protocol = report["protocol"]
    assert protocol["policy_sha256"] == canonical
    assert protocol["policy_file_sha256"] == file_sha


def _write_ember_dataset(data_dir: Path, *, seed: int = SEED) -> tuple[str, str, dict[str, Any]]:
    """Create a tiny valid full-format synthetic EMBER2018 dataset directory."""
    data_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    n_train, n_val = 40, 64
    X_train = rng.normal(0.0, 0.8, size=(n_train, FEATURE_DIM)).astype(np.float32)
    y_train = np.array([0] * (n_train // 2) + [1] * (n_train // 2), dtype=np.int8)
    # Add light class signal so models/ROC metrics are well-conditioned.
    X_train[y_train == 1, :8] += 0.7

    X_val = rng.normal(0.0, 0.8, size=(n_val, FEATURE_DIM)).astype(np.float32)
    y_val = np.array([0] * (n_val // 2) + [1] * (n_val // 2), dtype=np.int8)
    X_val[y_val == 1, :8] += 0.7

    # Keep reviewed scalar policy features (512 int, 513 float) strictly in bounds.
    for arr in (X_train, X_val):
        arr[:, 512] = rng.integers(1, 20, size=len(arr)).astype(np.float32)
        arr[:, 513] = rng.uniform(1.0, 20.0, size=len(arr)).astype(np.float32)

    np.save(data_dir / "train_X.npy", X_train)
    np.save(data_dir / "train_y.npy", y_train)
    np.save(data_dir / "val_X.npy", X_val)
    np.save(data_dir / "val_y.npy", y_val)

    feature_names = [f"f{i}" for i in range(FEATURE_DIM)]
    write_json_atomic(data_dir / "feature_names.json", feature_names)
    write_json_atomic(data_dir / "label_mapping.json", {"0": "benign", "1": "malicious"})

    artifacts: dict[str, dict[str, Any]] = {}
    for key, fname in (
        ("train_X", "train_X.npy"),
        ("train_y", "train_y.npy"),
        ("val_X", "val_X.npy"),
        ("val_y", "val_y.npy"),
        ("feature_names", "feature_names.json"),
    ):
        fpath = data_dir / fname
        artifacts[key] = {
            "file": fname,
            "sha256": sha256_file(fpath),
            "size_bytes": fpath.stat().st_size,
        }

    manifest = {
        "schema_version": 1,
        "dataset": "ember2018",
        "subset": False,
        "artifacts": artifacts,
    }
    manifest_path = data_dir / "manifest.json"
    write_json_atomic(manifest_path, manifest)

    _, _, operating_pool = validation_partitions(y_val, seed)
    partitions = {
        "operating": {
            "rows": int(len(operating_pool)),
            "indices_sha256": index_hash(operating_pool),
        }
    }
    return sha256_file(manifest_path), sha256_file(data_dir / "feature_names.json"), partitions


def _write_candidate_bundle(
    bundle_dir: Path,
    *,
    manifest_sha256: str,
    schema_sha256: str,
    partitions: dict[str, Any],
    seed: int = SEED,
) -> None:
    """Write a hash-verified synthetic candidate bundle blocked below 93%."""
    bundle_dir.mkdir(parents=True, exist_ok=True)
    set_seed(seed)
    model = TabularMLP(FEATURE_DIM, (8,), 0.0)
    torch.save(model.state_dict(), bundle_dir / "weights.pt")

    mean = np.zeros(FEATURE_DIM, dtype=np.float64)
    scale = np.ones(FEATURE_DIM, dtype=np.float64)
    np.savez(bundle_dir / "scaler.npz", mean=mean, scale=scale)
    write_json_atomic(bundle_dir / "features.json", [f"f{i}" for i in range(FEATURE_DIM)])

    weights_sha = sha256_file(bundle_dir / "weights.pt")
    scaler_sha = sha256_file(bundle_dir / "scaler.npz")
    features_sha = sha256_file(bundle_dir / "features.json")
    assert features_sha == schema_sha256

    record = {
        "schema_version": 1,
        "model_version": "sprint4_candidate",
        "status": "blocked_validation_accuracy",
        "subset": False,
        "test_evaluated": False,
        "dataset": "ember2018",
        "feature_count": FEATURE_DIM,
        "seed": seed,
        "preprocessing": PREPROCESSING,
        "preprocessing_sha256": hashlib.sha256((PREPROCESSING + scaler_sha).encode()).hexdigest(),
        "feature_schema_sha256": schema_sha256,
        "manifest_sha256": manifest_sha256,
        "generated_at": "2027-01-01T00:00:00+00:00",
        "selected_config": {
            "architecture": "mlp",
            "hidden": [8],
            "dropout": 0.0,
            "grad_clip": 1.0,
        },
        "temperature": 1.25,
        "operating_threshold": 0.5,
        "validation_metrics": {"accuracy": 0.875, "n_samples": 16},
        "partitions": partitions,
        "artifacts": {
            "weights": {"file": "weights.pt", "sha256": weights_sha},
            "scaler": {"file": "scaler.npz", "sha256": scaler_sha},
            "features": {"file": "features.json", "sha256": features_sha},
        },
    }
    write_json_atomic(bundle_dir / "bundle.json", record)


def _write_policy(policy_path: Path, schema_sha256: str) -> None:
    policy = {
        "schema_version": 1,
        "status": "reviewed_feature_space",
        "security_review": "reviewed_scalar_feature_space",
        "reviewer": "Synthetic CLI test reviewer",
        "feature_schema_sha256": schema_sha256,
        "features": [
            {
                "index": 512,
                "minimum": 0.0,
                "maximum": 100.0,
                "integer": True,
                "nondecreasing": False,
                "operation": "Synthetic mutable integer scalar",
            },
            {
                "index": 513,
                "minimum": 0.0,
                "maximum": 100.0,
                "integer": False,
                "nondecreasing": False,
                "operation": "Synthetic mutable float scalar",
            },
        ],
    }
    write_json_atomic(policy_path, policy)


def _register_synthetic_cw_artifact(adv_dir: Path) -> None:
    """Add a hash-verified ``cw_l2_i20_bs3`` slug derived from ``fgsm_eps0p1``.

    Avoids running 60 expensive CW-L2 binary-search iterations inside unit tests
    while keeping ``load_locked_cohort`` SHA-256 and array integrity checks real.
    """
    meta_path = adv_dir / "metadata.json"
    manifest = json.loads(meta_path.read_text(encoding="utf-8"))
    if any(cfg["id"] == "cw_l2_i20_bs3" for cfg in manifest["configurations"]):
        return
    src = load_adversarial_array(adv_dir / "fgsm_eps0p1.npz")
    cw_file = "cw_l2_i20_bs3.npz"
    cw_path = adv_dir / cw_file
    np.savez_compressed(
        cw_path,
        X_adv=src["X_adv"].astype(np.float32),
        y=src["y"].astype(np.int64),
        split_indices=src["split_indices"].astype(np.int64),
    )
    cw_sha = sha256_file(cw_path)
    manifest["configurations"].append(
        {
            "id": "cw_l2_i20_bs3",
            "file": cw_file,
            "file_sha256": cw_sha,
            "attack": "CW-L2",
            "norm": "L2",
            "parameters": {"iterations": 20, "binary_search_steps": 3},
            "projection": "after_generation",
        }
    )
    manifest["artifacts"]["cw_l2_i20_bs3"] = {
        "file": cw_file,
        "size_bytes": cw_path.stat().st_size,
        "sha256": cw_sha,
        "attack": "CW-L2",
        "norm": "L2",
        "parameters": {"iterations": 20, "binary_search_steps": 3},
    }
    write_json_atomic(meta_path, manifest)


@pytest.fixture(scope="module")
def ws(tmp_path_factory: pytest.TempPathFactory) -> SyntheticWorkspace:
    """Build one tiny synthetic workspace shared across chained Sprint 8-13 tests."""
    torch.set_num_threads(1)
    root = tmp_path_factory.mktemp("sprint_cli_ws")
    data_dir = root / "ember_processed"
    baseline_dir = root / "models" / "sprint4" / "cpu_candidate_v1"
    policy_path = root / "policy.json"
    adv_dir = root / "adversarial" / "cohort_v1"
    manifest_sha, schema_sha, partitions = _write_ember_dataset(data_dir)
    _write_candidate_bundle(
        baseline_dir,
        manifest_sha256=manifest_sha,
        schema_sha256=schema_sha,
        partitions=partitions,
    )
    _write_policy(policy_path, schema_sha)

    # Confirm the M1 93% freeze gate remains enforced on the synthetic candidate bundle.
    with pytest.raises(ValueError, match="No frozen baseline"):
        FrozenBaseline(baseline_dir, require_frozen=True)

    manifest, _ = generate_adversarial_dataset(
        data_dir,
        baseline_dir,
        policy_path,
        [
            AttackConfig("FGSM", 0.1),
            AttackConfig("PGD", 0.1, step_size=0.01, iterations=10),
        ],
        adv_dir,
        cohort_size=8,
        split="val",
        seed=SEED,
        allow_candidate=True,
        candidate_reason="Synthetic chained CLI test cohort",
    )
    _register_synthetic_cw_artifact(adv_dir)

    return SyntheticWorkspace(
        root=root,
        data_dir=data_dir,
        baseline_dir=baseline_dir,
        policy_path=policy_path,
        adv_dir=adv_dir,
        cohort_indices_sha256=manifest["cohort_indices_sha256"],
        hardened_dir=root / "models" / "sprint9" / "hardened_v1",
        s10_models_dir=root / "models" / "sprint10",
        s11_models_dir=root / "models" / "sprint11",
    )


def _real_cohort_loader(expected_sha: str):
    """Delegate to the real ``load_locked_cohort`` verifying the synthetic cohort SHA-256."""

    def _loader(
        adv_dataset_dir: Path,
        *,
        expected_indices_sha256: str | None = expected_sha,
        require_replayed: bool = True,
    ):
        return defense_protocol.load_locked_cohort(
            adv_dataset_dir,
            expected_indices_sha256=expected_indices_sha256,
            require_replayed=require_replayed,
        )

    return _loader


def test_sprint8_generate_adversarial_dataset_cli(ws: SyntheticWorkspace, tmp_path: Path) -> None:
    adv_out = tmp_path / "adv_cli"
    manifest_out = tmp_path / "adversarial_manifest.json"

    rc = gen_adv_cli.main(
        [
            "--data-dir",
            str(ws.data_dir),
            "--bundle",
            str(ws.baseline_dir),
            "--policy",
            str(ws.policy_path),
            "--output-dir",
            str(adv_out),
            "--manifest-out",
            str(manifest_out),
            "--cohort-size",
            "8",
            "--split",
            "val",
            "--epsilon",
            "0.01",
            "0.05",
            "0.1",
            "--pgd-iterations",
            "2",
            "--cw-iterations",
            "1",
            "--cw-binary-search-steps",
            "1",
            "--threads",
            "1",
            "--allow-candidate",
            "--candidate-reason",
            "Synthetic Sprint 8 CLI test",
        ]
    )
    assert rc == 0
    assert manifest_out.is_file()
    assert verify_adversarial_dataset(adv_out) == []

    manifest = json.loads(manifest_out.read_text(encoding="utf-8"))
    assert manifest["evidence_stage"] == "candidate_exploratory"
    assert manifest["cohort_size"] == 8
    assert manifest["cohort_indices_sha256"] == ws.cohort_indices_sha256
    assert len(manifest["configurations"]) == 7  # 3 FGSM + 3 PGD + 1 CW-L2

    # Error path: refusing overwrite returns exit code 1.
    rc_err = gen_adv_cli.main(
        [
            "--data-dir",
            str(ws.data_dir),
            "--bundle",
            str(ws.baseline_dir),
            "--policy",
            str(ws.policy_path),
            "--output-dir",
            str(adv_out),
            "--manifest-out",
            str(tmp_path / "m2.json"),
            "--skip-cw",
            "--allow-candidate",
        ]
    )
    assert rc_err == 1


def test_sprint9_defense_pipeline_cli(
    ws: SyntheticWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert s9_cli._parse_eps_schedule("0.01, 0.05, 0.1") == (0.01, 0.05, 0.1)
    assert s9_cli._format_eps(0.05) == "0p05"
    with pytest.raises(ValueError, match="empty"):
        s9_cli._parse_eps_schedule(" , ")

    monkeypatch.setattr(s9_cli, "load_locked_cohort", _real_cohort_loader(ws.cohort_indices_sha256))
    report_out = tmp_path / "defense_sprint9.json"
    figures_dir = tmp_path / "sprint9_figs"
    rc = s9_cli.main(
        [
            "--data-dir",
            str(ws.data_dir),
            "--baseline-dir",
            str(ws.baseline_dir),
            "--adv-dataset-dir",
            str(ws.adv_dir),
            "--policy-path",
            str(ws.policy_path),
            "--bundle-out",
            str(ws.hardened_dir),
            "--report-out",
            str(report_out),
            "--figures-dir",
            str(figures_dir),
            "--train-rows",
            "16",
            "--epochs",
            "1",
            "--batch-size",
            "8",
            "--pgd-steps",
            "1",
            "--cw-iterations",
            "1",
            "--cw-binary-search-steps",
            "1",
            "--seed",
            str(SEED),
        ]
    )
    assert rc == 0
    assert (ws.hardened_dir / "bundle.json").is_file()
    for name in ("sprint9_policy_protocol.png", "sprint9_linf_stress.png"):
        assert (figures_dir / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    report = json.loads(report_out.read_text(encoding="utf-8"))
    validate_defense_report(report)
    assert report["sprint"] == 9
    assert report["evidence_stage"] == "candidate_exploratory"
    assert report["baseline_frozen"] is False
    assert set(report["models"]) == {"cpu_candidate_v1", "hardened_v1"}
    assert len(report["stress_checks"]) == 12
    _assert_policy_provenance(report, ws.policy_path)


def test_sprint10_ensemble_distillation_cli(
    ws: SyntheticWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert s10_cli._format_eps(0.1) == "0p1"
    monkeypatch.setattr(
        s10_cli, "load_locked_cohort", _real_cohort_loader(ws.cohort_indices_sha256)
    )
    report_out = tmp_path / "defense_sprint10.json"
    figures_dir = tmp_path / "sprint10_figs"
    rc = s10_cli.main(
        [
            "--data-dir",
            str(ws.data_dir),
            "--baseline-dir",
            str(ws.baseline_dir),
            "--hardened-dir",
            str(ws.hardened_dir),
            "--adv-dataset-dir",
            str(ws.adv_dir),
            "--policy-path",
            str(ws.policy_path),
            "--models-out",
            str(ws.s10_models_dir),
            "--report-out",
            str(report_out),
            "--figures-dir",
            str(figures_dir),
            "--train-rows",
            "16",
            "--cnn-epochs",
            "1",
            "--gbdt-max-iter",
            "2",
            "--distill-rows",
            "16",
            "--distill-epochs",
            "1",
            "--cw-iterations",
            "1",
            "--cw-binary-search-steps",
            "1",
            "--seed",
            str(SEED),
        ]
    )
    assert rc == 0
    assert (ws.s10_models_dir / "tabular_cnn" / "bundle.json").is_file()
    assert (ws.s10_models_dir / "hist_gbdt" / "bundle.json").is_file()
    assert (ws.s10_models_dir / "distilled_student" / "bundle.json").is_file()
    assert (ws.s10_models_dir / "ensemble_3" / "ensemble.json").is_file()
    for name in (
        "sprint10_model_families.png",
        "sprint10_transfer_heatmap.png",
        "sprint10_distillation.png",
    ):
        assert (figures_dir / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    report = json.loads(report_out.read_text(encoding="utf-8"))
    validate_defense_report(report)
    assert report["sprint"] == 10
    assert report["evidence_stage"] == "candidate_exploratory"
    assert report["baseline_frozen"] is False
    assert "transfer_matrices" in report and "distillation" in report
    assert "ensemble_3_hard" in report["models"] and "hist_gbdt" in report["models"]
    _assert_policy_provenance(report, ws.policy_path)


def test_sprint11_sanitizer_detector_pipeline_and_main(
    ws: SyntheticWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        s11_cli, "load_locked_cohort", _real_cohort_loader(ws.cohort_indices_sha256)
    )
    report_out = tmp_path / "defense_sprint11.json"
    figures_dir = tmp_path / "sprint11_figs"

    report = s11_cli.run_sprint11_pipeline(
        data_dir=ws.data_dir,
        adv_dataset_dir=ws.adv_dir,
        baseline_bundle_dir=ws.baseline_dir,
        hardened_bundle_dir=ws.hardened_dir,
        cnn_bundle_dir=ws.s10_models_dir / "tabular_cnn",
        policy_path=ws.policy_path,
        output_models_dir=ws.s11_models_dir,
        report_path=report_out,
        figures_dir=figures_dir,
        sanitizer_train_rows=16,
        det_train_per_class=12,
        det_cal_per_class=12,
        dae_epochs=1,
        target_fpr=0.05,
        seed=SEED,
    )
    validate_defense_report(report)
    assert report["sprint"] == 11
    assert report["evidence_stage"] == "candidate_exploratory"
    assert report["baseline_frozen"] is False
    assert (ws.s11_models_dir / "sanitizer" / "sanitizer.json").is_file()
    assert (ws.s11_models_dir / "detector" / "detector.json").is_file()
    for name in ("sprint11_sanitizer_clean_accuracy.png", "sprint11_bpda_robustness.png"):
        assert (figures_dir / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert len(report["adaptive_bpda"]) == 3
    assert report["detector"]["feature_mode"] == "sanitizer_only"
    _assert_policy_provenance(report, ws.policy_path)

    # Cover main() CLI parsing and summary output without touching repo paths.
    captured: dict[str, Any] = {}

    def _stub_run(**kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        return report

    monkeypatch.setattr(s11_cli, "run_sprint11_pipeline", _stub_run)
    monkeypatch.setattr(
        "sys.argv",
        [
            "run_sprint11_defenses.py",
            "--sanitizer-train-rows",
            "16",
            "--det-train-rows",
            "12",
            "--det-cal-rows",
            "12",
            "--dae-epochs",
            "1",
            "--target-fpr",
            "0.05",
            "--seed",
            "42",
        ],
    )
    s11_cli.main()
    assert captured["sanitizer_train_rows"] == 16
    assert captured["dae_epochs"] == 1


def test_sprint12_ablation_pipeline_and_main(
    ws: SyntheticWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Verify mismatched locked cohort hash fails loudly before patching for synthetic run.
    with pytest.raises(ValueError, match="hash mismatch"):
        s12_cli.run_ablation(
            baseline_bundle_dir=ws.baseline_dir,
            hardened_bundle_dir=ws.hardened_dir,
            cnn_bundle_dir=ws.s10_models_dir / "tabular_cnn",
            gbdt_bundle_dir=ws.s10_models_dir / "hist_gbdt",
            student_bundle_dir=ws.s10_models_dir / "distilled_student",
            sanitizer_dir=ws.s11_models_dir / "sanitizer",
            detector_dir=ws.s11_models_dir / "detector",
            adv_dataset_dir=ws.adv_dir,
            policy_path=ws.policy_path,
            report_out=tmp_path / "bad.json",
            figures_dir=tmp_path / "bad_figs",
        )

    # Point the constant at our real synthetic cohort SHA-256; load_locked_cohort
    # still executes full file read, allow_pickle=False, and SHA-256 verification.
    monkeypatch.setattr(s12_cli, "LOCKED_COHORT_INDICES_SHA256", ws.cohort_indices_sha256)
    report_out = tmp_path / "defense_sprint12.json"
    figures_dir = tmp_path / "figs12"

    report = s12_cli.run_ablation(
        baseline_bundle_dir=ws.baseline_dir,
        hardened_bundle_dir=ws.hardened_dir,
        cnn_bundle_dir=ws.s10_models_dir / "tabular_cnn",
        gbdt_bundle_dir=ws.s10_models_dir / "hist_gbdt",
        student_bundle_dir=ws.s10_models_dir / "distilled_student",
        sanitizer_dir=ws.s11_models_dir / "sanitizer",
        detector_dir=ws.s11_models_dir / "detector",
        adv_dataset_dir=ws.adv_dir,
        policy_path=ws.policy_path,
        report_out=report_out,
        figures_dir=figures_dir,
    )
    validate_defense_report(report)
    assert report["sprint"] == 12
    assert report["evidence_stage"] == "candidate_exploratory"
    assert report["baseline_frozen"] is False
    assert len(report["ablation"]) == 8
    assert len(report["adaptive_bpda"]) == 3
    assert "checkpoint_m4" in report
    _assert_policy_provenance(report, ws.policy_path)
    assert "policy_canonical_sha256_s9_s10" not in report["training"]
    for name in (
        "sprint12_ablation_accuracy.png",
        "sprint12_ablation_fpr.png",
        "sprint12_replay_vs_adaptive.png",
        "sprint12_adaptive_gap.png",
        "sprint12_cnn_transfer.png",
    ):
        assert (figures_dir / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    # Cover main() CLI parsing without touching repo paths.
    captured: dict[str, Any] = {}
    monkeypatch.setattr(s12_cli, "run_ablation", lambda **kw: captured.update(kw) or report)
    monkeypatch.setattr(
        "sys.argv",
        [
            "run_sprint12_ablation.py",
            "--report-out",
            str(tmp_path / "cli12.json"),
            "--figures-dir",
            str(tmp_path / "cli12_figs"),
        ],
    )
    s12_cli.main()
    assert captured["report_out"] == tmp_path / "cli12.json"
    assert captured["figures_dir"] == tmp_path / "cli12_figs"


def test_sprint13_benchmark_inference_cli(
    ws: SyntheticWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_dir = tmp_path / "ts_out"
    report_path = tmp_path / "latency.json"
    missing_dir = tmp_path / "does_not_exist"

    report = benchmark_cli.run_benchmark(
        bundles=(
            ("cpu_candidate_v1", ws.baseline_dir),
            ("hardened_v1", ws.hardened_dir),
            ("missing_bundle", missing_dir),
        ),
        output_dir=out_dir,
        report_path=report_path,
        batch_sizes=(1, 2),
        warmup=1,
        iterations=2,
        seed=SEED,
    )
    assert report["schema_version"] == 1
    assert report["sprint"] == 13
    assert report["evidence_stage"] == "candidate_exploratory"
    assert report["baseline_frozen"] is False
    assert report["models"]["cpu_candidate_v1"]["status"] == "benchmarked"
    assert report["models"]["cpu_candidate_v1"]["parity_passed"] is True
    assert report["models"]["hardened_v1"]["status"] == "benchmarked"
    assert report["models"]["hardened_v1"]["parity_passed"] is True
    assert report["models"]["missing_bundle"]["status"] == "unavailable"
    assert (out_dir / "cpu_candidate_v1.torchscript.pt").is_file()
    assert (out_dir / "hardened_v1.torchscript.pt").is_file()
    assert json.loads(report_path.read_text(encoding="utf-8")) == report

    # Cover main() CLI parsing without touching repo models/ or docs/.
    captured: dict[str, Any] = {}
    monkeypatch.setattr(benchmark_cli, "run_benchmark", lambda **kw: captured.update(kw) or report)
    rc = benchmark_cli.main(
        [
            "--output-dir",
            str(tmp_path / "cli_out"),
            "--report-path",
            str(tmp_path / "cli_report.json"),
            "--warmup",
            "1",
            "--iterations",
            "2",
            "--seed",
            str(SEED),
        ]
    )
    assert rc == 0
    assert captured["output_dir"] == tmp_path / "cli_out"
    assert captured["report_path"] == tmp_path / "cli_report.json"
    assert captured["warmup"] == 1
    assert captured["iterations"] == 2
    assert captured["seed"] == SEED

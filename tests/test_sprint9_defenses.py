"""Synthetic tests for Sprint 9 locked protocol, adversarial training, validator, and API."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import torch
from api.main import create_app
from fastapi.testclient import TestClient
from src.attacks.constraints import FeaturePolicy
from src.data.preprocessing import sha256_file
from src.defenses.adversarial_training import (
    AdversarialTrainer,
    AdversarialTrainingConfig,
    load_hardened_bundle,
    pgd_batch,
)
from src.defenses.protocol import (
    LOCKED_COHORT_INDICES_SHA256,
    LOCKED_EPSILONS,
    PROTOCOL_ID,
    PROTOCOL_RULES,
    assert_no_cohort_leakage,
    build_defense_report,
    evaluate_classifier_on_arrays,
    load_locked_cohort,
    run_linf_stress_check,
)
from src.evaluation.artifacts import ArtifactStore
from src.evaluation.defense_results import EVALUATION_TYPES, validate_defense_report
from src.models.frozen import BUNDLE_FILES
from src.models.sampling import index_hash


def _synthetic_policy(dim: int = 12) -> FeaturePolicy:
    return FeaturePolicy(
        {
            "schema_version": 1,
            "status": "reviewed_feature_space",
            "security_review": "reviewed_scalar_feature_space",
            "reviewer": "Synthetic test reviewer",
            "features": [
                {
                    "index": 1,
                    "minimum": 0.0,
                    "maximum": 100.0,
                    "integer": False,
                    "nondecreasing": False,
                    "operation": "Synthetic mutable feature 1",
                },
                {
                    "index": 3,
                    "minimum": 0.0,
                    "maximum": 50.0,
                    "integer": False,
                    "nondecreasing": False,
                    "operation": "Synthetic mutable feature 3",
                },
            ],
        },
        dim,
    )


def _synthetic_report(
    cohort_hash: str = "a" * 64,
    policy_hash: str = "b" * 64,
    manifest_hash: str = "c" * 64,
    *,
    sprint: int = 9,
) -> dict:
    clean_base = {
        "n_samples": 10,
        "accuracy": 0.9,
        "precision": 1.0,
        "recall": 0.8,
        "f1": 0.8888888888888888,
        "roc_auc": 0.95,
        "false_positive_rate": 0.0,
        "confusion_matrix": [[5, 0], [1, 4]],
        "confusion_matrix_labels": [0, 1],
        "threshold": 0.5,
    }
    clean_hard = {
        "n_samples": 10,
        "accuracy": 0.8,
        "precision": 0.8,
        "recall": 0.8,
        "f1": 0.8,
        "roc_auc": 0.9,
        "false_positive_rate": 0.2,
        "confusion_matrix": [[4, 1], [1, 4]],
        "confusion_matrix_labels": [0, 1],
        "threshold": 0.5,
    }
    paired_base = {
        "samples": 10,
        "clean_correct": 9,
        "attacked_correct": 5,
        "successful_attacks": 4,
        "asr_denominator": 9,
        "attack_success_rate": 4 / 9,
        "clean_accuracy": 0.9,
        "attacked_accuracy": 0.5,
        "mean_norms": {"L0": 2.0, "L2": 0.14, "Linf": 0.1},
    }
    return build_defense_report(
        sprint=sprint,
        defense_name="adversarial_training",
        title="Synthetic Sprint 9 Report",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="Synthetic M1 blocked check",
        cohort_size=10,
        cohort_indices_sha256=cohort_hash,
        policy_sha256=policy_hash,
        policy_feature_count=2,
        source_manifest_sha256=manifest_hash,
        epsilons=LOCKED_EPSILONS,
        models={
            "cpu_candidate_v1": {
                "model_version": "sprint4_candidate",
                "role": "baseline_candidate",
                "architecture": "mlp",
                "clean_metrics": clean_base,
            },
            "hardened_v1": {
                "model_version": "hardened_v1",
                "role": "adversarial_training",
                "architecture": "mlp",
                "clean_metrics": clean_hard,
            },
        },
        evaluations=[
            {
                "id": "base_clean",
                "model": "cpu_candidate_v1",
                "attack": "clean",
                "evaluation_type": "clean",
                "norm": "none",
                "parameters": {},
                "classification": clean_base,
                "runtime_seconds": 0.0,
            },
            {
                "id": "hard_adaptive_pgd",
                "model": "hardened_v1",
                "attack": "PGD",
                "evaluation_type": "adaptive_policy",
                "norm": "Linf",
                "parameters": {"epsilon": 0.1, "iterations": 10},
                "metrics": paired_base,
                "classification": clean_hard,
                "runtime_seconds": 0.12,
            },
        ],
    )


def test_protocol_constants_and_leakage_guard():
    assert PROTOCOL_ID == "phase2-ember2018-val256-v1"
    assert len(LOCKED_COHORT_INDICES_SHA256) == 64
    assert len(PROTOCOL_RULES) == 5
    # Disjoint splits are allowed even if integer positions overlap.
    assert_no_cohort_leakage(
        np.array([0, 1, 2]), np.array([1, 2, 3]), train_split="train", locked_split="val"
    )
    # Same split with overlapping row index must fail.
    with pytest.raises(ValueError, match="Data leakage"):
        assert_no_cohort_leakage(
            np.array([0, 1, 2]), np.array([2, 3, 4]), train_split="val", locked_split="val"
        )
    # Same split with disjoint indices passes.
    assert_no_cohort_leakage(
        np.array([0, 1]), np.array([2, 3]), train_split="val", locked_split="val"
    )


def test_load_locked_cohort_verifies_hash_and_pickle_safety(tmp_path: Path):
    X_clean = np.zeros((4, 6), dtype=np.float32)
    X_raw = np.zeros((4, 6), dtype=np.float32)
    X_adv = np.full((4, 6), 0.05, dtype=np.float32)
    y = np.array([0, 0, 1, 1], dtype=np.int64)
    idx = np.array([10, 20, 30, 40], dtype=np.int64)
    idx_sha = index_hash(idx)

    np.savez_compressed(
        tmp_path / "clean.npz", X_clean=X_clean, X_raw=X_raw, y=y, split_indices=idx
    )
    adv_path = tmp_path / "fgsm_eps0p05.npz"
    np.savez_compressed(adv_path, X_adv=X_adv, y=y, split_indices=idx)
    meta = {
        "cohort_indices_sha256": idx_sha,
        "configurations": [
            {
                "id": "fgsm_eps0p05",
                "file": "fgsm_eps0p05.npz",
                "file_sha256": sha256_file(adv_path),
            }
        ],
    }
    (tmp_path / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")

    cohort = load_locked_cohort(tmp_path, expected_indices_sha256=idx_sha)
    assert cohort.cohort_indices_sha256 == idx_sha
    assert "fgsm_eps0p05" in cohort.replayed_arrays
    np.testing.assert_allclose(cohort.replayed_arrays["fgsm_eps0p05"], X_adv)

    with pytest.raises(ValueError, match="hash mismatch"):
        load_locked_cohort(tmp_path, expected_indices_sha256="0" * 64)


def test_pgd_batch_respects_policy_mask_and_bounds():
    torch.manual_seed(42)
    model = torch.nn.Linear(6, 1)
    x = torch.zeros((4, 6), dtype=torch.float32)
    y = torch.tensor([0.0, 1.0, 0.0, 1.0])
    mask = torch.tensor([[0.0, 1.0, 0.0, 1.0, 0.0, 0.0]])
    low = torch.full((1, 6), -0.05)
    high = torch.full((1, 6), 0.05)

    x_adv = pgd_batch(
        model,
        x,
        y,
        epsilon=0.1,
        steps=4,
        step_size=0.05,
        random_start=True,
        mask=mask,
        low=low,
        high=high,
    )
    delta = (x_adv - x).abs().numpy()
    # Immutable columns remain strictly zero.
    assert np.all(delta[:, [0, 2, 4, 5]] == 0.0)
    # Mutable columns respect tighter [low, high] bound of 0.05.
    assert np.all(delta[:, [1, 3]] <= 0.05 + 1e-6)


def test_adversarial_trainer_fit_save_load_and_evaluate(tmp_path: Path):
    rng = np.random.default_rng(42)
    dim = 12
    X_train = rng.normal(size=(32, dim)).astype(np.float32)
    y_train = (X_train[:, 0] > 0).astype(np.int64)
    X_pre = X_train[:4] + 0.01
    y_pre = y_train[:4]
    policy = _synthetic_policy(dim)
    mean = np.zeros(dim, dtype=np.float64)
    scale = np.ones(dim, dtype=np.float64)

    cfg = AdversarialTrainingConfig(
        clean_ratio=0.5,
        eps_schedule=(0.01, 0.05),
        pgd_steps=2,
        constraint_mode="policy_scalar",
        epochs=2,
        batch_size=8,
        hidden=(16, 8),
        dropout=0.1,
        seed=42,
    )
    trainer = AdversarialTrainer(dim, cfg, policy=policy, scaler_mean=mean, scaler_scale=scale)
    summary = trainer.fit(
        X_train,
        y_train,
        X_val=X_train[:8],
        y_val=y_train[:8],
        precomputed_adv=X_pre,
        precomputed_y=y_pre,
    )
    assert summary["train_rows"] == 32
    assert summary["precomputed_adv_rows"] == 4
    assert len(summary["history"]) == 2
    probs = trainer.defend(X_train[:6])
    assert probs.shape == (6,) and np.all((0.0 <= probs) & (probs <= 1.0))

    # Build a synthetic baseline bundle to reuse scaler/features from.
    base_dir = tmp_path / "base"
    base_dir.mkdir()
    np.savez(base_dir / BUNDLE_FILES["scaler"], mean=mean, scale=scale)
    (base_dir / BUNDLE_FILES["features"]).write_text(
        json.dumps([f"f{i}" for i in range(dim)]), encoding="utf-8"
    )
    (base_dir / "bundle.json").write_text(json.dumps({"stub": True}), encoding="utf-8")

    out_dir = tmp_path / "hardened"
    saved = trainer.save_bundle(
        out_dir, baseline_bundle_dir=base_dir, manifest_sha256="d" * 64, model_version="hardened_v1"
    )
    assert saved["baseline_frozen"] is False
    model, loaded_mean, loaded_scale, record = load_hardened_bundle(out_dir)
    assert record["model_version"] == "hardened_v1"
    np.testing.assert_array_equal(loaded_mean, mean)
    np.testing.assert_array_equal(loaded_scale, scale)

    ev = evaluate_classifier_on_arrays(model, X_train[:8], y_train[:8], X_train[:8] + 0.02)
    assert ev["classification"]["n_samples"] == 8
    assert ev["paired"]["samples"] == 8
    stress = run_linf_stress_check(
        model, X_train[:8], y_train[:8], model_name="hardened_v1", epsilons=(0.05,), pgd_steps=2
    )
    assert len(stress) == 2
    assert all(row["evaluation_type"] == "stress_check_unconstrained" for row in stress)

    # Tampering with weights must fail hash verification.
    (out_dir / BUNDLE_FILES["weights"]).write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_hardened_bundle(out_dir)


def test_defense_report_validator_and_api_endpoint(tmp_path: Path):
    # Confirm evaluation types stay aligned between torch-free validator and protocol module.
    from src.defenses.protocol import EVALUATION_TYPES as PROTO_EVAL_TYPES

    assert EVALUATION_TYPES == PROTO_EVAL_TYPES

    valid = _synthetic_report()
    assert validate_defense_report(valid)["schema_version"] == 1

    # Invalid cases must raise ValueError.
    bad_frozen = _synthetic_report()
    bad_frozen["baseline_frozen"] = True
    with pytest.raises(ValueError, match="cannot claim baseline_frozen"):
        validate_defense_report(bad_frozen)

    bad_asr = _synthetic_report()
    bad_asr["evaluations"][1]["metrics"]["attack_success_rate"] = 0.99
    with pytest.raises(ValueError):
        validate_defense_report(bad_asr)

    # Empty store -> clean pending status.
    empty_docs = tmp_path / "empty_docs"
    (empty_docs / "results").mkdir(parents=True)
    client = TestClient(create_app(store=ArtifactStore(empty_docs)))
    resp = client.get("/v1/defenses")
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending"
    assert resp.json()["defenses"] == []

    # Populated store with one valid + one malformed report.
    docs = tmp_path / "docs"
    res = docs / "results"
    res.mkdir(parents=True)
    (res / "defense_sprint9_hardened_v1.json").write_text(json.dumps(valid), encoding="utf-8")
    (res / "defense_sprint9_malformed.json").write_text("{bad json", encoding="utf-8")
    client2 = TestClient(create_app(store=ArtifactStore(docs)))
    resp2 = client2.get("/v1/defenses")
    assert resp2.status_code == 200
    data = resp2.json()
    assert data["status"] == "completed"
    assert len(data["defenses"]) == 1
    assert data["unavailable_reports"] == 1
    # /v1/status reflects recorded defense evaluations.
    status_data = client2.get("/v1/status").json()
    assert status_data["defense_status"] == "recorded"
    assert status_data["defense_experiments"] == 1

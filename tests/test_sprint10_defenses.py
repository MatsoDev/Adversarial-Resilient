"""Synthetic tests for Sprint 10 ensemble, distillation, transferability matrix, and API."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import torch
from api.main import create_app
from fastapi.testclient import TestClient
from src.defenses.distillation import (
    DefensiveDistiller,
    DistillationConfig,
    load_distilled_bundle,
    measure_gradient_stats,
    run_logit_cw_l2_probe,
)
from src.defenses.ensemble import (
    NON_DIFFERENTIABLE_STATUS,
    CNNTrainingConfig,
    DiverseEnsemble,
    GBDTTrainingConfig,
    compute_transferability_matrix,
    load_cnn_bundle,
    load_gbdt_bundle,
    save_cnn_bundle,
    save_gbdt_bundle,
    sklearn_member,
    torch_member,
    train_hist_gbdt,
    train_tabular_cnn,
)
from src.defenses.protocol import LOCKED_EPSILONS, build_defense_report
from src.evaluation.artifacts import ArtifactStore
from src.evaluation.defense_results import validate_defense_report
from src.models.frozen import BUNDLE_FILES
from src.models.tabular import TabularMLP


def _make_stub_baseline(base_dir: Path, dim: int) -> tuple[np.ndarray, np.ndarray]:
    base_dir.mkdir(parents=True, exist_ok=True)
    mean = np.zeros(dim, dtype=np.float64)
    scale = np.ones(dim, dtype=np.float64)
    np.savez(base_dir / BUNDLE_FILES["scaler"], mean=mean, scale=scale)
    (base_dir / BUNDLE_FILES["features"]).write_text(
        json.dumps([f"f{i}" for i in range(dim)]), encoding="utf-8"
    )
    (base_dir / "bundle.json").write_text(json.dumps({"stub": True}), encoding="utf-8")
    return mean, scale


def _synthetic_cls(n: int = 12) -> dict:
    return {
        "n_samples": n,
        "accuracy": 0.75,
        "precision": 0.75,
        "recall": 0.75,
        "f1": 0.75,
        "roc_auc": 0.8,
        "false_positive_rate": 0.25,
        "confusion_matrix": [[5, 1], [2, 4]],
        "confusion_matrix_labels": [0, 1],
        "threshold": 0.5,
    }


def test_ensemble_votes_vs_probabilities_and_transfer_matrix(tmp_path: Path):
    rng = np.random.default_rng(42)
    dim = 32
    X = rng.normal(size=(40, dim)).astype(np.float32)
    y = (X[:, 0] + X[:, 1] > 0).astype(np.int64)
    base_dir = tmp_path / "base"
    _make_stub_baseline(base_dir, dim)

    mlp = TabularMLP(input_dim=dim, hidden=(16, 8), dropout=0.1).eval()
    cnn, cnn_summary = train_tabular_cnn(
        X, y, CNNTrainingConfig(epochs=2, batch_size=16, seed=101), X_val=X[:12], y_val=y[:12]
    )
    assert cnn_summary["train_rows"] == 40
    gbdt, gbdt_summary = train_hist_gbdt(
        X, y, GBDTTrainingConfig(max_iter=15, max_leaf_nodes=8, seed=202)
    )
    assert gbdt_summary["n_iter"] >= 1

    # Save/load hash-verified bundles and confirm tamper detection.
    cnn_dir = tmp_path / "cnn"
    save_cnn_bundle(
        cnn,
        cnn_dir,
        baseline_bundle_dir=base_dir,
        manifest_sha256="a" * 64,
        input_dim=dim,
        training_summary=cnn_summary,
    )
    loaded_cnn, _, _, _ = load_cnn_bundle(cnn_dir)
    np.testing.assert_allclose(
        cnn(torch.from_numpy(X[:4])).detach().numpy(),
        loaded_cnn(torch.from_numpy(X[:4])).detach().numpy(),
        atol=1e-6,
    )
    (cnn_dir / BUNDLE_FILES["weights"]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="verification failed"):
        load_cnn_bundle(cnn_dir)

    gbdt_dir = tmp_path / "gbdt"
    save_gbdt_bundle(
        gbdt,
        gbdt_dir,
        baseline_bundle_dir=base_dir,
        manifest_sha256="a" * 64,
        input_dim=dim,
        training_summary=gbdt_summary,
    )
    loaded_gbdt, _, _, _ = load_gbdt_bundle(gbdt_dir)
    np.testing.assert_allclose(gbdt.predict_proba(X[:4]), loaded_gbdt.predict_proba(X[:4]))
    (gbdt_dir / "model.joblib").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="verification failed"):
        load_gbdt_bundle(gbdt_dir)

    members = [
        torch_member("hardened_mlp", "mlp_madry_at", mlp),
        torch_member("tabular_cnn", "cnn_1d", cnn),
        sklearn_member("hist_gbdt", "hist_gbdt", gbdt),
    ]
    ens = DiverseEnsemble(members)
    per_member = ens.predict_members(X[:10])
    assert set(per_member.keys()) == {"hardened_mlp", "tabular_cnn", "hist_gbdt"}
    for info in per_member.values():
        assert set(np.unique(info["votes"])).issubset({0, 1})
        assert np.all((0.0 <= info["probabilities"]) & (info["probabilities"] <= 1.0))

    hv = ens.hard_vote(X[:10])
    assert hv["score_semantics"] == "discrete_vote_fraction_not_calibrated_probability"
    assert set(np.unique(hv["votes"])).issubset({0, 1})
    assert np.all(np.isin(hv["vote_counts"], [0, 1, 2, 3]))
    soft = ens.soft_average(X[:10])
    assert soft.shape == (10,) and np.all((0.0 <= soft) & (soft <= 1.0))

    ev_hard = ens.evaluate(X[:12], y[:12], X[:12] + 0.05, mode="hard")
    ev_soft = ens.evaluate(X[:12], y[:12], X[:12] + 0.05, mode="soft")
    assert ev_hard["classification"]["score_semantics"] == hv["score_semantics"]
    assert ev_soft["paired"]["samples"] == 12

    # 3x3 transferability matrix: hist_gbdt row is n/a_non_differentiable,
    # while hist_gbdt column is measured as a transfer target!
    tm = compute_transferability_matrix(
        members,
        X[:16],
        y[:16],
        attack="PGD",
        epsilon=0.1,
        pgd_steps=2,
        scope="unconstrained_linf_box",
    )
    assert tm["sources"] == ["hardened_mlp", "tabular_cnn", "hist_gbdt"]
    assert len(tm["matrix"]) == 3 and all(len(row) == 3 for row in tm["matrix"])
    # Differentiable rows: all 3 targets measured (including hist_gbdt at col 2).
    for r_idx in (0, 1):
        for c_idx in (0, 1, 2):
            assert tm["matrix"][r_idx][c_idx]["status"] == "measured"
            assert tm["matrix"][r_idx][c_idx]["is_white_box"] == (r_idx == c_idx)
    # Non-differentiable row: explicitly marked n/a with None values.
    for cell in tm["matrix"][2]:
        assert cell["status"] == NON_DIFFERENTIABLE_STATUS
        assert cell["attacked_accuracy"] is None
        assert cell["attack_success_rate"] is None


def test_defensive_distillation_teacher_student_and_diagnostics(tmp_path: Path):
    rng = np.random.default_rng(7)
    dim = 12
    X = rng.normal(size=(48, dim)).astype(np.float32)
    y = (X[:, 0] > 0).astype(np.int64)
    base_dir = tmp_path / "base"
    _make_stub_baseline(base_dir, dim)

    cfg = DistillationConfig(
        temperature=20.0,
        teacher_epochs=2,
        student_epochs=2,
        batch_size=16,
        hidden=(16, 8),
        dropout=0.1,
        seed=42,
    )
    distiller = DefensiveDistiller(dim, cfg)
    summary = distiller.fit(X, y, X_val=X[:12], y_val=y[:12])
    assert summary["train_temperature"] == 20.0
    assert summary["inference_temperature"] == 1.0
    # Soft targets at T=20 stay strictly inside (0, 1).
    assert 0.0 < summary["soft_target_stats"]["min"] <= summary["soft_target_stats"]["max"] < 1.0
    assert len(summary["teacher_history"]) == 2
    assert len(summary["student_history"]) == 2

    teacher_probs = distiller.predict_teacher(X[:8], temperature=1.0)
    student_probs = distiller.predict_student(X[:8], temperature=1.0)
    assert teacher_probs.shape == (8,) and student_probs.shape == (8,)

    t_dir = tmp_path / "teacher"
    s_dir = tmp_path / "student"
    t_rec, s_rec = distiller.save_bundles(
        t_dir, s_dir, baseline_bundle_dir=base_dir, manifest_sha256="b" * 64
    )
    assert t_rec["baseline_frozen"] is False
    assert s_rec["baseline_frozen"] is False
    assert s_rec["distillation"]["train_temperature"] == 20.0
    loaded_student, _, _, _ = load_distilled_bundle(s_dir)
    np.testing.assert_allclose(
        distiller.student(torch.from_numpy(X[:4])).detach().numpy(),
        loaded_student(torch.from_numpy(X[:4])).detach().numpy(),
        atol=1e-6,
    )

    gs = measure_gradient_stats(distiller.student, X[:12], y[:12], temperature=1.0)
    assert gs["mean_grad_l2"] >= 0.0 and 0.0 <= gs["frac_below_1e6"] <= 1.0
    probe = run_logit_cw_l2_probe(
        distiller.student, X[:12], y[:12], steps=5, lr=0.02, c=1.0, max_linf=0.1
    )
    assert probe["probe"] == "unconstrained_logit_cw_l2_probe"
    assert probe["metrics"]["samples"] == 12


def test_sprint10_report_validation_and_numeric_sprint_ordering(tmp_path: Path):
    cls = _synthetic_cls(12)
    report10 = build_defense_report(
        sprint=10,
        defense_name="ensemble_and_distillation",
        title="Synthetic Sprint 10 M3",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="M1 blocked < 93%",
        cohort_size=12,
        cohort_indices_sha256="4" * 64,
        policy_sha256="8" * 64,
        policy_feature_count=2,
        source_manifest_sha256="c" * 64,
        epsilons=LOCKED_EPSILONS,
        models={
            "cpu_candidate_v1": {
                "model_version": "cand",
                "architecture": "mlp",
                "clean_metrics": cls,
            },
            "hardened_v1": {
                "model_version": "hardened_v1",
                "architecture": "mlp_madry_at",
                "clean_metrics": cls,
            },
        },
        evaluations=[
            {
                "id": "clean_base",
                "model": "cpu_candidate_v1",
                "attack": "clean",
                "evaluation_type": "clean",
                "norm": "none",
                "parameters": {},
                "classification": cls,
                "runtime_seconds": 0.0,
            }
        ],
    )
    report10["transfer_matrices"] = {
        "unconstrained_pgd_eps0p1": {
            "sources": ["m1", "m2"],
            "targets": ["m1", "m2"],
            "matrix": [
                [
                    {"status": "measured", "attacked_accuracy": 0.5, "attack_success_rate": 0.4},
                    {"status": "measured", "attacked_accuracy": 0.7, "attack_success_rate": 0.2},
                ],
                [
                    {
                        "status": NON_DIFFERENTIABLE_STATUS,
                        "attacked_accuracy": None,
                        "attack_success_rate": None,
                    },
                    {
                        "status": NON_DIFFERENTIABLE_STATUS,
                        "attacked_accuracy": None,
                        "attack_success_rate": None,
                    },
                ],
            ],
        }
    }
    report10["distillation"] = {"train_temperature": 20.0, "inference_temperature": 1.0}
    validate_defense_report(report10)

    # Invalid transfer matrix cell must raise ValueError.
    bad = json.loads(json.dumps(report10))
    bad["transfer_matrices"]["unconstrained_pgd_eps0p1"]["matrix"][1][0]["attacked_accuracy"] = 0.0
    with pytest.raises(ValueError):
        validate_defense_report(bad)

    # Sprint 9 + Sprint 10 stored together: Sprint 10 must sort first numerically!
    report9 = json.loads(json.dumps(report10))
    report9["sprint"] = 9
    report9["report_id"] = "9" * 64
    del report9["transfer_matrices"]
    del report9["distillation"]
    validate_defense_report(report9)

    docs = tmp_path / "docs"
    res = docs / "results"
    res.mkdir(parents=True)
    (res / "defense_sprint9_hardened_v1.json").write_text(json.dumps(report9), encoding="utf-8")
    (res / "defense_sprint10_m3.json").write_text(json.dumps(report10), encoding="utf-8")

    client = TestClient(create_app(store=ArtifactStore(docs)))
    resp = client.get("/v1/defenses")
    assert resp.status_code == 200
    items = resp.json()["defenses"]
    assert [r["sprint"] for r in items] == [10, 9]

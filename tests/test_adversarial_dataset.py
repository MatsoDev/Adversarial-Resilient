"""Synthetic unit tests for versioned adversarial dataset generation and verification."""

from __future__ import annotations

import json
from copy import deepcopy

import numpy as np
import pytest
import src.attacks.dataset as adv_dataset
from api.main import create_app
from fastapi.testclient import TestClient
from src.attacks.dataset import (
    config_slug,
    generate_adversarial_dataset,
    load_adversarial_array,
    norm_summary,
    verify_adversarial_dataset,
)
from src.attacks.runner import AttackConfig
from src.evaluation.artifacts import FIGURES, ArtifactStore
from src.evaluation.figures import PUBLISHED_FIGURES

from tests import test_attacks

experiment_inputs = test_attacks.experiment_inputs


@pytest.fixture
def dataset_inputs(experiment_inputs, monkeypatch):
    def build(*, candidate: bool = True):
        inputs = experiment_inputs(candidate=candidate)
        bundle_path = inputs.root / "bundle.json"
        bundle_path.write_text("synthetic bundle metadata", encoding="utf-8")
        record = inputs.baseline.record
        record.setdefault("artifacts", {"weights": {"sha256": "b" * 64}})
        record.setdefault("selected_config", {"architecture": "mlp"})
        record.setdefault("validation_metrics", {"accuracy": 0.9})
        record.setdefault("seed", 42)
        record.setdefault("status", "blocked_validation_accuracy" if candidate else "frozen")
        record.setdefault("test_evaluated", not candidate)
        monkeypatch.setattr(adv_dataset, "FrozenBaseline", lambda *args, **kwargs: inputs.baseline)
        return inputs

    return build


def test_config_slug_is_deterministic_and_filesystem_safe():
    assert config_slug(AttackConfig("FGSM", 0.05)) == "fgsm_eps0p05"
    assert config_slug(AttackConfig("PGD", 0.1, iterations=10)) == "pgd_eps0p1_i10"
    assert (
        config_slug(AttackConfig("CW-L2", iterations=20, binary_search_steps=3)) == "cw_l2_i20_bs3"
    )


def test_norm_summary_computes_exact_quantiles():
    stats = norm_summary(np.array([0.0, 1.0, 2.0, 3.0, 4.0]))
    assert stats["min"] == 0.0
    assert stats["median"] == 2.0
    assert stats["max"] == 4.0
    assert stats["mean"] == 2.0
    with pytest.raises(ValueError, match="Invalid perturbation norm vector"):
        norm_summary(np.array([np.nan, 1.0]))


def test_generate_verify_and_plot_candidate_dataset_in_tmp_path(dataset_inputs, tmp_path):
    inputs = dataset_inputs(candidate=True)
    out_dir = tmp_path / "adv_out"
    manifest_path = tmp_path / "manifest_out.json"
    figures_dir = tmp_path / "figures"

    configs = [
        AttackConfig("FGSM", 0.01),
        AttackConfig("FGSM", 0.1),
        AttackConfig("PGD", 0.05, step_size=0.01, iterations=2),
        AttackConfig("CW-L2", iterations=2, binary_search_steps=1),
    ]
    manifest, norm_arrays = generate_adversarial_dataset(
        inputs.root,
        inputs.root,
        inputs.policy_path,
        configs,
        out_dir,
        manifest_out=manifest_path,
        cohort_size=4,
        split="val",
        seed=42,
        allow_candidate=True,
        candidate_reason="Synthetic unit test only",
    )

    assert manifest["evidence_stage"] == "candidate_exploratory"
    assert manifest["experiment_stage"] == "development_candidate_not_frozen"
    assert manifest["source_dataset"] == "ember2018"
    assert manifest["cohort"] == "operating_validation"
    assert len(manifest["configurations"]) == 4
    assert manifest_path.is_file()
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest

    # Verify SHA-256s and safe array read-back (allow_pickle=False).
    assert verify_adversarial_dataset(out_dir) == []
    clean = load_adversarial_array(out_dir / "clean.npz")
    assert set(clean.keys()) == {"X_clean", "X_raw", "y", "split_indices"}
    assert clean["X_clean"].dtype == np.float32
    assert np.isfinite(clean["X_clean"]).all()

    first_cfg = manifest["configurations"][0]
    adv = load_adversarial_array(out_dir / first_cfg["file"])
    assert adv["X_adv"].shape == clean["X_clean"].shape
    assert np.array_equal(adv["y"], clean["y"])
    assert np.array_equal(adv["split_indices"], clean["split_indices"])
    assert norm_arrays[first_cfg["id"]]["L0"].shape == (manifest["cohort_size"],)
    assert not list(figures_dir.glob("sprint7_*.png"))

    # Tampering triggers verification failure.
    adv_path = out_dir / first_cfg["file"]
    adv_path.write_bytes(adv_path.read_bytes() + b"corrupt")
    failures = verify_adversarial_dataset(out_dir)
    assert failures and any(first_cfg["id"] in item for item in failures)


def test_refuses_overwrite_duplicate_configs_and_candidate_test_split(dataset_inputs, tmp_path):
    inputs = dataset_inputs(candidate=True)
    out_dir = tmp_path / "adv_out"
    out_dir.mkdir()
    (out_dir / "metadata.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="Refusing to overwrite"):
        generate_adversarial_dataset(
            inputs.root,
            inputs.root,
            inputs.policy_path,
            [AttackConfig("FGSM", 0.05)],
            out_dir,
            cohort_size=2,
            allow_candidate=True,
            candidate_reason="test",
        )

    fresh = tmp_path / "fresh"
    with pytest.raises(ValueError, match="Duplicate attack configurations"):
        generate_adversarial_dataset(
            inputs.root,
            inputs.root,
            inputs.policy_path,
            [AttackConfig("FGSM", 0.05), AttackConfig("FGSM", 0.05)],
            fresh,
            cohort_size=2,
            allow_candidate=True,
            candidate_reason="test",
        )

    with pytest.raises(ValueError, match="val split"):
        generate_adversarial_dataset(
            inputs.root,
            inputs.root,
            inputs.policy_path,
            [AttackConfig("FGSM", 0.05)],
            fresh,
            cohort_size=2,
            split="test",
            allow_candidate=True,
            candidate_reason="test",
        )


def test_artifact_store_loads_transfer_reference_and_new_figures(tmp_path):
    assert FIGURES == PUBLISHED_FIGURES
    assert "sprint7_accuracy_vs_eps" not in FIGURES
    assert "sprint7_perturbation_norms" not in FIGURES
    assert "phase1_ember_models" in FIGURES
    assert "phase2_cicids_transfer_heatmap" in FIGURES
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    fig_dir = tmp_path / "figures"
    fig_dir.mkdir()

    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    (fig_dir / "phase1_ember_models.png").write_bytes(png_bytes)
    (fig_dir / "phase2_cicids_transfer_heatmap.png").write_bytes(png_bytes)

    good = deepcopy(test_attacks.report_fixture())
    (results_dir / "attack_reference.json").write_text(json.dumps(good), encoding="utf-8")

    store = ArtifactStore(tmp_path)
    with TestClient(create_app(store=store, baseline_dir=tmp_path / "no-model")) as client:
        assert client.get("/v1/attacks").json()["experiments"] == [good]
        assert client.get("/v1/transfers").json()["status"] == "pending"
        assert client.get("/v1/figures/phase1_ember_models").status_code == 200
        assert client.get("/v1/figures/phase2_cicids_transfer_heatmap").status_code == 200
        assert client.get("/v1/figures/sprint7_accuracy_vs_eps").status_code == 404

"""Committed JSON evidence and report-doc drift guards for the two-domain reset."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from src.defenses.protocol import (
    LOCKED_COHORT_INDICES_SHA256,
    PROTOCOL_ID,
    build_defense_report,
    load_reviewed_policy,
    policy_fingerprints,
)
from src.evaluation.attack_results import validate_attack_report
from src.evaluation.defense_results import validate_defense_report

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
RESULTS = DOCS / "results"
PHASE1_GPU = RESULTS / "phase1_ember_gpu"
PHASE2_GPU = RESULTS / "phase2_cicids_gpu"
POLICY_PATH = DOCS / "sprint8_reviewed_scalar_policy.json"

CANONICAL_POLICY_SHA256 = "8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77"
FILE_POLICY_SHA256 = "75be2639d85a4c06a0f80fd99332414092075330432cdf7e74a959b92a38128e"


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _doc(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def _pct(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def _lines_with(doc: str, *needles: str, source: str) -> list[str]:
    matches = [line for line in doc.splitlines() if all(needle in line for needle in needles)]
    assert matches, f"{source}: no line contains all of {needles!r}"
    return matches


def _assert_line_contains(
    doc: str, needles: tuple[str, ...], expected: list[str], source: str
) -> None:
    line = _lines_with(doc, *needles, source=source)[0]
    missing = [value for value in expected if value not in line]
    assert not missing, f"{source}: {missing!r} missing from line {line!r}"


def test_reviewed_policy_loader_and_fingerprint_convention(tmp_path: Path) -> None:
    raw = POLICY_PATH.read_bytes()
    record = json.loads(raw.decode("utf-8"))
    canonical = hashlib.sha256(
        json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8")
    ).hexdigest()
    file_sha = hashlib.sha256(raw).hexdigest()
    assert canonical == CANONICAL_POLICY_SHA256
    assert file_sha == FILE_POLICY_SHA256

    policy, loaded_record, hashes = load_reviewed_policy(POLICY_PATH, 2381)
    assert policy.digest == CANONICAL_POLICY_SHA256
    assert loaded_record["features"] == policy.record["features"]
    assert hashes == {
        "policy_sha256": CANONICAL_POLICY_SHA256,
        "policy_file_sha256": FILE_POLICY_SHA256,
    }

    reformatted = tmp_path / "policy.json"
    reformatted.write_text(json.dumps(record, indent=4, sort_keys=False), encoding="utf-8")
    reformatted_hashes = policy_fingerprints(reformatted)
    assert reformatted_hashes["policy_sha256"] == CANONICAL_POLICY_SHA256
    assert reformatted_hashes["policy_file_sha256"] != FILE_POLICY_SHA256
    reformatted_policy, _, _ = load_reviewed_policy(reformatted, 2381)
    assert reformatted_policy.digest == CANONICAL_POLICY_SHA256

    cls = {
        "n_samples": 10,
        "accuracy": 0.8,
        "precision": 0.8,
        "recall": 0.8,
        "f1": 0.8,
        "false_positive_rate": 0.2,
        "confusion_matrix": [[4, 1], [1, 4]],
    }
    models = {
        "candidate": {
            "model_version": "candidate_v1",
            "architecture": "mlp",
            "clean_metrics": cls,
        }
    }
    evaluations = [
        {
            "id": "cand_clean",
            "model": "candidate",
            "attack": "clean",
            "evaluation_type": "clean",
            "norm": "none",
            "classification": cls,
            "runtime_seconds": 0.01,
        }
    ]
    report = build_defense_report(
        sprint=9,
        defense_name="adversarial_training",
        title="fingerprint test",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="PyTorch neural < 93%",
        cohort_size=10,
        cohort_indices_sha256=LOCKED_COHORT_INDICES_SHA256,
        policy_sha256=CANONICAL_POLICY_SHA256,
        policy_file_sha256=FILE_POLICY_SHA256,
        policy_feature_count=18,
        source_manifest_sha256="e" * 64,
        models=models,
        evaluations=evaluations,
    )
    validated = validate_defense_report(report)
    assert validated["protocol"]["id"] == PROTOCOL_ID
    assert validated["protocol"]["policy_sha256"] == CANONICAL_POLICY_SHA256
    assert validated["protocol"]["policy_file_sha256"] == FILE_POLICY_SHA256

    without_file = build_defense_report(
        sprint=9,
        defense_name="adversarial_training",
        title="fingerprint test",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="PyTorch neural < 93%",
        cohort_size=10,
        cohort_indices_sha256=LOCKED_COHORT_INDICES_SHA256,
        policy_sha256=CANONICAL_POLICY_SHA256,
        policy_feature_count=18,
        source_manifest_sha256="e" * 64,
        models=models,
        evaluations=evaluations,
    )
    assert "policy_file_sha256" not in without_file["protocol"]
    validate_defense_report(without_file)


def test_phase1_ember_gpu_report_matches_banked_jsons() -> None:
    doc = _doc("sprint8_phase1_report.md")
    nn_gpu = _load_json(PHASE1_GPU / "ember_m1_nn_gpu_v1.json")
    nn_reg = _load_json(PHASE1_GPU / "ember_m1_nn_reg_gpu_v1.json")
    gbdt = _load_json(PHASE1_GPU / "ember_m1_gbdt_v1.json")
    test_once = _load_json(PHASE1_GPU / "ember_m1_gbdt_test_once.json")
    surrogate = _load_json(PHASE1_GPU / "ember_surrogate_cnn_gpu_v1.json")

    _assert_line_contains(
        doc,
        ("| `TabularCNN`",),
        [
            _pct(surrogate["validation_metrics"]["accuracy"], 4),
            f"{surrogate['validation_metrics']['f1']:.4f}",
            f"{surrogate['validation_metrics']['roc_auc']:.5f}",
            _pct(surrogate["validation_metrics"]["false_positive_rate"]),
        ],
        source="phase1 surrogate",
    )
    _assert_line_contains(
        doc,
        ("`TabularMLP` reg.",),
        [
            _pct(nn_reg["validation_metrics"]["accuracy"], 4),
            f"{nn_reg['validation_metrics']['f1']:.4f}",
            f"{nn_reg['validation_metrics']['roc_auc']:.5f}",
            _pct(nn_reg["validation_metrics"]["false_positive_rate"]),
        ],
        source="phase1 nn_reg",
    )
    _assert_line_contains(
        doc,
        ("`TabularMLP` best",),
        [
            _pct(nn_gpu["validation_metrics"]["accuracy"], 4),
            f"{nn_gpu['validation_metrics']['f1']:.4f}",
            f"{nn_gpu['validation_metrics']['roc_auc']:.5f}",
            _pct(nn_gpu["validation_metrics"]["false_positive_rate"]),
        ],
        source="phase1 nn_gpu",
    )
    for fam, label in (("hist_gbdt", "`HistGBDT`"), ("lightgbm", "op-val")):
        vm = gbdt["results"][fam]["validation_metrics"]
        _assert_line_contains(
            doc,
            (label, _pct(vm["accuracy"], 4)),
            [f"{vm['f1']:.4f}", f"{vm['roc_auc']:.5f}", _pct(vm["false_positive_rate"])],
            source=f"phase1 {fam}",
        )
    tm = test_once["test_metrics"]
    _assert_line_contains(
        doc,
        ("Official `200,000`-row test",),
        [
            _pct(tm["accuracy"], 4),
            f"{tm['f1']:.4f}",
            f"{tm['roc_auc']:.5f}",
            _pct(tm["false_positive_rate"]),
        ],
        source="phase1 lightgbm test",
    )
    assert "passed_test_gate" in doc

    for name in (
        "ember_attacks_pilot256_seed42.json",
        "ember_attacks_n1000_seed42.json",
        "ember_attacks_n1000_seed1337.json",
        "ember_attacks_n1000_seed2026.json",
    ):
        validate_attack_report(_load_json(PHASE1_GPU / name))

    manifest = _load_json(DOCS / "data" / "manifests" / "adversarial_ember_v1_gpu.json")
    assert manifest["policy"]["problem_space_validated"] is False
    assert manifest["evidence_stage"] == "candidate_exploratory"
    assert manifest["manifest_id"][:16] in doc


def test_phase2_cicids_report_matches_banked_jsons() -> None:
    doc = _doc("phase2_cicids_report.md")
    for split in ("stratified", "chronological_per_file", "day_holdout"):
        bl = _load_json(PHASE2_GPU / f"cicids_{split}" / f"cicids_baselines_{split}.json")
        assert bl["problem_space_validated"] is False
        assert bl["coupled_rate_features_enforced"] is False
        for model, info in bl["models"].items():
            vm = info["val_metrics"]
            tm = info["test_metrics"]
            _assert_line_contains(
                doc,
                (f"`{split}`", f"`{model}`"),
                [
                    _pct(vm["accuracy"], 4),
                    _pct(tm["accuracy"], 4),
                    f"{tm['f1']:.4f}",
                    f"{tm['roc_auc']:.5f}",
                    _pct(tm["false_positive_rate"]),
                ],
                source=f"phase2 baselines {split}/{model}",
            )

    for split in ("stratified", "chronological_per_file"):
        ablation = _load_json(PHASE2_GPU / f"cicids_{split}" / "cicids_ablation_and_latency.json")
        assert ablation["fail_closed_missing_detector_passed"] is True
        assert ablation["problem_space_validated"] is False
        assert ablation["coupled_rate_features_enforced"] is False

    strat_ab = _load_json(PHASE2_GPU / "cicids_stratified" / "cicids_ablation_and_latency.json")
    for row in strat_ab["ablation"]:
        lc = row["adaptive_linf_pgd10"]["label_counts"]
        labels = f"{lc['Benign']} / {lc['Malware']} / {lc['Suspicious']} / {lc['Unavailable']}"
        _assert_line_contains(
            doc,
            (f"| `{row['id']}` |",),
            [
                _pct(row["clean"]["accuracy"]),
                _pct(row["clean"]["benign_fpr"]),
                _pct(row["replay_policy_pgd10"]["accuracy"]),
                _pct(row["adaptive_policy_pgd10"]["accuracy"]),
                _pct(row["replay_linf_pgd10"]["accuracy"]),
                _pct(row["adaptive_linf_pgd10"]["accuracy"]),
                _pct(row["adaptive_cw_l2_logit"]["accuracy"]),
                labels,
            ],
            source=f"phase2 ablation {row['id']}",
        )

    strat_ed = _load_json(PHASE2_GPU / "cicids_stratified" / "cicids_ensemble_distill.json")
    dist = strat_ed["distillation"]
    assert _pct(dist["student_cw_l2_logit"]["classification"]["accuracy"]) in doc
    assert _pct(dist["student_pgd10_T1_unscaled"]["classification"]["accuracy"]) in doc

    chrono_ab = _load_json(
        PHASE2_GPU / "cicids_chronological_per_file" / "cicids_ablation_and_latency.json"
    )
    for model in ("mlp_clean", "hardened_mlp"):
        ts = chrono_ab["latency_benchmark"][model]["latency_ms"]["torchscript"]
        assert f"{ts['1']['p50_ms']:.4f}" in doc


def test_sprint13_latency_report_matches_committed_json() -> None:
    report = _load_json(RESULTS / "sprint13_inference_latency.json")
    assert report["sprint"] == 13
    assert report["schema_version"] == 1
    assert report["baseline_frozen"] is False
    assert report["evidence_stage"] == "candidate_exploratory"
    assert report["onnx_export"]["status"] == "skipped_missing_dependency"
    doc = _doc("sprint13_report.md")
    assert report["onnx_export"]["status"] in doc
    assert set(report["models"]) == {"cpu_candidate_v1", "hardened_v1"}
    for model, entry in report["models"].items():
        assert entry["max_abs_logit_diff"] == 0.0
        assert entry["max_abs_prob_diff"] == 0.0
        assert entry["parity_passed"] is True
        for batch in (1, 8, 32):
            eager = entry["latency_ms"]["eager_pytorch"][str(batch)]
            torchscript = entry["latency_ms"]["torchscript"][str(batch)]
            _assert_line_contains(
                doc,
                (
                    f"`{model}`",
                    f"`{entry['artifact_sha256'][:12]}…`",
                    f"| {batch} |",
                ),
                [
                    "`0.0` / `0.0` (pass)",
                    f"`{eager['p50_ms']:.4f}` / `{eager['p95_ms']:.4f}` / `{eager['p99_ms']:.4f}`",
                    f"`{torchscript['p50_ms']:.4f}` / `{torchscript['p95_ms']:.4f}` / `{torchscript['p99_ms']:.4f}`",
                    f"`{torchscript['throughput_rows_per_sec']:.2f}`",
                ],
                source=f"sprint13 latency row {model} batch {batch}",
            )


def test_progress_and_committed_m1_m2_artifacts_agree() -> None:
    progress = _doc("progress.md")
    m1_cpu = _load_json(RESULTS / "sprint4_m1_attempt.json")
    assert f"{m1_cpu['validation_metrics']['accuracy'] * 100:.4f}%" in progress
    test_once = _load_json(PHASE1_GPU / "ember_m1_gbdt_test_once.json")
    assert f"{test_once['test_metrics']['accuracy'] * 100:.4f}%" in progress
    surrogate = _load_json(PHASE1_GPU / "ember_surrogate_cnn_gpu_v1.json")
    assert f"{surrogate['validation_metrics']['accuracy'] * 100:.4f}%" in progress
    transfer = _load_json(RESULTS / "transfer_reference.json")
    assert transfer["evidence_stage"] == "candidate_exploratory"
    day_holdout = _load_json(
        PHASE2_GPU / "cicids_day_holdout" / "cicids_baselines_day_holdout.json"
    )
    assert f"{day_holdout['models']['lightgbm']['test_metrics']['accuracy'] * 100:.2f}%" in progress

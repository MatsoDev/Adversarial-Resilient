"""Committed JSON evidence and report-doc drift guards for Sprints 9-13."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from src.defenses.protocol import (
    LOCKED_COHORT_INDICES_SHA256,
    LOCKED_COHORT_SIZE,
    LOCKED_EPSILONS,
    PROTOCOL_ID,
    build_defense_report,
    load_reviewed_policy,
    policy_fingerprints,
)
from src.evaluation.defense_results import validate_defense_report

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
RESULTS = DOCS / "results"
POLICY_PATH = DOCS / "sprint8_reviewed_scalar_policy.json"

CANONICAL_POLICY_SHA256 = "8809e9affad94170109f27ac18435ffeed1a3f42ecaba9ef45fde6f632e98c77"
FILE_POLICY_SHA256 = "75be2639d85a4c06a0f80fd99332414092075330432cdf7e74a959b92a38128e"


def _load_json(name: str) -> dict[str, Any]:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def _doc(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def _pct(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def _cm(matrix: list[list[int]]) -> str:
    return f"[[{matrix[0][0]}, {matrix[0][1]}], [{matrix[1][0]}, {matrix[1][1]}]]"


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


def test_committed_defense_reports_pass_schema_and_policy_provenance() -> None:
    files = {
        9: "defense_sprint9_hardened_v1.json",
        10: "defense_sprint10_m3.json",
        11: "defense_sprint11_sanitizer_detector.json",
        12: "defense_sprint12_comparison_v1.json",
    }
    raw = POLICY_PATH.read_bytes()
    record = json.loads(raw.decode("utf-8"))
    canonical = hashlib.sha256(
        json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8")
    ).hexdigest()
    file_sha = hashlib.sha256(raw).hexdigest()
    assert canonical == CANONICAL_POLICY_SHA256
    assert file_sha == FILE_POLICY_SHA256
    assert policy_fingerprints(POLICY_PATH) == {
        "policy_sha256": canonical,
        "policy_file_sha256": file_sha,
    }

    for sprint, filename in files.items():
        report = _load_json(filename)
        validated = validate_defense_report(report)
        assert validated["sprint"] == sprint
        assert validated["evidence_stage"] == "candidate_exploratory"
        assert validated["baseline_frozen"] is False
        protocol = validated["protocol"]
        assert protocol["id"] == PROTOCOL_ID
        assert protocol["cohort_size"] == LOCKED_COHORT_SIZE == 256
        assert protocol["cohort_indices_sha256"] == LOCKED_COHORT_INDICES_SHA256
        assert protocol["epsilons"] == [float(e) for e in LOCKED_EPSILONS]
        assert protocol["policy_feature_count"] == 18
        assert protocol["policy_problem_space_validated"] is False
        # Historical committed reports preserve both original conventions; new runs
        # record canonical `policy_sha256` plus explicit `policy_file_sha256`.
        expected_policy = canonical if sprint <= 10 else file_sha
        assert protocol["policy_sha256"] == expected_policy
        assert "policy_file_sha256" not in protocol

    assert CANONICAL_POLICY_SHA256 in _doc("sprint9_report.md")
    assert CANONICAL_POLICY_SHA256 in _doc("sprint10_report.md")
    comparison_doc = _doc("comparison_report_v1.md")
    assert FILE_POLICY_SHA256[:12] in comparison_doc
    assert CANONICAL_POLICY_SHA256[:12] in comparison_doc


def test_reviewed_policy_loader_and_fingerprint_convention(tmp_path: Path) -> None:
    policy, record, hashes = load_reviewed_policy(POLICY_PATH, 2381)
    assert policy.digest == CANONICAL_POLICY_SHA256
    assert record["features"] == policy.record["features"]
    assert hashes["policy_sha256"] == CANONICAL_POLICY_SHA256
    assert hashes["policy_file_sha256"] == FILE_POLICY_SHA256

    # Whitespace-only formatting changes alter the raw file hash but not the
    # canonical feature-policy digest used by the adversarial dataset manifest.
    reformatted = tmp_path / "policy.json"
    reformatted.write_text(json.dumps(record, indent=4, sort_keys=False), encoding="utf-8")
    reformatted_hashes = policy_fingerprints(reformatted)
    assert reformatted_hashes["policy_sha256"] == CANONICAL_POLICY_SHA256
    assert reformatted_hashes["policy_file_sha256"] != FILE_POLICY_SHA256
    reformatted_policy, _, _ = load_reviewed_policy(reformatted, 2381)
    assert reformatted_policy.digest == CANONICAL_POLICY_SHA256

    report = build_defense_report(
        sprint=9,
        defense_name="adversarial_training",
        title="fingerprint test",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="M1 blocked",
        cohort_size=256,
        cohort_indices_sha256=LOCKED_COHORT_INDICES_SHA256,
        policy_sha256=CANONICAL_POLICY_SHA256,
        policy_file_sha256=FILE_POLICY_SHA256,
        policy_feature_count=18,
        source_manifest_sha256="e" * 64,
        models={},
        evaluations=[],
    )
    assert report["protocol"]["policy_sha256"] == CANONICAL_POLICY_SHA256
    assert report["protocol"]["policy_file_sha256"] == FILE_POLICY_SHA256

    without_file = build_defense_report(
        sprint=9,
        defense_name="adversarial_training",
        title="fingerprint test",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="M1 blocked",
        cohort_size=256,
        cohort_indices_sha256=LOCKED_COHORT_INDICES_SHA256,
        policy_sha256=CANONICAL_POLICY_SHA256,
        policy_feature_count=18,
        source_manifest_sha256="e" * 64,
        models={},
        evaluations=[],
    )
    assert "policy_file_sha256" not in without_file["protocol"]

    committed = _load_json("defense_sprint9_hardened_v1.json")
    extended = copy.deepcopy(committed)
    extended["protocol"]["policy_file_sha256"] = FILE_POLICY_SHA256
    validate_defense_report(extended)


def test_sprint9_report_matches_committed_json() -> None:
    report = _load_json("defense_sprint9_hardened_v1.json")
    doc = _doc("sprint9_report.md")
    for model, marker in (
        ("cpu_candidate_v1", "`cpu_candidate_v1` (baseline)"),
        ("hardened_v1", "`hardened_v1` (Madry AT, 25k rows)"),
    ):
        entry = report["models"][model]
        clean = entry["clean_metrics"]
        _assert_line_contains(
            doc,
            (marker,),
            [
                _pct(entry["operating_val_accuracy_full"], 4),
                _pct(clean["accuracy"]),
                _pct(clean["precision"]),
                _pct(clean["recall"]),
                _pct(clean["f1"]),
                _pct(clean["false_positive_rate"]),
                _cm(clean["confusion_matrix"]),
            ],
            source=f"sprint9 model row {model}",
        )

    for stress in report["stress_checks"]:
        metrics = stress["metrics"]
        model = stress["model"]
        attack = "PGD-10" if stress["attack"] == "PGD" else stress["attack"]
        epsilon = f"{stress['parameters']['epsilon']:.2f}"
        _assert_line_contains(
            doc,
            ("|", f"`{model}`", f"| {attack} |", f"| {epsilon} |"),
            [
                _pct(metrics["attacked_accuracy"]),
                _pct(metrics["attack_success_rate"]),
                _pct(stress["classification"]["false_positive_rate"]),
            ],
            source=f"sprint9 stress row {stress['id']}",
        )

    adaptive = [e for e in report["evaluations"] if e["evaluation_type"] == "adaptive_policy"]
    for entry in adaptive:
        attack = entry["attack"]
        eps = f"{entry['parameters']['epsilon']:.2f}"
        row_attack = f"| {attack} |" if attack == "FGSM" else "| PGD |"
        _assert_line_contains(
            doc,
            ("Adaptive (fresh)", "`hardened_v1`", row_attack, f"ε={eps}"),
            [
                _pct(entry["metrics"]["attacked_accuracy"]),
                _pct(entry["metrics"]["attack_success_rate"]),
                _pct(entry["classification"]["false_positive_rate"]),
            ],
            source=f"sprint9 adaptive row {entry['id']}",
        )
    held_out = [e for e in report["evaluations"] if e["evaluation_type"] == "held_out_cw_l2"]
    assert len(held_out) == 1
    entry = held_out[0]
    _assert_line_contains(
        doc,
        ("Held-out CW-L2", "`hardened_v1`", "CW-L2"),
        [
            _pct(entry["metrics"]["attacked_accuracy"]),
            _pct(entry["metrics"]["attack_success_rate"]),
            _pct(entry["classification"]["false_positive_rate"]),
        ],
        source=f"sprint9 held-out row {entry['id']}",
    )


def test_sprint10_report_matches_committed_json() -> None:
    report = _load_json("defense_sprint10_m3.json")
    doc = _doc("sprint10_report.md")
    model_markers = {
        "cpu_candidate_v1": "`cpu_candidate_v1` (baseline)",
        "hardened_v1": "`hardened_v1` (Sprint 9 AT)",
        "tabular_cnn": "`tabular_cnn` (Member 2)",
        "hist_gbdt": "`hist_gbdt` (Member 3)",
        "ensemble_3_hard": "`ensemble_3_hard` (majority 2/3)",
        "ensemble_3_soft": "`ensemble_3_soft` (mean prob)",
        "distilled_teacher": "`distilled_teacher` (`T=20→1`)",
        "distilled_student": "`distilled_student` (`T=20→1`)",
    }
    for model, marker in model_markers.items():
        entry = report["models"][model]
        clean = entry["clean_metrics"]
        _assert_line_contains(
            doc,
            (marker,),
            [
                _pct(entry["operating_val_accuracy_full"]),
                _pct(clean["accuracy"]),
                _pct(clean["f1"]),
                _pct(clean["false_positive_rate"]),
                _cm(clean["confusion_matrix"]),
            ],
            source=f"sprint10 model row {model}",
        )

    agreement = report["ensemble"]["clean_agreement"]
    disagreement_line = _lines_with(doc, "Clean disagreement", source="sprint10 disagreement")[0]
    assert _pct(agreement["disagreement_rate"]) in disagreement_line
    for key in ("unanimous_0", "split_1_of_3", "split_2_of_3", "unanimous_3"):
        assert f"{key} = {agreement[key]}" in disagreement_line

    for model, probe in report["distillation"]["logit_cw_l2_probes"].items():
        metrics = probe["metrics"]
        line = _lines_with(doc, f"- `{model}`:", source=f"sprint10 probe {model}")[0]
        assert _pct(probe["classification"]["accuracy"]) in line
        assert _pct(metrics["attack_success_rate"]) in line
        assert f"{metrics['successful_attacks']}/{metrics['asr_denominator']}" in line

    rescaled = {
        entry["attack"]: entry
        for entry in report["distillation"]["student_rescaled_T20_pgd_stress"]
    }
    rescaled_line = _lines_with(doc, "Temperature-rescaled", source="sprint10 rescaled stress")[0]
    for attack in ("FGSM", "PGD"):
        entry = rescaled[attack]
        assert _pct(entry["metrics"]["attacked_accuracy"]) in rescaled_line
        assert _pct(entry["metrics"]["attack_success_rate"]) in rescaled_line
        assert (
            f"{entry['metrics']['successful_attacks']}/{entry['metrics']['asr_denominator']}"
            in rescaled_line
        )

    stress_markers = {
        "cpu_candidate_v1": "`cpu_candidate_v1`",
        "hardened_v1": "`hardened_v1` (Sprint 9)",
        "tabular_cnn": "`tabular_cnn`",
        "distilled_teacher": "`distilled_teacher`",
        "distilled_student": "`distilled_student`",
    }
    for stress in report["stress_checks"]:
        if stress["parameters"]["epsilon"] not in (0.05, 0.1):
            continue
        model = stress["model"]
        _lines_with(
            doc,
            stress_markers[model],
            _pct(stress["metrics"]["attacked_accuracy"]),
            f"{_pct(stress['metrics']['attack_success_rate'])} ASR",
            source=f"sprint10 stress row {stress['id']}",
        )

    source_markers = {
        "hardened_mlp": "`hardened_mlp`",
        "tabular_cnn": "`tabular_cnn`",
        "hist_gbdt": "`hist_gbdt`",
    }
    pgd_matrix = report["transfer_matrices"]["unconstrained_pgd_eps0p1"]
    for row_index, source in enumerate(pgd_matrix["sources"]):
        if source == "hist_gbdt":
            line = _lines_with(
                doc,
                f"| {source_markers[source]} |",
                "n/a_non_differentiable",
                source="s10 transfer hist",
            )[0]
            assert line.count("n/a_non_differentiable") == 3
            continue
        cells = pgd_matrix["matrix"][row_index]
        for cell in cells:
            _lines_with(
                doc,
                source_markers[source],
                f"{_pct(cell['attack_success_rate'])} ASR",
                source=f"s10 transfer {source}->{cell['target']}",
            )


def test_sprint11_report_matches_committed_json() -> None:
    report = _load_json("defense_sprint11_sanitizer_detector.json")
    doc = _doc("sprint11_report.md")
    model_markers = {
        "cpu_candidate_v1": "`cpu_candidate_v1` (raw)",
        "cpu_candidate_v1_san_nodae": "`cpu_candidate_v1` + no-DAE",
        "cpu_candidate_v1_san_full": "`cpu_candidate_v1` + full",
        "hardened_v1": "`hardened_v1` (raw, S9)",
        "hardened_v1_san_nodae": "`hardened_v1` + no-DAE",
        "hardened_v1_san_full": "`hardened_v1` + full",
    }
    for model, marker in model_markers.items():
        clean = report["models"][model]["clean_metrics"]
        _assert_line_contains(
            doc,
            (marker,),
            [
                _pct(clean["accuracy"]),
                f"{clean['f1']:.4f}",
                _pct(clean["false_positive_rate"]),
                _cm(clean["confusion_matrix"]),
            ],
            source=f"sprint11 clean model row {model}",
        )

    detector_evals = report["detector"]["evaluations"]
    clean_fprs = {_pct(entry["fpr"]) for entry in detector_evals}
    assert clean_fprs == {"1.56%"}
    detector_row_ids = {
        "seen_linf_fgsm_eps0p05": "linf_fgsm_eps0p05",
        "seen_linf_fgsm_eps0p10": "linf_fgsm_eps0p10",
        "seen_linf_pgd10_eps0p05": "linf_pgd10_eps0p05",
        "seen_linf_pgd10_eps0p10": "linf_pgd10_eps0p10",
        "policy_fgsm_eps0p1": "policy_fgsm_eps0p1",
        "policy_pgd_eps0p1_i10": "policy_pgd_eps0p1_i10",
        "policy_cw_l2_i20_bs3": "policy_cw_l2_i20_bs3",
        "unseen_cw_l2_logit_margin": "unseen_cw_l2_logit_margin",
        "unseen_cnn_transfer_fgsm_eps0p10": "unseen_cnn_transfer_fgsm_eps0p10",
        "unseen_cnn_transfer_pgd10_eps0p10": "unseen_cnn_transfer_pgd10_eps0p10",
        "adaptive_bpda_pgd10_base_nodae": "adaptive_bpda_pgd10_base_nodae",
        "adaptive_bpda_pgd10_base_full": "adaptive_bpda_pgd10_base_full",
        "adaptive_bpda_pgd10_hardened_full": "adaptive_bpda_pgd10_hardened_full",
    }
    for entry in detector_evals:
        expected = [
            f"{entry['roc_auc']:.4f} / {_pct(entry['tpr'])}",
            f"{entry['ablations']['dae_plus_classifier']['roc_auc']:.4f} / "
            f"{_pct(entry['ablations']['dae_plus_classifier']['tpr'])}",
            f"{entry['ablations']['nodae_sanitizer_only']['roc_auc']:.4f} / "
            f"{_pct(entry['ablations']['nodae_sanitizer_only']['tpr'])}",
        ]
        _assert_line_contains(
            doc,
            (f"`{detector_row_ids[entry['id']]}`",),
            expected,
            source=f"sprint11 detector row {entry['id']}",
        )

    bpda_markers = {
        "bpda_pgd10_base_nodae": "`cpu_candidate_v1` + no-DAE",
        "bpda_pgd10_base_full": "`cpu_candidate_v1` + full (`+DAE`)",
        "bpda_pgd10_hardened_full": "`hardened_v1` + full (`+DAE`)",
    }
    for entry in report["adaptive_bpda"]:
        marker = bpda_markers[entry["id"]]
        bpda_rows = [
            line
            for line in _lines_with(doc, marker, source=f"sprint11 bpda row {entry['id']}")
            if _pct(entry["metrics"]["attacked_accuracy"]) in line
            and _pct(entry["metrics"]["attack_success_rate"]) in line
        ]
        assert bpda_rows, f"sprint11 bpda row {entry['id']} not found"
        line = bpda_rows[0]
        for expected in (
            _pct(entry["non_adaptive_attacked_accuracy"]),
            _pct(entry["metrics"]["attacked_accuracy"]),
            _pct(entry["metrics"]["attack_success_rate"]),
            f"{entry['detector_roc_auc']:.4f} / {_pct(entry['detector_tpr'])}",
        ):
            assert (
                expected in line
            ), f"sprint11 bpda {entry['id']}: missing {expected!r} in {line!r}"

    runtime = report["runtime"]
    total_line = _lines_with(doc, "Total end-to-end pipeline", source="sprint11 runtime")[0]
    assert f"{runtime['total_seconds']:.2f}" in total_line
    for key, label in (
        ("sanitizer_fit_seconds", "Sanitizer fit (12,000 rows"),
        ("detector_fit_seconds", "Standalone detector fit"),
        ("cw_l2_probe_seconds", "Unseen CW-L2 logit-margin probe"),
        ("bpda_seconds", "Adaptive BPDA-PGD-10 (`3` pipelines)"),
    ):
        line = _lines_with(doc, label, source=f"sprint11 runtime {key}")[0]
        assert f"{runtime[key]:.2f}" in line


def test_sprint12_comparison_and_reports_match_committed_json() -> None:
    report = _load_json("defense_sprint12_comparison_v1.json")
    comparison = _doc("comparison_report_v1.md")
    sprint12 = comparison

    for row in report["ablation"]:
        ident = row["id"]
        expected = [
            _pct(row["clean_accuracy"]),
            _pct(row["benign_fpr"]),
            _pct(row["non_adaptive_policy_pgd10_acc"]),
            _pct(row["adaptive_policy_pgd10_acc"]),
            _pct(row["non_adaptive_linf_pgd10_acc"]),
            _pct(row["adaptive_linf_pgd10_acc"]),
            _pct(row["adaptive_fgsm_eps0p1_acc"]),
            _pct(row["adaptive_cw_l2_logit_acc"]),
            _pct(row["adaptive_cnn_transfer_pgd10_acc"]),
            f"{row['pipeline_latency_ms_per_sample']:.3f}",
        ]
        if row["detector_tpr_pgd10"] is not None:
            expected.append(
                f"{_pct(row['detector_tpr_pgd10'])} / {_pct(row['detector_fpr_clean'])}"
            )
        line = _lines_with(
            comparison,
            f"| `{ident}` |",
            f"{row['pipeline_latency_ms_per_sample']:.3f}",
            source=f"sprint12 ablation row {ident}",
        )[0]
        for value in expected:
            assert value in line, f"sprint12 ablation {ident}: missing {value!r} in {line!r}"

        # Confusion-matrix / label-count table in section 5.
        clean_labels = row["clean_label_counts"]
        adv_labels = row["adv_label_counts"]
        clean_counts = (
            f"{clean_labels['Benign']} / {clean_labels['Malware']} / "
            f"{clean_labels['Suspicious']} / {clean_labels['Unavailable']}"
        )
        adv_counts = (
            f"{adv_labels['Benign']} / {adv_labels['Malware']} / "
            f"{adv_labels['Suspicious']} / {adv_labels['Unavailable']}"
        )
        confusion_rows = [
            line
            for line in comparison.splitlines()
            if f"| `{ident}` |" in line and _cm(row["clean_confusion_matrix"]) in line
        ]
        assert confusion_rows, f"sprint12 confusion row {ident} not found"
        for value in (
            _cm(row["clean_confusion_matrix"]),
            _cm(row["adaptive_linf_pgd10_cm"]),
            clean_counts,
            adv_counts,
        ):
            assert value in confusion_rows[0], f"sprint12 confusion row {ident}: missing {value!r}"

        gap_lines = [
            line for line in comparison.splitlines() if f"| `{ident}` |" in line and " pp |" in line
        ]
        if gap_lines:
            gap = row["adaptive_gap_linf_pp"]
            assert f"{gap:+.2f} pp".replace("-", "−") in gap_lines[0]

    detector_markers = {
        "det_full_stacked_nodae_bpda": "BPDA-PGD-10 (no-DAE, hardened)",
        "det_full_stacked_dae_bpda": "BPDA-PGD-10 (+DAE, hardened)",
        "det_hardened_cw_l2_logit": "CW-L2 logit-margin (hardened)",
        "det_policy_pgd10_hardened": "18-feat policy PGD-10 (hardened)",
    }
    for entry in report["detector"]["evaluations"]:
        _assert_line_contains(
            comparison,
            (detector_markers[entry["id"]],),
            [
                f"{entry['roc_auc']:.4f}",
                _pct(entry["tpr"]),
                _pct(entry["fpr"]),
            ],
            source=f"sprint12 detector row {entry['id']}",
        )

    checkpoint = report["checkpoint_m4"]
    assert checkpoint["status"] == "below_target"
    assert _pct(checkpoint["primary_policy_best_acc"]) in comparison
    assert _pct(checkpoint["diagnostic_linf_best_acc"]) in comparison
    for row_id in ("full_stacked_nodae", "full_stacked_dae"):
        row = next(r for r in report["ablation"] if r["id"] == row_id)
        values = [
            _pct(row["benign_fpr"]),
            _pct(row["adaptive_bpda_pgd10_acc"]),
        ]
        if row_id == "full_stacked_nodae":
            values.extend(
                [
                    _pct(row["clean_accuracy"]),
                    _pct(row["adaptive_cw_l2_logit_acc"]),
                ]
            )
        for value in values:
            assert value in sprint12, f"sprint12 report missing {value!r} for {row_id}"


def test_sprint13_latency_report_matches_committed_json() -> None:
    report = _load_json("sprint13_inference_latency.json")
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
    m1_cpu = _load_json("sprint4_m1_attempt.json")
    assert f"{m1_cpu['validation_metrics']['accuracy'] * 100:.4f}%" in progress
    ext = _load_json("sprint4_extended_10epochs.json")
    assert f"{ext['validation_metrics']['accuracy'] * 100:.2f}%" in progress
    transfer = _load_json("transfer_reference.json")
    assert transfer["evidence_stage"] == "candidate_exploratory"
    assert "Transfer recorded" in progress or "Transfer reference" in progress

"""Schema validator for compact Phase 2 defense comparison reports (Sprints 9-12)."""

from __future__ import annotations

import math
from typing import Any

# Kept local so API startup validates defense reports without importing torch/numpy.
EVALUATION_TYPES = frozenset(
    {
        "clean",
        "replayed_phase1",
        "adaptive_policy",
        "held_out_cw_l2",
        "stress_check_unconstrained",
    }
)


def validate_defense_report(report: dict[str, Any]) -> dict[str, Any]:
    """Validate structure, finite numbers, provenance, and metric consistency."""

    def require(condition: bool, message: str = "Invalid defense report") -> None:
        if not condition:
            raise ValueError(message)

    def finite_tree(value: Any) -> None:
        if isinstance(value, float):
            require(math.isfinite(value), "Nonfinite float in defense report")
        elif isinstance(value, dict):
            for v in value.values():
                finite_tree(v)
        elif isinstance(value, list):
            for v in value:
                finite_tree(v)

    def is_hex64(value: Any) -> bool:
        return (
            isinstance(value, str)
            and len(value) == 64
            and all(c in "0123456789abcdef" for c in value)
        )

    def check_classification(cls: dict[str, Any], n: int) -> None:
        require(isinstance(cls, dict), "Missing classification metrics")
        require(cls.get("n_samples") == n, "Classification n_samples mismatch")
        for key in ("accuracy", "precision", "recall", "f1"):
            val = cls.get(key)
            require(isinstance(val, int | float) and not isinstance(val, bool))
            require(0.0 <= float(val) <= 1.0, f"Out-of-range {key}")
        fpr = cls.get("false_positive_rate")
        if fpr is not None:
            require(isinstance(fpr, int | float) and not isinstance(fpr, bool))
            require(0.0 <= float(fpr) <= 1.0, "Out-of-range false_positive_rate")
        matrix = cls.get("confusion_matrix")
        require(isinstance(matrix, list) and len(matrix) == 2, "Expected 2x2 confusion matrix")
        total = 0
        for row in matrix:
            require(isinstance(row, list) and len(row) == 2, "Expected 2x2 confusion matrix row")
            for cell in row:
                require(type(cell) is int and cell >= 0, "Invalid confusion matrix count")
                total += cell
        require(total == n, "Confusion matrix sum mismatch")

    def check_paired(m: dict[str, Any], n: int) -> None:
        require(isinstance(m, dict), "Missing paired metrics")
        require(m.get("samples") == n, "Paired metrics sample count mismatch")
        for key in ("clean_correct", "attacked_correct", "successful_attacks", "asr_denominator"):
            require(type(m.get(key)) is int and 0 <= m[key] <= n, f"Invalid count {key}")
        d = m["clean_correct"]
        require(d == m["asr_denominator"], "ASR denominator must equal clean_correct")
        require(m["successful_attacks"] <= d, "Successes cannot exceed clean_correct")
        require(math.isclose(m["clean_accuracy"], d / n, abs_tol=1e-12))
        require(math.isclose(m["attacked_accuracy"], m["attacked_correct"] / n, abs_tol=1e-12))
        if d:
            require(
                math.isclose(m["attack_success_rate"], m["successful_attacks"] / d, abs_tol=1e-12)
            )
        else:
            require(m["attack_success_rate"] is None)
        norms = m.get("mean_norms")
        require(isinstance(norms, dict), "Missing mean_norms")
        for norm_key in ("L0", "L2", "Linf"):
            val = norms.get(norm_key)
            require(isinstance(val, int | float) and not isinstance(val, bool) and val >= 0)

    require(isinstance(report, dict), "Defense report must be a JSON object")
    finite_tree(report)
    require(report.get("schema_version") == 1, "Unsupported defense report schema_version")
    require(report.get("status") == "completed", "Defense report status must be completed")
    require(type(report.get("sprint")) is int and report["sprint"] >= 9, "Invalid sprint number")
    require(
        isinstance(report.get("defense"), str) and bool(report["defense"].strip()),
        "Missing defense name",
    )
    require(
        isinstance(report.get("protocol_id"), str) and bool(report["protocol_id"].strip()),
        "Missing protocol_id",
    )
    require(
        isinstance(report.get("generated_at"), str) and bool(report["generated_at"].strip()),
        "Missing generated_at",
    )
    require(is_hex64(report.get("report_id")), "Invalid report_id hash")

    stage = report.get("evidence_stage")
    require(stage in {"candidate_exploratory", "frozen_baseline"}, "Invalid evidence_stage")
    baseline_frozen = report.get("baseline_frozen")
    require(type(baseline_frozen) is bool, "baseline_frozen must be boolean")
    if stage == "candidate_exploratory":
        require(baseline_frozen is False, "candidate_exploratory cannot claim baseline_frozen")
        reason = report.get("candidate_reason")
        require(isinstance(reason, str) and bool(reason.strip()), "Missing candidate_reason")

    protocol = report.get("protocol")
    require(isinstance(protocol, dict), "Missing protocol section")
    require(protocol.get("id") == report["protocol_id"], "Protocol ID mismatch")
    require(protocol.get("dataset") == "ember2018", "Unsupported dataset")
    n = protocol.get("cohort_size")
    require(type(n) is int and 2 <= n <= 4096, "Invalid cohort_size")
    require(is_hex64(protocol.get("cohort_indices_sha256")), "Invalid cohort_indices_sha256")
    require(is_hex64(protocol.get("policy_sha256")), "Invalid policy_sha256")
    if "policy_file_sha256" in protocol:
        require(is_hex64(protocol["policy_file_sha256"]), "Invalid policy_file_sha256")
    require(protocol.get("policy_problem_space_validated") is False)
    epsilons = protocol.get("epsilons")
    require(
        isinstance(epsilons, list)
        and len(epsilons) >= 1
        and all(
            isinstance(e, int | float) and not isinstance(e, bool) and e >= 0 for e in epsilons
        ),
        "Invalid epsilons list",
    )
    rules = protocol.get("rules")
    require(isinstance(rules, list) and len(rules) == 5, "Protocol must record all 5 locked rules")

    models = report.get("models")
    require(isinstance(models, dict) and len(models) >= 1, "At least one model entry required")
    for model_key, model_info in models.items():
        require(isinstance(model_key, str) and bool(model_key.strip()))
        require(isinstance(model_info, dict))
        require(
            isinstance(model_info.get("model_version"), str) and bool(model_info["model_version"])
        )
        require(
            isinstance(model_info.get("architecture"), str) and bool(model_info["architecture"])
        )
        check_classification(model_info["clean_metrics"], n)

    evaluations = report.get("evaluations")
    require(
        isinstance(evaluations, list) and len(evaluations) >= 1, "Nonempty evaluations required"
    )
    seen_ids: set[str] = set()
    for row in evaluations:
        require(isinstance(row, dict))
        entry_id = row.get("id")
        require(isinstance(entry_id, str) and bool(entry_id.strip()) and entry_id not in seen_ids)
        seen_ids.add(entry_id)
        require(row.get("model") in models, "Evaluation references unknown model")
        require(row.get("evaluation_type") in EVALUATION_TYPES, "Invalid evaluation_type")
        require(isinstance(row.get("attack"), str) and bool(row["attack"].strip()))
        require(row.get("norm") in {"none", "Linf", "L2"})
        rt = row.get("runtime_seconds", 0.0)
        require(isinstance(rt, int | float) and not isinstance(rt, bool) and rt >= 0)
        if row["evaluation_type"] == "clean":
            check_classification(row["classification"], n)
        else:
            check_paired(row["metrics"], n)
            if "classification" in row:
                check_classification(row["classification"], n)

    stress_checks = report.get("stress_checks", [])
    require(isinstance(stress_checks, list), "stress_checks must be a list")
    for row in stress_checks:
        require(isinstance(row, dict))
        require(row.get("model") in models, "Stress check references unknown model")
        require(row.get("evaluation_type") == "stress_check_unconstrained")
        check_paired(row["metrics"], n)
        if "classification" in row:
            check_classification(row["classification"], n)

    # Optional Sprint 10+ sections (strictly backward-compatible with Sprint 9 reports).
    def check_transfer_matrix(tm: Any, label: str) -> None:
        require(isinstance(tm, dict), f"{label} must be an object")
        sources = tm.get("sources")
        targets = tm.get("targets")
        grid = tm.get("matrix")
        require(
            isinstance(sources, list) and len(sources) >= 2 and isinstance(targets, list),
            f"{label} must define sources and targets",
        )
        require(
            isinstance(grid, list) and len(grid) == len(sources),
            f"{label} matrix row count mismatch",
        )
        for row_idx, row in enumerate(grid):
            require(
                isinstance(row, list) and len(row) == len(targets),
                f"{label} matrix column count mismatch at row {row_idx}",
            )
            for cell in row:
                require(isinstance(cell, dict), f"{label} cell must be an object")
                status = cell.get("status")
                require(
                    status in {"measured", "n/a_non_differentiable"},
                    f"Invalid {label} cell status",
                )
                if status == "measured":
                    acc = cell.get("attacked_accuracy")
                    require(
                        isinstance(acc, int | float) and not isinstance(acc, bool) and 0 <= acc <= 1
                    )
                    asr = cell.get("attack_success_rate")
                    if asr is not None:
                        require(
                            isinstance(asr, int | float)
                            and not isinstance(asr, bool)
                            and 0 <= asr <= 1
                        )
                else:
                    require(cell.get("attacked_accuracy") is None)
                    require(cell.get("attack_success_rate") is None)

    transfer_matrices = report.get("transfer_matrices")
    if transfer_matrices is not None:
        require(isinstance(transfer_matrices, dict), "transfer_matrices must be an object")
        for key, tm in transfer_matrices.items():
            check_transfer_matrix(tm, f"transfer_matrices.{key}")
    elif "transfer_matrix" in report:
        check_transfer_matrix(report["transfer_matrix"], "transfer_matrix")

    distillation = report.get("distillation")
    if distillation is not None:
        require(isinstance(distillation, dict), "distillation must be an object")
        for temp_key in ("train_temperature", "inference_temperature"):
            if temp_key in distillation:
                tval = distillation[temp_key]
                require(
                    isinstance(tval, int | float) and not isinstance(tval, bool) and tval > 0,
                    f"Invalid distillation.{temp_key}",
                )

    # Optional Sprint 11+ sections (sanitizer, standalone detector, BPDA adaptive checks).
    sanitizer = report.get("sanitizer")
    if sanitizer is not None:
        require(isinstance(sanitizer, dict), "sanitizer must be an object")
        require(
            isinstance(sanitizer.get("version"), str) and bool(sanitizer["version"].strip()),
            "Invalid sanitizer.version",
        )
        stages = sanitizer.get("stages")
        require(
            isinstance(stages, list)
            and len(stages) >= 1
            and all(isinstance(s, str) for s in stages),
            "Invalid sanitizer.stages",
        )

    detector = report.get("detector")
    if detector is not None:
        require(isinstance(detector, dict), "detector must be an object")
        require(
            isinstance(detector.get("version"), str) and bool(detector["version"].strip()),
            "Invalid detector.version",
        )
        thresh = detector.get("threshold")
        require(
            isinstance(thresh, int | float)
            and not isinstance(thresh, bool)
            and 0.0 <= float(thresh) <= 1.0,
            "Invalid detector.threshold",
        )
        det_evals = detector.get("evaluations")
        if det_evals is not None:
            require(isinstance(det_evals, list), "detector.evaluations must be a list")
            for row in det_evals:
                require(isinstance(row, dict), "detector evaluation row must be an object")
                for metric_key in ("roc_auc", "tpr", "fpr"):
                    mv = row.get(metric_key)
                    require(
                        isinstance(mv, int | float)
                        and not isinstance(mv, bool)
                        and 0.0 <= float(mv) <= 1.0,
                        f"Invalid detector metric {metric_key}",
                    )

    adaptive_bpda = report.get("adaptive_bpda")
    if adaptive_bpda is not None:
        require(isinstance(adaptive_bpda, list), "adaptive_bpda must be a list")
        for row in adaptive_bpda:
            require(isinstance(row, dict), "adaptive_bpda row must be an object")
            check_paired(row["metrics"], n)
            if "classification" in row:
                check_classification(row["classification"], n)

    # Optional Sprint 12+ sections (integrated pipeline, 7+ config ablation, M4 checkpoint).
    pipeline = report.get("pipeline")
    if pipeline is not None:
        require(isinstance(pipeline, dict), "pipeline must be an object")
        p_stages = pipeline.get("stages")
        require(
            isinstance(p_stages, list)
            and len(p_stages) >= 1
            and all(isinstance(s, str) and bool(s.strip()) for s in p_stages),
            "Invalid pipeline.stages",
        )
        p_labels = pipeline.get("final_labels")
        if p_labels is not None:
            allowed = {"Malware", "Benign", "Suspicious", "Unavailable"}
            require(
                isinstance(p_labels, list)
                and len(p_labels) >= 1
                and all(isinstance(lbl, str) and lbl in allowed for lbl in p_labels),
                "Invalid pipeline.final_labels",
            )
        require(
            isinstance(pipeline.get("advisory"), str) and bool(pipeline["advisory"].strip()),
            "Invalid pipeline.advisory",
        )

    ablation = report.get("ablation")
    if ablation is not None:
        require(isinstance(ablation, list) and len(ablation) >= 1, "Invalid ablation list")
        seen_ablation_ids: set[str] = set()
        for row in ablation:
            require(isinstance(row, dict), "ablation row must be an object")
            aid = row.get("id")
            require(
                isinstance(aid, str) and bool(aid.strip()) and aid not in seen_ablation_ids,
                "Invalid or duplicate ablation id",
            )
            seen_ablation_ids.add(aid)
            require(
                isinstance(row.get("label"), str) and bool(row["label"].strip()),
                "Invalid ablation label",
            )
            for rate_key in (
                "clean_accuracy",
                "benign_fpr",
                "non_adaptive_policy_pgd10_acc",
                "non_adaptive_linf_pgd10_acc",
                "adaptive_policy_pgd10_acc",
                "adaptive_fgsm_eps0p1_acc",
                "adaptive_linf_pgd10_acc",
                "adaptive_cw_l2_logit_acc",
                "adaptive_cnn_transfer_pgd10_acc",
                "adaptive_bpda_pgd10_acc",
                "detector_tpr_pgd10",
                "detector_fpr_clean",
            ):
                val = row.get(rate_key)
                if val is not None:
                    require(
                        isinstance(val, int | float)
                        and not isinstance(val, bool)
                        and 0.0 <= float(val) <= 1.0,
                        f"Out-of-range ablation.{rate_key}",
                    )
            if "deltas" in row:
                require(isinstance(row["deltas"], dict), "Invalid ablation.deltas")

    checkpoint = report.get("checkpoint_m4")
    if checkpoint is not None:
        require(isinstance(checkpoint, dict), "checkpoint_m4 must be an object")
        target = checkpoint.get("target_robust_accuracy")
        require(
            isinstance(target, int | float)
            and not isinstance(target, bool)
            and 0.0 < float(target) <= 1.0,
            "Invalid checkpoint_m4.target_robust_accuracy",
        )
        for flag in ("primary_policy_met", "diagnostic_linf_met"):
            if flag in checkpoint:
                require(type(checkpoint[flag]) is bool, f"Invalid checkpoint_m4.{flag}")
        require(
            isinstance(checkpoint.get("status"), str) and bool(checkpoint["status"].strip()),
            "Invalid checkpoint_m4.status",
        )

    return report

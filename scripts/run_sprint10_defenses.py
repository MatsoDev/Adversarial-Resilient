"""One-command Sprint 10 (Milestone M3) defense evaluation pipeline.

Builds and evaluates:
1. Diverse 3-model ensemble:
   - Member 1: ``hardened_mlp`` (reused read-only from ``models/sprint9/hardened_v1/``)
   - Member 2: ``tabular_cnn`` (1D-CNN, distinct stratified train subset, seed 101)
   - Member 3: ``hist_gbdt`` (HistGradientBoostingClassifier, distinct subset, seed 202)
   with explicit hard majority voting vs soft-mean probability outputs and 3x3
   intra-ensemble transferability matrices (both policy-constrained and diagnostic
   unconstrained ``linf_box``).
2. Defensive distillation (teacher trained at ``T=1.0`` -> student ``TabularMLP``
   trained on soft targets at ``T=20.0``, evaluated at ``T=1.0``) with explicit
   CW-L2 and gradient-masking diagnostics.

Usage:
    .venv/bin/python -m scripts.run_sprint10_defenses

All outputs are labeled ``candidate_exploratory`` (M1 blocked < 93% freeze gate).
Model artifacts remain strictly inside gitignored ``models/sprint10/``.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import torch
from src.attacks.runner import AttackConfig, BinaryLogits, generate, library_version
from src.config import (
    ADVERSARIAL_DIR,
    EMBER_PROCESSED_DIR,
    FIGURES_DIR,
    MODELS_DIR,
    RESULTS_DIR,
    ROOT,
    SEED,
)
from src.data.loader import load_ember
from src.data.preprocessing import write_json_atomic
from src.defenses.adversarial_training import load_hardened_bundle
from src.defenses.distillation import (
    DefensiveDistiller,
    DistillationConfig,
    measure_gradient_stats,
    run_logit_cw_l2_probe,
)
from src.defenses.ensemble import (
    CNNTrainingConfig,
    DiverseEnsemble,
    GBDTTrainingConfig,
    compute_transferability_matrix,
    evaluate_member_on_arrays,
    save_cnn_bundle,
    save_gbdt_bundle,
    sklearn_member,
    torch_member,
    train_hist_gbdt,
    train_tabular_cnn,
)
from src.defenses.protocol import (
    LOCKED_EPSILONS,
    LOCKED_POLICY_RELPATH,
    assert_no_cohort_leakage,
    build_defense_report,
    evaluate_classifier_on_arrays,
    load_locked_cohort,
    load_reviewed_policy,
    run_linf_stress_check,
    verify_ember_splits_manifest,
)
from src.evaluation.defense_results import validate_defense_report
from src.models.frozen import FrozenBaseline, transform
from src.models.sampling import index_hash, sample_indices, validation_partitions
from src.utils.seed import set_seed

logger = logging.getLogger(__name__)
STRESS_EPSILONS: tuple[float, ...] = (0.05, 0.1)


def _format_eps(value: float) -> str:
    return f"{value:g}".replace(".", "p")


def _generate_m3_figure(report: dict[str, Any], out_path: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bg = "#FAF8F4"
    fg = "#1E1B18"
    muted = "#6E655D"
    grid = "#E5DED3"
    col_clean = "#2C5E6B"
    col_fpr = "#B8502E"
    col_pgd = "#7D4E7A"

    models = report["models"]
    ordered_keys = [
        k
        for k in (
            "cpu_candidate_v1",
            "hardened_v1",
            "tabular_cnn",
            "hist_gbdt",
            "ensemble_3_hard",
            "ensemble_3_soft",
            "distilled_teacher",
            "distilled_student",
        )
        if k in models
    ]
    short_labels = {
        "cpu_candidate_v1": "Baseline\nMLP",
        "hardened_v1": "Hardened\nMLP (S9)",
        "tabular_cnn": "Tabular\nCNN",
        "hist_gbdt": "Hist\nGBDT",
        "ensemble_3_hard": "Ensemble\nHard Vote",
        "ensemble_3_soft": "Ensemble\nSoft Mean",
        "distilled_teacher": "Distill\nTeacher",
        "distilled_student": "Distill\nStudent",
    }

    stress_map: dict[str, float] = {}
    for s in report.get("stress_checks", []):
        if s["attack"] == "PGD" and abs(s["parameters"]["epsilon"] - 0.1) < 1e-9:
            stress_map[s["model"]] = s["metrics"]["attacked_accuracy"] * 100.0

    clean_vals = [models[k]["clean_metrics"]["accuracy"] * 100.0 for k in ordered_keys]
    fpr_vals = [
        (models[k]["clean_metrics"]["false_positive_rate"] or 0.0) * 100.0 for k in ordered_keys
    ]
    pgd_vals = [stress_map.get(k, np.nan) for k in ordered_keys]

    fig = plt.figure(figsize=(14.6, 5.5), dpi=160)
    fig.patch.set_facecolor(bg)
    gs = fig.add_gridspec(1, 3, width_ratios=[1.55, 1.0, 0.95], wspace=0.38)

    # Panel A: Clean vs FPR vs diagnostic unconstrained PGD-10 (eps=0.10)
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.set_facecolor(bg)
    x = np.arange(len(ordered_keys))
    w = 0.26
    b1 = ax1.bar(x - w, clean_vals, w, color=col_clean, alpha=0.92, label="Clean acc")
    b2 = ax1.bar(x, fpr_vals, w, color=col_fpr, alpha=0.88, label="Benign FPR")
    pgd_plot_vals = [0.0 if np.isnan(v) else v for v in pgd_vals]
    b3 = ax1.bar(x + w, pgd_plot_vals, w, color=col_pgd, alpha=0.88, label="PGD-10 ε=0.10 (uncon.)")
    for idx, bar in enumerate(b3):
        if np.isnan(pgd_vals[idx]):
            bar.set_hatch("//")
            bar.set_alpha(0.25)
            bar.set_height(0.0)
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                3.0,
                "n/a",
                ha="center",
                va="bottom",
                fontsize=6.2,
                color=muted,
                rotation=90,
            )
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                h + 1.2,
                f"{h:.0f}",
                ha="center",
                va="bottom",
                fontsize=5.8,
                color=fg,
            )
    ax1.axhline(
        93.0, color=col_fpr, linestyle=":", linewidth=1.0, alpha=0.75, label="M1 gate (93%)"
    )
    ax1.set_xticks(x)
    ax1.set_xticklabels([short_labels.get(k, k) for k in ordered_keys], fontsize=7.2, color=fg)
    ax1.set_ylim(0, 112)
    ax1.set_ylabel("Percentage (%)", fontsize=9.0, color=fg)
    ax1.set_title(
        "A. M3 Model Families (n=256 locked cohort)\n(PGD-10 bars are diagnostic unconstrained L∞)",
        fontsize=9.6,
        fontweight="bold",
        color=fg,
        pad=9,
    )
    ax1.grid(True, axis="y", color=grid, linewidth=0.7)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.spines["left"].set_color(muted)
    ax1.spines["bottom"].set_color(muted)
    ax1.legend(
        frameon=True, facecolor="#FFFFFF", edgecolor=grid, fontsize=6.9, loc="upper right", ncol=2
    )

    # Panel B: 3x3 intra-ensemble transferability heatmap (diagnostic unconstrained PGD-10)
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.set_facecolor(bg)
    tm = report["transfer_matrices"]["unconstrained_pgd_eps0p1"]
    srcs = tm["sources"]
    tgts = tm["targets"]
    arr = np.full((len(srcs), len(tgts)), np.nan, dtype=np.float64)
    for r_idx, row in enumerate(tm["matrix"]):
        for c_idx, cell in enumerate(row):
            if cell["status"] == "measured" and cell["attack_success_rate"] is not None:
                arr[r_idx, c_idx] = cell["attack_success_rate"] * 100.0
    cmap = plt.get_cmap("YlOrRd").copy()
    cmap.set_bad(color="#E6E1D9")
    im = ax2.imshow(np.ma.masked_invalid(arr), cmap=cmap, vmin=0, vmax=100, aspect="auto")
    for r_idx in range(len(srcs)):
        for c_idx in range(len(tgts)):
            cell = tm["matrix"][r_idx][c_idx]
            if cell["status"] != "measured":
                txt = "n/a\n(trees)"
                tcol = muted
            else:
                val = arr[r_idx, c_idx]
                tag = "WB" if cell["is_white_box"] else "TR"
                txt = f"{val:.1f}%\n({tag})"
                tcol = "#FFFFFF" if val >= 60 else fg
            ax2.text(
                c_idx,
                r_idx,
                txt,
                ha="center",
                va="center",
                fontsize=7.6,
                fontweight="bold"
                if cell["status"] == "measured" and cell["is_white_box"]
                else "normal",
                color=tcol,
            )
    ax2.set_xticks(range(len(tgts)))
    ax2.set_xticklabels(tgts, fontsize=7.6, color=fg, rotation=15, ha="right")
    ax2.set_yticks(range(len(srcs)))
    ax2.set_yticklabels(srcs, fontsize=7.6, color=fg)
    ax2.set_xlabel("Target model", fontsize=8.5, color=fg)
    ax2.set_ylabel("Attack source", fontsize=8.5, color=fg)
    ax2.set_title(
        "B. 3×3 Intra-Ensemble Transfer\n(ASR %, diagnostic PGD-10 ε=0.10)",
        fontsize=9.6,
        fontweight="bold",
        color=fg,
        pad=9,
    )
    cbar = fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=7.0, colors=fg)
    cbar.set_label("Conditional ASR (%)", fontsize=7.5, color=fg)

    # Panel C: Distillation diagnostic (T=1 PGD-10 vs logit-space CW-L2 probe)
    ax3 = fig.add_subplot(gs[0, 2])
    ax3.set_facecolor(bg)
    dist = report["distillation"]
    probes = dist["logit_cw_l2_probes"]
    d_keys = [
        k for k in ("cpu_candidate_v1", "distilled_teacher", "distilled_student") if k in probes
    ]
    d_labels = ["Baseline\nMLP", "Distill\nTeacher", "Distill\nStudent"]
    d_pgd_asr = []
    d_cw_asr = []
    for k in d_keys:
        matching = [
            s
            for s in report.get("stress_checks", [])
            if s["model"] == k
            and s["attack"] == "PGD"
            and abs(s["parameters"]["epsilon"] - 0.1) < 1e-9
        ]
        d_pgd_asr.append(
            (matching[0]["metrics"]["attack_success_rate"] or 0.0) * 100.0 if matching else 0.0
        )
        d_cw_asr.append((probes[k]["metrics"]["attack_success_rate"] or 0.0) * 100.0)
    xd = np.arange(len(d_keys))
    wd = 0.34
    bd1 = ax3.bar(
        xd - wd / 2, d_pgd_asr, wd, color=col_clean, alpha=0.90, label="T=1 PGD-10 ε=0.10"
    )
    bd2 = ax3.bar(xd + wd / 2, d_cw_asr, wd, color=col_fpr, alpha=0.90, label="Logit CW-L2 probe")
    for bars in (bd1, bd2):
        for bar in bars:
            h = bar.get_height()
            ax3.text(
                bar.get_x() + bar.get_width() / 2,
                h + 1.5,
                f"{h:.1f}%",
                ha="center",
                va="bottom",
                fontsize=6.8,
                color=fg,
            )
    ax3.set_xticks(xd)
    ax3.set_xticklabels(d_labels[: len(d_keys)], fontsize=8.0, color=fg)
    ax3.set_ylim(0, 114)
    ax3.set_ylabel("Conditional ASR (%)", fontsize=9.0, color=fg)
    ax3.set_title(
        f"C. Distillation Check (T={dist['train_temperature']:g}→1)\n(Sign PGD-10 vs logit CW-L2 probe)",
        fontsize=9.6,
        fontweight="bold",
        color=fg,
        pad=9,
    )
    ax3.grid(True, axis="y", color=grid, linewidth=0.7)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    ax3.spines["left"].set_color(muted)
    ax3.spines["bottom"].set_color(muted)
    ax3.legend(frameon=True, facecolor="#FFFFFF", edgecolor=grid, fontsize=7.0, loc="upper left")

    n_samples = report["protocol"]["cohort_size"]
    fig.suptitle(
        f"Sprint 10 / M3 · Diverse 3-Model Ensemble & Defensive Distillation — EMBER2018 val (n={n_samples})\n"
        "candidate/exploratory (M1 blocked < 93% freeze gate) · official test split unopened",
        fontsize=11.0,
        fontweight="bold",
        color=fg,
        y=0.99,
    )
    fig.text(
        0.01,
        0.01,
        f"cohort_sha={report['protocol']['cohort_indices_sha256'][:12]}… · "
        f"policy_sha={report['protocol']['policy_sha256'][:12]}… · "
        f"runtime={report['runtime']['total_seconds']:.1f}s CPU · "
        "non-differentiable hist_gbdt evaluated as transfer target only",
        fontsize=7.4,
        color=muted,
    )
    fig.subplots_adjust(left=0.05, right=0.97, top=0.80, bottom=0.16)
    fig.savefig(out_path, dpi=160, facecolor=bg)
    plt.close(fig)
    return out_path


def run_pipeline(args: argparse.Namespace) -> dict[str, Any]:
    total_start = time.perf_counter()
    set_seed(args.seed)

    data_dir = Path(args.data_dir)
    baseline_dir = Path(args.baseline_dir)
    hardened_dir = Path(args.hardened_dir)
    adv_dataset_dir = Path(args.adv_dataset_dir)
    policy_path = Path(args.policy_path)
    out_models = Path(args.models_out)
    report_out = Path(args.report_out)
    figure_out = Path(args.figure_out)

    logger.info(
        "Loading baseline (%s) and Sprint 9 hardened (%s) bundles read-only",
        baseline_dir,
        hardened_dir,
    )
    baseline = FrozenBaseline(baseline_dir, require_frozen=False)
    base_temp = float(baseline.record["temperature"])
    hardened_model, hard_mean, hard_scale, hardened_rec = load_hardened_bundle(hardened_dir)
    if not (
        np.array_equal(baseline.mean, hard_mean) and np.array_equal(baseline.scale, hard_scale)
    ):
        raise ValueError("Scaler mismatch between baseline and hardened_v1 bundles")

    policy, _, policy_hashes = load_reviewed_policy(policy_path, baseline.record["feature_count"])
    cohort = load_locked_cohort(adv_dataset_dir, require_replayed=True)
    if cohort.manifest["source_data"]["manifest_sha256"] != baseline.record["manifest_sha256"]:
        raise ValueError("Manifest mismatch between baseline and locked cohort")

    logger.info("Loading EMBER train/val arrays (memory-mapped)")
    verify_ember_splits_manifest(
        data_dir, ("train", "val"), expected_manifest_sha256=baseline.record["manifest_sha256"]
    )
    train_ds = load_ember("train", root=data_dir, mmap_mode="r")
    val_ds = load_ember("val", root=data_dir, mmap_mode="r")
    _, _, operating_pool = validation_partitions(val_ds.y, baseline.record["seed"])
    remaining_val = np.setdiff1d(operating_pool, cohort.split_indices)
    monitor_local = sample_indices(
        val_ds.y[remaining_val], min(1024, len(remaining_val)), args.seed
    )
    monitor_indices = remaining_val[monitor_local]
    assert_no_cohort_leakage(
        monitor_indices,
        cohort.split_indices,
        train_split="val",
        locked_split="val",
        label="epoch_monitor",
    )
    X_monitor = transform(
        np.asarray(val_ds.X[monitor_indices], dtype=np.float32), baseline.mean, baseline.scale
    )
    y_monitor = np.asarray(val_ds.y[monitor_indices], dtype=np.int64)

    # Distinct stratified subsets from train split for each new component.
    cnn_indices = sample_indices(train_ds.y, args.train_rows, args.cnn_seed)
    gbdt_indices = sample_indices(train_ds.y, args.train_rows, args.gbdt_seed)
    distill_indices = sample_indices(train_ds.y, args.distill_rows, args.seed)
    for label, idx in (
        ("tabular_cnn", cnn_indices),
        ("hist_gbdt", gbdt_indices),
        ("distillation", distill_indices),
    ):
        assert_no_cohort_leakage(
            idx, cohort.split_indices, train_split="train", locked_split="val", label=label
        )

    # 1. Train Member 2: TabularCNN
    logger.info(
        "Training TabularCNN (%d rows, %d epochs, seed=%d)",
        len(cnn_indices),
        args.cnn_epochs,
        args.cnn_seed,
    )
    X_cnn = transform(
        np.asarray(train_ds.X[cnn_indices], dtype=np.float32), baseline.mean, baseline.scale
    )
    y_cnn = np.asarray(train_ds.y[cnn_indices], dtype=np.int64)
    cnn_cfg = CNNTrainingConfig(
        epochs=args.cnn_epochs, batch_size=256, learning_rate=1e-3, dropout=0.2, seed=args.cnn_seed
    )
    cnn_model, cnn_summary = train_tabular_cnn(
        X_cnn, y_cnn, cnn_cfg, X_val=X_monitor, y_val=y_monitor
    )
    cnn_dir = out_models / "tabular_cnn"
    cnn_rec = save_cnn_bundle(
        cnn_model,
        cnn_dir,
        baseline_bundle_dir=baseline_dir,
        manifest_sha256=baseline.record["manifest_sha256"],
        input_dim=baseline.record["feature_count"],
        training_summary=cnn_summary,
        extra_metadata={"train_indices_sha256": index_hash(cnn_indices)},
    )
    logger.info("TabularCNN trained in %.2fs", cnn_summary["training_seconds"])
    del X_cnn, y_cnn

    # 2. Train Member 3: HistGradientBoostingClassifier (non-differentiable trees)
    logger.info(
        "Training HistGradientBoostingClassifier (%d rows, max_iter=%d, seed=%d)",
        len(gbdt_indices),
        args.gbdt_max_iter,
        args.gbdt_seed,
    )
    X_gbdt = transform(
        np.asarray(train_ds.X[gbdt_indices], dtype=np.float32), baseline.mean, baseline.scale
    )
    y_gbdt = np.asarray(train_ds.y[gbdt_indices], dtype=np.int64)
    gbdt_cfg = GBDTTrainingConfig(
        max_iter=args.gbdt_max_iter, learning_rate=0.08, max_leaf_nodes=31, seed=args.gbdt_seed
    )
    gbdt_clf, gbdt_summary = train_hist_gbdt(X_gbdt, y_gbdt, gbdt_cfg)
    gbdt_dir = out_models / "hist_gbdt"
    gbdt_rec = save_gbdt_bundle(
        gbdt_clf,
        gbdt_dir,
        baseline_bundle_dir=baseline_dir,
        manifest_sha256=baseline.record["manifest_sha256"],
        input_dim=baseline.record["feature_count"],
        training_summary=gbdt_summary,
        extra_metadata={"train_indices_sha256": index_hash(gbdt_indices)},
    )
    logger.info(
        "HistGBDT trained in %.2fs (%d trees)",
        gbdt_summary["training_seconds"],
        gbdt_summary["n_iter"],
    )
    del X_gbdt, y_gbdt

    # 3. Build 3-member diverse ensemble (reusing Sprint 9 hardened_v1 read-only).
    members = [
        torch_member("hardened_mlp", "mlp_madry_at", hardened_model, temperature=1.0),
        torch_member("tabular_cnn", "cnn_1d", cnn_model, temperature=1.0),
        sklearn_member("hist_gbdt", "hist_gbdt", gbdt_clf),
    ]
    ensemble = DiverseEnsemble(members)
    ensemble_dir = out_models / "ensemble_3"
    ensemble_dir.mkdir(parents=True, exist_ok=True)
    ensemble_manifest = {
        "schema_version": 1,
        "model_version": "ensemble_3_v1",
        "evidence_stage": "candidate_exploratory",
        "baseline_frozen": False,
        "members": [
            {
                "name": "hardened_mlp",
                "architecture": "mlp_madry_at",
                "differentiable": True,
                "source_bundle": "models/sprint9/hardened_v1",
                "weights_sha256": hardened_rec["artifacts"]["weights"]["sha256"],
            },
            {
                "name": "tabular_cnn",
                "architecture": "cnn_1d",
                "differentiable": True,
                "source_bundle": "models/sprint10/tabular_cnn",
                "weights_sha256": cnn_rec["artifacts"]["weights"]["sha256"],
            },
            {
                "name": "hist_gbdt",
                "architecture": "hist_gbdt",
                "differentiable": False,
                "source_bundle": "models/sprint10/hist_gbdt",
                "model_sha256": gbdt_rec["artifacts"]["model"]["sha256"],
            },
        ],
        "hard_vote_rule": "majority_2_of_3 (vote_fraction is discrete, not a calibrated probability)",
        "soft_average_rule": "unweighted_mean_member_probabilities",
        "train_indices_sha256": {
            "hardened_mlp": hardened_rec.get("train_indices_sha256"),
            "tabular_cnn": index_hash(cnn_indices),
            "hist_gbdt": index_hash(gbdt_indices),
        },
        "cohort_indices_sha256": cohort.cohort_indices_sha256,
    }
    write_json_atomic(ensemble_dir / "ensemble.json", ensemble_manifest)

    # 4. Train Papernot defensive distillation teacher -> student (T=20 -> T=1)
    logger.info(
        "Training DefensiveDistiller (%d rows, T=%.1f, teacher_epochs=%d, student_epochs=%d, seed=%d)",
        len(distill_indices),
        args.distill_temperature,
        args.distill_epochs,
        args.distill_epochs,
        args.seed,
    )
    X_dist = transform(
        np.asarray(train_ds.X[distill_indices], dtype=np.float32), baseline.mean, baseline.scale
    )
    y_dist = np.asarray(train_ds.y[distill_indices], dtype=np.int64)
    dist_cfg = DistillationConfig(
        temperature=args.distill_temperature,
        teacher_epochs=args.distill_epochs,
        student_epochs=args.distill_epochs,
        batch_size=256,
        learning_rate=5e-4,
        weight_decay=1e-2,
        dropout=0.2,
        hidden=tuple(baseline.record["selected_config"]["hidden"]),
        grad_clip=baseline.record["selected_config"]["grad_clip"],
        seed=args.seed,
    )
    distiller = DefensiveDistiller(baseline.record["feature_count"], dist_cfg)
    dist_summary = distiller.fit(X_dist, y_dist, X_val=X_monitor, y_val=y_monitor)
    teacher_dir = out_models / "distilled_teacher"
    student_dir = out_models / "distilled_student"
    teacher_rec, student_rec = distiller.save_bundles(
        teacher_dir,
        student_dir,
        baseline_bundle_dir=baseline_dir,
        manifest_sha256=baseline.record["manifest_sha256"],
        extra_metadata={
            "train_indices_sha256": index_hash(distill_indices),
            "locked_val_cohort_indices_sha256": cohort.cohort_indices_sha256,
            "phase1_val_npz_used_in_training": False,
        },
    )
    logger.info(
        "Distillation trained in %.2fs (teacher=%.2fs, student=%.2fs)",
        dist_summary["total_seconds"],
        dist_summary["teacher_seconds"],
        dist_summary["student_seconds"],
    )
    del X_dist, y_dist

    # 5. Full operating-validation clean metrics (n=22,500) for honest baseline comparison
    logger.info("Computing full operating-validation clean metrics (n=%d)", len(operating_pool))
    X_op = transform(
        np.asarray(val_ds.X[operating_pool], dtype=np.float32), baseline.mean, baseline.scale
    )
    y_op = np.asarray(val_ds.y[operating_pool], dtype=np.int64)
    op_val_acc: dict[str, dict[str, Any]] = {
        "cpu_candidate_v1": {
            "accuracy": baseline.record["validation_metrics"]["accuracy"],
            "n_samples": baseline.record["validation_metrics"]["n_samples"],
        },
        "hardened_v1": {
            "accuracy": hardened_rec["operating_validation_metrics"]["accuracy"],
            "n_samples": hardened_rec["operating_validation_metrics"]["n_samples"],
        },
        "tabular_cnn": {
            "accuracy": evaluate_classifier_on_arrays(cnn_model, X_op, y_op)["classification"][
                "accuracy"
            ],
            "n_samples": len(y_op),
        },
        "hist_gbdt": {
            "accuracy": evaluate_member_on_arrays(members[2], X_op, y_op)["classification"][
                "accuracy"
            ],
            "n_samples": len(y_op),
        },
        "ensemble_3_hard": {
            "accuracy": ensemble.evaluate(X_op, y_op, mode="hard")["classification"]["accuracy"],
            "n_samples": len(y_op),
        },
        "ensemble_3_soft": {
            "accuracy": ensemble.evaluate(X_op, y_op, mode="soft")["classification"]["accuracy"],
            "n_samples": len(y_op),
        },
        "distilled_teacher": {
            "accuracy": evaluate_classifier_on_arrays(distiller.teacher, X_op, y_op)[
                "classification"
            ]["accuracy"],
            "n_samples": len(y_op),
        },
        "distilled_student": {
            "accuracy": evaluate_classifier_on_arrays(distiller.student, X_op, y_op)[
                "classification"
            ]["accuracy"],
            "n_samples": len(y_op),
        },
    }
    del X_op, y_op

    # 6. Clean metrics on locked 256-row operating-validation cohort
    clean_evals: dict[str, dict[str, Any]] = {
        "cpu_candidate_v1": evaluate_classifier_on_arrays(
            baseline.model, cohort.X_clean, cohort.y, temperature=base_temp
        ),
        "hardened_v1": evaluate_classifier_on_arrays(
            hardened_model, cohort.X_clean, cohort.y, temperature=1.0
        ),
        "tabular_cnn": evaluate_classifier_on_arrays(
            cnn_model, cohort.X_clean, cohort.y, temperature=1.0
        ),
        "hist_gbdt": evaluate_member_on_arrays(members[2], cohort.X_clean, cohort.y),
        "ensemble_3_hard": ensemble.evaluate(cohort.X_clean, cohort.y, mode="hard"),
        "ensemble_3_soft": ensemble.evaluate(cohort.X_clean, cohort.y, mode="soft"),
        "distilled_teacher": evaluate_classifier_on_arrays(
            distiller.teacher, cohort.X_clean, cohort.y, temperature=1.0
        ),
        "distilled_student": evaluate_classifier_on_arrays(
            distiller.student, cohort.X_clean, cohort.y, temperature=1.0
        ),
    }

    evaluations: list[dict[str, Any]] = []
    for model_key, ev in clean_evals.items():
        evaluations.append(
            {
                "id": f"{model_key}_clean",
                "model": model_key,
                "attack": "clean",
                "evaluation_type": "clean",
                "norm": "none",
                "parameters": {},
                "classification": ev["classification"],
                "runtime_seconds": 0.0,
            }
        )

    # 7. Primary locked protocol: replayed Phase 1 attacks across all 8 models
    logger.info("Evaluating replayed Phase 1 attacks across all 8 models")
    for cfg in cohort.manifest["configurations"]:
        slug = cfg["id"]
        X_adv = cohort.replayed_arrays[slug]
        for model_key, fn in (
            (
                "cpu_candidate_v1",
                lambda Xa: evaluate_classifier_on_arrays(
                    baseline.model, cohort.X_clean, cohort.y, Xa, temperature=base_temp
                ),
            ),
            (
                "hardened_v1",
                lambda Xa: evaluate_classifier_on_arrays(
                    hardened_model, cohort.X_clean, cohort.y, Xa, temperature=1.0
                ),
            ),
            (
                "tabular_cnn",
                lambda Xa: evaluate_classifier_on_arrays(
                    cnn_model, cohort.X_clean, cohort.y, Xa, temperature=1.0
                ),
            ),
            (
                "hist_gbdt",
                lambda Xa: evaluate_member_on_arrays(members[2], cohort.X_clean, cohort.y, Xa),
            ),
            (
                "ensemble_3_hard",
                lambda Xa: ensemble.evaluate(cohort.X_clean, cohort.y, Xa, mode="hard"),
            ),
            (
                "ensemble_3_soft",
                lambda Xa: ensemble.evaluate(cohort.X_clean, cohort.y, Xa, mode="soft"),
            ),
            (
                "distilled_teacher",
                lambda Xa: evaluate_classifier_on_arrays(
                    distiller.teacher, cohort.X_clean, cohort.y, Xa, temperature=1.0
                ),
            ),
            (
                "distilled_student",
                lambda Xa: evaluate_classifier_on_arrays(
                    distiller.student, cohort.X_clean, cohort.y, Xa, temperature=1.0
                ),
            ),
        ):
            t0 = time.perf_counter()
            ev = fn(X_adv)
            evaluations.append(
                {
                    "id": f"{model_key}_replayed_{slug}",
                    "model": model_key,
                    "attack": cfg["attack"],
                    "evaluation_type": "replayed_phase1",
                    "source_artifact": slug,
                    "norm": cfg["norm"],
                    "parameters": cfg["parameters"],
                    "projection": cfg.get("projection", "each_step"),
                    "metrics": ev["paired"],
                    "classification": ev["classification"],
                    "outcomes": ev["outcomes"],
                    "runtime_seconds": float(time.perf_counter() - t0),
                }
            )

    # 8. Adaptive fresh ART attacks (policy-constrained) on new differentiable models
    art_ver = library_version("ART")
    adaptive_targets = (
        ("tabular_cnn", cnn_model, 1.0),
        ("distilled_teacher", distiller.teacher, 1.0),
        ("distilled_student", distiller.student, 1.0),
    )
    adaptive_configs: list[tuple[str, AttackConfig]] = (
        [
            ("adaptive_policy", AttackConfig(attack="FGSM", epsilon=float(eps)))
            for eps in LOCKED_EPSILONS
        ]
        + [
            (
                "adaptive_policy",
                AttackConfig(attack="PGD", epsilon=float(eps), step_size=0.01, iterations=10),
            )
            for eps in LOCKED_EPSILONS
        ]
        + [
            (
                "held_out_cw_l2",
                AttackConfig(
                    attack="CW-L2",
                    iterations=args.cw_iterations,
                    binary_search_steps=args.cw_binary_search_steps,
                    learning_rate=0.01,
                    initial_const=0.01,
                ),
            )
        ]
    )

    for model_key, mod, temp in adaptive_targets:
        wrapped = BinaryLogits(mod, temperature=temp).eval()
        for eval_type, acfg in adaptive_configs:
            logger.info("Adaptive ART %s (%s) on %s", acfg.attack, acfg.parameters(), model_key)
            t0 = time.perf_counter()
            X_adv = generate(
                wrapped,
                cohort.X_raw,
                cohort.y,
                baseline.mean,
                baseline.scale,
                policy,
                acfg,
                library="ART",
                seed=args.seed,
            )
            elapsed = float(time.perf_counter() - t0)
            ev = evaluate_classifier_on_arrays(
                mod, cohort.X_clean, cohort.y, X_adv, temperature=temp
            )
            slug = (
                f"cw_l2_i{acfg.iterations}_bs{acfg.binary_search_steps}"
                if acfg.attack == "CW-L2"
                else f"{acfg.attack.lower()}_eps{_format_eps(float(acfg.epsilon))}"
                + (f"_i{acfg.iterations}" if acfg.attack == "PGD" else "")
            )
            evaluations.append(
                {
                    "id": f"{model_key}_adaptive_{slug}",
                    "model": model_key,
                    "attack": acfg.attack,
                    "evaluation_type": eval_type,
                    "library": "ART",
                    "library_version": art_ver,
                    "norm": acfg.norm,
                    "parameters": acfg.parameters(),
                    "projection": "after_generation" if acfg.attack == "CW-L2" else "each_step",
                    "metrics": ev["paired"],
                    "classification": ev["classification"],
                    "outcomes": ev["outcomes"],
                    "runtime_seconds": elapsed,
                }
            )

    # 9. Diagnostic unconstrained linf_box stress checks (eps = 0.05, 0.10) — strictly separated!
    logger.info("Running diagnostic unconstrained linf_box stress checks (eps=%s)", STRESS_EPSILONS)
    stress_checks: list[dict[str, Any]] = []
    for model_key, mod, temp in (
        ("cpu_candidate_v1", baseline.model, base_temp),
        ("hardened_v1", hardened_model, 1.0),
        ("tabular_cnn", cnn_model, 1.0),
        ("distilled_teacher", distiller.teacher, 1.0),
        ("distilled_student", distiller.student, 1.0),
    ):
        stress_checks.extend(
            run_linf_stress_check(
                mod,
                cohort.X_clean,
                cohort.y,
                model_name=model_key,
                epsilons=STRESS_EPSILONS,
                pgd_steps=10,
                step_size=0.01,
                temperature=temp,
            )
        )

    # 10. 3x3 intra-ensemble transferability matrices (policy + diagnostic unconstrained)
    logger.info("Computing 3x3 intra-ensemble transferability matrices")
    transfer_matrices = {
        "policy_pgd_eps0p1": compute_transferability_matrix(
            members,
            cohort.X_clean,
            cohort.y,
            attack="PGD",
            epsilon=0.1,
            pgd_steps=10,
            step_size=0.01,
            scope="policy_scalar",
            policy=policy,
            X_raw=cohort.X_raw,
            mean=baseline.mean,
            scale=baseline.scale,
            seed=args.seed,
        ),
        "unconstrained_pgd_eps0p1": compute_transferability_matrix(
            members,
            cohort.X_clean,
            cohort.y,
            attack="PGD",
            epsilon=0.1,
            pgd_steps=10,
            step_size=0.01,
            scope="unconstrained_linf_box",
            seed=args.seed,
        ),
        "unconstrained_fgsm_eps0p1": compute_transferability_matrix(
            members,
            cohort.X_clean,
            cohort.y,
            attack="FGSM",
            epsilon=0.1,
            scope="unconstrained_linf_box",
            seed=args.seed,
        ),
    }

    # 11. Distillation gradient-masking diagnostics (T=1 vs T=20 + logit-space CW-L2 probe)
    logger.info("Running defensive distillation gradient-masking diagnostics")
    gradient_stats = {
        "cpu_candidate_v1_T1": measure_gradient_stats(
            baseline.model, cohort.X_clean, cohort.y, temperature=base_temp
        ),
        "distilled_teacher_T1": measure_gradient_stats(
            distiller.teacher, cohort.X_clean, cohort.y, temperature=1.0
        ),
        "distilled_student_T1": measure_gradient_stats(
            distiller.student, cohort.X_clean, cohort.y, temperature=1.0
        ),
        "distilled_student_T20": measure_gradient_stats(
            distiller.student, cohort.X_clean, cohort.y, temperature=args.distill_temperature
        ),
    }
    logit_cw_l2_probes = {
        "cpu_candidate_v1": run_logit_cw_l2_probe(
            baseline.model,
            cohort.X_clean,
            cohort.y,
            steps=40,
            lr=0.02,
            c=1.0,
            max_linf=0.1,
            temperature=base_temp,
        ),
        "distilled_teacher": run_logit_cw_l2_probe(
            distiller.teacher,
            cohort.X_clean,
            cohort.y,
            steps=40,
            lr=0.02,
            c=1.0,
            max_linf=0.1,
            temperature=1.0,
        ),
        "distilled_student": run_logit_cw_l2_probe(
            distiller.student,
            cohort.X_clean,
            cohort.y,
            steps=40,
            lr=0.02,
            c=1.0,
            max_linf=0.1,
            temperature=1.0,
        ),
    }
    student_t20_pgd = run_linf_stress_check(
        distiller.student,
        cohort.X_clean,
        cohort.y,
        model_name="distilled_student",
        epsilons=(0.1,),
        pgd_steps=10,
        step_size=0.01,
        temperature=args.distill_temperature,
    )

    # Record ensemble disagreement stats on clean cohort (member votes vs probability mean)
    hv_clean = ensemble.hard_vote(cohort.X_clean, threshold=0.5)
    vote_counts = hv_clean["vote_counts"]
    ensemble_agreement = {
        "unanimous_0": int(np.sum(vote_counts == 0)),
        "split_1_of_3": int(np.sum(vote_counts == 1)),
        "split_2_of_3": int(np.sum(vote_counts == 2)),
        "unanimous_3": int(np.sum(vote_counts == 3)),
        "disagreement_rate": float(np.mean((vote_counts == 1) | (vote_counts == 2))),
        "hard_vote_score_semantics": hv_clean["score_semantics"],
        "soft_average_score_semantics": "uncalibrated_member_probability_mean",
    }

    models_summary: dict[str, dict[str, Any]] = {
        "cpu_candidate_v1": {
            "model_version": baseline.record["model_version"],
            "role": "baseline_candidate",
            "architecture": "mlp",
            "differentiable": True,
            "temperature": base_temp,
            "operating_val_accuracy_full": op_val_acc["cpu_candidate_v1"]["accuracy"],
            "operating_val_rows_full": op_val_acc["cpu_candidate_v1"]["n_samples"],
            "clean_metrics": clean_evals["cpu_candidate_v1"]["classification"],
        },
        "hardened_v1": {
            "model_version": hardened_rec["model_version"],
            "role": "adversarial_training_member_1",
            "architecture": "mlp_madry_at",
            "differentiable": True,
            "temperature": 1.0,
            "operating_val_accuracy_full": op_val_acc["hardened_v1"]["accuracy"],
            "operating_val_rows_full": op_val_acc["hardened_v1"]["n_samples"],
            "clean_metrics": clean_evals["hardened_v1"]["classification"],
        },
        "tabular_cnn": {
            "model_version": cnn_rec["model_version"],
            "role": "ensemble_member_2_cnn",
            "architecture": "cnn_1d",
            "differentiable": True,
            "temperature": 1.0,
            "training_seconds": cnn_summary["training_seconds"],
            "operating_val_accuracy_full": op_val_acc["tabular_cnn"]["accuracy"],
            "operating_val_rows_full": op_val_acc["tabular_cnn"]["n_samples"],
            "clean_metrics": clean_evals["tabular_cnn"]["classification"],
        },
        "hist_gbdt": {
            "model_version": gbdt_rec["model_version"],
            "role": "ensemble_member_3_gbdt",
            "architecture": "hist_gbdt",
            "differentiable": False,
            "temperature": None,
            "training_seconds": gbdt_summary["training_seconds"],
            "operating_val_accuracy_full": op_val_acc["hist_gbdt"]["accuracy"],
            "operating_val_rows_full": op_val_acc["hist_gbdt"]["n_samples"],
            "clean_metrics": clean_evals["hist_gbdt"]["classification"],
        },
        "ensemble_3_hard": {
            "model_version": "ensemble_3_hard_v1",
            "role": "diverse_ensemble_hard_vote",
            "architecture": "ensemble_3_majority_vote",
            "differentiable": False,
            "score_semantics": "discrete_vote_fraction_not_calibrated_probability",
            "operating_val_accuracy_full": op_val_acc["ensemble_3_hard"]["accuracy"],
            "operating_val_rows_full": op_val_acc["ensemble_3_hard"]["n_samples"],
            "clean_metrics": clean_evals["ensemble_3_hard"]["classification"],
        },
        "ensemble_3_soft": {
            "model_version": "ensemble_3_soft_v1",
            "role": "diverse_ensemble_soft_mean",
            "architecture": "ensemble_3_probability_mean",
            "differentiable": False,
            "score_semantics": "uncalibrated_member_probability_mean",
            "operating_val_accuracy_full": op_val_acc["ensemble_3_soft"]["accuracy"],
            "operating_val_rows_full": op_val_acc["ensemble_3_soft"]["n_samples"],
            "clean_metrics": clean_evals["ensemble_3_soft"]["classification"],
        },
        "distilled_teacher": {
            "model_version": teacher_rec["model_version"],
            "role": "distillation_teacher",
            "architecture": "mlp",
            "differentiable": True,
            "temperature": 1.0,
            "train_temperature": float(args.distill_temperature),
            "training_seconds": dist_summary["teacher_seconds"],
            "operating_val_accuracy_full": op_val_acc["distilled_teacher"]["accuracy"],
            "operating_val_rows_full": op_val_acc["distilled_teacher"]["n_samples"],
            "clean_metrics": clean_evals["distilled_teacher"]["classification"],
        },
        "distilled_student": {
            "model_version": student_rec["model_version"],
            "role": "distillation_student",
            "architecture": "mlp_distilled",
            "differentiable": True,
            "temperature": 1.0,
            "train_temperature": float(args.distill_temperature),
            "training_seconds": dist_summary["student_seconds"],
            "operating_val_accuracy_full": op_val_acc["distilled_student"]["accuracy"],
            "operating_val_rows_full": op_val_acc["distilled_student"]["n_samples"],
            "clean_metrics": clean_evals["distilled_student"]["classification"],
        },
    }

    total_seconds = float(time.perf_counter() - total_start)
    report = build_defense_report(
        sprint=10,
        defense_name="ensemble_and_distillation",
        title="Sprint 10 / M3 · Diverse 3-Model Ensemble & Defensive Distillation",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason=(
            "M1 baseline remains blocked at 92.5778% historical GPU / 90.9467% local CPU "
            "operating-validation accuracy (< 93% freeze gate); official test set unopened."
        ),
        cohort_size=len(cohort.y),
        cohort_indices_sha256=cohort.cohort_indices_sha256,
        policy_sha256=policy_hashes["policy_sha256"],
        policy_file_sha256=policy_hashes["policy_file_sha256"],
        policy_feature_count=len(policy.record["features"]),
        source_manifest_sha256=baseline.record["manifest_sha256"],
        epsilons=LOCKED_EPSILONS,
        models=models_summary,
        evaluations=evaluations,
        stress_checks=stress_checks,
        training={
            "method": "diverse_ensemble_plus_defensive_distillation",
            "train_rows_per_new_model": int(args.train_rows),
            "distill_rows": int(args.distill_rows),
            "cnn_training": cnn_summary,
            "gbdt_training": gbdt_summary,
            "distillation_training": {
                "teacher_seconds": dist_summary["teacher_seconds"],
                "student_seconds": dist_summary["student_seconds"],
                "epochs": args.distill_epochs,
                "train_temperature": float(args.distill_temperature),
                "soft_target_stats": dist_summary["soft_target_stats"],
            },
            "training_seconds": float(
                cnn_summary["training_seconds"]
                + gbdt_summary["training_seconds"]
                + dist_summary["total_seconds"]
            ),
            "history": dist_summary["student_history"],
        },
        runtime={
            "device": "cpu",
            "torch_version": torch.__version__,
            "numpy_version": np.__version__,
            "art_version": art_ver,
            "threads": torch.get_num_threads(),
            "total_seconds": total_seconds,
        },
        notes=[
            "Ensemble member 1 reuses Sprint 9 models/sprint9/hardened_v1/ read-only; members 2 (tabular_cnn, seed=101) and 3 (hist_gbdt, seed=202) train on distinct EMBER2018 train subsets.",
            "Hard majority voting outputs discrete votes (0/1) and vote_fraction (0, 1/3, 2/3, 1); these are never presented as calibrated probabilities.",
            "In 3x3 transferability matrices, hist_gbdt is marked n/a_non_differentiable as a white-box source and evaluated as a black-box transfer target only.",
            "Diagnostic unconstrained linf_box stress checks and logit-space CW-L2 probes are strictly separated from the primary 18-feature scalar policy table.",
            "All artifacts under models/sprint10/ remain gitignored locally for Sprint 12 reuse.",
        ],
    )
    # Attach Sprint 10 M3 structured sections.
    report["ensemble"] = {
        "members": ensemble_manifest["members"],
        "hard_vote_rule": ensemble_manifest["hard_vote_rule"],
        "soft_average_rule": ensemble_manifest["soft_average_rule"],
        "clean_agreement": ensemble_agreement,
        "train_indices_sha256": ensemble_manifest["train_indices_sha256"],
    }
    report["transfer_matrices"] = transfer_matrices
    report["distillation"] = {
        "train_temperature": float(args.distill_temperature),
        "inference_temperature": 1.0,
        "train_rows": int(args.distill_rows),
        "epochs": int(args.distill_epochs),
        "soft_target_stats": dist_summary["soft_target_stats"],
        "gradient_stats": gradient_stats,
        "logit_cw_l2_probes": logit_cw_l2_probes,
        "student_rescaled_T20_pgd_stress": student_t20_pgd,
    }
    # Recompute deterministic bundle digest metadata? Keep report_id from build_defense_report.
    validate_defense_report(report)
    write_json_atomic(report_out, report)
    _generate_m3_figure(report, figure_out)
    logger.info(
        "Saved Sprint 10 M3 report to %s and figure to %s (%.2fs total)",
        report_out,
        figure_out,
        total_seconds,
    )
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Sprint 10 M3 ensemble & distillation pipeline."
    )
    parser.add_argument("--data-dir", default=str(EMBER_PROCESSED_DIR))
    parser.add_argument("--baseline-dir", default=str(MODELS_DIR / "sprint4" / "cpu_candidate_v1"))
    parser.add_argument("--hardened-dir", default=str(MODELS_DIR / "sprint9" / "hardened_v1"))
    parser.add_argument(
        "--adv-dataset-dir", default=str(ADVERSARIAL_DIR / "ember2018_candidate_v1")
    )
    parser.add_argument("--policy-path", default=str(ROOT / LOCKED_POLICY_RELPATH))
    parser.add_argument("--models-out", default=str(MODELS_DIR / "sprint10"))
    parser.add_argument("--report-out", default=str(RESULTS_DIR / "defense_sprint10_m3.json"))
    parser.add_argument("--figure-out", default=str(FIGURES_DIR / "sprint10_m3_comparison.png"))
    parser.add_argument("--train-rows", type=int, default=25000)
    parser.add_argument("--cnn-epochs", type=int, default=4)
    parser.add_argument("--cnn-seed", type=int, default=101)
    parser.add_argument("--gbdt-max-iter", type=int, default=150)
    parser.add_argument("--gbdt-seed", type=int, default=202)
    parser.add_argument("--distill-rows", type=int, default=25000)
    parser.add_argument("--distill-epochs", type=int, default=5)
    parser.add_argument("--distill-temperature", type=float, default=20.0)
    parser.add_argument("--cw-iterations", type=int, default=15)
    parser.add_argument("--cw-binary-search-steps", type=int, default=3)
    parser.add_argument("--seed", type=int, default=SEED)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    run_pipeline(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""One-command Sprint 9 defense pipeline: train -> attack -> evaluate -> plot.

Usage:
    .venv/bin/python -m scripts.run_defense_pipeline
    .venv/bin/python -m scripts.run_defense_pipeline --constraint-mode policy_scalar

All outputs are labeled ``candidate_exploratory`` (M1 blocked < 93% freeze gate).
Model weights remain in gitignored ``models/sprint9/hardened_v1/``.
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
from src.data.preprocessing import sha256_file, write_json_atomic
from src.defenses.adversarial_training import AdversarialTrainer, AdversarialTrainingConfig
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


def _parse_eps_schedule(raw: str) -> tuple[float, ...]:
    parts = [float(token.strip()) for token in raw.split(",") if token.strip()]
    if not parts:
        raise ValueError("eps_schedule cannot be empty")
    return tuple(parts)


def _format_eps(value: float) -> str:
    return f"{value:g}".replace(".", "p")


def _generate_defense_plot(report: dict[str, Any], out_path: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bg = "#FAF8F4"
    fg = "#1E1B18"
    muted = "#6E655D"
    grid = "#E5DED3"
    base_color = "#B8502E"
    hard_color = "#2C5E6B"
    clean_color = "#4A443F"
    cw_color = "#7D4E7A"

    models = report["models"]
    base_key = "cpu_candidate_v1"
    hard_key = "hardened_v1"
    base_clean = models[base_key]["clean_metrics"]["accuracy"] * 100.0
    hard_clean = models[hard_key]["clean_metrics"]["accuracy"] * 100.0
    base_fpr = (models[base_key]["clean_metrics"]["false_positive_rate"] or 0.0) * 100.0
    hard_fpr = (models[hard_key]["clean_metrics"]["false_positive_rate"] or 0.0) * 100.0

    evals = report["evaluations"]
    replayed_pgd = sorted(
        (e["parameters"]["epsilon"], e["metrics"]["attacked_accuracy"] * 100.0)
        for e in evals
        if e["model"] == hard_key
        and e["evaluation_type"] == "replayed_phase1"
        and e["attack"] == "PGD"
    )
    adaptive_pgd = sorted(
        (e["parameters"]["epsilon"], e["metrics"]["attacked_accuracy"] * 100.0)
        for e in evals
        if e["model"] == hard_key
        and e["evaluation_type"] == "adaptive_policy"
        and e["attack"] == "PGD"
    )
    adaptive_fgsm = sorted(
        (e["parameters"]["epsilon"], e["metrics"]["attacked_accuracy"] * 100.0)
        for e in evals
        if e["model"] == hard_key
        and e["evaluation_type"] == "adaptive_policy"
        and e["attack"] == "FGSM"
    )
    base_policy_pgd = sorted(
        (e["parameters"]["epsilon"], e["metrics"]["attacked_accuracy"] * 100.0)
        for e in evals
        if e["model"] == base_key
        and e["evaluation_type"] == "replayed_phase1"
        and e["attack"] == "PGD"
    )
    cw_hard = [
        e for e in evals if e["model"] == hard_key and e["evaluation_type"] == "held_out_cw_l2"
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 5.0), dpi=160)
    fig.patch.set_facecolor(bg)

    # Panel 1: Locked policy-constrained protocol + clean/FPR comparison
    ax1.set_facecolor(bg)
    categories = [
        "Clean\naccuracy",
        "Benign\nFPR",
        "Replayed\nPGD ε=0.1",
        "Adaptive\nPGD ε=0.1",
        "Held-out\nCW-L2",
    ]
    base_pgd_01 = dict(base_policy_pgd).get(0.1, base_clean)
    hard_rep_01 = dict(replayed_pgd).get(0.1, hard_clean)
    hard_adp_01 = dict(adaptive_pgd).get(0.1, hard_clean)
    base_cw_entries = [
        e
        for e in evals
        if e["model"] == base_key
        and e["evaluation_type"] == "replayed_phase1"
        and e["attack"] == "CW-L2"
    ]
    base_cw_val = (
        base_cw_entries[0]["metrics"]["attacked_accuracy"] * 100.0
        if base_cw_entries
        else base_clean
    )
    hard_cw_val = cw_hard[0]["metrics"]["attacked_accuracy"] * 100.0 if cw_hard else hard_clean
    base_fgsm_01 = dict(
        (e["parameters"]["epsilon"], e["metrics"]["attacked_accuracy"] * 100.0)
        for e in evals
        if e["model"] == base_key
        and e["evaluation_type"] == "replayed_phase1"
        and e["attack"] == "FGSM"
    ).get(0.1, base_clean)
    hard_adp_fgsm_01 = dict(adaptive_fgsm).get(0.1, hard_clean)

    # Add clean/FPR and policy endpoints cleanly
    x_pos = np.arange(len(categories))
    width = 0.36
    base_vals = [base_clean, base_fpr, base_pgd_01, base_pgd_01, base_cw_val]
    hard_vals = [hard_clean, hard_fpr, hard_rep_01, hard_adp_01, hard_cw_val]
    bars1 = ax1.bar(
        x_pos - width / 2,
        base_vals,
        width,
        color=base_color,
        alpha=0.88,
        label=f"Baseline ({base_key})",
    )
    bars2 = ax1.bar(
        x_pos + width / 2,
        hard_vals,
        width,
        color=hard_color,
        alpha=0.90,
        label=f"Hardened ({hard_key})",
    )
    for bars in (bars1, bars2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                h + 1.4,
                f"{h:.1f}%",
                ha="center",
                va="bottom",
                fontsize=6.8,
                color=fg,
            )
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(categories, fontsize=8.0, color=fg)
    ax1.set_ylim(0, 116)
    ax1.set_ylabel("Percentage (%)", color=fg, fontsize=9.5)
    ax1.set_title(
        "A. Locked 18-Feature Scalar Policy Protocol\n"
        f"(FGSM ε=0.1: base {base_fgsm_01:.2f}% · adaptive hardened {hard_adp_fgsm_01:.2f}%)",
        color=fg,
        fontsize=10.2,
        fontweight="bold",
        pad=10,
    )
    ax1.grid(True, axis="y", color=grid, linewidth=0.8)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.spines["left"].set_color(muted)
    ax1.spines["bottom"].set_color(muted)
    ax1.legend(
        frameon=True, facecolor="#FFFFFF", edgecolor=grid, fontsize=7.6, loc="upper center", ncol=2
    )

    # Panel 2: Supplementary unconstrained L-inf stress check
    ax2.set_facecolor(bg)
    stress = report.get("stress_checks", [])
    for model_name, color, label_prefix in (
        (base_key, base_color, "Baseline"),
        (hard_key, hard_color, "Hardened"),
    ):
        pts_pgd = sorted(
            (s["parameters"]["epsilon"], s["metrics"]["attacked_accuracy"] * 100.0)
            for s in stress
            if s["model"] == model_name and s["attack"] == "PGD"
        )
        pts_fgsm = sorted(
            (s["parameters"]["epsilon"], s["metrics"]["attacked_accuracy"] * 100.0)
            for s in stress
            if s["model"] == model_name and s["attack"] == "FGSM"
        )
        if pts_pgd:
            xs, ys = zip(*pts_pgd, strict=True)
            ax2.plot(
                [0.0, *xs],
                [
                    base_clean if model_name == base_key else hard_clean,
                    *ys,
                ],
                marker="s",
                linewidth=2.2,
                markersize=6.2,
                color=color,
                label=f"{label_prefix} PGD-10",
            )
        if pts_fgsm:
            xs, ys = zip(*pts_fgsm, strict=True)
            ax2.plot(
                [0.0, *xs],
                [
                    base_clean if model_name == base_key else hard_clean,
                    *ys,
                ],
                marker="o",
                linestyle="--",
                linewidth=1.5,
                markersize=5.0,
                color=color,
                alpha=0.72,
                label=f"{label_prefix} FGSM",
            )
    ax2.axhline(93.0, color=cw_color, linestyle=":", linewidth=1.2, label="M1 gate (93%, not met)")
    ax2.axhline(50.0, color=clean_color, linestyle=":", linewidth=0.9, alpha=0.5)
    ax2.set_ylim(0, 104)
    ax2.set_xlabel("Perturbation budget ε (all 2,381 standardized features)", color=fg, fontsize=9)
    ax2.set_ylabel("Accuracy (%)", color=fg, fontsize=9.5)
    ax2.set_title(
        "B. Diagnostic Unconstrained L∞ Stress Check\n"
        "(feature-space probe only; NOT problem-space PE attack)",
        color=fg,
        fontsize=10.2,
        fontweight="bold",
        pad=10,
    )
    ax2.grid(True, color=grid, linewidth=0.8)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.spines["left"].set_color(muted)
    ax2.spines["bottom"].set_color(muted)
    ax2.legend(frameon=True, facecolor="#FFFFFF", edgecolor=grid, fontsize=7.6, loc="lower left")

    n_samples = report["protocol"]["cohort_size"]
    tr = report["training"]
    fig.suptitle(
        f"Sprint 9 Adversarial Training (hardened_v1) — EMBER2018 val cohort (n={n_samples})\n"
        f"candidate/exploratory (M1 blocked < 93%) · mode={tr.get('constraint_mode')} · "
        f"clean_ratio={tr.get('clean_ratio')} · pgd_steps={tr.get('pgd_steps')}",
        color=fg,
        fontsize=11.0,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.01,
        0.01,
        f"train_rows={tr.get('train_rows')} · epochs={tr.get('epochs')} · "
        f"eps_schedule={tr.get('eps_schedule')} · seed={report['protocol']['seed']} · "
        "val cohort strictly excluded from training",
        color=muted,
        fontsize=7.6,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 0.92))
    fig.savefig(out_path, dpi=160, facecolor=bg)
    plt.close(fig)
    return out_path


def run_pipeline(args: argparse.Namespace) -> dict[str, Any]:
    total_start = time.perf_counter()
    set_seed(args.seed)

    data_dir = Path(args.data_dir)
    baseline_dir = Path(args.baseline_dir)
    adv_dataset_dir = Path(args.adv_dataset_dir)
    policy_path = Path(args.policy_path)
    bundle_out = Path(args.bundle_out)
    report_out = Path(args.report_out)
    figure_out = Path(args.figure_out)

    logger.info("Loading baseline candidate bundle from %s", baseline_dir)
    baseline = FrozenBaseline(baseline_dir, require_frozen=False)
    policy, _, policy_hashes = load_reviewed_policy(policy_path, baseline.record["feature_count"])

    logger.info("Loading locked 256-row operating-validation cohort from %s", adv_dataset_dir)
    cohort = load_locked_cohort(adv_dataset_dir, require_replayed=True)
    if cohort.manifest["source_data"]["manifest_sha256"] != baseline.record["manifest_sha256"]:
        raise ValueError("Source dataset manifest mismatch between baseline and locked cohort")

    logger.info(
        "Loading EMBER train split (stratified %d rows, seed=%d)", args.train_rows, args.seed
    )
    verify_ember_splits_manifest(
        data_dir, ("train", "val"), expected_manifest_sha256=baseline.record["manifest_sha256"]
    )
    train_ds = load_ember("train", root=data_dir, mmap_mode="r")
    val_ds = load_ember("val", root=data_dir, mmap_mode="r")
    train_indices = sample_indices(train_ds.y, args.train_rows, args.seed)
    # Explicit leakage guard: verify train split vs val split label and index safety.
    assert_no_cohort_leakage(
        train_indices, cohort.split_indices, train_split="train", locked_split="val"
    )
    # Also select a small disjoint operating-val monitor subset for epoch logging ONLY (never trained on).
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

    X_train = transform(
        np.asarray(train_ds.X[train_indices], dtype=np.float32),
        baseline.mean,
        baseline.scale,
    )
    y_train = np.asarray(train_ds.y[train_indices], dtype=np.int64)
    X_monitor = transform(
        np.asarray(val_ds.X[monitor_indices], dtype=np.float32),
        baseline.mean,
        baseline.scale,
    )
    y_monitor = np.asarray(val_ds.y[monitor_indices], dtype=np.int64)

    eps_schedule = _parse_eps_schedule(args.eps_schedule)
    train_cfg = AdversarialTrainingConfig(
        clean_ratio=args.clean_ratio,
        eps_schedule=eps_schedule,
        pgd_steps=args.pgd_steps,
        random_start=True,
        constraint_mode=args.constraint_mode,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        dropout=baseline.record["selected_config"]["dropout"],
        hidden=tuple(baseline.record["selected_config"]["hidden"]),
        grad_clip=baseline.record["selected_config"]["grad_clip"],
        seed=args.seed,
    )
    trainer = AdversarialTrainer(
        input_dim=baseline.record["feature_count"],
        config=train_cfg,
        policy=policy if args.constraint_mode == "policy_scalar" else None,
        scaler_mean=baseline.mean,
        scaler_scale=baseline.scale,
    )

    # IMPORTANT: Phase 1 data/adversarial/ember2018_candidate_v1/*.npz IS the locked
    # 256-row operating-validation cohort. We MUST NOT mix it into training.
    logger.info(
        "Training hardened_v1 (%d rows, %d epochs, mode=%s, clean_ratio=%.2f, pgd_steps=%d, eps=%s)",
        len(X_train),
        args.epochs,
        args.constraint_mode,
        args.clean_ratio,
        args.pgd_steps,
        eps_schedule,
    )
    fit_summary = trainer.fit(
        X_train,
        y_train,
        X_val=X_monitor,
        y_val=y_monitor,
        precomputed_adv=None,
        precomputed_y=None,
    )
    logger.info("Training completed in %.2fs", fit_summary["training_seconds"])

    # Also compute full operating-validation clean metrics on the 22,500-row partition for comparison.
    X_op = transform(
        np.asarray(val_ds.X[operating_pool], dtype=np.float32),
        baseline.mean,
        baseline.scale,
    )
    y_op = np.asarray(val_ds.y[operating_pool], dtype=np.int64)
    hard_op_metrics = evaluate_classifier_on_arrays(trainer.model, X_op, y_op, temperature=1.0)[
        "classification"
    ]

    bundle_record = trainer.save_bundle(
        bundle_out,
        baseline_bundle_dir=baseline_dir,
        manifest_sha256=baseline.record["manifest_sha256"],
        model_version="hardened_v1",
        evidence_stage="candidate_exploratory",
        extra_metadata={
            "train_indices_sha256": index_hash(train_indices),
            "locked_val_cohort_indices_sha256": cohort.cohort_indices_sha256,
            "phase1_val_npz_used_in_training": False,
            "operating_validation_metrics": hard_op_metrics,
        },
    )

    # Evaluate BOTH models on the exact locked 256-row cohort.
    base_temp = float(baseline.record["temperature"])
    base_clean_ev = evaluate_classifier_on_arrays(
        baseline.model, cohort.X_clean, cohort.y, temperature=base_temp
    )
    hard_clean_ev = evaluate_classifier_on_arrays(
        trainer.model, cohort.X_clean, cohort.y, temperature=1.0
    )

    evaluations: list[dict[str, Any]] = [
        {
            "id": "cpu_candidate_v1_clean",
            "model": "cpu_candidate_v1",
            "attack": "clean",
            "evaluation_type": "clean",
            "norm": "none",
            "parameters": {},
            "classification": base_clean_ev["classification"],
            "runtime_seconds": 0.0,
        },
        {
            "id": "hardened_v1_clean",
            "model": "hardened_v1",
            "attack": "clean",
            "evaluation_type": "clean",
            "norm": "none",
            "parameters": {},
            "classification": hard_clean_ev["classification"],
            "runtime_seconds": 0.0,
        },
    ]

    # 1. Replayed Phase 1 adversarial dataset (.npz crafted on cpu_candidate_v1)
    for cfg in cohort.manifest["configurations"]:
        slug = cfg["id"]
        X_adv = cohort.replayed_arrays[slug]
        for model_key, model_obj, temp in (
            ("cpu_candidate_v1", baseline.model, base_temp),
            ("hardened_v1", trainer.model, 1.0),
        ):
            t0 = time.perf_counter()
            ev = evaluate_classifier_on_arrays(
                model_obj, cohort.X_clean, cohort.y, X_adv, temperature=temp
            )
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

    # 2. Adaptive fresh ART attacks against hardened_v1 (FGSM, PGD, held-out CW-L2)
    art_ver = library_version("ART")
    hard_wrapped = BinaryLogits(trainer.model, temperature=1.0).eval()
    adaptive_configs: list[tuple[str, AttackConfig]] = []
    for eps in LOCKED_EPSILONS:
        adaptive_configs.append(
            ("adaptive_policy", AttackConfig(attack="FGSM", epsilon=float(eps)))
        )
    for eps in LOCKED_EPSILONS:
        adaptive_configs.append(
            (
                "adaptive_policy",
                AttackConfig(attack="PGD", epsilon=float(eps), step_size=0.01, iterations=10),
            )
        )
    adaptive_configs.append(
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
    )

    for eval_type, acfg in adaptive_configs:
        logger.info(
            "Running adaptive ART %s (%s) against hardened_v1", acfg.attack, acfg.parameters()
        )
        t0 = time.perf_counter()
        X_adv = generate(
            hard_wrapped,
            cohort.X_raw,
            cohort.y,
            baseline.mean,
            baseline.scale,
            policy,
            acfg,
            library="ART",
            seed=args.seed,
        )
        elapsed = time.perf_counter() - t0
        ev = evaluate_classifier_on_arrays(
            trainer.model, cohort.X_clean, cohort.y, X_adv, temperature=1.0
        )
        slug = (
            f"cw_l2_i{acfg.iterations}_bs{acfg.binary_search_steps}"
            if acfg.attack == "CW-L2"
            else f"{acfg.attack.lower()}_eps{_format_eps(float(acfg.epsilon))}"
            + (f"_i{acfg.iterations}" if acfg.attack == "PGD" else "")
        )
        evaluations.append(
            {
                "id": f"hardened_v1_adaptive_{slug}",
                "model": "hardened_v1",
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
                "runtime_seconds": float(elapsed),
            }
        )

    # 3. Diagnostic unconstrained L-inf stress check on both models (clearly separated!)
    logger.info("Running supplementary unconstrained L-inf stress checks on both models")
    stress_checks = run_linf_stress_check(
        baseline.model,
        cohort.X_clean,
        cohort.y,
        model_name="cpu_candidate_v1",
        epsilons=LOCKED_EPSILONS,
        pgd_steps=10,
        step_size=0.01,
        temperature=base_temp,
    )
    stress_checks.extend(
        run_linf_stress_check(
            trainer.model,
            cohort.X_clean,
            cohort.y,
            model_name="hardened_v1",
            epsilons=LOCKED_EPSILONS,
            pgd_steps=10,
            step_size=0.01,
            temperature=1.0,
        )
    )

    models_summary = {
        "cpu_candidate_v1": {
            "model_version": baseline.record["model_version"],
            "role": "baseline_candidate",
            "architecture": baseline.record["selected_config"]["architecture"],
            "hidden": baseline.record["selected_config"]["hidden"],
            "temperature": base_temp,
            "bundle_sha256": sha256_file(baseline_dir / "bundle.json"),
            "weights_sha256": baseline.record["artifacts"]["weights"]["sha256"],
            "operating_val_accuracy_full": baseline.record["validation_metrics"]["accuracy"],
            "operating_val_rows_full": baseline.record["validation_metrics"]["n_samples"],
            "clean_metrics": base_clean_ev["classification"],
        },
        "hardened_v1": {
            "model_version": bundle_record["model_version"],
            "role": "adversarial_training",
            "architecture": bundle_record["selected_config"]["architecture"],
            "hidden": bundle_record["selected_config"]["hidden"],
            "temperature": bundle_record["temperature"],
            "bundle_sha256": sha256_file(bundle_out / "bundle.json"),
            "weights_sha256": bundle_record["artifacts"]["weights"]["sha256"],
            "operating_val_accuracy_full": hard_op_metrics["accuracy"],
            "operating_val_rows_full": hard_op_metrics["n_samples"],
            "clean_metrics": hard_clean_ev["classification"],
        },
    }

    total_seconds = time.perf_counter() - total_start
    report = build_defense_report(
        sprint=9,
        defense_name="adversarial_training",
        title="Sprint 9 · Madry-style Adversarial Training (hardened_v1)",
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
            "method": "madry_pgd_adversarial_training",
            "constraint_mode": args.constraint_mode,
            "clean_ratio": args.clean_ratio,
            "eps_schedule": [float(e) for e in eps_schedule],
            "pgd_steps": args.pgd_steps,
            "random_start": True,
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "learning_rate": args.learning_rate,
            "weight_decay": args.weight_decay,
            "train_rows": len(X_train),
            "train_indices_sha256": index_hash(train_indices),
            "precomputed_adv_rows": 0,
            "phase1_val_npz_used_in_training": False,
            "training_seconds": fit_summary["training_seconds"],
            "history": fit_summary["history"],
        },
        runtime={
            "device": "cpu",
            "torch_version": torch.__version__,
            "numpy_version": np.__version__,
            "art_version": art_ver,
            "threads": torch.get_num_threads(),
            "total_seconds": float(total_seconds),
        },
        notes=[
            "Phase 1 data/adversarial/ember2018_candidate_v1/*.npz is generated from the locked 256-row operating-validation cohort and was strictly excluded from training to prevent evaluation leakage.",
            "Primary evaluations enforce the reviewed 18-feature scalar policy (docs/sprint8_reviewed_scalar_policy.json), which is feature-space only and not problem-space PE verified.",
            "Diagnostic stress_checks probe unconstrained standardized L-inf perturbations across all 2,381 features and are strictly separated from policy-constrained metrics.",
        ],
    )
    validate_defense_report(report)
    write_json_atomic(report_out, report)
    _generate_defense_plot(report, figure_out)
    logger.info(
        "Saved validated defense report to %s and figure to %s (%.2fs total)",
        report_out,
        figure_out,
        total_seconds,
    )
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Sprint 9 adversarial training defense pipeline."
    )
    parser.add_argument("--data-dir", default=str(EMBER_PROCESSED_DIR))
    parser.add_argument("--baseline-dir", default=str(MODELS_DIR / "sprint4" / "cpu_candidate_v1"))
    parser.add_argument(
        "--adv-dataset-dir", default=str(ADVERSARIAL_DIR / "ember2018_candidate_v1")
    )
    parser.add_argument("--policy-path", default=str(ROOT / LOCKED_POLICY_RELPATH))
    parser.add_argument("--bundle-out", default=str(MODELS_DIR / "sprint9" / "hardened_v1"))
    parser.add_argument(
        "--report-out", default=str(RESULTS_DIR / "defense_sprint9_hardened_v1.json")
    )
    parser.add_argument("--figure-out", default=str(FIGURES_DIR / "sprint9_adv_training.png"))
    parser.add_argument("--train-rows", type=int, default=25000)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--clean-ratio", type=float, default=0.5)
    parser.add_argument("--eps-schedule", default="0.01,0.03,0.05,0.075,0.1")
    parser.add_argument("--pgd-steps", type=int, default=5)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--weight-decay", type=float, default=0.02)
    parser.add_argument(
        "--constraint-mode",
        choices=("linf_box", "policy_scalar"),
        default="linf_box",
        help="linf_box trains against full standardized L-inf perturbations; policy_scalar projects onto the 18-feature mask.",
    )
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
    sys.exit(main())

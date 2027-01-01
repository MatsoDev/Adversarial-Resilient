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
from src.evaluation.figures import render_sprint9_figures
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


def _generate_defense_plots(report: dict[str, Any], out_dir: Path) -> list[Path]:
    return render_sprint9_figures(report, out_dir)


def run_pipeline(args: argparse.Namespace) -> dict[str, Any]:
    total_start = time.perf_counter()
    set_seed(args.seed)

    data_dir = Path(args.data_dir)
    baseline_dir = Path(args.baseline_dir)
    adv_dataset_dir = Path(args.adv_dataset_dir)
    policy_path = Path(args.policy_path)
    bundle_out = Path(args.bundle_out)
    report_out = Path(args.report_out)
    figures_dir = Path(args.figures_dir)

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
    written = _generate_defense_plots(report, figures_dir)
    logger.info(
        "Saved validated defense report to %s and %d figures to %s (%.2fs total)",
        report_out,
        len(written),
        figures_dir,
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
    parser.add_argument("--figures-dir", default=str(FIGURES_DIR))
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

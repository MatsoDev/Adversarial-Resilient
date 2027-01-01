"""One-command Sprint 11 input sanitizer + adversarial detector pipeline.

Builds, saves (ignored ``models/sprint11/``), and evaluates on the locked
256-row EMBER2018 operating-validation cohort (``phase2-ember2018-val256-v1``):

1. ``InputSanitizer`` fitted strictly on clean ``train`` rows (zero val leakage):
   - Non-DAE baseline: ``clip`` (0.5%-99.5%) -> ``iqr_clamp`` -> ``squeeze`` (0.05)
   - Full sanitizer (+DAE): above + lightweight ``DenoisingAutoencoder``
2. Pickle-free ``AdversarialDetector`` (PyTorch ``DetectorMLP``, ``weights_only=True``):
   - Primary standalone detector (``sanitizer_only``) persisted for ``POST /detect``
   - Ablation detector (``sanitizer_only`` on non-DAE sanitizer)
   - Offline classifier-assisted ablation (``sanitizer_plus_classifier``)
   Thresholds are calibrated strictly on a held-out ``train``-derived slice
   targeting ~5% benign/clean FPR.
3. Evaluation on the locked 256-row cohort:
   - Clean accuracy & FPR of ``cpu_candidate_v1`` and ``hardened_v1`` before/after sanitization
   - Detector ROC-AUC / TPR / FPR on seen attacks, 18-feature scalar-policy attacks,
     unseen CW-L2 logit-margin probe, and unseen ``tabular_cnn`` transfer attacks
   - Sanitizer-aware adaptive BPDA PGD-10 (``eps=0.10``) against
     ``sanitizer -> cpu_candidate_v1`` and ``sanitizer -> hardened_v1``

All outputs are labeled ``candidate_exploratory`` (M1 blocked < 93% freeze gate).
Model artifacts remain strictly inside gitignored ``models/sprint11/``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import logging
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from src.config import (
    ADVERSARIAL_DIR,
    EMBER_PROCESSED_DIR,
    FIGURES_DIR,
    MODELS_DIR,
    RESULTS_DIR,
    ROOT,
    SEED,
    SPRINT11_MODELS_DIR,
)
from src.data.loader import load_ember
from src.data.preprocessing import sha256_file, write_json_atomic
from src.defenses.adversarial_training import load_hardened_bundle
from src.defenses.detector import (
    DETECTOR_ADVISORY,
    AdversarialDetector,
    DetectorConfig,
)
from src.defenses.ensemble import load_cnn_bundle
from src.defenses.protocol import (
    LOCKED_EPSILONS,
    LOCKED_POLICY_RELPATH,
    _batched_linf_attack,
    assert_no_cohort_leakage,
    build_defense_report,
    evaluate_classifier_on_arrays,
    load_locked_cohort,
    load_reviewed_policy,
    predict_probabilities,
    verify_ember_splits_manifest,
)
from src.defenses.sanitizer import InputSanitizer, SanitizerConfig
from src.evaluation.attacks import attack_metrics
from src.evaluation.binary import binary_metrics
from src.evaluation.defense_results import validate_defense_report
from src.models.frozen import BUNDLE_FILES, PREPROCESSING, FrozenBaseline, transform
from src.models.sampling import index_hash, sample_indices
from src.utils.seed import set_seed
from torch import nn

logger = logging.getLogger(__name__)


def _generate_logit_cw_l2(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    steps: int = 40,
    lr: float = 0.02,
    c: float = 10.0,
    confidence: float = 0.0,
    max_linf: float = 0.10,
) -> np.ndarray:
    """Fast diagnostic unconstrained logit-margin CW-L2 attack array generator."""
    was_training = model.training
    model.eval()
    try:
        x0 = torch.from_numpy(np.asarray(X_clean, dtype=np.float32))
        y_sign = torch.from_numpy(
            np.where(np.asarray(y, dtype=np.int64) == 1, 1.0, -1.0).astype(np.float32)
        )
        delta = torch.zeros_like(x0, requires_grad=True)
        opt = torch.optim.Adam([delta], lr=lr)
        for _ in range(steps):
            opt.zero_grad(set_to_none=True)
            eff_delta = torch.clamp(delta, -max_linf, max_linf)
            logits = model(x0 + eff_delta).reshape(-1)
            margin = y_sign * logits
            l2_sq = torch.sum(eff_delta * eff_delta, dim=1)
            cls_loss = torch.clamp(margin + confidence, min=0.0)
            loss = torch.mean(l2_sq + c * cls_loss)
            loss.backward()
            opt.step()
        with torch.no_grad():
            eff_delta = torch.clamp(delta, -max_linf, max_linf)
            return (x0 + eff_delta).numpy().astype(np.float32)
    finally:
        if was_training:
            model.train()


def _bpda_pgd_attack(
    model: nn.Module,
    sanitizer: InputSanitizer,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    epsilon: float = 0.1,
    steps: int = 10,
    step_size: float = 0.02,
    temperature: float = 1.0,
    stages: tuple[str, ...] | None = None,
    batch_size: int = 256,
) -> np.ndarray:
    """Sanitizer-aware adaptive PGD using straight-through BPDA gradients.

    Forward evaluates ``model(S(x))`` exactly; backward treats ``dS/dx ≈ I``.
    """
    criterion = nn.BCEWithLogitsLoss()
    outputs: list[np.ndarray] = []
    was_training = model.training
    model.eval()
    try:
        for start in range(0, len(X_clean), batch_size):
            x0 = torch.from_numpy(np.asarray(X_clean[start : start + batch_size], dtype=np.float32))
            yt = torch.from_numpy(np.asarray(y[start : start + batch_size], dtype=np.float32))
            x = x0.clone()
            for _ in range(steps):
                x = x.detach().requires_grad_(True)
                x_san = sanitizer.sanitize_tensor_bpda(x, stages=stages)
                logits = model(x_san) / temperature
                loss = criterion(logits.reshape(-1), yt)
                grad = torch.autograd.grad(loss, x)[0]
                x = x.detach() + step_size * grad.sign()
                delta = torch.clamp(x - x0, -epsilon, epsilon)
                x = x0 + delta
            outputs.append(x.detach().numpy().astype(np.float32))
    finally:
        if was_training:
            model.train()
    return np.concatenate(outputs, axis=0)


def _eval_sanitized_classifier(
    model: nn.Module,
    sanitizer: InputSanitizer,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    X_adv: np.ndarray | None = None,
    stages: tuple[str, ...] | None = None,
    temperature: float = 1.0,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Evaluate classifier on sanitized clean (and optional paired adversarial) inputs."""
    y_arr = np.asarray(y, dtype=np.int64)
    X_clean_san = sanitizer.transform(X_clean, stages=stages)
    clean_scores = predict_probabilities(model, X_clean_san, temperature=temperature)
    clean_cls = binary_metrics(y_arr, clean_scores, threshold)
    clean_preds = (clean_scores >= threshold).astype(np.int64)
    if X_adv is None:
        return {
            "classification": clean_cls,
            "sanitizer_summary": InputSanitizer.summary(X_clean, X_clean_san),
        }

    X_adv_san = sanitizer.transform(X_adv, stages=stages)
    adv_scores = predict_probabilities(model, X_adv_san, temperature=temperature)
    adv_cls = binary_metrics(y_arr, adv_scores, threshold)
    adv_preds = (adv_scores >= threshold).astype(np.int64)
    # Report perturbation norms of the adversary's input delta (X_adv - X_clean).
    paired = attack_metrics(y_arr, clean_preds, adv_preds, X_clean, X_adv)
    return {
        "classification": adv_cls,
        "paired": paired,
        "sanitizer_summary_adv": InputSanitizer.summary(X_adv, X_adv_san),
    }


def _generate_figure(report: dict[str, Any], out_path: Path) -> Path:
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
    col_nodae = "#8B6F47"
    col_dae = "#7D4E7A"
    col_fpr = "#B8502E"

    fig = plt.figure(figsize=(15.0, 5.4), dpi=160)
    fig.patch.set_facecolor(bg)
    gs = fig.add_gridspec(1, 3, width_ratios=[1.25, 1.05, 1.05], wspace=0.34)

    # Panel A: ROC curves for primary standalone detector (seen vs policy vs unseen vs BPDA)
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.set_facecolor(bg)
    det_evals = report["detector"]["evaluations"]
    curve_styles = [
        ("seen_linf_pgd10_eps0p10", "Seen PGD-10 ε=0.10", "#2C5E6B", "-", 2.1),
        ("seen_linf_fgsm_eps0p10", "Seen FGSM ε=0.10", "#4A8B9C", "--", 1.8),
        ("unseen_cw_l2_logit_margin", "Unseen CW-L2 (logit)", "#7D4E7A", "-", 2.1),
        ("unseen_cnn_transfer_pgd10_eps0p10", "Unseen CNN transfer PGD-10", "#B8502E", "-.", 1.9),
        ("policy_pgd_eps0p1_i10", "18-feat policy PGD-10", "#8B6F47", ":", 2.0),
        ("adaptive_bpda_pgd10_base_full", "Adaptive BPDA PGD-10", "#1E1B18", "--", 1.7),
    ]
    eval_by_id = {row["id"]: row for row in det_evals}
    for eid, label, color, ls, lw in curve_styles:
        row = eval_by_id.get(eid)
        if not row:
            continue
        roc = row.get("roc_curve") or {}
        fpr = roc.get("fpr", [])
        tpr = roc.get("tpr", [])
        if fpr and tpr:
            ax1.plot(
                fpr,
                tpr,
                color=color,
                linestyle=ls,
                linewidth=lw,
                label=f"{label} (AUC {row['roc_auc']:.3f})",
            )
    ax1.plot([0, 1], [0, 1], color=muted, linestyle=":", linewidth=1.0, alpha=0.6)
    ax1.set_title("A. Standalone detector ROC (locked n=256)", color=fg, fontsize=10.5, pad=10)
    ax1.set_xlabel("False positive rate (clean cohort)", color=fg, fontsize=9)
    ax1.set_ylabel("True positive rate (attack detection)", color=fg, fontsize=9)
    ax1.set_xlim(-0.02, 1.02)
    ax1.set_ylim(-0.02, 1.04)
    ax1.grid(True, color=grid, linewidth=0.7)
    ax1.tick_params(colors=muted, labelsize=8.5)
    ax1.legend(loc="lower right", fontsize=7.2, frameon=True, facecolor=bg, edgecolor=grid)

    # Panel B: Clean accuracy & FPR before vs after sanitization
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.set_facecolor(bg)
    models = report["models"]
    labels = ["Baseline\nMLP", "Hardened\nMLP (S9)"]
    raw_acc = [
        models["cpu_candidate_v1"]["clean_metrics"]["accuracy"] * 100.0,
        models["hardened_v1"]["clean_metrics"]["accuracy"] * 100.0,
    ]
    nodae_acc = [
        models["cpu_candidate_v1_san_nodae"]["clean_metrics"]["accuracy"] * 100.0,
        models["hardened_v1_san_nodae"]["clean_metrics"]["accuracy"] * 100.0,
    ]
    dae_acc = [
        models["cpu_candidate_v1_san_full"]["clean_metrics"]["accuracy"] * 100.0,
        models["hardened_v1_san_full"]["clean_metrics"]["accuracy"] * 100.0,
    ]
    x = np.arange(len(labels))
    w = 0.25
    b1 = ax2.bar(x - w, raw_acc, w, color=col_clean, label="Raw (no sanitizer)")
    b2 = ax2.bar(x, nodae_acc, w, color=col_nodae, label="Clip+IQR+Squeeze")
    b3 = ax2.bar(x + w, dae_acc, w, color=col_dae, label="+ DAE")
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax2.text(
                bar.get_x() + bar.get_width() / 2.0,
                h + 1.0,
                f"{h:.1f}%",
                ha="center",
                va="bottom",
                fontsize=7.3,
                color=fg,
            )
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, color=fg, fontsize=9)
    ax2.set_ylim(0, 106)
    ax2.set_ylabel("Clean accuracy (%)", color=fg, fontsize=9)
    ax2.set_title("B. Clean accuracy before / after sanitizer", color=fg, fontsize=10.5, pad=10)
    ax2.grid(True, axis="y", color=grid, linewidth=0.7)
    ax2.set_axisbelow(True)
    ax2.tick_params(colors=muted, labelsize=8.5)
    ax2.legend(loc="lower center", fontsize=7.3, frameon=True, facecolor=bg, edgecolor=grid)

    # Panel C: Sanitizer-aware adaptive BPDA PGD-10 (eps=0.10) robust accuracy vs raw PGD-10
    ax3 = fig.add_subplot(gs[0, 2])
    ax3.set_facecolor(bg)
    bpda_rows = {row["id"]: row for row in report["adaptive_bpda"]}
    raw_pgd_rows = {
        row["model"]: row
        for row in report["stress_checks"]
        if row["attack"] == "PGD" and abs(row["parameters"]["epsilon"] - 0.1) < 1e-9
    }
    cat_labels = [
        "Base MLP\n(raw PGD)",
        "Base +\nNo-DAE",
        "Base +\nFull (+DAE)",
        "Hard. +\nFull (+DAE)",
    ]
    vals = [
        raw_pgd_rows["cpu_candidate_v1"]["metrics"]["attacked_accuracy"] * 100.0,
        bpda_rows["bpda_pgd10_base_nodae"]["metrics"]["attacked_accuracy"] * 100.0,
        bpda_rows["bpda_pgd10_base_full"]["metrics"]["attacked_accuracy"] * 100.0,
        bpda_rows["bpda_pgd10_hardened_full"]["metrics"]["attacked_accuracy"] * 100.0,
    ]
    colors = [col_fpr, col_nodae, col_dae, col_clean]
    xp = np.arange(len(cat_labels))
    bars = ax3.bar(xp, vals, 0.56, color=colors, alpha=0.92)
    for bar, val in zip(bars, vals, strict=True):
        ax3.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 1.4,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=7.6,
            color=fg,
        )
    ax3.set_xticks(xp)
    ax3.set_xticklabels(cat_labels, color=fg, fontsize=8.0)
    ax3.set_ylim(0, 100)
    ax3.set_ylabel("Robust accuracy (%)", color=fg, fontsize=9)
    ax3.set_title("C. Unconstrained PGD-10 (ε=0.10) vs BPDA", color=fg, fontsize=10.5, pad=10)
    ax3.grid(True, axis="y", color=grid, linewidth=0.7)
    ax3.set_axisbelow(True)
    ax3.tick_params(colors=muted, labelsize=8.5)

    for ax in (ax1, ax2, ax3):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(grid)
        ax.spines["bottom"].set_color(grid)

    fig.suptitle(
        "Sprint 11 · Input Sanitizer & Standalone Adversarial Detector (candidate_exploratory, n=256)",
        color=fg,
        fontsize=12.0,
        fontweight="bold",
        y=0.99,
    )
    fig.text(
        0.5,
        0.01,
        "M1 blocked (<93% freeze gate). Advisory: an adversarial alert does not prove malware. Unconstrained L∞ & BPDA probes are diagnostic.",
        ha="center",
        color=muted,
        fontsize=7.8,
    )
    fig.subplots_adjust(top=0.83, bottom=0.18, left=0.055, right=0.98)
    fig.savefig(out_path, dpi=160, facecolor=bg)
    plt.close(fig)
    return out_path


def run_sprint11_pipeline(
    *,
    data_dir: Path = EMBER_PROCESSED_DIR,
    adv_dataset_dir: Path = ADVERSARIAL_DIR / "ember2018_candidate_v1",
    baseline_bundle_dir: Path = MODELS_DIR / "sprint4" / "cpu_candidate_v1",
    hardened_bundle_dir: Path = MODELS_DIR / "sprint9" / "hardened_v1",
    cnn_bundle_dir: Path = MODELS_DIR / "sprint10" / "tabular_cnn",
    policy_path: Path = ROOT / LOCKED_POLICY_RELPATH,
    output_models_dir: Path = SPRINT11_MODELS_DIR,
    report_path: Path = RESULTS_DIR / "defense_sprint11_sanitizer_detector.json",
    figure_path: Path = FIGURES_DIR / "sprint11_detector_roc.png",
    sanitizer_train_rows: int = 12000,
    det_train_per_class: int = 1800,
    det_cal_per_class: int = 450,
    dae_epochs: int = 4,
    target_fpr: float = 0.05,
    seed: int = SEED,
) -> dict[str, Any]:
    started_all = time.perf_counter()
    set_seed(seed)
    torch.set_num_threads(min(6, max(1, torch.get_num_threads())))

    logger.info("Loading locked cohort from %s", adv_dataset_dir)
    cohort = load_locked_cohort(adv_dataset_dir, require_replayed=True)
    source_manifest_sha = str(
        cohort.manifest.get("source_data", {}).get("manifest_sha256")
        or cohort.manifest.get("source_manifest_sha256", "0" * 64)
    )

    logger.info("Loading baseline, hardened_v1, and tabular_cnn bundles read-only")
    baseline = FrozenBaseline(baseline_bundle_dir, require_frozen=False)
    policy, _, policy_hashes = load_reviewed_policy(policy_path, baseline.record["feature_count"])
    policy_sha = policy_hashes["policy_sha256"]
    base_model = baseline.model.eval()
    base_temp = float(baseline.record["temperature"])
    base_mean = baseline.mean
    base_scale = baseline.scale
    base_schema_sha = str(baseline.record["feature_schema_sha256"])
    base_prep_sha = str(baseline.record["preprocessing_sha256"])

    hardened_model, _, _, hardened_rec = load_hardened_bundle(hardened_bundle_dir)
    hardened_model.eval()
    cnn_model, _, _, cnn_rec = load_cnn_bundle(cnn_bundle_dir)
    cnn_model.eval()

    logger.info(
        "Loading EMBER2018 train split lazily (memory-mapped) for sanitizer & detector fitting"
    )
    verify_ember_splits_manifest(
        data_dir, ("train",), expected_manifest_sha256=baseline.record["manifest_sha256"]
    )
    train_ds = load_ember("train", root=data_dir, mmap_mode="r")
    X_train_all, y_train_all = train_ds.X, train_ds.y
    total_needed = sanitizer_train_rows + det_train_per_class + det_cal_per_class
    train_idx = sample_indices(y_train_all, total_needed, seed=seed)
    assert_no_cohort_leakage(
        train_idx,
        cohort.split_indices,
        train_split="train",
        locked_split="val",
        label="sprint11_sanitizer_and_detector_train",
    )
    rng = np.random.default_rng(seed + 11)
    shuffled_idx = rng.permutation(train_idx)
    san_idx = shuffled_idx[:sanitizer_train_rows]
    det_tr_idx = shuffled_idx[sanitizer_train_rows : sanitizer_train_rows + det_train_per_class]
    det_cal_idx = shuffled_idx[
        sanitizer_train_rows + det_train_per_class : sanitizer_train_rows
        + det_train_per_class
        + det_cal_per_class
    ]

    X_san_train = transform(X_train_all[san_idx], base_mean, base_scale)
    X_det_tr_clean = transform(X_train_all[det_tr_idx], base_mean, base_scale)
    y_det_tr = np.asarray(y_train_all[det_tr_idx], dtype=np.int64)
    X_det_cal_clean = transform(X_train_all[det_cal_idx], base_mean, base_scale)
    y_det_cal = np.asarray(y_train_all[det_cal_idx], dtype=np.int64)

    # 1. Fit InputSanitizer strictly on clean train split.
    logger.info(
        "Fitting InputSanitizer (clip+iqr_clamp+squeeze+dae) on %d clean train rows (%d DAE epochs)",
        len(X_san_train),
        dae_epochs,
    )
    san_cfg = SanitizerConfig(
        stages=("clip", "iqr_clamp", "squeeze", "dae"),
        clip_low_pct=0.5,
        clip_high_pct=99.5,
        iqr_factor=3.0,
        squeeze_step=0.05,
        dae_hidden_dim=128,
        dae_bottleneck_dim=64,
        dae_epochs=dae_epochs,
        dae_batch_size=256,
        dae_lr=1e-3,
        dae_noise_std=0.08,
        seed=seed,
    )
    sanitizer = InputSanitizer(san_cfg).fit(X_san_train, train_dae=True)
    sanitizer_nodae = sanitizer.without_dae()
    san_fit_seconds = sanitizer.fit_seconds
    logger.info("Sanitizer fitted in %.2fs", san_fit_seconds)

    # 2. Generate train-split adversarial examples for detector training & calibration (NO val leakage!).
    logger.info(
        "Generating train-split FGSM/PGD samples for detector (%d train, %d cal)",
        len(X_det_tr_clean),
        len(X_det_cal_clean),
    )
    adv_gen_start = time.perf_counter()
    tr_chunks: list[np.ndarray] = []
    # Six balanced buckets: FGSM & PGD-5 across eps in {0.01, 0.05, 0.10}
    specs_tr = [
        (1, 0.01),
        (1, 0.05),
        (1, 0.10),
        (5, 0.01),
        (5, 0.05),
        (5, 0.10),
    ]
    split_tr = np.array_split(np.arange(len(X_det_tr_clean)), len(specs_tr))
    for (steps, eps), sub in zip(specs_tr, split_tr, strict=True):
        tr_chunks.append(
            _batched_linf_attack(
                base_model,
                X_det_tr_clean[sub],
                y_det_tr[sub],
                epsilon=eps,
                steps=steps,
                step_size=max(eps / 3.0, 0.005),
                temperature=base_temp,
            )
        )
    X_det_tr_adv = np.concatenate(tr_chunks, axis=0)

    cal_chunks: list[np.ndarray] = []
    split_cal = np.array_split(np.arange(len(X_det_cal_clean)), len(specs_tr))
    for (steps, eps), sub in zip(specs_tr, split_cal, strict=True):
        cal_chunks.append(
            _batched_linf_attack(
                base_model,
                X_det_cal_clean[sub],
                y_det_cal[sub],
                epsilon=eps,
                steps=steps,
                step_size=max(eps / 3.0, 0.005),
                temperature=base_temp,
            )
        )
    X_det_cal_adv = np.concatenate(cal_chunks, axis=0)
    adv_gen_seconds = float(time.perf_counter() - adv_gen_start)

    # 3. Train standalone detector (full +DAE), non-DAE ablation, and classifier-assisted ablation.
    logger.info("Training standalone detector (sanitizer_only, +DAE)")
    det_full = AdversarialDetector(
        DetectorConfig(
            feature_mode="sanitizer_only",
            hidden=(64, 32),
            dropout=0.1,
            epochs=25,
            target_fpr=target_fpr,
            seed=seed,
            version="detector_v1",
        )
    ).fit(
        X_det_tr_clean,
        X_det_tr_adv,
        sanitizer=sanitizer,
        X_clean_cal=X_det_cal_clean,
        X_adv_cal=X_det_cal_adv,
    )

    logger.info("Training ablation detector (sanitizer_only, no DAE)")
    det_nodae = AdversarialDetector(
        DetectorConfig(
            feature_mode="sanitizer_only",
            hidden=(64, 32),
            dropout=0.1,
            epochs=25,
            target_fpr=target_fpr,
            seed=seed,
            version="detector_v1_nodae",
        )
    ).fit(
        X_det_tr_clean,
        X_det_tr_adv,
        sanitizer=sanitizer_nodae,
        X_clean_cal=X_det_cal_clean,
        X_adv_cal=X_det_cal_adv,
    )

    def _base_proba(X: np.ndarray) -> np.ndarray:
        return predict_probabilities(base_model, X, temperature=base_temp)

    logger.info("Training classifier-assisted ablation detector (sanitizer_plus_classifier)")
    det_clf = AdversarialDetector(
        DetectorConfig(
            feature_mode="sanitizer_plus_classifier",
            hidden=(64, 32),
            dropout=0.1,
            epochs=25,
            target_fpr=target_fpr,
            seed=seed,
            version="detector_v1_clf_ablation",
        )
    ).fit(
        X_det_tr_clean,
        X_det_tr_adv,
        sanitizer=sanitizer,
        X_clean_cal=X_det_cal_clean,
        X_adv_cal=X_det_cal_adv,
        predict_proba_fn=_base_proba,
    )

    # Save local ignored bundles for POST /detect (read-only consumers).
    out_root = Path(output_models_dir)
    san_dir = out_root / "sanitizer"
    det_dir = out_root / "detector"
    out_root.mkdir(parents=True, exist_ok=True)
    san_rec = sanitizer.save(
        san_dir,
        extra_metadata={
            "preprocessing": PREPROCESSING,
            "preprocessing_sha256": base_prep_sha,
            "feature_schema_sha256": base_schema_sha,
            "train_indices_sha256": index_hash(san_idx),
            "locked_val_cohort_used": False,
        },
    )
    san_manifest_sha = sha256_file(san_dir / "sanitizer.json")
    shutil.copy2(baseline_bundle_dir / BUNDLE_FILES["scaler"], out_root / BUNDLE_FILES["scaler"])
    shutil.copy2(
        baseline_bundle_dir / BUNDLE_FILES["features"], out_root / BUNDLE_FILES["features"]
    )
    det_rec = det_full.save(
        det_dir,
        sanitizer_manifest_sha256=san_manifest_sha,
        preprocessing_sha256=base_prep_sha,
        feature_schema_sha256=base_schema_sha,
        extra_metadata={
            "train_clean_indices_sha256": index_hash(det_tr_idx),
            "cal_clean_indices_sha256": index_hash(det_cal_idx),
            "locked_val_cohort_used": False,
            "evidence_stage": "candidate_exploratory",
        },
    )
    logger.info("Saved local sanitizer & detector bundles to %s", out_root)

    # 4. Evaluate clean accuracy/FPR before vs after sanitization on locked 256-row cohort.
    X_val = cohort.X_clean
    y_val = cohort.y
    logger.info(
        "Evaluating clean metrics before/after sanitization on locked n=%d cohort", len(y_val)
    )

    base_clean = evaluate_classifier_on_arrays(base_model, X_val, y_val, temperature=base_temp)
    base_san_nodae_clean = _eval_sanitized_classifier(
        base_model, sanitizer_nodae, X_val, y_val, temperature=base_temp
    )
    base_san_full_clean = _eval_sanitized_classifier(
        base_model, sanitizer, X_val, y_val, temperature=base_temp
    )

    hard_clean = evaluate_classifier_on_arrays(hardened_model, X_val, y_val, temperature=1.0)
    hard_san_nodae_clean = _eval_sanitized_classifier(
        hardened_model, sanitizer_nodae, X_val, y_val, temperature=1.0
    )
    hard_san_full_clean = _eval_sanitized_classifier(
        hardened_model, sanitizer, X_val, y_val, temperature=1.0
    )

    models_section: dict[str, dict[str, Any]] = {
        "cpu_candidate_v1": {
            "model_version": str(baseline.record["model_version"]),
            "architecture": "mlp",
            "role": "baseline_candidate_raw",
            "clean_metrics": base_clean["classification"],
        },
        "cpu_candidate_v1_san_nodae": {
            "model_version": f"{baseline.record['model_version']}+san_nodae",
            "architecture": "sanitizer_nodae+mlp",
            "role": "clip_iqr_squeeze_only",
            "clean_metrics": base_san_nodae_clean["classification"],
        },
        "cpu_candidate_v1_san_full": {
            "model_version": f"{baseline.record['model_version']}+san_full",
            "architecture": "sanitizer_dae+mlp",
            "role": "clip_iqr_squeeze_dae",
            "clean_metrics": base_san_full_clean["classification"],
        },
        "hardened_v1": {
            "model_version": str(hardened_rec["model_version"]),
            "architecture": "mlp_madry_at",
            "role": "hardened_raw",
            "clean_metrics": hard_clean["classification"],
        },
        "hardened_v1_san_nodae": {
            "model_version": f"{hardened_rec['model_version']}+san_nodae",
            "architecture": "sanitizer_nodae+mlp_madry_at",
            "role": "clip_iqr_squeeze_only",
            "clean_metrics": hard_san_nodae_clean["classification"],
        },
        "hardened_v1_san_full": {
            "model_version": f"{hardened_rec['model_version']}+san_full",
            "architecture": "sanitizer_dae+mlp_madry_at",
            "role": "clip_iqr_squeeze_dae",
            "clean_metrics": hard_san_full_clean["classification"],
        },
    }

    # 5. Build test attack sets on locked cohort: seen, policy, unseen CW-L2, unseen CNN transfer, adaptive BPDA.
    logger.info("Generating locked-cohort seen, unseen, and BPDA adaptive attacks")
    seen_attacks = {
        "seen_linf_fgsm_eps0p05": (
            "FGSM",
            "seen_linf_box",
            "Linf",
            {"epsilon": 0.05, "iterations": 1},
            _batched_linf_attack(
                base_model,
                X_val,
                y_val,
                epsilon=0.05,
                steps=1,
                step_size=0.05,
                temperature=base_temp,
            ),
        ),
        "seen_linf_fgsm_eps0p10": (
            "FGSM",
            "seen_linf_box",
            "Linf",
            {"epsilon": 0.10, "iterations": 1},
            _batched_linf_attack(
                base_model,
                X_val,
                y_val,
                epsilon=0.10,
                steps=1,
                step_size=0.10,
                temperature=base_temp,
            ),
        ),
        "seen_linf_pgd10_eps0p05": (
            "PGD",
            "seen_linf_box",
            "Linf",
            {"epsilon": 0.05, "iterations": 10},
            _batched_linf_attack(
                base_model,
                X_val,
                y_val,
                epsilon=0.05,
                steps=10,
                step_size=0.01,
                temperature=base_temp,
            ),
        ),
        "seen_linf_pgd10_eps0p10": (
            "PGD",
            "seen_linf_box",
            "Linf",
            {"epsilon": 0.10, "iterations": 10},
            _batched_linf_attack(
                base_model,
                X_val,
                y_val,
                epsilon=0.10,
                steps=10,
                step_size=0.01,
                temperature=base_temp,
            ),
        ),
    }

    policy_attacks: dict[str, tuple[str, str, str, dict[str, Any], np.ndarray]] = {}
    for slug in ("fgsm_eps0p1", "pgd_eps0p1_i10", "cw_l2_i20_bs3"):
        if slug in cohort.replayed_arrays:
            atk_label = (
                "CW-L2" if slug.startswith("cw") else ("PGD" if slug.startswith("pgd") else "FGSM")
            )
            norm_label = "L2" if atk_label == "CW-L2" else "Linf"
            policy_attacks[f"policy_{slug}"] = (
                atk_label,
                "policy_scalar_18feat",
                norm_label,
                {"replayed_slug": slug},
                cohort.replayed_arrays[slug],
            )

    # Unseen 1: Held-out unconstrained logit-margin CW-L2 probe
    t_cw = time.perf_counter()
    X_cw_unseen = _generate_logit_cw_l2(
        base_model,
        X_val,
        y_val,
        steps=40,
        lr=0.02,
        c=10.0,
        max_linf=0.10,
    )
    cw_seconds = float(time.perf_counter() - t_cw)

    # Unseen 2: Transferred attacks crafted on Sprint 10 tabular_cnn
    cnn_temp = float(cnn_rec.get("temperature", 1.0))
    X_cnn_fgsm = _batched_linf_attack(
        cnn_model, X_val, y_val, epsilon=0.10, steps=1, step_size=0.10, temperature=cnn_temp
    )
    X_cnn_pgd = _batched_linf_attack(
        cnn_model, X_val, y_val, epsilon=0.10, steps=10, step_size=0.01, temperature=cnn_temp
    )

    unseen_attacks = {
        "unseen_cw_l2_logit_margin": (
            "CW-L2-logit",
            "unseen_attack_family",
            "L2",
            {"steps": 40, "c": 10.0, "max_linf": 0.10, "runtime_seconds": round(cw_seconds, 2)},
            X_cw_unseen,
        ),
        "unseen_cnn_transfer_fgsm_eps0p10": (
            "FGSM (CNN transfer)",
            "unseen_transfer_source",
            "Linf",
            {"source": "tabular_cnn", "epsilon": 0.10, "iterations": 1},
            X_cnn_fgsm,
        ),
        "unseen_cnn_transfer_pgd10_eps0p10": (
            "PGD (CNN transfer)",
            "unseen_transfer_source",
            "Linf",
            {"source": "tabular_cnn", "epsilon": 0.10, "iterations": 10},
            X_cnn_pgd,
        ),
    }

    # Sanitizer-aware adaptive BPDA PGD-10 (eps=0.10)
    t_bpda = time.perf_counter()
    X_bpda_base_nodae = _bpda_pgd_attack(
        base_model,
        sanitizer_nodae,
        X_val,
        y_val,
        epsilon=0.10,
        steps=10,
        step_size=0.02,
        temperature=base_temp,
    )
    X_bpda_base_full = _bpda_pgd_attack(
        base_model,
        sanitizer,
        X_val,
        y_val,
        epsilon=0.10,
        steps=10,
        step_size=0.02,
        temperature=base_temp,
    )
    X_bpda_hard_full = _bpda_pgd_attack(
        hardened_model,
        sanitizer,
        X_val,
        y_val,
        epsilon=0.10,
        steps=10,
        step_size=0.02,
        temperature=1.0,
    )
    bpda_seconds = float(time.perf_counter() - t_bpda)

    adaptive_attacks = {
        "adaptive_bpda_pgd10_base_nodae": (
            "BPDA-PGD-10 (no DAE)",
            "adaptive_sanitizer_aware",
            "Linf",
            {"target": "sanitizer_nodae+cpu_candidate_v1", "epsilon": 0.10, "iterations": 10},
            X_bpda_base_nodae,
        ),
        "adaptive_bpda_pgd10_base_full": (
            "BPDA-PGD-10 (+DAE)",
            "adaptive_sanitizer_aware",
            "Linf",
            {"target": "sanitizer_full+cpu_candidate_v1", "epsilon": 0.10, "iterations": 10},
            X_bpda_base_full,
        ),
        "adaptive_bpda_pgd10_hardened_full": (
            "BPDA-PGD-10 (hardened+DAE)",
            "adaptive_sanitizer_aware",
            "Linf",
            {"target": "sanitizer_full+hardened_v1", "epsilon": 0.10, "iterations": 10},
            X_bpda_hard_full,
        ),
    }

    # Evaluate detector across all attack suites.
    all_suites: dict[str, tuple[str, str, str, dict[str, Any], np.ndarray]] = {
        **seen_attacks,
        **policy_attacks,
        **unseen_attacks,
        **adaptive_attacks,
    }
    detector_eval_rows: list[dict[str, Any]] = []
    for eid, (atk_name, category, norm_name, params, X_adv) in all_suites.items():
        ev_full = det_full.evaluate(X_val, X_adv, sanitizer=sanitizer)
        ev_nodae = det_nodae.evaluate(X_val, X_adv, sanitizer=sanitizer_nodae)
        ev_clf = det_clf.evaluate(X_val, X_adv, sanitizer=sanitizer, predict_proba_fn=_base_proba)
        detector_eval_rows.append(
            {
                "id": eid,
                "attack": atk_name,
                "category": category,
                "norm": norm_name,
                "parameters": params,
                "roc_auc": ev_full["roc_auc"],
                "tpr": ev_full["tpr"],
                "fpr": ev_full["fpr"],
                "precision": ev_full["precision"],
                "f1": ev_full["f1"],
                "confusion_matrix": ev_full["confusion_matrix"],
                "clean_score_mean": ev_full["clean_score_mean"],
                "adv_score_mean": ev_full["adv_score_mean"],
                "roc_curve": ev_full["roc_curve"],
                "ablations": {
                    "nodae_sanitizer_only": {
                        "roc_auc": ev_nodae["roc_auc"],
                        "tpr": ev_nodae["tpr"],
                        "fpr": ev_nodae["fpr"],
                    },
                    "dae_plus_classifier": {
                        "roc_auc": ev_clf["roc_auc"],
                        "tpr": ev_clf["tpr"],
                        "fpr": ev_clf["fpr"],
                    },
                },
            }
        )

    # Evaluate classifier robustness: replayed policy (schema-v1 evaluations), raw stress, and BPDA adaptive.
    evaluations: list[dict[str, Any]] = []
    for slug in ("fgsm_eps0p1", "pgd_eps0p1_i10"):
        if slug not in cohort.replayed_arrays:
            continue
        X_rep = cohort.replayed_arrays[slug]
        atk = "PGD" if slug.startswith("pgd") else "FGSM"
        for mkey, mdl, san_obj, temp in (
            ("cpu_candidate_v1_san_nodae", base_model, sanitizer_nodae, base_temp),
            ("cpu_candidate_v1_san_full", base_model, sanitizer, base_temp),
            ("hardened_v1_san_nodae", hardened_model, sanitizer_nodae, 1.0),
            ("hardened_v1_san_full", hardened_model, sanitizer, 1.0),
        ):
            ev = _eval_sanitized_classifier(
                mdl, san_obj, X_val, y_val, X_adv=X_rep, temperature=temp
            )
            evaluations.append(
                {
                    "id": f"{mkey}_replayed_{slug}",
                    "model": mkey,
                    "attack": atk,
                    "evaluation_type": "replayed_phase1",
                    "norm": "Linf",
                    "parameters": {"replayed_slug": slug, "policy": "18_scalar_features"},
                    "metrics": ev["paired"],
                    "classification": ev["classification"],
                    "runtime_seconds": 0.0,
                }
            )

    # Raw unconstrained stress checks for apples-to-apples comparison with BPDA.
    X_raw_pgd_base = seen_attacks["seen_linf_pgd10_eps0p10"][4]
    ev_raw_pgd_base = evaluate_classifier_on_arrays(
        base_model, X_val, y_val, X_raw_pgd_base, temperature=base_temp
    )
    X_raw_pgd_hard = _batched_linf_attack(
        hardened_model, X_val, y_val, epsilon=0.10, steps=10, step_size=0.01, temperature=1.0
    )
    ev_raw_pgd_hard = evaluate_classifier_on_arrays(
        hardened_model, X_val, y_val, X_raw_pgd_hard, temperature=1.0
    )
    stress_checks: list[dict[str, Any]] = [
        {
            "id": "cpu_candidate_v1_stress_pgd_eps0p1_i10",
            "model": "cpu_candidate_v1",
            "attack": "PGD",
            "evaluation_type": "stress_check_unconstrained",
            "scope": "unconstrained_feature_space_stress_check",
            "norm": "Linf",
            "parameters": {"epsilon": 0.10, "iterations": 10, "step_size": 0.01},
            "metrics": ev_raw_pgd_base["paired"],
            "classification": ev_raw_pgd_base["classification"],
            "runtime_seconds": 0.0,
        },
        {
            "id": "hardened_v1_stress_pgd_eps0p1_i10",
            "model": "hardened_v1",
            "attack": "PGD",
            "evaluation_type": "stress_check_unconstrained",
            "scope": "unconstrained_feature_space_stress_check",
            "norm": "Linf",
            "parameters": {"epsilon": 0.10, "iterations": 10, "step_size": 0.01},
            "metrics": ev_raw_pgd_hard["paired"],
            "classification": ev_raw_pgd_hard["classification"],
            "runtime_seconds": 0.0,
        },
    ]

    # Also measure non-adaptive replayed PGD-10 through sanitizers (to show adaptive drop!).
    ev_nonadp_base_nodae = _eval_sanitized_classifier(
        base_model, sanitizer_nodae, X_val, y_val, X_adv=X_raw_pgd_base, temperature=base_temp
    )
    ev_nonadp_base_full = _eval_sanitized_classifier(
        base_model, sanitizer, X_val, y_val, X_adv=X_raw_pgd_base, temperature=base_temp
    )
    ev_nonadp_hard_full = _eval_sanitized_classifier(
        hardened_model, sanitizer, X_val, y_val, X_adv=X_raw_pgd_hard, temperature=1.0
    )

    ev_bpda_base_nodae = _eval_sanitized_classifier(
        base_model, sanitizer_nodae, X_val, y_val, X_adv=X_bpda_base_nodae, temperature=base_temp
    )
    ev_bpda_base_full = _eval_sanitized_classifier(
        base_model, sanitizer, X_val, y_val, X_adv=X_bpda_base_full, temperature=base_temp
    )
    ev_bpda_hard_full = _eval_sanitized_classifier(
        hardened_model, sanitizer, X_val, y_val, X_adv=X_bpda_hard_full, temperature=1.0
    )

    adaptive_bpda_rows: list[dict[str, Any]] = [
        {
            "id": "bpda_pgd10_base_nodae",
            "model": "cpu_candidate_v1_san_nodae",
            "attack": "BPDA-PGD-10",
            "norm": "Linf",
            "parameters": {"epsilon": 0.10, "iterations": 10, "step_size": 0.02, "ste": True},
            "metrics": ev_bpda_base_nodae["paired"],
            "classification": ev_bpda_base_nodae["classification"],
            "non_adaptive_attacked_accuracy": ev_nonadp_base_nodae["paired"]["attacked_accuracy"],
            "non_adaptive_asr": ev_nonadp_base_nodae["paired"]["attack_success_rate"],
            "detector_tpr": next(
                r["tpr"] for r in detector_eval_rows if r["id"] == "adaptive_bpda_pgd10_base_nodae"
            ),
            "detector_roc_auc": next(
                r["roc_auc"]
                for r in detector_eval_rows
                if r["id"] == "adaptive_bpda_pgd10_base_nodae"
            ),
        },
        {
            "id": "bpda_pgd10_base_full",
            "model": "cpu_candidate_v1_san_full",
            "attack": "BPDA-PGD-10",
            "norm": "Linf",
            "parameters": {"epsilon": 0.10, "iterations": 10, "step_size": 0.02, "ste": True},
            "metrics": ev_bpda_base_full["paired"],
            "classification": ev_bpda_base_full["classification"],
            "non_adaptive_attacked_accuracy": ev_nonadp_base_full["paired"]["attacked_accuracy"],
            "non_adaptive_asr": ev_nonadp_base_full["paired"]["attack_success_rate"],
            "detector_tpr": next(
                r["tpr"] for r in detector_eval_rows if r["id"] == "adaptive_bpda_pgd10_base_full"
            ),
            "detector_roc_auc": next(
                r["roc_auc"]
                for r in detector_eval_rows
                if r["id"] == "adaptive_bpda_pgd10_base_full"
            ),
        },
        {
            "id": "bpda_pgd10_hardened_full",
            "model": "hardened_v1_san_full",
            "attack": "BPDA-PGD-10",
            "norm": "Linf",
            "parameters": {"epsilon": 0.10, "iterations": 10, "step_size": 0.02, "ste": True},
            "metrics": ev_bpda_hard_full["paired"],
            "classification": ev_bpda_hard_full["classification"],
            "non_adaptive_attacked_accuracy": ev_nonadp_hard_full["paired"]["attacked_accuracy"],
            "non_adaptive_asr": ev_nonadp_hard_full["paired"]["attack_success_rate"],
            "detector_tpr": next(
                r["tpr"]
                for r in detector_eval_rows
                if r["id"] == "adaptive_bpda_pgd10_hardened_full"
            ),
            "detector_roc_auc": next(
                r["roc_auc"]
                for r in detector_eval_rows
                if r["id"] == "adaptive_bpda_pgd10_hardened_full"
            ),
        },
    ]

    total_seconds = float(time.perf_counter() - started_all)

    report = build_defense_report(
        sprint=11,
        defense_name="sanitization_and_detector",
        title="Input Sanitizer & Standalone Adversarial Detector",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason="M1 blocked at 92.5778% GPU / 90.9467% CPU operating-validation accuracy (< 93% freeze gate).",
        cohort_size=len(y_val),
        cohort_indices_sha256=cohort.cohort_indices_sha256,
        policy_sha256=policy_sha,
        policy_file_sha256=policy_hashes["policy_file_sha256"],
        policy_feature_count=len(policy.record["features"]),
        source_manifest_sha256=source_manifest_sha,
        epsilons=LOCKED_EPSILONS,
        models=models_section,
        evaluations=evaluations,
        stress_checks=stress_checks,
        training={
            "method": "composable_sanitizer_plus_residual_mlp_detector",
            "sanitizer_train_rows": int(len(X_san_train)),
            "dae_epochs": int(dae_epochs),
            "detector_train_clean_rows": int(len(X_det_tr_clean)),
            "detector_train_adv_rows": int(len(X_det_tr_adv)),
            "detector_cal_clean_rows": int(len(X_det_cal_clean)),
            "detector_cal_adv_rows": int(len(X_det_cal_adv)),
            "target_fpr": float(target_fpr),
            "training_seconds": float(san_fit_seconds + det_full.fit_seconds),
            "history": [],
        },
        runtime={
            "sanitizer_fit_seconds": float(san_fit_seconds),
            "adv_generation_seconds": float(adv_gen_seconds),
            "detector_fit_seconds": float(det_full.fit_seconds),
            "cw_l2_probe_seconds": float(cw_seconds),
            "bpda_seconds": float(bpda_seconds),
            "total_seconds": float(total_seconds),
        },
        notes=[
            DETECTOR_ADVISORY,
            "Sanitizer and detector were fitted exclusively on train-split rows; the locked 256-row operating-validation cohort was never seen during fitting or threshold calibration.",
            "Standalone detector (models/sprint11/detector/) uses sanitizer_only residual features with zero dependency on classifier weights so POST /detect operates independently of the M1 freeze gate.",
            "When models/sprint11/ is absent or invalid, POST /detect returns detector_status='unavailable' and detector_alert=null (never 'clean' or false).",
            "Unconstrained L∞ and BPDA-PGD-10 probes are diagnostic stress checks, not PE-verified executable attacks.",
        ],
    )
    report["sanitizer"] = {
        "version": san_rec["sanitizer_version"],
        "stages": list(san_cfg.stages),
        "config": san_rec["config"],
        "fit_rows": int(len(X_san_train)),
        "fit_seconds": float(san_fit_seconds),
        "dae_history": san_rec["dae_history"],
        "clean_shift_summary_nodae": base_san_nodae_clean["sanitizer_summary"],
        "clean_shift_summary_full": base_san_full_clean["sanitizer_summary"],
    }
    report["detector"] = {
        "version": det_rec["detector_version"],
        "architecture": "detector_mlp",
        "feature_mode": "sanitizer_only",
        "feature_count": int(det_rec["feature_count"]),
        "advisory": DETECTOR_ADVISORY,
        "target_fpr": float(target_fpr),
        "threshold": float(det_full.threshold),
        "calibration_fpr": det_full.calibration_fpr,
        "calibration_tpr": det_full.calibration_tpr,
        "ablation_thresholds": {
            "nodae_sanitizer_only": float(det_nodae.threshold),
            "dae_plus_classifier": float(det_clf.threshold),
        },
        "evaluations": detector_eval_rows,
    }
    report["adaptive_bpda"] = adaptive_bpda_rows
    # Recompute report_id over Sprint 11 identity too for deterministic uniqueness.
    report["report_id"] = hashlib.sha256(
        json.dumps(
            {
                "sprint": report["sprint"],
                "defense": report["defense"],
                "protocol_id": report["protocol_id"],
                "cohort_indices_sha256": cohort.cohort_indices_sha256,
                "policy_sha256": policy_sha,
                "sanitizer_manifest_sha256": san_manifest_sha,
                "models": sorted(models_section.keys()),
                "evaluations": [e["id"] for e in evaluations],
                "detector_evals": [d["id"] for d in detector_eval_rows],
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()

    validate_defense_report(report)
    write_json_atomic(report_path, report)
    _generate_figure(report, figure_path)
    logger.info("Sprint 11 report written to %s in %.2fs", report_path, total_seconds)
    logger.info("Sprint 11 figure written to %s", figure_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sprint 11 sanitizer + detector pipeline")
    parser.add_argument("--sanitizer-train-rows", type=int, default=12000)
    parser.add_argument("--det-train-rows", type=int, default=1800)
    parser.add_argument("--det-cal-rows", type=int, default=450)
    parser.add_argument("--dae-epochs", type=int, default=4)
    parser.add_argument("--target-fpr", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--models-out", type=Path, default=SPRINT11_MODELS_DIR)
    parser.add_argument(
        "--report-out",
        type=Path,
        default=RESULTS_DIR / "defense_sprint11_sanitizer_detector.json",
    )
    parser.add_argument(
        "--figure-out",
        type=Path,
        default=FIGURES_DIR / "sprint11_detector_roc.png",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    report = run_sprint11_pipeline(
        output_models_dir=args.models_out,
        report_path=args.report_out,
        figure_path=args.figure_out,
        sanitizer_train_rows=args.sanitizer_train_rows,
        det_train_per_class=args.det_train_rows,
        det_cal_per_class=args.det_cal_rows,
        dae_epochs=args.dae_epochs,
        target_fpr=args.target_fpr,
        seed=args.seed,
    )
    print(f"Completed Sprint 11 in {report['runtime']['total_seconds']:.2f}s")
    print(
        f"Detector threshold (target FPR {args.target_fpr:.2f}): {report['detector']['threshold']:.4f}"
    )
    for row in report["detector"]["evaluations"]:
        print(
            f"  {row['id']:35s} AUC={row['roc_auc']:.4f} TPR={row['tpr']:.4f} FPR={row['fpr']:.4f}"
        )


if __name__ == "__main__":
    main()

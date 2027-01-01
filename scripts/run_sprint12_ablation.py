"""Sprint 12 full-pipeline assembly, 7+ config ablation & adaptive re-attack (M4).

Reuses saved local bundles from Sprints 4, 9, 10, and 11 READ-ONLY (no retraining)
and evaluates the locked 256-row EMBER2018 operating-validation cohort
(``phase2-ember2018-val256-v1``) across:

1. ``undefended_baseline`` — ``cpu_candidate_v1`` (MLP)
2. ``adv_trained_only`` — ``hardened_v1`` (Madry PGD ``linf_box`` MLP)
3. ``distilled_only`` — ``distilled_student`` (Papernot ``T=20 -> 1``)
4. ``ensemble_only`` — ``ensemble_3_hard`` (``hardened_v1 + tabular_cnn + hist_gbdt`` vote)
5. ``sanitizer_only_nodae`` — ``clip+iqr_clamp+squeeze -> cpu_candidate_v1``
6. ``detector_only`` — ``detector_v1`` sidecar + raw ``cpu_candidate_v1``
7. ``full_stacked_nodae`` — ``sanitizer(no-DAE) -> detector_v1 -> hardened_v1 -> ensemble_3_hard -> result``
8. ``full_stacked_dae`` — ``sanitizer(+DAE) -> detector_v1 -> hardened_v1 -> ensemble_3_hard -> result``

Reports non-adaptive replayed attacks separately from fresh adaptive attacks
(FGSM, PGD-10, logit-margin CW-L2, CNN transfer, and BPDA-PGD-10), computes
per-defense contribution deltas vs ``undefended_baseline``, writes validated
``docs/results/defense_sprint12_comparison_v1.json``, and renders two PNG figures.

All outputs are labeled ``candidate_exploratory`` (M1 blocked < 93% freeze gate).
"""

from __future__ import annotations

import argparse
import logging
import platform
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import torch
from src.config import (
    ADVERSARIAL_DIR,
    FIGURES_DIR,
    MODELS_DIR,
    RESULTS_DIR,
    ROOT,
    SEED,
    SPRINT11_MODELS_DIR,
)
from src.data.preprocessing import write_json_atomic
from src.defenses.adversarial_training import load_hardened_bundle, policy_bounds_tensors
from src.defenses.detector import DETECTOR_ADVISORY, AdversarialDetector
from src.defenses.distillation import load_distilled_bundle
from src.defenses.ensemble import (
    DiverseEnsemble,
    load_cnn_bundle,
    load_gbdt_bundle,
    sklearn_member,
    torch_member,
)
from src.defenses.pipeline import (
    PIPELINE_STAGES,
    VALID_FINAL_LABELS,
    DefensePipeline,
)
from src.defenses.protocol import (
    LOCKED_COHORT_INDICES_SHA256,
    LOCKED_EPSILONS,
    LOCKED_POLICY_RELPATH,
    _batched_linf_attack,
    build_defense_report,
    load_locked_cohort,
    load_reviewed_policy,
)
from src.defenses.sanitizer import InputSanitizer
from src.evaluation.attacks import attack_metrics
from src.evaluation.binary import binary_metrics
from src.evaluation.defense_results import validate_defense_report
from src.models.frozen import FrozenBaseline
from src.utils.seed import set_seed
from torch import nn

logger = logging.getLogger(__name__)


def _masked_policy_pgd(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    mask: torch.Tensor,
    low: torch.Tensor,
    high: torch.Tensor,
    epsilon: float = 0.10,
    steps: int = 10,
    step_size: float = 0.01,
    temperature: float = 1.0,
    sanitizer: InputSanitizer | None = None,
    policy: Any | None = None,
    original_raw: np.ndarray | None = None,
    mean: np.ndarray | None = None,
    scale: np.ndarray | None = None,
) -> np.ndarray:
    """Fast batched 18-feature scalar-policy PGD-10 (with optional BPDA).

    When ``policy``, ``original_raw``, ``mean``, and ``scale`` are supplied,
    every iteration projects through ``FeaturePolicy.project()`` to enforce
    ``integer``, ``nondecreasing``, ``max_increase``, and immutable-coordinate
    invariants (note: committed Sprint 12 JSON predates this enforcement and is
    documented as continuous 18-feature box relaxation under Gate A2).
    """
    proj_args = (policy, original_raw, mean, scale)
    if any(v is not None for v in proj_args) and any(v is None for v in proj_args):
        raise ValueError("policy, original_raw, mean, and scale must all be provided together")
    criterion = nn.BCEWithLogitsLoss()
    was_training = model.training
    model.eval()
    try:
        x0 = torch.from_numpy(np.asarray(X_clean, dtype=np.float32))
        yt = torch.from_numpy(np.asarray(y, dtype=np.float32))
        x = x0.clone()
        for _ in range(steps):
            x = x.detach().requires_grad_(True)
            x_in = sanitizer.sanitize_tensor_bpda(x) if sanitizer is not None else x
            logits = model(x_in).reshape(-1) / temperature
            loss = criterion(logits, yt)
            grad = torch.autograd.grad(loss, x)[0]
            step = step_size * grad.sign() * mask
            x = x.detach() + step
            delta = torch.clamp(x - x0, -epsilon, epsilon) * mask
            x = torch.clamp(x0 + delta, min=low, max=high)
            if policy is not None:
                projected = policy.project(
                    x.detach().numpy(),
                    original_raw,
                    mean,
                    scale,
                    epsilon=epsilon,
                )
                x = torch.from_numpy(np.asarray(projected, dtype=np.float32))
            # Keep immutable coordinates bit-identical to x0.
            x = torch.where(mask > 0.5, x, x0)
        return x.detach().numpy().astype(np.float32)
    finally:
        if was_training:
            model.train()


def _bpda_pgd_attack(
    model: nn.Module,
    sanitizer: InputSanitizer,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    epsilon: float = 0.10,
    steps: int = 10,
    step_size: float = 0.02,
    temperature: float = 1.0,
) -> np.ndarray:
    """Sanitizer-aware adaptive PGD using straight-through BPDA (``dS/dx ≈ I``)."""
    criterion = nn.BCEWithLogitsLoss()
    was_training = model.training
    model.eval()
    try:
        x0 = torch.from_numpy(np.asarray(X_clean, dtype=np.float32))
        yt = torch.from_numpy(np.asarray(y, dtype=np.float32))
        x = x0.clone()
        for _ in range(steps):
            x = x.detach().requires_grad_(True)
            x_san = sanitizer.sanitize_tensor_bpda(x)
            logits = model(x_san).reshape(-1) / temperature
            loss = criterion(logits, yt)
            grad = torch.autograd.grad(loss, x)[0]
            x = x.detach() + step_size * grad.sign()
            delta = torch.clamp(x - x0, -epsilon, epsilon)
            x = x0 + delta
        return x.detach().numpy().astype(np.float32)
    finally:
        if was_training:
            model.train()


def _logit_cw_l2_attack(
    model: nn.Module,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    steps: int = 40,
    lr: float = 0.02,
    c: float = 10.0,
    confidence: float = 0.0,
    max_linf: float = 0.10,
    sanitizer: InputSanitizer | None = None,
) -> np.ndarray:
    """Fast unconstrained logit-margin CW-L2 probe (bypasses softmax saturation)."""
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
            x_cand = x0 + eff_delta
            x_in = sanitizer.sanitize_tensor_bpda(x_cand) if sanitizer is not None else x_cand
            logits = model(x_in).reshape(-1)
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


def _eval_preds_metrics(
    y: np.ndarray,
    clean_scores: np.ndarray,
    adv_scores: np.ndarray | None,
    X_clean: np.ndarray,
    X_adv: np.ndarray | None = None,
    threshold: float = 0.5,
) -> dict[str, Any]:
    y_arr = np.asarray(y, dtype=np.int64)
    clean_cls = binary_metrics(y_arr, clean_scores, threshold)
    clean_preds = (clean_scores >= threshold).astype(np.int64)
    if adv_scores is None or X_adv is None:
        return {"classification": clean_cls}
    adv_cls = binary_metrics(y_arr, adv_scores, threshold)
    adv_preds = (adv_scores >= threshold).astype(np.int64)
    paired = attack_metrics(y_arr, clean_preds, adv_preds, X_clean, X_adv)
    return {"classification": adv_cls, "paired": paired}


def _score_config(
    X: np.ndarray,
    *,
    scorer_fn: Any,
    sanitizer: InputSanitizer | None,
) -> np.ndarray:
    X_in = sanitizer.transform(X) if sanitizer is not None else X
    return np.asarray(scorer_fn(X_in), dtype=np.float64).reshape(-1)


def _label_counts(labels: tuple[str, ...]) -> dict[str, int]:
    c = Counter(labels)
    return {k: int(c.get(k, 0)) for k in ("Malware", "Benign", "Suspicious", "Unavailable")}


def _generate_figures(report: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    bg = "#FAF8F4"
    fg = "#1E1B18"
    muted = "#6E655D"
    grid = "#E5DED3"
    col_clean = "#2C5E6B"
    col_policy = "#8B6F47"
    col_nonadapt = "#4A8B9C"
    col_adapt = "#B8502E"
    col_cw = "#7D4E7A"

    ablation = report["ablation"]
    short_labels = [row["short_label"] for row in ablation]
    n_cfg = len(ablation)
    x = np.arange(n_cfg)

    # Figure 1: Complete 8-config ablation matrix (clean, FPR, policy PGD-10, diag PGD-10/BPDA)
    fig1_path = out_dir / "sprint12_ablation.png"
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(15.5, 5.8), dpi=160, gridspec_kw={"width_ratios": [1.55, 1.0]}
    )
    fig.patch.set_facecolor(bg)
    for ax in (ax1, ax2):
        ax.set_facecolor(bg)
        ax.grid(axis="y", color=grid, linewidth=0.8, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(muted)
        ax.spines["bottom"].set_color(muted)
        ax.tick_params(colors=fg, labelsize=8.5)

    w = 0.21
    clean_vals = [r["clean_accuracy"] * 100.0 for r in ablation]
    policy_vals = [r["adaptive_policy_pgd10_acc"] * 100.0 for r in ablation]
    diag_vals = [r["adaptive_linf_pgd10_acc"] * 100.0 for r in ablation]
    bpda_or_cw = [
        (
            r["adaptive_bpda_pgd10_acc"]
            if r["adaptive_bpda_pgd10_acc"] is not None
            else r["adaptive_cw_l2_logit_acc"]
        )
        * 100.0
        for r in ablation
    ]

    ax1.bar(x - 1.5 * w, clean_vals, w, color=col_clean, label="Clean accuracy", zorder=3)
    ax1.bar(
        x - 0.5 * w,
        policy_vals,
        w,
        color=col_policy,
        label="Adaptive 18-feat policy PGD-10",
        zorder=3,
    )
    ax1.bar(
        x + 0.5 * w, diag_vals, w, color=col_adapt, label="Adaptive diag. PGD-10 (ε=0.10)", zorder=3
    )
    ax1.bar(
        x + 1.5 * w, bpda_or_cw, w, color=col_cw, label="BPDA (san.) / CW-L2 logit probe", zorder=3
    )
    ax1.axhline(
        91.0, color="#1E1B18", linestyle="--", linewidth=1.1, label="M4 91% target", zorder=4
    )
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, rotation=22, ha="right", fontsize=7.8)
    ax1.set_ylim(0, 122)
    ax1.set_ylabel("Accuracy (%)", color=fg, fontsize=10)
    ax1.set_title(
        "A. Ablation accuracy across 8 configurations (n=256)",
        color=fg,
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax1.legend(loc="upper center", fontsize=7.6, frameon=True, facecolor=bg, edgecolor=grid, ncol=2)

    # Panel B: Benign Clean FPR tradeoff
    fpr_vals = [r["benign_fpr"] * 100.0 for r in ablation]
    bar_colors = [
        col_adapt if v > 20.0 else col_policy if v > 10.0 else col_clean for v in fpr_vals
    ]
    bars = ax2.bar(x, fpr_vals, width=0.58, color=bar_colors, zorder=3)
    for bar, val in zip(bars, fpr_vals, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 0.8,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=7.6,
            color=fg,
            fontweight="bold",
        )
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, rotation=22, ha="right", fontsize=7.6)
    ax2.set_ylim(0, max(fpr_vals) + 10)
    ax2.set_ylabel("Benign False Positive Rate (%)", color=fg, fontsize=10)
    ax2.set_title(
        "B. Clean benign FPR tradeoff (n=92 benign)",
        color=fg,
        fontsize=11,
        fontweight="bold",
        pad=10,
    )

    fig.suptitle(
        "Sprint 12 · Complete defense ablation matrix (candidate/exploratory · locked EMBER val256)",
        color=fg,
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.5,
        0.01,
        "M1 blocked at 92.5778% GPU / 90.9467% CPU < 93%. Diagnostic L∞ & CW-L2/BPDA probes are feature-space only (not PE-verified).",
        ha="center",
        fontsize=8.2,
        color=muted,
    )
    fig.subplots_adjust(left=0.055, right=0.98, top=0.86, bottom=0.25, wspace=0.24)
    fig.savefig(fig1_path, facecolor=bg, dpi=160)
    plt.close(fig)

    # Figure 2: Non-adaptive replay vs Adaptive attack gap (highlighting distillation collapse & BPDA)
    fig2_path = out_dir / "sprint12_adaptive_vs_nonadaptive.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 5.6), dpi=160)
    fig.patch.set_facecolor(bg)
    for ax in (ax1, ax2):
        ax.set_facecolor(bg)
        ax.grid(axis="y", color=grid, linewidth=0.8, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(muted)
        ax.spines["bottom"].set_color(muted)
        ax.tick_params(colors=fg, labelsize=8.5)

    non_adapt_linf = [r["non_adaptive_linf_pgd10_acc"] * 100.0 for r in ablation]
    adapt_linf = [
        (
            r["adaptive_bpda_pgd10_acc"]
            if r["adaptive_bpda_pgd10_acc"] is not None
            else r["adaptive_linf_pgd10_acc"]
        )
        * 100.0
        for r in ablation
    ]
    cw_vals = [r["adaptive_cw_l2_logit_acc"] * 100.0 for r in ablation]
    transfer_vals = [r["adaptive_cnn_transfer_pgd10_acc"] * 100.0 for r in ablation]

    w2 = 0.27
    ax1.bar(
        x - w2,
        non_adapt_linf,
        w2,
        color=col_nonadapt,
        label="Non-adaptive replay (base PGD-10)",
        zorder=3,
    )
    ax1.bar(x, adapt_linf, w2, color=col_adapt, label="Adaptive PGD-10 / BPDA (ε=0.10)", zorder=3)
    ax1.bar(x + w2, cw_vals, w2, color=col_cw, label="Adaptive CW-L2 logit probe", zorder=3)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, rotation=22, ha="right", fontsize=7.8)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("Robust accuracy (%)", color=fg, fontsize=10)
    ax1.set_title(
        "A. Non-adaptive replay vs adaptive attacks (L∞ ε=0.10)",
        color=fg,
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax1.legend(loc="upper right", fontsize=7.6, frameon=True, facecolor=bg, edgecolor=grid)

    # Panel B: Adaptive gap (Non-adaptive minus Adaptive) & CNN transfer
    gap_vals = [na - ad for na, ad in zip(non_adapt_linf, adapt_linf, strict=True)]
    bars_g = ax2.bar(
        x - 0.18, gap_vals, 0.36, color=col_adapt, label="Replay − Adaptive gap (pp)", zorder=3
    )
    ax2.bar(
        x + 0.18,
        transfer_vals,
        0.36,
        color=col_clean,
        alpha=0.9,
        label="CNN transfer PGD-10 acc (%)",
        zorder=3,
    )
    for bar, val in zip(bars_g, gap_vals, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            max(val, 0) + 1.0,
            f"{val:+.1f}",
            ha="center",
            va="bottom",
            fontsize=7.3,
            color=fg,
        )
    ax2.axhline(0.0, color=muted, linewidth=0.9)
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, rotation=22, ha="right", fontsize=7.8)
    ax2.set_ylim(min(min(gap_vals) - 8, -5), max(max(gap_vals), max(transfer_vals)) + 16)
    ax2.set_ylabel("Percentage points / Accuracy (%)", color=fg, fontsize=10)
    ax2.set_title(
        "B. Adaptive gap & cross-family CNN transfer accuracy",
        color=fg,
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax2.legend(loc="upper right", fontsize=7.6, frameon=True, facecolor=bg, edgecolor=grid)

    fig.suptitle(
        "Sprint 12 · Adaptive vs non-adaptive evaluation gap (distillation & sanitizer BPDA exposed)",
        color=fg,
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.5,
        0.01,
        "High non-adaptive replay accuracy overstates robustness for differentiable models without adaptive PGD/BPDA/CW-L2 testing.",
        ha="center",
        fontsize=8.2,
        color=muted,
    )
    fig.subplots_adjust(left=0.055, right=0.98, top=0.86, bottom=0.25, wspace=0.22)
    fig.savefig(fig2_path, facecolor=bg, dpi=160)
    plt.close(fig)

    return fig1_path, fig2_path


def run_ablation(
    *,
    baseline_bundle_dir: Path = MODELS_DIR / "sprint4" / "cpu_candidate_v1",
    hardened_bundle_dir: Path = MODELS_DIR / "sprint9" / "hardened_v1",
    cnn_bundle_dir: Path = MODELS_DIR / "sprint10" / "tabular_cnn",
    gbdt_bundle_dir: Path = MODELS_DIR / "sprint10" / "hist_gbdt",
    student_bundle_dir: Path = MODELS_DIR / "sprint10" / "distilled_student",
    sanitizer_dir: Path = SPRINT11_MODELS_DIR / "sanitizer",
    detector_dir: Path = SPRINT11_MODELS_DIR / "detector",
    adv_dataset_dir: Path = ADVERSARIAL_DIR / "ember2018_candidate_v1",
    policy_path: Path = ROOT / LOCKED_POLICY_RELPATH,
    report_out: Path = RESULTS_DIR / "defense_sprint12_comparison_v1.json",
    figures_dir: Path = FIGURES_DIR,
) -> dict[str, Any]:
    started_all = time.perf_counter()
    set_seed(SEED)
    torch.set_num_threads(1)

    logger.info("Loading locked 256-row operating-validation cohort")
    cohort = load_locked_cohort(
        adv_dataset_dir,
        expected_indices_sha256=LOCKED_COHORT_INDICES_SHA256,
        require_replayed=True,
    )
    X_clean = cohort.X_clean
    y = cohort.y
    source_manifest_sha256 = cohort.manifest.get("source_data", {}).get(
        "manifest_sha256"
    ) or cohort.manifest.get("source_manifest_sha256", "0" * 64)

    logger.info("Loading saved local bundles read-only (Sprints 4, 9, 10, 11)")
    baseline = FrozenBaseline(baseline_bundle_dir, require_frozen=False)
    policy, _, policy_hashes = load_reviewed_policy(policy_path, baseline.record["feature_count"])
    mask_t, low_t, high_t = policy_bounds_tensors(policy, baseline.mean, baseline.scale)

    base_model = baseline.model.eval()
    base_temp = float(baseline.record["temperature"])

    hardened_model, _, _, hardened_rec = load_hardened_bundle(hardened_bundle_dir)
    cnn_model, _, _, cnn_rec = load_cnn_bundle(cnn_bundle_dir)
    gbdt_est, _, _, gbdt_rec = load_gbdt_bundle(gbdt_bundle_dir)
    student_model, _, _, student_rec = load_distilled_bundle(student_bundle_dir)

    sanitizer_full, sanitizer_meta = InputSanitizer.load(sanitizer_dir)
    sanitizer_nodae = sanitizer_full.without_dae()
    detector, detector_meta = AdversarialDetector.load(detector_dir)

    # Ensemble members (same Sprint 10 diverse 3-family ensemble).
    m_base = torch_member("cpu_candidate_v1", "mlp", base_model, temperature=base_temp)
    m_hard = torch_member(
        "hardened_v1",
        "mlp_adv_trained",
        hardened_model,
        temperature=float(hardened_rec["temperature"]),
    )
    m_student = torch_member(
        "distilled_student",
        "mlp_distilled_T20",
        student_model,
        temperature=float(student_rec["temperature"]),
    )
    m_cnn = torch_member(
        "tabular_cnn", "cnn_1d", cnn_model, temperature=float(cnn_rec["temperature"])
    )
    m_gbdt = sklearn_member("hist_gbdt", "hist_gbdt", gbdt_est)
    ensemble = DiverseEnsemble([m_hard, m_cnn, m_gbdt])

    def _ens_vote_scores(X_in: np.ndarray) -> np.ndarray:
        return ensemble.hard_vote(X_in, threshold=0.5)["vote_fraction"]

    # Shared non-adaptive replayed arrays (crafted ONCE on baseline / CNN).
    logger.info("Generating shared baseline replay and CNN transfer arrays")
    t_shared = time.perf_counter()
    X_replay_policy_fgsm = cohort.replayed_arrays["fgsm_eps0p1"]
    X_replay_policy_pgd = cohort.replayed_arrays["pgd_eps0p1_i10"]
    X_replay_policy_cw = cohort.replayed_arrays["cw_l2_i20_bs3"]
    X_replay_base_linf_pgd10 = _batched_linf_attack(
        base_model, X_clean, y, epsilon=0.10, steps=10, step_size=0.01, temperature=base_temp
    )
    X_cnn_transfer_pgd10 = _batched_linf_attack(
        cnn_model,
        X_clean,
        y,
        epsilon=0.10,
        steps=10,
        step_size=0.01,
        temperature=float(cnn_rec["temperature"]),
    )
    shared_gen_seconds = float(time.perf_counter() - t_shared)

    # Pre-craft adaptive attacks against each target model family (with and without sanitizer BPDA).
    logger.info("Running adaptive FGSM, PGD-10, 18-feat policy PGD-10, CW-L2 logit & BPDA probes")
    t_adapt = time.perf_counter()

    # Baseline raw
    X_base_fgsm = _batched_linf_attack(
        base_model, X_clean, y, epsilon=0.10, steps=1, step_size=0.10, temperature=base_temp
    )
    X_base_pgd10 = X_replay_base_linf_pgd10
    X_base_policy_pgd10 = _masked_policy_pgd(
        base_model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.10,
        steps=10,
        temperature=base_temp,
        policy=policy,
        original_raw=cohort.X_raw,
        mean=baseline.mean,
        scale=baseline.scale,
    )
    X_base_cw = _logit_cw_l2_attack(base_model, X_clean, y, steps=40, max_linf=0.10)

    # Hardened raw
    h_temp = float(hardened_rec["temperature"])
    X_hard_fgsm = _batched_linf_attack(
        hardened_model, X_clean, y, epsilon=0.10, steps=1, step_size=0.10, temperature=h_temp
    )
    X_hard_pgd10 = _batched_linf_attack(
        hardened_model, X_clean, y, epsilon=0.10, steps=10, step_size=0.01, temperature=h_temp
    )
    X_hard_policy_pgd10 = _masked_policy_pgd(
        hardened_model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.10,
        steps=10,
        temperature=h_temp,
        policy=policy,
        original_raw=cohort.X_raw,
        mean=baseline.mean,
        scale=baseline.scale,
    )
    X_hard_cw = _logit_cw_l2_attack(hardened_model, X_clean, y, steps=40, max_linf=0.10)

    # Distilled student raw
    s_temp = float(student_rec["temperature"])
    X_stud_fgsm = _batched_linf_attack(
        student_model, X_clean, y, epsilon=0.10, steps=1, step_size=0.10, temperature=s_temp
    )
    X_stud_pgd10 = _batched_linf_attack(
        student_model, X_clean, y, epsilon=0.10, steps=10, step_size=0.01, temperature=s_temp
    )
    X_stud_policy_pgd10 = _masked_policy_pgd(
        student_model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.10,
        steps=10,
        temperature=s_temp,
        policy=policy,
        original_raw=cohort.X_raw,
        mean=baseline.mean,
        scale=baseline.scale,
    )
    X_stud_cw = _logit_cw_l2_attack(student_model, X_clean, y, steps=40, max_linf=0.10)

    # Sanitizer-aware BPDA attacks
    X_base_nodae_bpda = _bpda_pgd_attack(
        base_model,
        sanitizer_nodae,
        X_clean,
        y,
        epsilon=0.10,
        steps=10,
        step_size=0.02,
        temperature=base_temp,
    )
    X_base_nodae_bpda_policy = _masked_policy_pgd(
        base_model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.10,
        steps=10,
        temperature=base_temp,
        sanitizer=sanitizer_nodae,
        policy=policy,
        original_raw=cohort.X_raw,
        mean=baseline.mean,
        scale=baseline.scale,
    )
    X_base_nodae_bpda_cw = _logit_cw_l2_attack(
        base_model, X_clean, y, steps=40, max_linf=0.10, sanitizer=sanitizer_nodae
    )

    X_hard_nodae_bpda = _bpda_pgd_attack(
        hardened_model,
        sanitizer_nodae,
        X_clean,
        y,
        epsilon=0.10,
        steps=10,
        step_size=0.02,
        temperature=h_temp,
    )
    X_hard_nodae_bpda_policy = _masked_policy_pgd(
        hardened_model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.10,
        steps=10,
        temperature=h_temp,
        sanitizer=sanitizer_nodae,
        policy=policy,
        original_raw=cohort.X_raw,
        mean=baseline.mean,
        scale=baseline.scale,
    )
    X_hard_nodae_bpda_cw = _logit_cw_l2_attack(
        hardened_model, X_clean, y, steps=40, max_linf=0.10, sanitizer=sanitizer_nodae
    )

    X_hard_full_bpda = _bpda_pgd_attack(
        hardened_model,
        sanitizer_full,
        X_clean,
        y,
        epsilon=0.10,
        steps=10,
        step_size=0.02,
        temperature=h_temp,
    )
    X_hard_full_bpda_policy = _masked_policy_pgd(
        hardened_model,
        X_clean,
        y,
        mask=mask_t,
        low=low_t,
        high=high_t,
        epsilon=0.10,
        steps=10,
        temperature=h_temp,
        sanitizer=sanitizer_full,
        policy=policy,
        original_raw=cohort.X_raw,
        mean=baseline.mean,
        scale=baseline.scale,
    )
    X_hard_full_bpda_cw = _logit_cw_l2_attack(
        hardened_model, X_clean, y, steps=40, max_linf=0.10, sanitizer=sanitizer_full
    )
    adapt_gen_seconds = float(time.perf_counter() - t_adapt)

    # Assemble the 8 real DefensePipeline instances
    configs: list[dict[str, Any]] = [
        {
            "id": "undefended_baseline",
            "short_label": "1. Undef.\nBase",
            "label": "Undefended baseline (cpu_candidate_v1)",
            "architecture": "mlp",
            "role": "baseline",
            "model_version": baseline.record.get("model_version", "cpu_candidate_v1"),
            "sanitizer": None,
            "has_detector": False,
            "scorer": m_base.predict_proba,
            "pipeline": DefensePipeline(
                classifier=m_base,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="undefended_baseline",
            ),
            "attacks": {
                "fgsm": X_base_fgsm,
                "linf_pgd10": X_base_pgd10,
                "policy_pgd10": X_base_policy_pgd10,
                "cw_l2": X_base_cw,
                "bpda": None,
            },
            "adaptive_note": "Direct white-box gradients on cpu_candidate_v1.",
        },
        {
            "id": "adv_trained_only",
            "short_label": "2. Adv.\nTrain (S9)",
            "label": "Adversarial training only (hardened_v1)",
            "architecture": "mlp_adv_trained",
            "role": "single_defense",
            "model_version": hardened_rec.get("model_version", "hardened_v1"),
            "sanitizer": None,
            "has_detector": False,
            "scorer": m_hard.predict_proba,
            "pipeline": DefensePipeline(
                classifier=m_hard,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="adv_trained_only",
            ),
            "attacks": {
                "fgsm": X_hard_fgsm,
                "linf_pgd10": X_hard_pgd10,
                "policy_pgd10": X_hard_policy_pgd10,
                "cw_l2": X_hard_cw,
                "bpda": None,
            },
            "adaptive_note": "Direct white-box gradients on hardened_v1.",
        },
        {
            "id": "distilled_only",
            "short_label": "3. Distill.\n(T=20→1)",
            "label": "Defensive distillation only (T=20→1 student)",
            "architecture": "mlp_distilled_T20",
            "role": "single_defense",
            "model_version": student_rec.get("model_version", "distilled_student_v1"),
            "sanitizer": None,
            "has_detector": False,
            "scorer": m_student.predict_proba,
            "pipeline": DefensePipeline(
                classifier=m_student,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="distilled_only",
            ),
            "attacks": {
                "fgsm": X_stud_fgsm,
                "linf_pgd10": X_stud_pgd10,
                "policy_pgd10": X_stud_policy_pgd10,
                "cw_l2": X_stud_cw,
                "bpda": None,
            },
            "adaptive_note": "Direct white-box gradients + raw logit CW-L2 bypasses softmax saturation.",
        },
        {
            "id": "ensemble_only",
            "short_label": "4. Ensem.\n(3-fam.)",
            "label": "Diverse ensemble only (hardened_v1 + CNN + HistGBDT vote)",
            "architecture": "ensemble_hard_vote_3",
            "role": "single_defense",
            "model_version": "ensemble_3_hard_v1",
            "sanitizer": None,
            "has_detector": False,
            "scorer": _ens_vote_scores,
            "pipeline": DefensePipeline(
                classifier=m_hard,
                ensemble=ensemble,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=True,
                use_ensemble_for_label=True,
                pipeline_id="ensemble_only",
            ),
            "attacks": {
                "fgsm": X_hard_fgsm,
                "linf_pgd10": X_hard_pgd10,
                "policy_pgd10": X_hard_policy_pgd10,
                "cw_l2": X_hard_cw,
                "bpda": None,
            },
            "adaptive_note": "Proxy white-box on hardened_v1 member + CNN transfer (HistGBDT non-differentiable).",
        },
        {
            "id": "sanitizer_only_nodae",
            "short_label": "5. Sanit.\n(no-DAE)",
            "label": "Sanitizer only (clip+iqr+squeeze → cpu_candidate_v1)",
            "architecture": "sanitizer_nodae_mlp",
            "role": "single_defense",
            "model_version": "sanitizer_v1_nodae+cpu_candidate_v1",
            "sanitizer": sanitizer_nodae,
            "has_detector": False,
            "scorer": m_base.predict_proba,
            "pipeline": DefensePipeline(
                classifier=m_base,
                sanitizer=sanitizer_nodae,
                enable_sanitizer=True,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="sanitizer_only_nodae",
            ),
            "attacks": {
                "fgsm": X_base_fgsm,
                "linf_pgd10": X_base_nodae_bpda,
                "policy_pgd10": X_base_nodae_bpda_policy,
                "cw_l2": X_base_nodae_bpda_cw,
                "bpda": X_base_nodae_bpda,
            },
            "adaptive_note": "BPDA straight-through PGD-10 (dS/dx ≈ I) through no-DAE sanitizer.",
        },
        {
            "id": "detector_only",
            "short_label": "6. Detect.\n(sidecar)",
            "label": "Detector only (detector_v1 sidecar + raw cpu_candidate_v1)",
            "architecture": "detector_sidecar_mlp",
            "role": "single_defense",
            "model_version": "detector_v1+cpu_candidate_v1",
            "sanitizer": None,
            "has_detector": True,
            "scorer": m_base.predict_proba,
            "pipeline": DefensePipeline(
                classifier=m_base,
                detector=detector,
                detector_sanitizer=sanitizer_full,
                enable_sanitizer=False,
                enable_detector=True,
                enable_ensemble=False,
                pipeline_id="detector_only",
            ),
            "attacks": {
                "fgsm": X_base_fgsm,
                "linf_pgd10": X_base_pgd10,
                "policy_pgd10": X_base_policy_pgd10,
                "cw_l2": X_base_cw,
                "bpda": None,
            },
            "adaptive_note": "Detector flags anomalous residual structure separately; does not alter classifier verdict.",
        },
        {
            "id": "full_stacked_nodae",
            "short_label": "7. Stacked\n(no-DAE)",
            "label": "Full stacked pipeline (no-DAE sanitizer → det → hardened → ens)",
            "architecture": "pipeline_stacked_nodae",
            "role": "stacked_pipeline",
            "model_version": "full_pipeline_nodae_v1",
            "sanitizer": sanitizer_nodae,
            "has_detector": True,
            "scorer": _ens_vote_scores,
            "pipeline": DefensePipeline(
                classifier=m_hard,
                sanitizer=sanitizer_nodae,
                detector=detector,
                detector_sanitizer=sanitizer_full,
                ensemble=ensemble,
                enable_sanitizer=True,
                enable_detector=True,
                enable_ensemble=True,
                use_ensemble_for_label=True,
                pipeline_id="full_stacked_nodae",
            ),
            "attacks": {
                "fgsm": X_hard_fgsm,
                "linf_pgd10": X_hard_nodae_bpda,
                "policy_pgd10": X_hard_nodae_bpda_policy,
                "cw_l2": X_hard_nodae_bpda_cw,
                "bpda": X_hard_nodae_bpda,
            },
            "adaptive_note": "BPDA through no-DAE sanitizer to hardened_v1 surrogate + detector full-residual sidecar + 3-family vote.",
        },
        {
            "id": "full_stacked_dae",
            "short_label": "8. Stacked\n(+DAE)",
            "label": "Full stacked pipeline (+DAE sanitizer → det → hardened → ens)",
            "architecture": "pipeline_stacked_dae",
            "role": "stacked_pipeline",
            "model_version": "full_pipeline_dae_v1",
            "sanitizer": sanitizer_full,
            "has_detector": True,
            "scorer": _ens_vote_scores,
            "pipeline": DefensePipeline(
                classifier=m_hard,
                sanitizer=sanitizer_full,
                detector=detector,
                detector_sanitizer=sanitizer_full,
                ensemble=ensemble,
                enable_sanitizer=True,
                enable_detector=True,
                enable_ensemble=True,
                use_ensemble_for_label=True,
                pipeline_id="full_stacked_dae",
            ),
            "attacks": {
                "fgsm": X_hard_fgsm,
                "linf_pgd10": X_hard_full_bpda,
                "policy_pgd10": X_hard_full_bpda_policy,
                "cw_l2": X_hard_full_bpda_cw,
                "bpda": X_hard_full_bpda,
            },
            "adaptive_note": "BPDA through full 4-stage (+DAE) sanitizer to hardened_v1 surrogate + detector + 3-family vote.",
        },
    ]

    models_section: dict[str, dict[str, Any]] = {}
    evaluations: list[dict[str, Any]] = []
    stress_checks: list[dict[str, Any]] = []
    adaptive_bpda_rows: list[dict[str, Any]] = []
    ablation_rows: list[dict[str, Any]] = []
    pipeline_benchmarks: dict[str, Any] = {}

    base_clean_acc: float | None = None
    base_benign_fpr: float | None = None
    base_policy_acc: float | None = None
    base_linf_acc: float | None = None

    for cfg in configs:
        cid = cfg["id"]
        san: InputSanitizer | None = cfg["sanitizer"]
        scorer = cfg["scorer"]
        pipe: DefensePipeline = cfg["pipeline"]
        atks = cfg["attacks"]

        logger.info("Evaluating config: %s", cid)
        clean_scores = _score_config(X_clean, scorer_fn=scorer, sanitizer=san)
        clean_ev = _eval_preds_metrics(y, clean_scores, None, X_clean)
        clean_cls = clean_ev["classification"]
        models_section[cid] = {
            "model_version": cfg["model_version"],
            "architecture": cfg["architecture"],
            "role": cfg["role"],
            "clean_metrics": clean_cls,
        }
        evaluations.append(
            {
                "id": f"{cid}_clean",
                "model": cid,
                "attack": "clean",
                "evaluation_type": "clean",
                "norm": "none",
                "classification": clean_cls,
                "runtime_seconds": 0.0,
            }
        )

        # Non-adaptive replays
        rep_pol_fgsm_scores = _score_config(X_replay_policy_fgsm, scorer_fn=scorer, sanitizer=san)
        rep_pol_pgd_scores = _score_config(X_replay_policy_pgd, scorer_fn=scorer, sanitizer=san)
        rep_pol_cw_scores = _score_config(X_replay_policy_cw, scorer_fn=scorer, sanitizer=san)
        rep_linf_pgd_scores = _score_config(
            X_replay_base_linf_pgd10, scorer_fn=scorer, sanitizer=san
        )

        ev_rep_pol_pgd = _eval_preds_metrics(
            y, clean_scores, rep_pol_pgd_scores, X_clean, X_replay_policy_pgd
        )
        ev_rep_pol_fgsm = _eval_preds_metrics(
            y, clean_scores, rep_pol_fgsm_scores, X_clean, X_replay_policy_fgsm
        )
        ev_rep_pol_cw = _eval_preds_metrics(
            y, clean_scores, rep_pol_cw_scores, X_clean, X_replay_policy_cw
        )
        ev_rep_linf_pgd = _eval_preds_metrics(
            y, clean_scores, rep_linf_pgd_scores, X_clean, X_replay_base_linf_pgd10
        )

        evaluations.append(
            {
                "id": f"{cid}_replayed_pgd_eps0p1_i10",
                "model": cid,
                "attack": "PGD-10 (replayed Phase 1)",
                "evaluation_type": "replayed_phase1",
                "norm": "Linf",
                "parameters": {"epsilon": 0.1, "iterations": 10},
                "metrics": ev_rep_pol_pgd["paired"],
                "classification": ev_rep_pol_pgd["classification"],
                "runtime_seconds": 0.0,
            }
        )
        evaluations.append(
            {
                "id": f"{cid}_replayed_fgsm_eps0p1",
                "model": cid,
                "attack": "FGSM (replayed Phase 1)",
                "evaluation_type": "replayed_phase1",
                "norm": "Linf",
                "parameters": {"epsilon": 0.1},
                "metrics": ev_rep_pol_fgsm["paired"],
                "classification": ev_rep_pol_fgsm["classification"],
                "runtime_seconds": 0.0,
            }
        )
        evaluations.append(
            {
                "id": f"{cid}_replayed_cw_l2",
                "model": cid,
                "attack": "CW-L2 (replayed Phase 1)",
                "evaluation_type": "replayed_phase1",
                "norm": "L2",
                "parameters": {"iterations": 20, "binary_search_steps": 3},
                "metrics": ev_rep_pol_cw["paired"],
                "classification": ev_rep_pol_cw["classification"],
                "runtime_seconds": 0.0,
            }
        )

        # Adaptive attacks
        ad_pol_pgd_scores = _score_config(atks["policy_pgd10"], scorer_fn=scorer, sanitizer=san)
        ad_fgsm_scores = _score_config(atks["fgsm"], scorer_fn=scorer, sanitizer=san)
        ad_linf_pgd_scores = _score_config(atks["linf_pgd10"], scorer_fn=scorer, sanitizer=san)
        ad_cw_scores = _score_config(atks["cw_l2"], scorer_fn=scorer, sanitizer=san)
        ad_cnn_scores = _score_config(X_cnn_transfer_pgd10, scorer_fn=scorer, sanitizer=san)

        ev_ad_pol_pgd = _eval_preds_metrics(
            y, clean_scores, ad_pol_pgd_scores, X_clean, atks["policy_pgd10"]
        )
        ev_ad_fgsm = _eval_preds_metrics(y, clean_scores, ad_fgsm_scores, X_clean, atks["fgsm"])
        ev_ad_linf_pgd = _eval_preds_metrics(
            y, clean_scores, ad_linf_pgd_scores, X_clean, atks["linf_pgd10"]
        )
        ev_ad_cw = _eval_preds_metrics(y, clean_scores, ad_cw_scores, X_clean, atks["cw_l2"])
        ev_ad_cnn = _eval_preds_metrics(
            y, clean_scores, ad_cnn_scores, X_clean, X_cnn_transfer_pgd10
        )

        evaluations.append(
            {
                "id": f"{cid}_adaptive_policy_pgd_eps0p1_i10",
                "model": cid,
                "attack": "PGD-10 (adaptive 18-feat policy)",
                "evaluation_type": "adaptive_policy",
                "norm": "Linf",
                "parameters": {"epsilon": 0.1, "iterations": 10},
                "metrics": ev_ad_pol_pgd["paired"],
                "classification": ev_ad_pol_pgd["classification"],
                "runtime_seconds": 0.0,
            }
        )
        stress_checks.append(
            {
                "id": f"{cid}_stress_pgd_eps0p1_i10",
                "model": cid,
                "attack": "PGD-10 (adaptive linfs / BPDA)"
                if atks["bpda"] is not None
                else "PGD-10 (adaptive linf_box)",
                "evaluation_type": "stress_check_unconstrained",
                "norm": "Linf",
                "parameters": {"epsilon": 0.1, "iterations": 10},
                "metrics": ev_ad_linf_pgd["paired"],
                "classification": ev_ad_linf_pgd["classification"],
                "runtime_seconds": 0.0,
            }
        )
        stress_checks.append(
            {
                "id": f"{cid}_stress_cw_l2_logit",
                "model": cid,
                "attack": "CW-L2 logit-margin probe",
                "evaluation_type": "stress_check_unconstrained",
                "norm": "L2",
                "parameters": {"steps": 40, "c": 10.0, "max_linf": 0.1},
                "metrics": ev_ad_cw["paired"],
                "classification": ev_ad_cw["classification"],
                "runtime_seconds": 0.0,
            }
        )

        # Detector metrics (standalone full-residual sidecar where enabled)
        det_tpr_pgd10: float | None = None
        det_fpr_clean: float | None = None
        det_auc_pgd10: float | None = None
        if cfg["has_detector"]:
            det_ev = detector.evaluate(X_clean, atks["linf_pgd10"], sanitizer=sanitizer_full)
            det_tpr_pgd10 = float(det_ev["tpr"])
            det_fpr_clean = float(det_ev["fpr"])
            det_auc_pgd10 = float(det_ev["roc_auc"])

        # BPDA explicit row when sanitizer is active
        bpda_acc: float | None = None
        if atks["bpda"] is not None:
            bpda_acc = float(ev_ad_linf_pgd["paired"]["attacked_accuracy"])
            adaptive_bpda_rows.append(
                {
                    "id": f"bpda_{cid}",
                    "model": cid,
                    "attack": "BPDA-PGD-10 (ε=0.10)",
                    "non_adaptive_attacked_accuracy": float(
                        ev_rep_linf_pgd["paired"]["attacked_accuracy"]
                    ),
                    "metrics": ev_ad_linf_pgd["paired"],
                    "classification": ev_ad_linf_pgd["classification"],
                    "detector_roc_auc": det_auc_pgd10,
                    "detector_tpr": det_tpr_pgd10,
                }
            )

        # Execute real DefensePipeline on clean + primary adaptive attack for timings & label mix
        clean_pipe = pipe.run(X_clean)
        adv_pipe = pipe.run(atks["linf_pgd10"])
        assert clean_pipe.is_ok and adv_pipe.is_ok, f"Pipeline failed unexpectedly for {cid}"
        pipeline_benchmarks[cid] = {
            "clean_duration_ms": clean_pipe.total_duration_ms,
            "clean_ms_per_sample": clean_pipe.total_duration_ms / len(X_clean),
            "adv_duration_ms": adv_pipe.total_duration_ms,
            "clean_label_counts": _label_counts(clean_pipe.final_labels),
            "adv_label_counts": _label_counts(adv_pipe.final_labels),
            "stage_statuses": [s.to_dict() for s in clean_pipe.stage_statuses],
            "versions": clean_pipe.versions,
        }

        clean_acc = float(clean_cls["accuracy"])
        benign_fpr = float(clean_cls["false_positive_rate"])
        pol_acc = float(ev_ad_pol_pgd["paired"]["attacked_accuracy"])
        linf_acc = float(ev_ad_linf_pgd["paired"]["attacked_accuracy"])
        non_adapt_pol = float(ev_rep_pol_pgd["paired"]["attacked_accuracy"])
        non_adapt_linf = float(ev_rep_linf_pgd["paired"]["attacked_accuracy"])

        if cid == "undefended_baseline":
            base_clean_acc = clean_acc
            base_benign_fpr = benign_fpr
            base_policy_acc = pol_acc
            base_linf_acc = linf_acc

        assert (
            base_clean_acc is not None
            and base_benign_fpr is not None
            and base_policy_acc is not None
            and base_linf_acc is not None
        )
        ablation_rows.append(
            {
                "id": cid,
                "short_label": cfg["short_label"],
                "label": cfg["label"],
                "role": cfg["role"],
                "clean_accuracy": clean_acc,
                "clean_f1": float(clean_cls["f1"]),
                "benign_fpr": benign_fpr,
                "clean_confusion_matrix": clean_cls["confusion_matrix"],
                "non_adaptive_policy_pgd10_acc": non_adapt_pol,
                "non_adaptive_linf_pgd10_acc": non_adapt_linf,
                "adaptive_policy_pgd10_acc": pol_acc,
                "adaptive_fgsm_eps0p1_acc": float(ev_ad_fgsm["paired"]["attacked_accuracy"]),
                "adaptive_linf_pgd10_acc": linf_acc,
                "adaptive_linf_pgd10_cm": ev_ad_linf_pgd["classification"]["confusion_matrix"],
                "adaptive_cw_l2_logit_acc": float(ev_ad_cw["paired"]["attacked_accuracy"]),
                "adaptive_cnn_transfer_pgd10_acc": float(ev_ad_cnn["paired"]["attacked_accuracy"]),
                "adaptive_bpda_pgd10_acc": bpda_acc,
                "adaptive_gap_linf_pp": (
                    non_adapt_linf - (bpda_acc if bpda_acc is not None else linf_acc)
                )
                * 100.0,
                "detector_auc_pgd10": det_auc_pgd10,
                "detector_tpr_pgd10": det_tpr_pgd10,
                "detector_fpr_clean": det_fpr_clean,
                "pipeline_latency_ms_per_sample": clean_pipe.total_duration_ms / len(X_clean),
                "clean_label_counts": _label_counts(clean_pipe.final_labels),
                "adv_label_counts": _label_counts(adv_pipe.final_labels),
                "adaptive_note": cfg["adaptive_note"],
                "deltas": {
                    "clean_acc_pp": (clean_acc - base_clean_acc) * 100.0,
                    "benign_fpr_pp": (benign_fpr - base_benign_fpr) * 100.0,
                    "adaptive_policy_pgd10_pp": (pol_acc - base_policy_acc) * 100.0,
                    "adaptive_linf_pgd10_pp": (linf_acc - base_linf_acc) * 100.0,
                },
            }
        )

    # Evaluate M4 91% target checkpoint honestly
    target = 0.91
    best_policy = max(ablation_rows, key=lambda r: r["adaptive_policy_pgd10_acc"])
    best_linf = max(ablation_rows, key=lambda r: r["adaptive_linf_pgd10_acc"])
    best_stacked_nodae = next(r for r in ablation_rows if r["id"] == "full_stacked_nodae")
    best_stacked_dae = next(r for r in ablation_rows if r["id"] == "full_stacked_dae")
    checkpoint_m4 = {
        "target_robust_accuracy": target,
        "primary_policy_best_id": best_policy["id"],
        "primary_policy_best_acc": best_policy["adaptive_policy_pgd10_acc"],
        "primary_policy_met": bool(best_policy["adaptive_policy_pgd10_acc"] >= target),
        "diagnostic_linf_best_id": best_linf["id"],
        "diagnostic_linf_best_acc": best_linf["adaptive_linf_pgd10_acc"],
        "diagnostic_linf_met": bool(best_linf["adaptive_linf_pgd10_acc"] >= target),
        "stacked_nodae_linf_acc": best_stacked_nodae["adaptive_linf_pgd10_acc"],
        "stacked_dae_linf_acc": best_stacked_dae["adaptive_linf_pgd10_acc"],
        "status": "mixed_policy_met_linf_below_target"
        if (
            best_policy["adaptive_policy_pgd10_acc"] >= target
            and best_linf["adaptive_linf_pgd10_acc"] < target
        )
        else ("target_met" if best_linf["adaptive_linf_pgd10_acc"] >= target else "below_target"),
        "recommendation": (
            "Narrow scope to EMBER2018 single-domain hardening: keep adversarial training (hardened_v1) "
            "as the primary robust classifier, keep no-DAE sanitization for clean FPR preservation, "
            "and use standalone detector_v1 for dense-perturbation alerting (separating Malware vs Suspicious). "
            "Drop distillation from the defense stack (fails adaptive CW-L2/PGD-10). "
            "Do not ship 4-epoch DAE on the default classification path until retrained to cut clean FPR."
        ),
    }

    total_seconds = float(time.perf_counter() - started_all)
    report = build_defense_report(
        sprint=12,
        defense_name="full_pipeline_ablation",
        title="Sprint 12 · Integrated defense pipeline & 8-configuration ablation (Milestone M4)",
        evidence_stage="candidate_exploratory",
        baseline_frozen=False,
        candidate_reason=(
            "M1 blocked at 92.5778% GPU / 90.9467% CPU operating-validation accuracy (< 93% freeze gate); "
            "all Sprint 12 comparisons reuse candidate/exploratory bundles with official test unopened."
        ),
        cohort_size=len(y),
        cohort_indices_sha256=cohort.cohort_indices_sha256,
        policy_sha256=policy_hashes["policy_sha256"],
        policy_file_sha256=policy_hashes["policy_file_sha256"],
        policy_feature_count=len(policy.record["features"]),
        source_manifest_sha256=source_manifest_sha256,
        epsilons=LOCKED_EPSILONS,
        models=models_section,
        evaluations=evaluations,
        stress_checks=stress_checks,
        training={
            "method": "reused_saved_bundles_no_retraining",
            "reused_bundles": [
                "models/sprint4/cpu_candidate_v1",
                "models/sprint9/hardened_v1",
                "models/sprint10/tabular_cnn",
                "models/sprint10/hist_gbdt",
                "models/sprint10/distilled_student",
                "models/sprint11/sanitizer",
                "models/sprint11/detector",
            ],
        },
        runtime={
            "device": "cpu",
            "threads": 1,
            "python_version": platform.python_version(),
            "torch_version": torch.__version__,
            "numpy_version": np.__version__,
            "shared_attack_seconds": shared_gen_seconds,
            "adaptive_attack_seconds": adapt_gen_seconds,
            "total_seconds": total_seconds,
        },
        notes=[
            "All 8 configurations reuse saved Sprint 4-11 bundles read-only on the exact locked 256-row operating-validation cohort.",
            "Ensemble/stacked adaptive attacks optimize gradients against the differentiable hardened_v1 member (+ BPDA when sanitized); HistGBDT is non-differentiable.",
            "In full_stacked_nodae, the classifier & ensemble receive no-DAE sanitized inputs (clip+iqr+squeeze) to preserve clean FPR, while detector_v1 extracts residuals from the full 4-stage sanitizer it was trained on.",
            "Detector alerts never alter classifier_verdict to Malware; benign-classified samples with detector_alert=True surface final_label='Suspicious' with explicit advisory.",
            "policy_sha256 is the canonical JSON policy digest (matching Sprint 9/10 and the adversarial manifest); policy_file_sha256 records the raw policy file SHA-256. Historical Sprint 11/12 reports stored the file digest under policy_sha256 (see docs/phase2_evaluation_protocol.md).",
        ],
    )
    report["pipeline"] = {
        "stages": list(PIPELINE_STAGES),
        "final_labels": sorted(VALID_FINAL_LABELS),
        "advisory": DETECTOR_ADVISORY,
        "failure_mode": "fail_closed_unavailable",
        "benchmarks": pipeline_benchmarks,
    }
    report["sanitizer"] = {
        "version": sanitizer_meta.get("sanitizer_version", sanitizer_full.version),
        "stages": list(sanitizer_full.config.stages),
        "fit_rows": int(sanitizer_meta.get("fit_rows", sanitizer_full.fit_rows)),
        "fit_seconds": float(sanitizer_meta.get("fit_seconds", sanitizer_full.fit_seconds)),
        "clean_shift_summary_nodae": InputSanitizer.summary(
            X_clean, sanitizer_nodae.transform(X_clean)
        ),
        "clean_shift_summary_full": InputSanitizer.summary(
            X_clean, sanitizer_full.transform(X_clean)
        ),
    }
    detector_eval_rows = []
    for det_id, det_attack, det_cat, det_adv in (
        (
            "det_full_stacked_nodae_bpda",
            "BPDA-PGD-10 (no-DAE, hardened)",
            "adaptive_sanitizer_aware",
            X_hard_nodae_bpda,
        ),
        (
            "det_full_stacked_dae_bpda",
            "BPDA-PGD-10 (+DAE, hardened)",
            "adaptive_sanitizer_aware",
            X_hard_full_bpda,
        ),
        (
            "det_hardened_cw_l2_logit",
            "CW-L2 logit-margin (hardened)",
            "unseen_attack_family",
            X_hard_cw,
        ),
        (
            "det_policy_pgd10_hardened",
            "18-feat policy PGD-10 (hardened)",
            "policy_scalar_18feat",
            X_hard_policy_pgd10,
        ),
    ):
        det_metrics = detector.evaluate(X_clean, det_adv, sanitizer=sanitizer_full)
        detector_eval_rows.append(
            {
                "id": det_id,
                "attack": det_attack,
                "category": det_cat,
                "roc_auc": float(det_metrics["roc_auc"]),
                "tpr": float(det_metrics["tpr"]),
                "fpr": float(det_metrics["fpr"]),
            }
        )
    report["detector"] = {
        "version": detector_meta.get("detector_version", detector.version),
        "feature_mode": detector.config.feature_mode,
        "feature_count": len(detector.feature_names),
        "threshold": float(detector.threshold),
        "target_fpr": float(detector.config.target_fpr),
        "calibration_fpr": detector.calibration_fpr,
        "calibration_tpr": detector.calibration_tpr,
        "advisory": DETECTOR_ADVISORY,
        "evaluations": detector_eval_rows,
    }
    report["adaptive_bpda"] = adaptive_bpda_rows
    report["ablation"] = ablation_rows
    report["checkpoint_m4"] = checkpoint_m4

    validate_defense_report(report)
    write_json_atomic(report_out, report)
    fig1, fig2 = _generate_figures(report, figures_dir)
    logger.info("Saved report %s and figures %s, %s (%.2fs)", report_out, fig1, fig2, total_seconds)
    return report


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Run Sprint 12 integrated pipeline ablation (M4)")
    parser.add_argument(
        "--report-out", type=Path, default=RESULTS_DIR / "defense_sprint12_comparison_v1.json"
    )
    parser.add_argument("--figures-dir", type=Path, default=FIGURES_DIR)
    args = parser.parse_args()
    run_ablation(report_out=args.report_out, figures_dir=args.figures_dir)


if __name__ == "__main__":
    main()

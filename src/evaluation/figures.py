"""Publication figures rendered from committed, measured research artifacts.

Every function here draws exactly one chart per PNG in a shared light academic
style, so the same figure is produced whether it is called by an experiment
runner right after a measurement or re-rendered later from ``docs/results``.
Nothing in this module measures anything; it only visualizes recorded values.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# Published figure identifiers (without ``.png``), grouped by producer.
SPRINT9_FIGURES = ("sprint9_policy_protocol", "sprint9_linf_stress")
SPRINT10_FIGURES = (
    "sprint10_model_families",
    "sprint10_transfer_heatmap",
    "sprint10_distillation",
)
SPRINT11_FIGURES = ("sprint11_sanitizer_clean_accuracy", "sprint11_bpda_robustness")
SPRINT12_FIGURES = (
    "sprint12_ablation_accuracy",
    "sprint12_ablation_fpr",
    "sprint12_replay_vs_adaptive",
    "sprint12_adaptive_gap",
    "sprint12_cnn_transfer",
)
ART_FIGURES = ("art_accuracy_vs_eps",)
CICIDS_HISTOGRAM_FEATURES = {
    "Flow Duration": ("data_cicids_hist_flow_duration", "Flow duration", "µs"),
    "Flow Bytes/s": ("data_cicids_hist_flow_bytes", "Flow bytes per second", "bytes/s"),
    "Flow Packets/s": ("data_cicids_hist_flow_packets", "Flow packets per second", "packets/s"),
}
CICIDS_FIGURES = (
    "data_cicids_class_counts",
    "data_cicids_per_file",
    *(name for name, _, _ in CICIDS_HISTOGRAM_FEATURES.values()),
)
PHASE1_GPU_FIGURES = (
    "phase1_ember_models",
    "phase1_ember_attacks_n1000",
)
PHASE2_CICIDS_FIGURES = (
    "phase2_cicids_splits_baselines",
    "phase2_cicids_at_robustness",
    "phase2_cicids_transfer_heatmap",
    "phase2_cicids_distillation",
    "phase2_cicids_detector_auc",
    "phase2_cicids_ablation_labels",
    "phase2_cicids_ablation_fpr",
    "phase2_cicids_replay_vs_adaptive",
)
PUBLISHED_FIGURES = (
    *ART_FIGURES,
    *CICIDS_FIGURES,
    *PHASE1_GPU_FIGURES,
    *PHASE2_CICIDS_FIGURES,
)

# Light academic palette (colorblind-distinguishable hues, muted saturation).
INK = "#1F2328"
MUTED = "#5F6B7A"
GRID = "#E6E8EB"
SPINE = "#C9CED6"
BLUE = "#2F5D8A"
RED = "#C0533A"
GOLD = "#D4952B"
TEAL = "#3C8D84"
PURPLE = "#7A5C99"
GRAY = "#A3ACB9"

_FONT_CANDIDATES = ("Inter", "Adwaita Sans", "Noto Sans", "Ubuntu Sans", "DejaVu Sans")
_DPI = 200


def _pyplot():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _font_family() -> list[str]:
    from matplotlib import font_manager

    installed = {entry.name for entry in font_manager.fontManager.ttflist}
    family = [name for name in _FONT_CANDIDATES if name in installed]
    return family or ["DejaVu Sans"]


def _rc() -> dict[str, Any]:
    return {
        "font.family": _font_family(),
        "font.size": 10,
        "axes.edgecolor": SPINE,
        "axes.labelcolor": INK,
        "axes.labelsize": 10,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.facecolor": "#FFFFFF",
        "axes.axisbelow": True,
        "figure.facecolor": "#FFFFFF",
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.labelcolor": INK,
        "ytick.labelcolor": INK,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "legend.frameon": False,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "svg.fonttype": "none",
    }


def _figure(plt, size: tuple[float, float] = (8.0, 4.6)):
    fig, ax = plt.subplots(figsize=size, dpi=_DPI)
    return fig, ax


def _titles(ax, title: str, subtitle: str | None = None) -> None:
    ax.set_title(
        title,
        loc="left",
        fontsize=13,
        fontweight="semibold",
        color=INK,
        pad=26 if subtitle else 12,
    )
    if subtitle:
        ax.text(
            0.0,
            1.025,
            subtitle,
            transform=ax.transAxes,
            fontsize=9.2,
            color=MUTED,
            ha="left",
            va="bottom",
        )


def _percent_axis(ax, top: float = 100.0, headroom: float = 14.0) -> None:
    ax.set_ylim(0, top + headroom)
    ax.set_yticks(np.arange(0, top + 0.1, 20 if top >= 60 else 10))
    ax.yaxis.set_major_formatter(_percent_formatter())
    ax.grid(True, axis="y")


def _percent_formatter():
    from matplotlib.ticker import FuncFormatter

    return FuncFormatter(lambda value, _pos: f"{value:.0f}%")


def _bar_labels(ax, bars, values: Sequence[float], fmt: str = "{:.1f}%", size: float = 8.0):
    for bar, value in zip(bars, values, strict=True):
        if value is None or (isinstance(value, float) and math.isnan(value)):
            continue
        ax.annotate(
            fmt.format(value),
            (bar.get_x() + bar.get_width() / 2.0, bar.get_height()),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=size,
            color=INK,
        )


def _top_legend(ax, ncol: int) -> None:
    ax.legend(loc="upper center", ncol=ncol, bbox_to_anchor=(0.5, 1.0), handlelength=1.2)


def _save(fig, path: Path) -> Path:
    plt = _pyplot()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=_DPI, bbox_inches="tight", pad_inches=0.22, facecolor="#FFFFFF")
    plt.close(fig)
    logger.info("Wrote figure %s", path)
    return path


def _pct(value: float | None) -> float:
    return float("nan") if value is None else float(value) * 100.0


def _cohort(report: Mapping[str, Any]) -> int | None:
    return (report.get("protocol") or {}).get("cohort_size")


def _cohort_note(report: Mapping[str, Any]) -> str:
    size = _cohort(report)
    return f"EMBER2018 validation cohort (n = {size})" if size else "EMBER2018 validation cohort"


def _stress_value(
    report: Mapping[str, Any], model: str, attack: str, epsilon: float, metric: str
) -> float:
    for row in report.get("stress_checks", []):
        if (
            row.get("model") == model
            and row.get("attack") == attack
            and abs(row["parameters"]["epsilon"] - epsilon) < 1e-9
        ):
            return _pct(row["metrics"].get(metric))
    return float("nan")


# ---------------------------------------------------------------------------
# Sprint 9 · adversarial training
# ---------------------------------------------------------------------------


def _sprint9_eval(report, model: str, kind: str, attack: str, epsilon: float | None = None):
    for row in report.get("evaluations", []):
        if row.get("model") != model or row.get("evaluation_type") != kind:
            continue
        if row.get("attack") != attack:
            continue
        if epsilon is not None and abs(row["parameters"].get("epsilon", -1) - epsilon) > 1e-9:
            continue
        return _pct(row["metrics"]["attacked_accuracy"])
    return float("nan")


def render_sprint9_figures(report: Mapping[str, Any], out_dir: Path) -> list[Path]:
    """Baseline vs. adversarially trained MLP (policy protocol) and L∞ stress curves."""
    plt = _pyplot()
    out_dir = Path(out_dir)
    base, hard = "cpu_candidate_v1", "hardened_v1"
    models = report["models"]
    paths: list[Path] = []

    with plt.rc_context(_rc()):
        base_clean = _pct(models[base]["clean_metrics"]["accuracy"])
        hard_clean = _pct(models[hard]["clean_metrics"]["accuracy"])
        base_fpr = _pct(models[base]["clean_metrics"].get("false_positive_rate") or 0.0)
        hard_fpr = _pct(models[hard]["clean_metrics"].get("false_positive_rate") or 0.0)
        base_pgd = _sprint9_eval(report, base, "replayed_phase1", "PGD", 0.1)
        base_cw = _sprint9_eval(report, base, "replayed_phase1", "CW-L2")
        hard_replay = _sprint9_eval(report, hard, "replayed_phase1", "PGD", 0.1)
        hard_adaptive = _sprint9_eval(report, hard, "adaptive_policy", "PGD", 0.1)
        hard_cw = _sprint9_eval(report, hard, "held_out_cw_l2", "CW-L2")
        fallback = lambda value, default: default if math.isnan(value) else value  # noqa: E731
        categories = [
            "Clean\naccuracy",
            "Replayed\nPGD (ε = 0.1)",
            "Adaptive\nPGD (ε = 0.1)",
            "Held-out\nCW-L2",
            "Benign FPR\n(lower is better)",
        ]
        base_vals = [
            base_clean,
            fallback(base_pgd, base_clean),
            fallback(base_pgd, base_clean),
            fallback(base_cw, base_clean),
            base_fpr,
        ]
        hard_vals = [
            hard_clean,
            fallback(hard_replay, hard_clean),
            fallback(hard_adaptive, hard_clean),
            fallback(hard_cw, hard_clean),
            hard_fpr,
        ]
        fig, ax = _figure(plt, (8.6, 4.8))
        x = np.arange(len(categories))
        width = 0.36
        bars_b = ax.bar(x - width / 2, base_vals, width, color=RED, label="Baseline MLP")
        bars_h = ax.bar(x + width / 2, hard_vals, width, color=BLUE, label="Adversarially trained")
        _bar_labels(ax, bars_b, base_vals)
        _bar_labels(ax, bars_h, hard_vals)
        ax.axvline(len(categories) - 1.5, color=SPINE, linewidth=0.9, linestyle=(0, (3, 3)))
        ax.set_xticks(x, categories)
        ax.set_ylabel("Rate (%)")
        _percent_axis(ax)
        _top_legend(ax, 2)
        _titles(
            ax,
            "Baseline vs. adversarially trained detector",
            f"18-feature scalar policy protocol · {_cohort_note(report)}",
        )
        paths.append(_save(fig, out_dir / "sprint9_policy_protocol.png"))

        fig, ax = _figure(plt, (8.0, 4.8))
        for model, color, name, clean in (
            (base, RED, "Baseline", base_clean),
            (hard, BLUE, "Adversarially trained", hard_clean),
        ):
            for attack, style, marker in (("PGD", "-", "s"), ("FGSM", "--", "o")):
                points = sorted(
                    (row["parameters"]["epsilon"], _pct(row["metrics"]["attacked_accuracy"]))
                    for row in report.get("stress_checks", [])
                    if row.get("model") == model and row.get("attack") == attack
                )
                if not points:
                    continue
                xs, ys = zip(*points, strict=True)
                label = f"{name} · {'PGD-10' if attack == 'PGD' else 'FGSM'}"
                ax.plot(
                    [0.0, *xs],
                    [clean, *ys],
                    linestyle=style,
                    marker=marker,
                    color=color,
                    linewidth=2.2 if attack == "PGD" else 1.5,
                    markersize=6 if attack == "PGD" else 5,
                    alpha=1.0 if attack == "PGD" else 0.75,
                    label=label,
                )
                if attack == "PGD":
                    ax.annotate(
                        f"{ys[-1]:.1f}%",
                        (xs[-1], ys[-1]),
                        xytext=(8, 0),
                        textcoords="offset points",
                        va="center",
                        fontsize=8.5,
                        color=color,
                        fontweight="semibold",
                    )
        ax.set_xlabel("Perturbation budget ε (standardized L∞)")
        ax.set_ylabel("Accuracy (%)")
        ax.set_ylim(0, 100)
        ax.yaxis.set_major_formatter(_percent_formatter())
        ax.grid(True)
        ax.margins(x=0.08)
        ax.legend(loc="lower left")
        _titles(
            ax,
            "Accuracy under unconstrained L∞ attacks",
            f"Diagnostic stress test over all 2,381 features · {_cohort_note(report)}",
        )
        paths.append(_save(fig, out_dir / "sprint9_linf_stress.png"))
    return paths


# ---------------------------------------------------------------------------
# Sprint 10 · ensemble & distillation
# ---------------------------------------------------------------------------

_MODEL_LABELS = {
    "cpu_candidate_v1": "Baseline\nMLP",
    "hardened_v1": "Adv.-trained\nMLP",
    "hardened_mlp": "Adv.-trained MLP",
    "tabular_cnn": "Tabular\nCNN",
    "hist_gbdt": "Hist.\nGBDT",
    "ensemble_3_hard": "Ensemble\n(hard vote)",
    "ensemble_3_soft": "Ensemble\n(soft mean)",
    "distilled_teacher": "Distillation\nteacher",
    "distilled_student": "Distillation\nstudent",
}


def _model_label(key: str, *, single_line: bool = False) -> str:
    label = _MODEL_LABELS.get(key, key)
    return label.replace("\n", " ") if single_line else label


def render_sprint10_figures(report: Mapping[str, Any], out_dir: Path) -> list[Path]:
    """Model-family comparison, 3×3 transfer heatmap and distillation check."""
    plt = _pyplot()
    out_dir = Path(out_dir)
    models = report["models"]
    paths: list[Path] = []

    with plt.rc_context(_rc()):
        keys = [
            key
            for key in (
                "cpu_candidate_v1",
                "hardened_v1",
                "tabular_cnn",
                "hist_gbdt",
                "ensemble_3_hard",
                "ensemble_3_soft",
                "distilled_teacher",
                "distilled_student",
            )
            if key in models
        ]
        clean = [_pct(models[k]["clean_metrics"]["accuracy"]) for k in keys]
        fpr = [_pct(models[k]["clean_metrics"].get("false_positive_rate") or 0.0) for k in keys]
        pgd = [_stress_value(report, k, "PGD", 0.1, "attacked_accuracy") for k in keys]
        fig, ax = _figure(plt, (11.0, 5.0))
        x = np.arange(len(keys))
        width = 0.26
        series = (
            (clean, BLUE, "Clean accuracy", -width),
            (fpr, RED, "Benign false-positive rate", 0.0),
            (pgd, GOLD, "Accuracy under PGD-10 (ε = 0.10)", width),
        )
        for values, color, label, offset in series:
            plotted = [0.0 if math.isnan(v) else v for v in values]
            bars = ax.bar(x + offset, plotted, width, color=color, label=label)
            _bar_labels(ax, bars, values, fmt="{:.0f}", size=7.6)
            for bar, value in zip(bars, values, strict=True):
                if math.isnan(value):
                    ax.text(
                        bar.get_x() + bar.get_width() / 2.0,
                        1.5,
                        "n/a",
                        ha="center",
                        va="bottom",
                        fontsize=7.2,
                        color=MUTED,
                    )
        ax.set_xticks(x, [_model_label(k) for k in keys])
        ax.set_ylabel("Rate (%)")
        _percent_axis(ax)
        _top_legend(ax, 3)
        _titles(
            ax,
            "Clean performance and robustness by model family",
            f"{_cohort_note(report)} · PGD-10 is an unconstrained L∞ diagnostic · "
            "n/a = not differentiable",
        )
        paths.append(_save(fig, out_dir / "sprint10_model_families.png"))

        matrix = report["transfer_matrices"]["unconstrained_pgd_eps0p1"]
        sources, targets = matrix["sources"], matrix["targets"]
        grid = np.full((len(sources), len(targets)), np.nan)
        for r, row in enumerate(matrix["matrix"]):
            for c, cell in enumerate(row):
                if cell.get("status") == "measured" and cell.get("attack_success_rate") is not None:
                    grid[r, c] = cell["attack_success_rate"] * 100.0
        from matplotlib.colors import LinearSegmentedColormap

        cmap = LinearSegmentedColormap.from_list(
            "arsm_reds", ["#FFFFFF", "#F3C7B8", RED, "#7A2414"]
        )
        cmap.set_bad("#F1F2F4")
        fig, ax = _figure(plt, (6.6, 5.4))
        image = ax.imshow(np.ma.masked_invalid(grid), cmap=cmap, vmin=0, vmax=100)
        for r in range(len(sources)):
            for c in range(len(targets)):
                cell = matrix["matrix"][r][c]
                if cell.get("status") != "measured" or math.isnan(grid[r, c]):
                    text, color, weight = "n/a\nnot differentiable", MUTED, "normal"
                else:
                    kind = "white-box" if cell.get("is_white_box") else "transfer"
                    value = grid[r, c]
                    text = f"{value:.1f}%\n{kind}"
                    color = "#FFFFFF" if value >= 55 else INK
                    weight = "semibold"
                ax.text(
                    c,
                    r,
                    text,
                    ha="center",
                    va="center",
                    fontsize=9,
                    color=color,
                    fontweight=weight,
                    linespacing=1.4,
                )
        ax.set_xticks(range(len(targets)), [_model_label(t, single_line=True) for t in targets])
        ax.set_yticks(range(len(sources)), [_model_label(s, single_line=True) for s in sources])
        ax.set_xlabel("Target model")
        ax.set_ylabel("Attack crafted on")
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_xticks(np.arange(-0.5, len(targets), 1), minor=True)
        ax.set_yticks(np.arange(-0.5, len(sources), 1), minor=True)
        ax.grid(which="minor", color="#FFFFFF", linewidth=2.5)
        ax.tick_params(which="minor", length=0)
        colorbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
        colorbar.outline.set_visible(False)
        colorbar.ax.yaxis.set_major_formatter(_percent_formatter())
        colorbar.set_label("Attack success rate", color=INK)
        _titles(
            ax, "Attack transfer within the ensemble", "PGD-10, L∞ ε = 0.10 · attack success rate"
        )
        paths.append(_save(fig, out_dir / "sprint10_transfer_heatmap.png"))

        distillation = report["distillation"]
        probes = distillation["logit_cw_l2_probes"]
        d_keys = [
            k for k in ("cpu_candidate_v1", "distilled_teacher", "distilled_student") if k in probes
        ]
        pgd_asr = [
            0.0 if math.isnan(v) else v
            for v in (_stress_value(report, k, "PGD", 0.1, "attack_success_rate") for k in d_keys)
        ]
        cw_asr = [_pct(probes[k]["metrics"].get("attack_success_rate") or 0.0) for k in d_keys]
        fig, ax = _figure(plt, (7.2, 4.8))
        x = np.arange(len(d_keys))
        width = 0.34
        bars1 = ax.bar(x - width / 2, pgd_asr, width, color=GOLD, label="PGD-10 (ε = 0.10)")
        bars2 = ax.bar(x + width / 2, cw_asr, width, color=PURPLE, label="Logit-space CW-L2")
        _bar_labels(ax, bars1, pgd_asr)
        _bar_labels(ax, bars2, cw_asr)
        ax.set_xticks(x, [_model_label(k) for k in d_keys])
        ax.set_ylabel("Attack success rate (%)")
        _percent_axis(ax)
        _top_legend(ax, 2)
        temperature = distillation.get("train_temperature")
        note = f"Soft targets at T = {temperature:g}, evaluated at T = 1" if temperature else ""
        _titles(ax, "Attack success against distilled models", note or None)
        paths.append(_save(fig, out_dir / "sprint10_distillation.png"))
    return paths


# ---------------------------------------------------------------------------
# Sprint 11 · sanitizer & BPDA
# ---------------------------------------------------------------------------


def render_sprint11_figures(report: Mapping[str, Any], out_dir: Path) -> list[Path]:
    """Sanitizer clean-accuracy cost and sanitizer-aware BPDA robustness."""
    plt = _pyplot()
    out_dir = Path(out_dir)
    models = report["models"]
    paths: list[Path] = []

    def acc(key: str) -> float:
        return _pct(models[key]["clean_metrics"]["accuracy"])

    with plt.rc_context(_rc()):
        groups = ["Baseline MLP", "Adversarially trained MLP"]
        raw = [acc("cpu_candidate_v1"), acc("hardened_v1")]
        nodae = [acc("cpu_candidate_v1_san_nodae"), acc("hardened_v1_san_nodae")]
        dae = [acc("cpu_candidate_v1_san_full"), acc("hardened_v1_san_full")]
        fig, ax = _figure(plt, (7.6, 4.8))
        x = np.arange(len(groups))
        width = 0.25
        for values, color, label, offset in (
            (raw, BLUE, "No sanitizer", -width),
            (nodae, GOLD, "Sanitizer (clip + IQR + squeeze)", 0.0),
            (dae, PURPLE, "Sanitizer + denoising autoencoder", width),
        ):
            bars = ax.bar(x + offset, values, width, color=color, label=label)
            _bar_labels(ax, bars, values)
        ax.set_xticks(x, groups)
        ax.set_ylabel("Clean accuracy (%)")
        _percent_axis(ax, headroom=22)
        ax.legend(loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.0))
        _titles(ax, "Clean accuracy with input sanitization", _cohort_note(report))
        paths.append(_save(fig, out_dir / "sprint11_sanitizer_clean_accuracy.png"))

        bpda = {row["id"]: row for row in report.get("adaptive_bpda", [])}
        raw_pgd = _stress_value(report, "cpu_candidate_v1", "PGD", 0.1, "attacked_accuracy")
        entries = [
            ("Baseline MLP\n(no defense)", raw_pgd, GRAY),
            ("Baseline +\nsanitizer", None, BLUE),
            ("Baseline +\nsanitizer + DAE", None, BLUE),
            ("Adv.-trained +\nsanitizer + DAE", None, BLUE),
        ]
        ids = [None, "bpda_pgd10_base_nodae", "bpda_pgd10_base_full", "bpda_pgd10_hardened_full"]
        labels, values, colors = [], [], []
        for (label, value, color), key in zip(entries, ids, strict=True):
            if key is not None:
                row = bpda.get(key)
                value = _pct(row["metrics"]["attacked_accuracy"]) if row else float("nan")
            labels.append(label)
            values.append(0.0 if value is None or math.isnan(value) else value)
            colors.append(color)
        fig, ax = _figure(plt, (7.6, 4.8))
        bars = ax.bar(np.arange(len(labels)), values, 0.58, color=colors)
        _bar_labels(ax, bars, values)
        ax.set_xticks(np.arange(len(labels)), labels)
        ax.set_ylabel("Robust accuracy (%)")
        _percent_axis(ax, headroom=8)
        _titles(
            ax,
            "Robust accuracy under sanitizer-aware BPDA",
            f"BPDA-PGD-10, L∞ ε = 0.10 · {_cohort_note(report)}",
        )
        paths.append(_save(fig, out_dir / "sprint11_bpda_robustness.png"))
    return paths


# ---------------------------------------------------------------------------
# Sprint 12 · ablation & adaptive evaluation
# ---------------------------------------------------------------------------

_CONFIG_LABELS = {
    "undefended_baseline": "Undefended\nbaseline",
    "adv_trained_only": "Adversarial\ntraining",
    "distilled_only": "Defensive\ndistillation",
    "ensemble_only": "Diverse\nensemble",
    "sanitizer_only_nodae": "Input\nsanitizer",
    "detector_only": "Adversarial\ndetector",
    "full_stacked_nodae": "Full stack\n(no DAE)",
    "full_stacked_dae": "Full stack\n(with DAE)",
}


def _config_labels(ablation: Iterable[Mapping[str, Any]]) -> list[str]:
    return [_CONFIG_LABELS.get(row["id"], row.get("short_label", row["id"])) for row in ablation]


def _benign_count(report: Mapping[str, Any]) -> int | None:
    for model in (report.get("models") or {}).values():
        matrix = (model.get("clean_metrics") or {}).get("confusion_matrix")
        if matrix:
            return int(sum(matrix[0]))
    return None


def _group_separators(ax, count: int) -> None:
    for boundary in np.arange(0.5, count - 0.5, 1.0):
        ax.axvline(boundary, color=GRID, linewidth=0.8, zorder=0)


def render_sprint12_figures(report: Mapping[str, Any], out_dir: Path) -> list[Path]:
    """Eight-configuration ablation (accuracy, FPR) and adaptive-evaluation charts."""
    plt = _pyplot()
    out_dir = Path(out_dir)
    ablation = report["ablation"]
    labels = _config_labels(ablation)
    x = np.arange(len(ablation))
    paths: list[Path] = []

    def first(row: Mapping[str, Any], *keys: str) -> float:
        for key in keys:
            if row.get(key) is not None:
                return _pct(row[key])
        return float("nan")

    with plt.rc_context(_rc()):
        clean = [_pct(r["clean_accuracy"]) for r in ablation]
        policy = [_pct(r["adaptive_policy_pgd10_acc"]) for r in ablation]
        linf = [_pct(r["adaptive_linf_pgd10_acc"]) for r in ablation]
        strongest = [
            first(r, "adaptive_bpda_pgd10_acc", "adaptive_cw_l2_logit_acc") for r in ablation
        ]
        fig, ax = _figure(plt, (12.0, 5.2))
        width = 0.2
        for values, color, label, offset in (
            (clean, BLUE, "Clean accuracy", -1.5 * width),
            (policy, TEAL, "Policy PGD-10 (18 features)", -0.5 * width),
            (linf, GOLD, "PGD-10, L∞ ε = 0.10", 0.5 * width),
            (strongest, PURPLE, "BPDA or logit CW-L2", 1.5 * width),
        ):
            ax.bar(
                x + offset,
                [0.0 if math.isnan(v) else v for v in values],
                width,
                color=color,
                label=label,
            )
        target = (report.get("checkpoint_m4") or {}).get("target_accuracy")
        target_pct = _pct(target) if isinstance(target, float) and target <= 1 else 91.0
        ax.axhline(target_pct, color=INK, linewidth=1.0, linestyle=(0, (4, 3)), zorder=4)
        ax.text(
            len(ablation) - 0.45,
            target_pct + 1.2,
            f"M4 target ({target_pct:.0f}%)",
            ha="right",
            va="bottom",
            fontsize=8.4,
            color=INK,
        )
        _group_separators(ax, len(ablation))
        ax.set_xticks(x, labels)
        ax.set_xlim(-0.55, len(ablation) - 0.45)
        ax.set_ylabel("Accuracy (%)")
        _percent_axis(ax)
        _top_legend(ax, 4)
        _titles(
            ax,
            "Accuracy across the eight defense configurations",
            f"{_cohort_note(report)} · all attacks adapt to the evaluated configuration",
        )
        paths.append(_save(fig, out_dir / "sprint12_ablation_accuracy.png"))

        fpr = [_pct(r["benign_fpr"]) for r in ablation]
        colors = [RED if v > 20 else GOLD if v > 10 else BLUE for v in fpr]
        fig, ax = _figure(plt, (10.0, 4.6))
        bars = ax.bar(x, fpr, 0.58, color=colors)
        _bar_labels(ax, bars, fpr)
        ax.set_xticks(x, labels)
        ax.set_ylabel("Benign false-positive rate (%)")
        top = max(10.0, math.ceil((max(fpr) + 5) / 10) * 10)
        ax.set_ylim(0, top + 6)
        ax.set_yticks(np.arange(0, top + 0.1, 10))
        ax.yaxis.set_major_formatter(_percent_formatter())
        ax.grid(True, axis="y")
        benign = _benign_count(report)
        _titles(
            ax,
            "False alarms on benign files",
            f"Lower is better · {benign} benign rows in the validation cohort"
            if benign
            else "Lower is better",
        )
        paths.append(_save(fig, out_dir / "sprint12_ablation_fpr.png"))

        replay = [_pct(r["non_adaptive_linf_pgd10_acc"]) for r in ablation]
        adaptive = [
            first(r, "adaptive_bpda_pgd10_acc", "adaptive_linf_pgd10_acc") for r in ablation
        ]
        cw = [_pct(r["adaptive_cw_l2_logit_acc"]) for r in ablation]
        fig, ax = _figure(plt, (12.0, 5.2))
        width = 0.26
        for values, color, label, offset in (
            (replay, GRAY, "Replayed (non-adaptive) PGD-10", -width),
            (adaptive, RED, "Adaptive PGD-10 / BPDA", 0.0),
            (cw, PURPLE, "Adaptive logit CW-L2", width),
        ):
            ax.bar(x + offset, values, width, color=color, label=label)
        _group_separators(ax, len(ablation))
        ax.set_xticks(x, labels)
        ax.set_xlim(-0.55, len(ablation) - 0.45)
        ax.set_ylabel("Robust accuracy (%)")
        _percent_axis(ax)
        _top_legend(ax, 3)
        _titles(
            ax,
            "Replayed vs. adaptive attacks",
            f"L∞ ε = 0.10 · {_cohort_note(report)}",
        )
        paths.append(_save(fig, out_dir / "sprint12_replay_vs_adaptive.png"))

        gap = [na - ad for na, ad in zip(replay, adaptive, strict=True)]
        fig, ax = _figure(plt, (10.0, 4.4))
        bars = ax.bar(x, gap, 0.58, color=[RED if v > 0 else GRAY for v in gap])
        _bar_labels(ax, bars, gap, fmt="{:+.1f} pp")
        ax.axhline(0, color=SPINE, linewidth=0.9)
        ax.set_xticks(x, labels)
        ax.set_ylabel("Accuracy drop (percentage points)")
        ax.set_ylim(min(0.0, min(gap) - 1.5), max(gap) * 1.25 + 1.0)
        ax.grid(True, axis="y")
        _titles(
            ax,
            "Robustness overstated by non-adaptive evaluation",
            "Replayed minus adaptive PGD-10 accuracy · larger gap = more overstated",
        )
        paths.append(_save(fig, out_dir / "sprint12_adaptive_gap.png"))

        transfer = [_pct(r["adaptive_cnn_transfer_pgd10_acc"]) for r in ablation]
        fig, ax = _figure(plt, (10.0, 4.6))
        bars = ax.bar(x, transfer, 0.58, color=TEAL)
        _bar_labels(ax, bars, transfer)
        ax.set_xticks(x, labels)
        ax.set_ylabel("Accuracy (%)")
        _percent_axis(ax, headroom=8)
        _titles(
            ax,
            "Accuracy under cross-family transfer attack",
            "PGD-10 crafted on the Tabular CNN, L∞ ε = 0.10 (black-box to each configuration)",
        )
        paths.append(_save(fig, out_dir / "sprint12_cnn_transfer.png"))
    return paths


# ---------------------------------------------------------------------------
# ART MNIST toolchain check
# ---------------------------------------------------------------------------


def render_art_accuracy_figure(table: Sequence[Mapping[str, float]], out_dir: Path) -> Path:
    """MNIST FGSM/PGD accuracy-vs-ε curve from the ART quickstart run."""
    plt = _pyplot()
    with plt.rc_context(_rc()):
        eps = [row["eps"] for row in table]
        fig, ax = _figure(plt, (7.4, 4.6))
        for key, color, marker, label, y_offset in (
            ("fgsm_acc", BLUE, "o", "FGSM", 6),
            ("pgd_acc", RED, "s", "PGD", -6),
        ):
            values = [row[key] * 100.0 for row in table]
            ax.plot(
                eps, values, marker=marker, color=color, linewidth=2.2, markersize=6, label=label
            )
            ax.annotate(
                f"{values[-1]:.1f}%",
                (eps[-1], values[-1]),
                xytext=(8, y_offset),
                textcoords="offset points",
                va="center",
                fontsize=8.5,
                color=color,
                fontweight="semibold",
            )
        ax.set_xlabel("Perturbation budget ε (L∞, pixel scale 0–1)")
        ax.set_ylabel("Accuracy (%)")
        ax.set_ylim(0, 100)
        ax.yaxis.set_major_formatter(_percent_formatter())
        ax.grid(True)
        ax.margins(x=0.08)
        ax.legend(loc="upper right")
        _titles(ax, "MNIST accuracy under FGSM and PGD", "Adversarial Robustness Toolbox check")
        return _save(fig, Path(out_dir) / "art_accuracy_vs_eps.png")


# ---------------------------------------------------------------------------
# CIC-IDS-2017 EDA
# ---------------------------------------------------------------------------

_CICIDS_FAMILIES = (
    ("Benign", BLUE, lambda name: name == "BENIGN"),
    ("DoS / DDoS", RED, lambda name: name.startswith(("DoS", "DDoS"))),
    ("Reconnaissance", TEAL, lambda name: name == "PortScan"),
    ("Brute force", GOLD, lambda name: "Patator" in name),
    ("Web attack", PURPLE, lambda name: name.startswith("Web Attack")),
    ("Other", GRAY, lambda name: True),
)


def _cicids_family(name: str) -> tuple[str, str]:
    for family, color, match in _CICIDS_FAMILIES:
        if match(name):
            return family, color
    return "Other", GRAY


def _compact_count(value: float) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M".replace(".0M", "M")
    if value >= 1_000:
        return f"{value / 1_000:.0f}k"
    return f"{value:.0f}"


def render_cicids_class_counts(class_counts: Mapping[str, int], out_dir: Path) -> Path:
    """Sorted, family-colored class distribution on a readable log axis."""
    plt = _pyplot()
    from matplotlib.patches import Patch
    from matplotlib.ticker import FuncFormatter, LogLocator

    items = sorted(class_counts.items(), key=lambda item: item[1])
    total = sum(class_counts.values())
    with plt.rc_context(_rc()):
        fig, ax = _figure(plt, (9.0, 6.0))
        names = [name.replace("Web Attack - ", "Web attack · ") for name, _ in items]
        counts = [count for _, count in items]
        colors = [_cicids_family(name)[1] for name, _ in items]
        y = np.arange(len(items))
        ax.barh(y, counts, 0.68, color=colors)
        for pos, count in zip(y, counts, strict=True):
            share = count / total * 100.0 if total else 0.0
            share_text = f"{share:.2f}%" if share >= 0.01 else "<0.01%"
            ax.text(
                count * 1.18,
                pos,
                f"{count:,}  ({share_text})",
                va="center",
                fontsize=8.4,
                color=INK,
            )
        ax.set_yticks(y, names)
        ax.set_xscale("log")
        ax.set_xlim(5, max(counts) * 30)
        ax.xaxis.set_major_locator(LogLocator(base=10))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: _compact_count(v)))
        ax.grid(True, axis="x")
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel("Flow records (log scale)")
        seen = []
        for name, _ in reversed(items):
            family, color = _cicids_family(name)
            if family not in [f for f, _ in seen]:
                seen.append((family, color))
        order = [family for family, _, _ in _CICIDS_FAMILIES]
        seen.sort(key=lambda item: order.index(item[0]))
        ax.legend(
            handles=[Patch(color=color, label=family) for family, color in seen],
            loc="lower right",
            title="Traffic family",
            title_fontsize=9,
        )
        _titles(
            ax,
            "CIC-IDS-2017 class distribution",
            f"{total:,} labeled flow records across {len(items)} classes",
        )
        return _save(fig, Path(out_dir) / "data_cicids_class_counts.png")


_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
_FILE_TOKENS = {
    "DDos": "DDoS",
    "PortScan": "port scan",
    "WebAttacks": "web attacks",
    "Infilteration": "infiltration",
}


def _capture_label(file_name: str) -> tuple[int, int, str]:
    stem = file_name.replace(".pcap_ISCX.csv", "")
    parts = stem.split("-")
    day = parts[0]
    rest = [part for part in parts[1:] if part.lower() != "workinghours"]
    session = ""
    if rest and rest[0] in ("Morning", "Afternoon"):
        session = rest.pop(0)
    label = day if not session else f"{day} {session.lower()}"
    if rest:
        label += " · " + " ".join(_FILE_TOKENS.get(part, part) for part in rest)
    day_index = _WEEKDAYS.index(day) if day in _WEEKDAYS else len(_WEEKDAYS)
    session_index = {"": 0, "Morning": 1, "Afternoon": 2}[session]
    return day_index, session_index, label


def render_cicids_per_file(per_file: Mapping[str, Mapping[str, Any]], out_dir: Path) -> Path:
    """Benign vs. attack records per daily capture file (chronological)."""
    plt = _pyplot()
    from matplotlib.ticker import FuncFormatter

    rows = []
    for name, info in per_file.items():
        benign = int(info["label_counts"].get("BENIGN", 0))
        total = int(info["rows"])
        rows.append((*_capture_label(name), benign, total - benign))
    rows.sort(key=lambda row: (row[0], row[1]))
    with plt.rc_context(_rc()):
        fig, ax = _figure(plt, (9.4, 5.0))
        labels = [row[2] for row in rows][::-1]
        benign = [row[3] for row in rows][::-1]
        attack = [row[4] for row in rows][::-1]
        y = np.arange(len(rows))
        ax.barh(y, benign, 0.62, color=BLUE, label="Benign")
        ax.barh(y, attack, 0.62, left=benign, color=RED, label="Attack")
        for pos, b, a in zip(y, benign, attack, strict=True):
            total = a + b
            share = a / total * 100.0 if total else 0.0
            share_text = "<0.1%" if 0 < share < 0.1 else f"{share:.1f}%"
            note = f"{_compact_count(total)} · {share_text} attack" if a else _compact_count(total)
            ax.text(total + max(benign) * 0.015, pos, note, va="center", fontsize=8.4, color=INK)
        ax.set_yticks(y, labels)
        ax.tick_params(axis="y", length=0)
        ax.set_xlim(0, max(b + a for b, a in zip(benign, attack, strict=True)) * 1.3)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: _compact_count(v)))
        ax.grid(True, axis="x")
        ax.set_xlabel("Flow records")
        ax.legend(loc="lower right")
        _titles(ax, "CIC-IDS-2017 records per capture file", "Benign and attack flows by day")
        return _save(fig, Path(out_dir) / "data_cicids_per_file.png")


def render_cicids_histograms(
    features: Mapping[str, np.ndarray], binary_labels: np.ndarray, out_dir: Path
) -> list[Path]:
    """Class-normalized log1p histograms, one PNG per flow-rate feature."""
    plt = _pyplot()
    labels = np.asarray(binary_labels)
    paths: list[Path] = []
    with plt.rc_context(_rc()):
        for feature, (stem, title, unit) in CICIDS_HISTOGRAM_FEATURES.items():
            if feature not in features:
                continue
            values = np.log1p(np.maximum(np.asarray(features[feature], dtype=float), 0.0))
            finite = np.isfinite(values)
            values, classes = values[finite], labels[finite]
            if values.size == 0:
                continue
            bins = np.linspace(values.min(), values.max(), 41)
            fig, ax = _figure(plt, (8.0, 4.4))
            for cls, color, name in ((0, BLUE, "Benign"), (1, RED, "Attack")):
                subset = values[classes == cls]
                if subset.size == 0:
                    continue
                weights = np.full(subset.shape, 100.0 / subset.size)
                ax.hist(
                    subset,
                    bins=bins,
                    weights=weights,
                    color=color,
                    alpha=0.28,
                    label=f"{name} (n = {subset.size:,})",
                )
                ax.hist(
                    subset, bins=bins, weights=weights, histtype="step", color=color, linewidth=1.5
                )
            ax.set_xlabel(f"log(1 + {title.lower()} [{unit}])")
            ax.set_ylabel("Share of class (%)")
            ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
            ax.yaxis.set_major_formatter(_percent_formatter())
            ax.grid(True, axis="y")
            _top_legend(ax, 2)
            _titles(
                ax,
                f"{title} by traffic class",
                f"Stratified sample of {values.size:,} flows · each class normalized to 100%",
            )
            paths.append(_save(fig, Path(out_dir) / f"{stem}.png"))
    return paths


def _load_json(path: Path) -> dict[str, Any]:
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))


def render_phase1_ember_gpu_figures(phase1_dir: Path, out_dir: Path) -> list[Path]:
    """Render curated Phase 1 EMBER2018 GPU summary figures from banked JSONs."""
    plt = _pyplot()
    phase1_dir = Path(phase1_dir)
    out_dir = Path(out_dir)
    nn_gpu = _load_json(phase1_dir / "ember_m1_nn_gpu_v1.json")
    nn_reg = _load_json(phase1_dir / "ember_m1_nn_reg_gpu_v1.json")
    gbdt = _load_json(phase1_dir / "ember_m1_gbdt_v1.json")
    lgb_test = _load_json(phase1_dir / "ember_m1_gbdt_test_once.json")
    surr = _load_json(phase1_dir / "ember_surrogate_cnn_gpu_v1.json")
    seeds = [42, 1337, 2026]
    attacks = [_load_json(phase1_dir / f"ember_attacks_n1000_seed{s}.json") for s in seeds]

    paths: list[Path] = []
    with plt.rc_context(_rc()):
        # 1) EMBER2018 M1 model pool vs. 93% gate
        fig, ax = _figure(plt, (9.0, 4.8))
        labels = [
            "TabularCNN\n(surrogate, op-val)",
            "TabularMLP reg.\n(ep 1, op-val)",
            "TabularMLP best\n(ep 1, op-val)",
            "HistGBDT\n(op-val)",
            "LightGBM\n(op-val)",
            "LightGBM\n(official 200k test)",
        ]
        vals = [
            surr["validation_metrics"]["accuracy"] * 100.0,
            nn_reg["validation_metrics"]["accuracy"] * 100.0,
            nn_gpu["validation_metrics"]["accuracy"] * 100.0,
            gbdt["results"]["hist_gbdt"]["validation_metrics"]["accuracy"] * 100.0,
            gbdt["results"]["lightgbm"]["validation_metrics"]["accuracy"] * 100.0,
            lgb_test["test_metrics"]["accuracy"] * 100.0,
        ]
        colors = [GRAY, BLUE, BLUE, TEAL, TEAL, RED]
        x = np.arange(len(labels))
        bars = ax.bar(x, vals, width=0.58, color=colors)
        ax.axhline(93.0, color=GOLD, linestyle="--", linewidth=1.4, label="M1 freeze gate (93%)")
        _bar_labels(ax, bars, vals, fmt="{:.2f}%", size=8.4)
        ax.set_xticks(x, labels)
        ax.set_ylabel("Accuracy (%)")
        ax.set_ylim(78, 102)
        ax.grid(True, axis="y")
        ax.legend(loc="upper left")
        _titles(
            ax,
            "EMBER2018 M1 model comparison (Colab Pro GPU)",
            "Validation-only selection (n=22,500 op-val); single-shot 200,000-row test for LightGBM only",
        )
        paths.append(_save(fig, out_dir / "phase1_ember_models.png"))

        # 2) n=1000 x 3 seeds constrained white-box vs CNN->MLP transfer ASR
        selected_specs = [
            ("FGSM", 0.05, None, "FGSM\nε=0.05"),
            ("FGSM", 0.1, None, "FGSM\nε=0.10"),
            ("FGSM", 0.2, None, "FGSM\nε=0.20"),
            ("PGD", 0.1, 10, "PGD-10\nε=0.10"),
            ("PGD", 0.2, 10, "PGD-10\nε=0.20"),
            ("PGD", 0.2, 20, "PGD-20\nε=0.20"),
            ("CW-L2", None, 100, "CW-L2\n(policy)"),
        ]

        def _find_row(rep: Mapping[str, Any], atk: str, eps: float | None, iters: int | None):
            for r in rep["results"]:
                if r["attack"] != atk:
                    continue
                p = r["parameters"]
                if atk == "CW-L2":
                    return r
                if p.get("epsilon") == eps and (iters is None or p.get("iterations") == iters):
                    return r
            raise KeyError((atk, eps, iters))

        wb_means, wb_lo, wb_hi = [], [], []
        tr_means, tr_lo, tr_hi = [], [], []
        for atk, eps, iters, _ in selected_specs:
            wb_vals = [
                (_find_row(rep, atk, eps, iters)["metrics"]["attack_success_rate"] or 0.0) * 100.0
                for rep in attacks
            ]
            tr_vals = [
                (
                    _find_row(rep, atk, eps, iters)["transfer"]["target_metrics"][
                        "attack_success_rate"
                    ]
                    or 0.0
                )
                * 100.0
                for rep in attacks
            ]
            wb_means.append(float(np.mean(wb_vals)))
            wb_lo.append(float(np.mean(wb_vals) - np.min(wb_vals)))
            wb_hi.append(float(np.max(wb_vals) - np.mean(wb_vals)))
            tr_means.append(float(np.mean(tr_vals)))
            tr_lo.append(float(np.mean(tr_vals) - np.min(tr_vals)))
            tr_hi.append(float(np.max(tr_vals) - np.mean(tr_vals)))

        fig, ax = _figure(plt, (9.0, 4.6))
        x = np.arange(len(selected_specs))
        w = 0.36
        b1 = ax.bar(
            x - w / 2,
            wb_means,
            w,
            yerr=[wb_lo, wb_hi],
            capsize=3,
            color=RED,
            label="White-box MLP (ART)",
            error_kw={"ecolor": INK, "elinewidth": 0.9},
        )
        b2 = ax.bar(
            x + w / 2,
            tr_means,
            w,
            yerr=[tr_lo, tr_hi],
            capsize=3,
            color=BLUE,
            label="Transfer (CNN → MLP)",
            error_kw={"ecolor": INK, "elinewidth": 0.9},
        )
        for bar, mean_v, hi_v in zip(b1, wb_means, wb_hi, strict=True):
            ax.annotate(
                f"{mean_v:.2f}%",
                (bar.get_x() + bar.get_width() / 2.0, mean_v + hi_v),
                xytext=(0, 4),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.4,
                color=INK,
            )
        for bar, mean_v, hi_v in zip(b2, tr_means, tr_hi, strict=True):
            ax.annotate(
                f"{mean_v:.2f}%",
                (bar.get_x() + bar.get_width() / 2.0, mean_v + hi_v),
                xytext=(0, 4),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.4,
                color=INK,
            )
        ax.set_xticks(x, [s[3] for s in selected_specs])
        ax.set_ylabel("Conditional ASR (%)")
        ax.set_ylim(0, 0.72)
        ax.grid(True, axis="y")
        _top_legend(ax, 2)
        _titles(
            ax,
            "EMBER2018 18-feature scalar-policy ASR (n=1,000 × 3 seeds)",
            "Mean bars with min–max seed range; unconstrained CW-L2 pilot hit 20.70% before policy projection",
        )
        paths.append(_save(fig, out_dir / "phase1_ember_attacks_n1000.png"))
    return paths


def render_phase2_cicids_gpu_figures(phase2_dir: Path, out_dir: Path) -> list[Path]:
    """Render curated Phase 2 CIC-IDS-2017 GPU defense figures from banked JSONs."""
    plt = _pyplot()
    phase2_dir = Path(phase2_dir)
    out_dir = Path(out_dir)

    b_strat = _load_json(phase2_dir / "cicids_stratified/cicids_baselines_stratified.json")
    b_chrono = _load_json(
        phase2_dir / "cicids_chronological_per_file/cicids_baselines_chronological_per_file.json"
    )
    b_hold = _load_json(phase2_dir / "cicids_day_holdout/cicids_baselines_day_holdout.json")
    at_strat = _load_json(phase2_dir / "cicids_stratified/cicids_at.json")
    ed_strat = _load_json(phase2_dir / "cicids_stratified/cicids_ensemble_distill.json")
    ed_chrono = _load_json(
        phase2_dir / "cicids_chronological_per_file/cicids_ensemble_distill.json"
    )
    sd_strat = _load_json(phase2_dir / "cicids_stratified/cicids_sanitizer_detector.json")
    ab_strat = _load_json(phase2_dir / "cicids_stratified/cicids_ablation_and_latency.json")
    ab_chrono = _load_json(
        phase2_dir / "cicids_chronological_per_file/cicids_ablation_and_latency.json"
    )

    paths: list[Path] = []
    with plt.rc_context(_rc()):
        # 1) 3-split baseline comparison
        fig, ax = _figure(plt, (9.0, 4.8))
        families = ["tabular_mlp", "tabular_cnn", "hist_gbdt", "lightgbm"]
        fam_labels = ["TabularMLP", "TabularCNN", "HistGBDT", "LightGBM"]
        x = np.arange(len(families))
        w = 0.25
        for offset, (label, rep, color) in enumerate(
            [
                ("Stratified 70/15/15", b_strat, BLUE),
                ("Chronological per-file", b_chrono, TEAL),
                ("Day holdout (Fri-PM unseen)", b_hold, RED),
            ]
        ):
            vals = [rep["models"][f]["test_metrics"]["accuracy"] * 100.0 for f in families]
            bars = ax.bar(x + (offset - 1) * w, vals, w, color=color, label=label)
            _bar_labels(ax, bars, vals, fmt="{:.1f}%", size=7.6)
        ax.set_xticks(x, fam_labels)
        ax.set_ylabel("Test accuracy (%)")
        _percent_axis(ax, top=100.0, headroom=16.0)
        _top_legend(ax, 3)
        _titles(
            ax,
            "CIC-IDS-2017 baseline accuracy across three split strategies",
            "Full deduplicated dataset; unseen-day holdout exposes sharp cross-family generalization drop",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_splits_baselines.png"))

        # 2) AT robustness: policy vs unconstrained (stratified 3-seed mean n=1000)
        specs = [
            ("policy_scalar", "FGSM", 0.2, "Policy\nFGSM 0.2"),
            ("policy_scalar", "PGD-20", 0.2, "Policy\nPGD-20 0.2"),
            ("policy_scalar", "CW-L2-logit", None, "Policy\nCW-L2"),
            ("linf_unconstrained", "FGSM", 0.2, "L∞\nFGSM 0.2"),
            ("linf_unconstrained", "PGD-10", 0.2, "L∞\nPGD-10 0.2"),
            ("linf_unconstrained", "PGD-10", 0.5, "L∞\nPGD-10 0.5"),
            ("unconstrained", "CW-L2-logit", None, "Unconstr.\nCW-L2"),
        ]

        def _at_mean(model_name: str, mode: str, atk: str, eps: float | None) -> float:
            hits = [
                e["metrics"]["attacked_accuracy"] * 100.0
                for e in at_strat["evaluations"]
                if e["model"] == model_name
                and e["mode"] == mode
                and e["attack"] == atk
                and e["epsilon"] == eps
            ]
            return float(np.mean(hits))

        clean_vals = [_at_mean("mlp_clean", m, a, e) for m, a, e, _ in specs]
        hard_vals = [_at_mean("hardened_mlp", m, a, e) for m, a, e, _ in specs]
        fig, ax = _figure(plt, (9.4, 4.8))
        x = np.arange(len(specs))
        w = 0.36
        b1 = ax.bar(x - w / 2, clean_vals, w, color=GRAY, label="mlp_clean (baseline)")
        b2 = ax.bar(x + w / 2, hard_vals, w, color=BLUE, label="hardened_mlp (Madry AT)")
        _bar_labels(ax, b1, clean_vals, fmt="{:.1f}%", size=7.2)
        _bar_labels(ax, b2, hard_vals, fmt="{:.1f}%", size=7.2)
        ax.set_xticks(x, [s[3] for s in specs])
        ax.set_ylabel("Attacked accuracy (%)")
        _percent_axis(ax, top=100.0, headroom=16.0)
        _top_legend(ax, 2)
        _titles(
            ax,
            "CIC-IDS-2017 Madry adversarial training vs. clean MLP (stratified)",
            "3-seed mean (n=1,000); policy perturbations rarely break either model, unconstrained L∞/CW-L2 do",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_at_robustness.png"))

        # 3) 3-family cross-transfer heatmap (unconstrained PGD-10 eps=0.2)
        tm = ed_strat["transfer_matrices"]["unconstrained_pgd10_eps0p2"]
        sources = tm["sources"]
        matrix = np.full((len(sources), len(sources)), np.nan)
        for i, row in enumerate(tm["matrix"]):
            for j, cell in enumerate(row):
                if cell["status"] == "completed":
                    matrix[i, j] = (cell["attack_success_rate"] or 0.0) * 100.0
        fig, ax = _figure(plt, (6.8, 5.2))
        cmap = plt.get_cmap("OrRd").copy()
        cmap.set_bad(color="#E8EAEE")
        im = ax.imshow(matrix, cmap=cmap, vmin=0, vmax=100, aspect="auto")
        pretty = {
            "hardened_mlp": "Hardened MLP",
            "tabular_cnn": "TabularCNN",
            "hist_gbdt": "HistGBDT",
        }
        ax.set_xticks(range(len(sources)), [pretty[s] for s in sources])
        ax.set_yticks(range(len(sources)), [pretty[s] for s in sources])
        ax.set_xlabel("Target model")
        ax.set_ylabel("Source model (white-box craft)")
        for i in range(len(sources)):
            for j in range(len(sources)):
                val = matrix[i, j]
                if math.isnan(val):
                    text, col = "n/a\n(non-diff.)", MUTED
                else:
                    text = f"{val:.2f}%"
                    col = "#FFFFFF" if val >= 55 else INK
                ax.text(
                    j,
                    i,
                    text,
                    ha="center",
                    va="center",
                    fontsize=9.5,
                    color=col,
                    fontweight="semibold",
                )
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label("Conditional ASR (%)")
        _titles(
            ax,
            "Cross-family transfer ASR (stratified, PGD-10 ε=0.2)",
            "Unconstrained L∞ craft; HistGBDT source is non-differentiable and marked n/a",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_transfer_heatmap.png"))

        # 4) Defensive distillation collapse across both splits
        fig, ax = _figure(plt, (8.4, 4.6))
        d_keys = [
            ("student_pgd10_T1_unscaled", "PGD-10 ε=0.2\n(T=1 unscaled)"),
            ("student_pgd10_T20_rescaled", "PGD-10 ε=0.2\n(T=20 rescaled)"),
            ("student_cw_l2_logit", "CW-L2\n(logit-margin)"),
        ]
        x = np.arange(len(d_keys))
        w = 0.34
        s_vals = [
            ed_strat["distillation"][k]["metrics"]["attacked_accuracy"] * 100.0 for k, _ in d_keys
        ]
        c_vals = [
            ed_chrono["distillation"][k]["metrics"]["attacked_accuracy"] * 100.0 for k, _ in d_keys
        ]
        b1 = ax.bar(x - w / 2, s_vals, w, color=BLUE, label="Stratified split")
        b2 = ax.bar(x + w / 2, c_vals, w, color=TEAL, label="Chronological per-file")
        _bar_labels(ax, b1, s_vals, fmt="{:.1f}%", size=8.3)
        _bar_labels(ax, b2, c_vals, fmt="{:.1f}%", size=8.3)
        ax.set_xticks(x, [lbl for _, lbl in d_keys])
        ax.set_ylabel("Student accuracy (%)")
        _percent_axis(ax, top=100.0, headroom=15.0)
        _top_legend(ax, 2)
        g1 = ed_strat["distillation"]["mean_grad_norm_student_T1"]
        g20 = ed_strat["distillation"]["mean_grad_norm_student_T20"]
        _titles(
            ax,
            "Defensive distillation check (T=20 → 1, n=1,000)",
            f"Student mean |∇x| collapsed (T=1: {g1:.4f}, T=20: {g20:.4f}); adaptive attacks defeat distillation",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_distillation.png"))

        # 5) Standalone detector ROC-AUC (full vs no-DAE) — highlights sparse policy blind spot
        det_rows = sd_strat["detector_evaluations"]
        det_labels = {
            "dense_fgsm_eps0p1": "Dense FGSM ε=0.1",
            "dense_fgsm_eps0p2": "Dense FGSM ε=0.2",
            "dense_pgd10_eps0p2": "Dense PGD-10 ε=0.2",
            "policy_fgsm_eps0p2": "Policy FGSM ε=0.2",
            "policy_pgd10_eps0p2": "Policy PGD-10 ε=0.2",
            "policy_cw_l2": "Policy CW-L2",
            "unseen_cw_l2_logit": "Unseen CW-L2 (logit)",
            "unseen_cnn_transfer_pgd10": "Unseen CNN transfer",
            "adaptive_bpda_pgd10_full": "Adaptive BPDA (+DAE)",
            "adaptive_bpda_pgd10_nodae": "Adaptive BPDA (no-DAE)",
        }
        fig, ax = _figure(plt, (9.2, 5.4))
        y = np.arange(len(det_rows))[::-1]
        h = 0.36
        full_auc = [r["detector_full_roc_auc"] for r in det_rows]
        nodae_auc = [r["detector_nodae_roc_auc"] for r in det_rows]
        ax.barh(y + h / 2, full_auc, h, color=BLUE, label="Full sanitizer (+DAE)")
        ax.barh(y - h / 2, nodae_auc, h, color=TEAL, label="no-DAE sanitizer")
        ax.axvline(0.5, color=RED, linestyle="--", linewidth=1.1, label="Random chance (0.50)")
        for pos, fv, nv in zip(y, full_auc, nodae_auc, strict=True):
            ax.text(
                min(fv + 0.012, 1.01),
                pos + h / 2,
                f"{fv:.3f}",
                va="center",
                fontsize=7.6,
                color=INK,
            )
            ax.text(
                min(nv + 0.012, 1.01),
                pos - h / 2,
                f"{nv:.3f}",
                va="center",
                fontsize=7.6,
                color=MUTED,
            )
        ax.set_yticks(y, [det_labels.get(r["id"], r["id"]) for r in det_rows])
        ax.set_xlim(0, 1.12)
        ax.set_xlabel("ROC-AUC")
        ax.grid(True, axis="x")
        ax.legend(loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.15), handlelength=1.2)
        _titles(
            ax,
            "Standalone detector ROC-AUC across attack types (stratified)",
            "Strong on dense/unseen/BPDA perturbations (0.91–0.998); blind to sparse policy edits (0.50–0.77)",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_detector_auc.png"))

        # 6) 8-config DefensePipeline label breakdown on adaptive Linf PGD-10 (proves Alert != Attack)
        ab_rows = ab_strat["ablation"]
        cfg_labels = {
            "baseline_raw": "baseline_raw",
            "hardened_only": "hardened_only",
            "sanitizer_only_nodae": "san_only (no-DAE)",
            "sanitizer_only_dae": "san_only (+DAE)",
            "hardened_plus_san_nodae": "hardened + san",
            "hardened_plus_ensemble": "hardened + ens",
            "full_stacked_nodae": "full_stacked (no-DAE)",
            "full_stacked_dae": "full_stacked (+DAE)",
        }
        fig, ax = _figure(plt, (9.4, 5.1))
        y = np.arange(len(ab_rows))[::-1]
        benign = np.array([r["adaptive_linf_pgd10"]["label_counts"]["Benign"] for r in ab_rows])
        malware = np.array([r["adaptive_linf_pgd10"]["label_counts"]["Malware"] for r in ab_rows])
        susp = np.array([r["adaptive_linf_pgd10"]["label_counts"]["Suspicious"] for r in ab_rows])
        unavail = np.array(
            [r["adaptive_linf_pgd10"]["label_counts"]["Unavailable"] for r in ab_rows]
        )
        ax.barh(y, benign, 0.6, color=BLUE, label="Benign")
        ax.barh(y, malware, 0.6, left=benign, color=RED, label="Attack / Malware")
        ax.barh(y, susp, 0.6, left=benign + malware, color=GOLD, label="Suspicious (alert)")
        ax.barh(y, unavail, 0.6, left=benign + malware + susp, color=GRAY, label="Unavailable")
        ax.set_yticks(y, [cfg_labels[r["id"]] for r in ab_rows])
        ax.set_xlim(0, 1080)
        ax.set_xlabel("Sample count (n = 1,000, adaptive L∞ PGD-10 ε=0.2)")
        ax.grid(True, axis="x")
        ax.legend(loc="upper center", ncol=4, bbox_to_anchor=(0.5, -0.16), handlelength=1.2)
        _titles(
            ax,
            "DefensePipeline verdict separation under adaptive L∞ PGD-10",
            "Alert ≠ Attack: full stacked pipelines route 852–933/1,000 dense-attacked flows to Suspicious",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_ablation_labels.png"))

        # 7) Clean benign FPR across all 8 DefensePipeline configs (stratified vs chronological)
        fig, ax = _figure(plt, (9.4, 4.6))
        x = np.arange(len(ab_rows))
        w = 0.36
        f_s = [r["clean"]["benign_fpr"] * 100.0 for r in ab_strat["ablation"]]
        f_c = [r["clean"]["benign_fpr"] * 100.0 for r in ab_chrono["ablation"]]
        b1 = ax.bar(x - w / 2, f_s, w, color=BLUE, label="Stratified split")
        b2 = ax.bar(x + w / 2, f_c, w, color=TEAL, label="Chronological per-file")
        _bar_labels(ax, b1, f_s, fmt="{:.2f}%", size=7.2)
        _bar_labels(ax, b2, f_c, fmt="{:.2f}%", size=7.2)
        ax.set_xticks(x, [cfg_labels[r["id"]] for r in ab_rows], rotation=18, ha="right")
        ax.set_ylabel("Clean benign FPR (%)")
        ax.set_ylim(0, max(max(f_s), max(f_c)) + 1.1)
        ax.grid(True, axis="y")
        _top_legend(ax, 2)
        _titles(
            ax,
            "Clean benign FPR across 8 DefensePipeline configurations",
            "Detector-enabled stacks reflect target FPR budget (0.72% stratified; 3.69–3.80% chronological)",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_ablation_fpr.png"))

        # 8) Non-adaptive replay vs adaptive L∞ PGD-10 (hardened configs only, pure verdict accuracy)
        rep_ids = ["hardened_only", "hardened_plus_san_nodae", "hardened_plus_ensemble"]
        rep_labels = [
            "hardened_only",
            "hardened + san\n(no-DAE)",
            "hardened + ensemble\n(3-family)",
        ]
        fig, ax = _figure(plt, (8.6, 4.6))
        x = np.arange(len(rep_ids))
        w = 0.2
        series = [
            ("Strat. replay", ab_strat, "replay_linf_pgd10", GRAY),
            ("Strat. adaptive", ab_strat, "adaptive_linf_pgd10", BLUE),
            ("Chrono. replay", ab_chrono, "replay_linf_pgd10", "#9CC5BE"),
            ("Chrono. adaptive", ab_chrono, "adaptive_linf_pgd10", TEAL),
        ]
        for idx, (lbl, rep, key, color) in enumerate(series):
            by_id = {r["id"]: r for r in rep["ablation"]}
            vals = [by_id[cid][key]["accuracy"] * 100.0 for cid in rep_ids]
            bars = ax.bar(x + (idx - 1.5) * w, vals, w, color=color, label=lbl)
            _bar_labels(ax, bars, vals, fmt="{:.1f}%", size=7.2)
        ax.set_xticks(x, rep_labels)
        ax.set_ylabel("Accuracy (%)")
        _percent_axis(ax, top=100.0, headroom=16.0)
        _top_legend(ax, 4)
        _titles(
            ax,
            "Non-adaptive replay vs. adaptive L∞ PGD-10 accuracy",
            "Detector-stacked configs omitted here because Suspicious alerts are tracked separately (see label chart)",
        )
        paths.append(_save(fig, out_dir / "phase2_cicids_replay_vs_adaptive.png"))

    return paths

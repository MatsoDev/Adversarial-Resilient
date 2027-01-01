"""Versioned offline adversarial feature-space dataset generation and verification.

Generates paired clean/adversarial standardized EMBER feature matrices under an
explicit scalar policy, records per-file SHA-256 provenance, and supports
safe read-back with ``allow_pickle=False``. Arrays remain in ignored runtime
storage (``data/adversarial/``); only compact manifests and plots are committed.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch

from src.attacks.constraints import FeaturePolicy
from src.attacks.runner import AttackConfig, BinaryLogits, generate, library_version
from src.attacks.transfer import array_hash, directional_metrics
from src.config import ROOT, SEED
from src.data.loader import load_ember
from src.data.preprocessing import (
    code_revision,
    sha256_file,
    verify_manifest_artifacts,
    write_json_atomic,
)
from src.evaluation.attacks import attack_metrics, labels
from src.models.frozen import FrozenBaseline, transform
from src.models.sampling import index_hash, sample_indices, validation_partitions
from src.utils.seed import set_seed

# Scalar box/integer feature indices supported by FeaturePolicy.project().
SUPPORTED_SCALAR_INDICES = frozenset(
    {
        512,
        513,
        514,
        611,
        612,
        613,
        614,
        615,
        616,
        617,
        619,
        620,
        625,
        688,
        689,
        690,
        691,
        692,
    }
)


def _format_float_slug(value: float) -> str:
    text = f"{value:g}".replace("-", "m").replace(".", "p")
    return text


def config_slug(config: AttackConfig) -> str:
    """Return a deterministic, filesystem-safe filename stem for an attack config."""
    if config.attack == "CW-L2":
        return f"cw_l2_i{config.iterations}_bs{config.binary_search_steps}"
    eps = _format_float_slug(float(config.epsilon))
    if config.attack == "FGSM":
        return f"fgsm_eps{eps}"
    return f"pgd_eps{eps}_i{config.iterations}"


def norm_summary(values: np.ndarray) -> dict[str, float]:
    """Compute exact summary statistics for a 1D per-row perturbation norm vector."""
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim != 1 or not len(arr) or not np.isfinite(arr).all():
        raise ValueError("Invalid perturbation norm vector")
    q25, q50, q75, q95 = np.percentile(arr, [25, 50, 75, 95])
    return {
        "min": float(arr.min()),
        "p25": float(q25),
        "median": float(q50),
        "p75": float(q75),
        "p95": float(q95),
        "max": float(arr.max()),
        "mean": float(arr.mean()),
        "std": float(arr.std()),
    }


def load_adversarial_array(path: Path) -> dict[str, np.ndarray]:
    """Load an adversarial dataset ``.npz`` file safely with ``allow_pickle=False``."""
    with np.load(Path(path), allow_pickle=False) as archive:
        return {key: np.array(archive[key]) for key in archive.files}


def verify_adversarial_dataset(dataset_dir: Path) -> list[str]:
    """Verify every artifact hash, size, and safe array readability in ``dataset_dir``."""
    dataset_dir = Path(dataset_dir)
    metadata_path = dataset_dir / "metadata.json"
    if not metadata_path.is_file():
        return ["missing metadata.json"]
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    failures: list[str] = []
    for key, entry in metadata.get("artifacts", {}).items():
        file_name = entry["file"]
        target = (dataset_dir / file_name).resolve()
        if not target.is_relative_to(dataset_dir.resolve()):
            failures.append(f"{key}: path escapes dataset directory")
            continue
        if not target.is_file():
            failures.append(f"{key}: missing file {file_name}")
            continue
        actual_size = target.stat().st_size
        if actual_size != entry["size_bytes"]:
            failures.append(f"{key}: size mismatch ({actual_size} != {entry['size_bytes']})")
        actual_sha = sha256_file(target)
        if actual_sha != entry["sha256"]:
            failures.append(f"{key}: sha256 mismatch ({actual_sha} != {entry['sha256']})")
        if target.suffix == ".npz":
            try:
                arrays = load_adversarial_array(target)
                for arr_name, arr in arrays.items():
                    if not np.isfinite(arr).all():
                        failures.append(f"{key}: nonfinite values in {arr_name}")
            except Exception as error:
                failures.append(f"{key}: failed safe np.load ({error})")
    return failures


def _validate_policy(policy_path: Path, expected_schema_sha256: str) -> FeaturePolicy:
    policy_record = json.loads(Path(policy_path).read_text(encoding="utf-8"))
    if policy_record.get("feature_schema_sha256") != expected_schema_sha256:
        raise ValueError("Policy feature schema mismatch")
    policy = FeaturePolicy(policy_record, 2381)
    if any(f["index"] not in SUPPORTED_SCALAR_INDICES for f in policy.record["features"]):
        raise ValueError("Policy requires a coupled or structural projector not implemented yet")
    if any(f["index"] not in {513, 611} and not f["integer"] for f in policy.record["features"]):
        raise ValueError("Count features must use integral projection")
    return policy


def generate_adversarial_dataset(
    data_dir: Path,
    bundle_dir: Path,
    policy_path: Path,
    configs: list[AttackConfig] | tuple[AttackConfig, ...],
    output_dir: Path,
    *,
    manifest_out: Path | None = None,
    cohort_size: int = 256,
    split: str = "val",
    seed: int = SEED,
    allow_candidate: bool = False,
    candidate_reason: str = "",
) -> tuple[dict, dict[str, dict[str, np.ndarray]]]:
    """Build a deterministic versioned adversarial dataset and compact manifest.

    Returns ``(manifest_dict, norm_arrays_by_config_id)`` where
    ``norm_arrays_by_config_id[config_id]`` holds 1D ``L0``, ``L2``, and ``Linf``
    arrays for plotting without re-reading disk.
    """
    if split not in {"val", "test"} or type(cohort_size) is not int or not 2 <= cohort_size <= 4096:
        raise ValueError("Use val/test and cohort_size in [2, 4096]")
    if not configs or len(configs) > 100:
        raise ValueError("Expected 1-100 attack configurations")
    slugs = [config_slug(c) for c in configs]
    if len(set(slugs)) != len(slugs):
        raise ValueError("Duplicate attack configurations produce colliding filenames")

    data_dir, bundle_dir, output_dir = map(Path, (data_dir, bundle_dir, output_dir))
    if (output_dir / "metadata.json").exists():
        raise ValueError(f"Refusing to overwrite existing adversarial dataset at {output_dir}")
    if allow_candidate and (split != "val" or not candidate_reason.strip()):
        raise ValueError("Exploratory candidate dataset requires val split and explicit reason")

    baseline = (
        FrozenBaseline(bundle_dir, require_frozen=False)
        if allow_candidate
        else FrozenBaseline(bundle_dir)
    )
    record = baseline.record
    if allow_candidate and (
        record.get("model_version") != "sprint4_candidate"
        or record.get("status") not in {"blocked_validation_accuracy", "blocked_test_accuracy"}
        or record.get("subset") is not False
    ):
        raise ValueError("Exploratory mode accepts only verified full-data blocked candidates")

    manifest_path = data_dir / "manifest.json"
    source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if source_manifest.get("dataset") != "ember2018" or source_manifest.get("subset"):
        raise ValueError("Expected full EMBER manifest")
    if sha256_file(manifest_path) != record["manifest_sha256"]:
        raise ValueError("Model dataset manifest mismatch")

    required = [f"{split}_X", f"{split}_y", "feature_names"]
    src_artifacts = source_manifest["artifacts"]
    for key in required:
        suffix = ".json" if key == "feature_names" else ".npy"
        if src_artifacts[key]["file"] != key + suffix:
            raise ValueError("Incompatible dataset artifact filename")
    if verify_manifest_artifacts(
        {"artifacts": {k: src_artifacts[k] for k in required}}, data_dir, require_hashes=True
    ):
        raise ValueError("Dataset artifact verification failed")
    if sha256_file(data_dir / "feature_names.json") != record["feature_schema_sha256"]:
        raise ValueError("Feature schema mismatch")

    policy = _validate_policy(Path(policy_path), record["feature_schema_sha256"])

    dataset = load_ember(split, root=data_dir, mmap_mode="r")
    if not np.isin(dataset.y, [0, 1]).all():
        raise ValueError("Expected binary labels")

    pool = np.arange(len(dataset.y))
    if allow_candidate:
        _, _, pool = validation_partitions(dataset.y, record["seed"])
        operating = record["partitions"]["operating"]
        if operating["indices_sha256"] != index_hash(pool) or operating["rows"] != len(pool):
            raise ValueError("Candidate operating-partition identity mismatch")

    indices = pool[sample_indices(dataset.y[pool], cohort_size, seed)]
    raw = np.asarray(dataset.X[indices], dtype=np.float32)
    y = np.asarray(dataset.y[indices], dtype=np.int64)
    set_seed(seed)
    clean = transform(raw, baseline.mean, baseline.scale)
    model = BinaryLogits(baseline.model, record["temperature"]).eval()
    before = labels(model, clean)

    output_dir.mkdir(parents=True, exist_ok=True)
    clean_file = "clean.npz"
    np.savez_compressed(
        output_dir / clean_file,
        X_clean=clean.astype(np.float32),
        X_raw=raw,
        y=y,
        split_indices=indices.astype(np.int64),
    )

    artifacts: dict[str, dict] = {
        "clean": {
            "file": clean_file,
            "size_bytes": (output_dir / clean_file).stat().st_size,
            "sha256": sha256_file(output_dir / clean_file),
            "attack": "clean",
            "norm": "none",
            "parameters": {},
        }
    }
    configurations: list[dict] = []
    norm_arrays: dict[str, dict[str, np.ndarray]] = {}
    art_version = library_version("ART")

    for config, slug in zip(configs, slugs, strict=True):
        started = time.perf_counter()
        attacked = generate(
            model,
            raw,
            y,
            baseline.mean,
            baseline.scale,
            policy,
            config,
            library="ART",
            seed=seed,
        )
        elapsed = time.perf_counter() - started
        after = labels(model, attacked)
        metrics = attack_metrics(y, before, after, clean, attacked)
        outcomes = directional_metrics(y, before, after)

        delta = attacked.astype(np.float64) - clean.astype(np.float64)
        row_l0 = np.count_nonzero(np.abs(delta) > 1e-6, axis=1).astype(np.int64)
        row_l2 = np.linalg.norm(delta, axis=1).astype(np.float32)
        row_linf = np.max(np.abs(delta), axis=1).astype(np.float32)

        file_name = f"{slug}.npz"
        file_path = output_dir / file_name
        np.savez_compressed(
            file_path,
            X_adv=attacked.astype(np.float32),
            y=y,
            split_indices=indices.astype(np.int64),
            clean_pred=before.astype(np.int64),
            adv_pred=after.astype(np.int64),
            delta_l0=row_l0,
            delta_l2=row_l2,
            delta_linf=row_linf,
        )
        file_sha = sha256_file(file_path)
        file_size = file_path.stat().st_size
        artifacts[slug] = {
            "file": file_name,
            "size_bytes": file_size,
            "sha256": file_sha,
            "attack": config.attack,
            "norm": config.norm,
            "parameters": config.parameters(),
        }
        norm_arrays[slug] = {"L0": row_l0, "L2": row_l2, "Linf": row_linf}
        configurations.append(
            {
                "id": slug,
                "file": file_name,
                "file_sha256": file_sha,
                "attack": config.attack,
                "norm": config.norm,
                "parameters": config.parameters(),
                "projection": "after_generation" if config.attack == "CW-L2" else "each_step",
                "library": "ART",
                "library_version": art_version,
                "candidate_sha256": array_hash(attacked),
                "runtime_seconds": float(elapsed),
                "metrics": metrics,
                "outcomes": outcomes,
                "norm_distributions": {
                    "L0": norm_summary(row_l0),
                    "L2": norm_summary(row_l2),
                    "Linf": norm_summary(row_linf),
                },
            }
        )

    evidence_stage = "candidate_exploratory" if allow_candidate else "frozen_baseline"
    cohort_name = "operating_validation" if allow_candidate else "stratified_all_classes"
    clean_correct = int(np.sum(before == y))
    manifest: dict = {
        "schema_version": 1,
        "dataset": "adversarial_ember_v1",
        "source_dataset": "ember2018",
        "evidence_stage": evidence_stage,
        "experiment_stage": (
            "development_candidate_not_frozen" if allow_candidate else "frozen_baseline"
        ),
        "candidate_reason": candidate_reason if allow_candidate else None,
        "generated_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision(),
        "split": split,
        "cohort": cohort_name,
        "cohort_size": len(y),
        "available_cohort_rows": len(pool),
        "cohort_indices_sha256": index_hash(indices),
        "class_counts": {
            "benign_0": int(np.sum(y == 0)),
            "malicious_1": int(np.sum(y == 1)),
        },
        "seed": seed,
        "clean_sha256": array_hash(clean),
        "clean_correct": clean_correct,
        "clean_accuracy": float(clean_correct / len(y)),
        "representation": "signed-log1p-standardized",
        "norm_units": "Signed-log1p standardized model coordinates; L0 tolerance 1e-6",
        "asr_definition": "Clean-correct rows made incorrect / clean-correct rows (all classes)",
        "source_model": {
            "bundle_sha256": sha256_file(bundle_dir / "bundle.json"),
            "weights_sha256": record["artifacts"]["weights"]["sha256"],
            "model_version": record["model_version"],
            "model_status": record.get("status", "frozen"),
            "architecture": record["selected_config"]["architecture"],
            "validation_accuracy": record["validation_metrics"]["accuracy"],
            "temperature": record["temperature"],
            "training_seed": record["seed"],
            "test_evaluated": record.get("test_evaluated", True),
        },
        "source_data": {
            "manifest_sha256": record["manifest_sha256"],
            "feature_schema_sha256": record["feature_schema_sha256"],
            "preprocessing_sha256": record["preprocessing_sha256"],
            "split_X_sha256": src_artifacts[f"{split}_X"]["sha256"],
            "split_y_sha256": src_artifacts[f"{split}_y"]["sha256"],
        },
        "policy": {
            "sha256": policy.digest,
            "status": policy.record["status"],
            "security_review": policy.record.get("security_review", "asserted_by_local_reviewer"),
            "reviewer": policy.record["reviewer"],
            "feature_count": len(policy.record["features"]),
            "problem_space_validated": False,
        },
        "runtime": {
            "torch_version": torch.__version__,
            "numpy_version": np.__version__,
            "device": "cpu",
            "threads": torch.get_num_threads(),
        },
        "storage_note": (
            "Full .npz feature arrays live in gitignored local runtime storage; "
            "only this compact SHA-256 manifest, data card, and plots are committed."
        ),
        "artifacts": artifacts,
        "configurations": configurations,
    }
    manifest["manifest_id"] = hashlib.sha256(
        json.dumps(
            {
                "cohort_indices_sha256": manifest["cohort_indices_sha256"],
                "source_model": manifest["source_model"],
                "policy_sha256": manifest["policy"]["sha256"],
                "artifacts": {k: v["sha256"] for k, v in artifacts.items()},
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()

    write_json_atomic(output_dir / "metadata.json", manifest)
    if manifest_out is not None:
        write_json_atomic(Path(manifest_out), manifest)
    return manifest, norm_arrays


def _label_for_config(entry: dict) -> str:
    attack = entry["attack"]
    params = entry["parameters"]
    if attack == "CW-L2":
        return f"CW-L2\n(i={params['iterations']})"
    return f"{attack}\nε={params['epsilon']:g}"


def generate_dataset_plots(
    manifest: dict,
    norm_arrays: dict[str, dict[str, np.ndarray]],
    figures_dir: Path,
) -> tuple[Path, Path]:
    """Generate real Matplotlib evaluation figures from measured adversarial arrays."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figures_dir = Path(figures_dir)
    figures_dir.mkdir(parents=True, exist_ok=True)

    # Warm editorial palette aligned with DESIGN.md
    bg = "#FAF8F4"
    fg = "#1E1B18"
    muted = "#6E655D"
    grid = "#E5DED3"
    fgsm_color = "#B8502E"
    pgd_color = "#2C5E6B"
    cw_color = "#7D4E7A"
    clean_color = "#4A443F"

    n_samples = manifest["cohort_size"]
    clean_acc = manifest["clean_accuracy"] * 100.0
    stage_label = (
        "candidate/exploratory (M1 blocked < 93%)"
        if manifest["evidence_stage"] == "candidate_exploratory"
        else "frozen baseline"
    )

    # Figure 1: Accuracy vs epsilon (+ CW-L2 post-projected reference)
    acc_path = figures_dir / "sprint7_accuracy_vs_eps.png"
    fig, ax = plt.subplots(figsize=(8.0, 4.8), dpi=160)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    fgsm_pts = sorted(
        [
            (c["parameters"]["epsilon"], c["metrics"]["attacked_accuracy"] * 100.0)
            for c in manifest["configurations"]
            if c["attack"] == "FGSM"
        ]
    )
    pgd_pts = sorted(
        [
            (c["parameters"]["epsilon"], c["metrics"]["attacked_accuracy"] * 100.0)
            for c in manifest["configurations"]
            if c["attack"] == "PGD"
        ]
    )
    cw_entries = [c for c in manifest["configurations"] if c["attack"] == "CW-L2"]

    ax.axhline(
        clean_acc,
        color=clean_color,
        linestyle="--",
        linewidth=1.3,
        label=f"Clean accuracy ({clean_acc:.2f}%)",
    )
    if fgsm_pts:
        xs, ys = zip(*fgsm_pts, strict=True)
        ax.plot(
            xs, ys, marker="o", linewidth=2.2, markersize=7, color=fgsm_color, label="FGSM (L∞)"
        )
    if pgd_pts:
        xs, ys = zip(*pgd_pts, strict=True)
        ax.plot(xs, ys, marker="s", linewidth=2.2, markersize=7, color=pgd_color, label="PGD (L∞)")
    if cw_entries:
        cw_acc = cw_entries[0]["metrics"]["attacked_accuracy"] * 100.0
        cw_iter = cw_entries[0]["parameters"]["iterations"]
        ax.axhline(
            cw_acc,
            color=cw_color,
            linestyle=":",
            linewidth=1.8,
            label=f"CW-L2 post-projected ({cw_acc:.2f}%, i={cw_iter})",
        )

    all_ys = [clean_acc] + [y for _, y in fgsm_pts] + [y for _, y in pgd_pts]
    if cw_entries:
        all_ys.append(cw_entries[0]["metrics"]["attacked_accuracy"] * 100.0)
    y_min = max(0.0, min(all_ys) - 3.0)
    y_max = min(100.0, max(all_ys) + 2.5)
    ax.set_ylim(y_min, y_max)
    ax.set_xlabel("Perturbation budget ε (signed-log1p standardized L∞)", color=fg, fontsize=10)
    ax.set_ylabel("Accuracy (%)", color=fg, fontsize=10)
    ax.set_title(
        f"EMBER2018 Accuracy vs. ε — {manifest['split']} operating cohort (n={n_samples})\n"
        f"{stage_label} · {manifest['policy']['feature_count']} scalar features",
        color=fg,
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.grid(True, color=grid, linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(muted)
    ax.spines["bottom"].set_color(muted)
    ax.tick_params(colors=fg)
    ax.legend(frameon=True, facecolor="#FFFFFF", edgecolor=grid, fontsize=9)
    fig.text(
        0.01,
        0.01,
        f"Source: {manifest['source_model']['architecture'].upper()} "
        f"({manifest['source_model']['validation_accuracy'] * 100:.2f}% val) · "
        f"seed={manifest['seed']} · feature-space only (not PE-verified)",
        color=muted,
        fontsize=7.8,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(acc_path, dpi=160, facecolor=bg)
    plt.close(fig)

    # Figure 2: Perturbation norm distributions (L0, L2, Linf)
    norm_path = figures_dir / "sprint7_perturbation_norms.png"
    configs = manifest["configurations"]
    labels_x = [_label_for_config(c) for c in configs]
    colors = [
        fgsm_color if c["attack"] == "FGSM" else pgd_color if c["attack"] == "PGD" else cw_color
        for c in configs
    ]

    fig, axes = plt.subplots(3, 1, figsize=(8.8, 7.8), dpi=160, sharex=True)
    fig.patch.set_facecolor(bg)
    panels = (
        ("L0", "L₀ count (|Δ| > 1e-6)"),
        ("L2", "L₂ norm (standardized)"),
        ("Linf", "L∞ norm (standardized)"),
    )
    positions = np.arange(1, len(configs) + 1)
    for ax, (norm_key, ylabel) in zip(axes, panels, strict=True):
        ax.set_facecolor(bg)
        data = [norm_arrays[c["id"]][norm_key] for c in configs]
        bp = ax.boxplot(
            data,
            positions=positions,
            widths=0.55,
            patch_artist=True,
            showfliers=True,
            flierprops={"marker": ".", "markersize": 3.5, "alpha": 0.45, "markerfacecolor": muted},
            medianprops={"color": "#FFFFFF", "linewidth": 1.6},
        )
        for patch, color in zip(bp["boxes"], colors, strict=True):
            patch.set_facecolor(color)
            patch.set_alpha(0.82)
            patch.set_edgecolor(fg)
            patch.set_linewidth(0.8)
        means = [float(np.mean(arr)) for arr in data]
        ax.scatter(positions, means, marker="D", s=22, color=fg, zorder=4, label="Mean")
        ax.set_ylabel(ylabel, color=fg, fontsize=9.5)
        ax.grid(True, axis="y", color=grid, linewidth=0.8)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(muted)
        ax.spines["bottom"].set_color(muted)
        ax.tick_params(colors=fg, labelsize=8.5)
        if norm_key == "L0":
            ax.legend(
                loc="upper left", frameon=True, facecolor="#FFFFFF", edgecolor=grid, fontsize=8
            )

    axes[-1].set_xticks(positions)
    axes[-1].set_xticklabels(labels_x, fontsize=8.5, color=fg)
    fig.suptitle(
        f"Perturbation Norm Distributions — EMBER2018 {manifest['split']} cohort (n={n_samples})\n"
        f"{stage_label} · signed-log1p standardized coordinates",
        color=fg,
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.01,
        0.008,
        f"Policy: {manifest['policy']['feature_count']} scalar features · "
        f"seed={manifest['seed']} · CW-L2 is post-projected only · "
        "not problem-space validated",
        color=muted,
        fontsize=7.8,
    )
    fig.tight_layout(rect=(0, 0.025, 1, 0.94))
    fig.savefig(norm_path, dpi=160, facecolor=bg)
    plt.close(fig)

    return acc_path, norm_path


def hash_existing_report(path: Path) -> str:
    """Expose SHA-256 helper for callers checking persisted reports."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ensure_under_root(path: Path) -> str:
    """Return a normalized POSIX path relative to repo root when possible."""
    resolved = Path(path).resolve()
    if resolved.is_relative_to(ROOT.resolve()):
        return resolved.relative_to(ROOT.resolve()).as_posix()
    return str(resolved)

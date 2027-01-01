"""Offline educational training trace generator for the dashboard demo.

Produces a compact, deterministic JSON trace capturing a real CPU ``TabularMLP``
before training, during a short mini-batch training loop, and after training on
the exact same held-out sample, with computed input x gradient attribution.

This is an educational trace only — never the frozen M1 baseline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import torch
from src.config import (
    RESULTS_DIR,
    SEED,
    resolve_ember_source,
)
from src.data.ember import (
    FEATURE_DIM,
    FEATURE_GROUPS,
    GENERAL_FIELDS,
    HEADER_OPTIONAL_FIELDS,
    EmberVectorizer,
    feature_names,
    iter_ember_records,
)
from src.data.preprocessing import apply_standardization, compute_scaler_stats, write_json_atomic
from src.models.tabular import TabularMLP
from src.utils.seed import set_seed
from torch import nn

logger = logging.getLogger(__name__)

TRACE_SCHEMA_VERSION = 1
DEFAULT_OUTPUT_PATH: Path = RESULTS_DIR / "training_demo_trace.json"
DEFAULT_SOURCE_FILE = "train_features_1.jsonl"
DEFAULT_HIDDEN: tuple[int, ...] = (64, 32)
DEFAULT_TRAIN_PER_CLASS = 128
DEFAULT_EVAL_PER_CLASS = 32
DEFAULT_EPOCHS = 12
DEFAULT_BATCH_SIZE = 32
DEFAULT_LR = 0.005
TOP_ATTRIBUTION_FEATURES = 10

_SECTION_SCALAR_LABELS = (
    "section_count",
    "section_zero_size_count",
    "section_empty_name_count",
    "section_rx_count",
    "section_write_count",
)


def ember_feature_label(index: int) -> dict[str, str | int]:
    """Return canonical group and human-readable label for an EMBER2018 v2 index.

    Labels match ``docs/data/ember_feature_layout.md`` verbatim.
    """
    if not 0 <= index < FEATURE_DIM:
        raise ValueError(f"feature index must be in [0, {FEATURE_DIM - 1}], got {index}")

    names = feature_names()
    base_name = names[index]
    group = ""
    local_idx = index
    for name, (start, stop) in FEATURE_GROUPS.items():
        if start <= index < stop:
            group = name
            local_idx = index - start
            break

    label = base_name
    if group == "histogram":
        label = f"histogram[byte 0x{local_idx:02x}]"
    elif group == "byteentropy":
        row, col = divmod(local_idx, 16)
        label = f"byteentropy[entropy_bin={row}, byte_bin={col}]"
    elif group == "strings":
        if local_idx == 0:
            label = "strings.numstrings"
        elif local_idx == 1:
            label = "strings.avlength"
        elif local_idx == 2:
            label = "strings.printables"
        elif 3 <= local_idx < 99:
            char_code = 32 + (local_idx - 3)
            label = f"strings.printabledist[{local_idx - 3}] (ASCII {char_code})"
        elif local_idx == 99:
            label = "strings.entropy"
        elif local_idx == 100:
            label = "strings.paths"
        elif local_idx == 101:
            label = "strings.urls"
        elif local_idx == 102:
            label = "strings.registry"
        else:
            label = "strings.MZ"
    elif group == "general":
        label = f"general.{GENERAL_FIELDS[local_idx]}"
    elif group == "header":
        if local_idx == 0:
            label = "header.coff.timestamp"
        elif local_idx < 11:
            label = f"header.coff.machine_hash[{local_idx - 1}]"
        elif local_idx < 21:
            label = f"header.coff.characteristics_hash[{local_idx - 11}]"
        elif local_idx < 31:
            label = f"header.optional.subsystem_hash[{local_idx - 21}]"
        elif local_idx < 41:
            label = f"header.optional.dll_characteristics_hash[{local_idx - 31}]"
        elif local_idx < 51:
            label = f"header.optional.magic_hash[{local_idx - 41}]"
        else:
            label = f"header.optional.{HEADER_OPTIONAL_FIELDS[local_idx - 51]}"
    elif group == "section":
        if local_idx < 5:
            label = _SECTION_SCALAR_LABELS[local_idx]
        elif local_idx < 55:
            label = f"section.name_size_hash[{local_idx - 5}]"
        elif local_idx < 105:
            label = f"section.name_entropy_hash[{local_idx - 55}]"
        elif local_idx < 155:
            label = f"section.name_vsize_hash[{local_idx - 105}]"
        elif local_idx < 205:
            label = f"section.entry_name_hash[{local_idx - 155}]"
        else:
            label = f"section.entry_props_hash[{local_idx - 205}]"
    elif group == "imports":
        if local_idx < 256:
            label = f"imports.library_hash[{local_idx}]"
        else:
            label = f"imports.library_function_hash[{local_idx - 256}]"
    elif group == "exports":
        label = f"exports.name_hash[{local_idx}]"
    elif group == "datadirectories":
        entry, field_idx = divmod(local_idx, 2)
        field = "size" if field_idx == 0 else "virtual_address"
        label = f"datadirectories[{entry}].{field}"

    return {"index": index, "group": group, "name": base_name, "label": label}


def _round_float(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def _group_summary(vector: np.ndarray) -> list[dict[str, Any]]:
    """Summarize each of the 9 EMBER groups for visual display of one sample."""
    summary: list[dict[str, Any]] = []
    for name, (start, stop) in FEATURE_GROUPS.items():
        chunk = vector[start:stop]
        l2_norm = float(np.linalg.norm(chunk))
        summary.append(
            {
                "group": name,
                "start": start,
                "stop": stop,
                "dim": stop - start,
                "nonzero_count": int(np.count_nonzero(chunk)),
                "l2_norm": _round_float(l2_norm, 5),
                "mean_abs": _round_float(float(np.mean(np.abs(chunk))), 5),
            }
        )
    return summary


def _evaluate_model(
    model: nn.Module, X_tensor: torch.Tensor, y_tensor: torch.Tensor, criterion: nn.Module
) -> dict[str, float]:
    model.eval()
    with torch.no_grad():
        logits = model(X_tensor)
        loss = float(criterion(logits, y_tensor).item())
        probs = torch.sigmoid(logits)
        preds = (probs >= 0.5).float()
        acc = float((preds == y_tensor).float().mean().item())
    return {"loss": _round_float(loss, 6), "accuracy": _round_float(acc, 6)}


def _probe_sample(
    model: nn.Module, x_tensor: torch.Tensor, true_label: int, criterion: nn.Module
) -> dict[str, Any]:
    model.eval()
    with torch.no_grad():
        logit = float(model(x_tensor).item())
        prob_malicious = float(torch.sigmoid(torch.tensor(logit)).item())
        target = torch.tensor([float(true_label)], dtype=torch.float32)
        loss = float(criterion(torch.tensor([logit], dtype=torch.float32), target).item())
    predicted_label = 1 if prob_malicious >= 0.5 else 0
    return {
        "logit": _round_float(logit, 6),
        "prob_malicious": _round_float(prob_malicious, 6),
        "prob_benign": _round_float(1.0 - prob_malicious, 6),
        "predicted_label": predicted_label,
        "predicted_class": "malicious" if predicted_label == 1 else "benign",
        "loss": _round_float(loss, 6),
        "correct": predicted_label == true_label,
    }


def _compute_input_x_gradient(
    model: nn.Module,
    x_raw: np.ndarray,
    x_std: np.ndarray,
    top_k: int = TOP_ATTRIBUTION_FEATURES,
) -> dict[str, Any]:
    """Compute exact input x gradient attribution wrt the malicious logit."""
    model.eval()
    x_in = torch.tensor(x_std[None, :], dtype=torch.float32, requires_grad=True)
    logit = model(x_in)
    model.zero_grad(set_to_none=True)
    logit.backward()
    grad = x_in.grad.detach().cpu().numpy()[0]
    attrib = x_std * grad

    top_indices = np.argsort(np.abs(attrib))[::-1][:top_k]
    top_features: list[dict[str, Any]] = []
    for idx in top_indices:
        idx_int = int(idx)
        meta = ember_feature_label(idx_int)
        top_features.append(
            {
                **meta,
                "raw_value": _round_float(float(x_raw[idx_int]), 6),
                "standardized_value": _round_float(float(x_std[idx_int]), 6),
                "gradient": _round_float(float(grad[idx_int]), 6),
                "attribution": _round_float(float(attrib[idx_int]), 6),
                "abs_attribution": _round_float(abs(float(attrib[idx_int])), 6),
                "direction": "malicious" if float(attrib[idx_int]) >= 0 else "benign",
            }
        )

    group_attributions: list[dict[str, Any]] = []
    total_abs = float(np.sum(np.abs(attrib))) or 1.0
    for name, (start, stop) in FEATURE_GROUPS.items():
        chunk = attrib[start:stop]
        abs_sum = float(np.sum(np.abs(chunk)))
        signed_sum = float(np.sum(chunk))
        group_attributions.append(
            {
                "group": name,
                "signed_sum": _round_float(signed_sum, 6),
                "abs_sum": _round_float(abs_sum, 6),
                "share": _round_float(abs_sum / total_abs, 6),
                "direction": "malicious" if signed_sum >= 0 else "benign",
            }
        )
    group_attributions.sort(key=lambda item: item["abs_sum"], reverse=True)

    return {
        "method": "input_x_gradient",
        "target": "malicious_logit",
        "note": (
            "Computed as standardized_input * d(logit)/d(input) on the trained model in eval mode. "
            "Measures local linear sensitivity on this vector, not causal proof of file intent."
        ),
        "top_features": top_features,
        "group_attributions": group_attributions,
    }


def _load_real_ember_subset(
    source_dir: Path,
    source_file: str,
    *,
    train_per_class: int,
    eval_per_class: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]], dict[str, Any]]:
    path = source_dir / source_file
    if not path.is_file():
        raise FileNotFoundError(f"EMBER source file not found: {path}")

    needed_per_class = train_per_class + eval_per_class
    vectorizer = EmberVectorizer()
    rows_by_label: dict[int, list[np.ndarray]] = {0: [], 1: []}
    meta_by_label: dict[int, list[dict[str, Any]]] = {0: [], 1: []}
    scanned = 0
    skipped_unlabeled = 0

    for _line_no, record in iter_ember_records(path):
        scanned += 1
        label = int(record.get("label", -1))
        if label not in (0, 1):
            skipped_unlabeled += 1
            continue
        if len(rows_by_label[label]) >= needed_per_class:
            continue
        vec = vectorizer.transform(record)
        rows_by_label[label].append(vec)
        meta_by_label[label].append(
            {
                "sha256": str(record["sha256"]),
                "appeared": str(record["appeared"]),
                "label": label,
            }
        )
        if len(rows_by_label[0]) >= needed_per_class and len(rows_by_label[1]) >= needed_per_class:
            break

    if len(rows_by_label[0]) < needed_per_class or len(rows_by_label[1]) < needed_per_class:
        raise ValueError(
            f"Insufficient labeled EMBER rows in {path}: "
            f"benign={len(rows_by_label[0])}, malicious={len(rows_by_label[1])}, "
            f"needed={needed_per_class} per class"
        )

    X_train = np.stack(
        rows_by_label[0][:train_per_class] + rows_by_label[1][:train_per_class], axis=0
    ).astype(np.float32)
    y_train = np.array([0] * train_per_class + [1] * train_per_class, dtype=np.int64)

    X_eval = np.stack(
        rows_by_label[0][train_per_class:needed_per_class]
        + rows_by_label[1][train_per_class:needed_per_class],
        axis=0,
    ).astype(np.float32)
    y_eval = np.array([0] * eval_per_class + [1] * eval_per_class, dtype=np.int64)
    eval_meta = (
        meta_by_label[0][train_per_class:needed_per_class]
        + meta_by_label[1][train_per_class:needed_per_class]
    )

    provenance = {
        "data_source": "ember2018_raw_local",
        "data_label": "Real EMBER2018 v2 (local raw JSONL subset)",
        "is_synthetic": False,
        "source_file": source_file,
        "records_scanned": scanned,
        "skipped_unlabeled": skipped_unlabeled,
    }
    return X_train, y_train, X_eval, y_eval, eval_meta, provenance


def _build_synthetic_subset(
    *,
    seed: int,
    train_per_class: int,
    eval_per_class: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]], dict[str, Any]]:
    rng = np.random.default_rng(seed)
    total_per_class = train_per_class + eval_per_class
    signal_dims = [512, 513, 611, 616, 617, 623, 688, 692, 943, 2351]

    def make_class(label: int, count: int) -> np.ndarray:
        X = rng.normal(0.0, 0.4, size=(count, FEATURE_DIM)).astype(np.float32)
        shift = 1.8 if label == 1 else -1.8
        for idx in signal_dims:
            X[:, idx] = rng.normal(shift, 0.6, size=count).astype(np.float32)
        return X

    X0 = make_class(0, total_per_class)
    X1 = make_class(1, total_per_class)
    X_train = np.concatenate([X0[:train_per_class], X1[:train_per_class]], axis=0)
    y_train = np.array([0] * train_per_class + [1] * train_per_class, dtype=np.int64)
    X_eval = np.concatenate([X0[train_per_class:], X1[train_per_class:]], axis=0)
    y_eval = np.array([0] * eval_per_class + [1] * eval_per_class, dtype=np.int64)
    eval_meta = [
        {
            "sha256": hashlib.sha256(f"synthetic-{seed}-{lbl}-{i}".encode()).hexdigest(),
            "appeared": "synthetic",
            "label": lbl,
        }
        for lbl in (0, 1)
        for i in range(eval_per_class)
    ]
    provenance = {
        "data_source": "synthetic_demo",
        "data_label": "Synthetic demo data (NOT real EMBER2018 malware features)",
        "is_synthetic": True,
        "source_file": None,
        "records_scanned": total_per_class * 2,
        "skipped_unlabeled": 0,
    }
    return X_train, y_train, X_eval, y_eval, eval_meta, provenance


def generate_training_trace(
    *,
    source_dir: Path | None = None,
    source_file: str = DEFAULT_SOURCE_FILE,
    synthetic: bool = False,
    seed: int = SEED,
    train_per_class: int = DEFAULT_TRAIN_PER_CLASS,
    eval_per_class: int = DEFAULT_EVAL_PER_CLASS,
    epochs: int = DEFAULT_EPOCHS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    lr: float = DEFAULT_LR,
    hidden: tuple[int, ...] = DEFAULT_HIDDEN,
) -> dict[str, Any]:
    """Run a real deterministic CPU TabularMLP training loop and record the trace."""
    if batch_size < 2:
        raise ValueError("batch_size must be >= 2 for BatchNorm1d")

    set_seed(seed)

    if synthetic:
        X_train_raw, y_train, X_eval_raw, y_eval, eval_meta, provenance = _build_synthetic_subset(
            seed=seed, train_per_class=train_per_class, eval_per_class=eval_per_class
        )
    else:
        resolved = source_dir if source_dir is not None else resolve_ember_source()
        X_train_raw, y_train, X_eval_raw, y_eval, eval_meta, provenance = _load_real_ember_subset(
            resolved, source_file, train_per_class=train_per_class, eval_per_class=eval_per_class
        )

    # Strictly train-only standardization (reusing repository helper).
    mean, scale = compute_scaler_stats(X_train_raw)
    X_train_std = apply_standardization(X_train_raw, mean, scale)
    X_eval_std = apply_standardization(X_eval_raw, mean, scale)

    # Clip extreme standardized outliers for numerical stability in tiny educational loop.
    X_train_std = np.clip(X_train_std, -10.0, 10.0).astype(np.float32)
    X_eval_std = np.clip(X_eval_std, -10.0, 10.0).astype(np.float32)

    X_train_t = torch.tensor(X_train_std, dtype=torch.float32)
    y_train_t = torch.tensor(y_train, dtype=torch.float32)
    X_eval_t = torch.tensor(X_eval_std, dtype=torch.float32)
    y_eval_t = torch.tensor(y_eval, dtype=torch.float32)

    criterion = nn.BCEWithLogitsLoss()

    # Fixed initial weights for deterministic before/after comparison.
    set_seed(seed)
    model = TabularMLP(input_dim=FEATURE_DIM, hidden=hidden, dropout=0.0)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)

    # Snapshot untrained predictions on all eval samples to choose one honest probe
    # deterministically: first held-out sample where untrained model is wrong or near 0.5.
    init_metrics_train = _evaluate_model(model, X_train_t, y_train_t, criterion)
    init_metrics_eval = _evaluate_model(model, X_eval_t, y_eval_t, criterion)
    init_probes = [
        _probe_sample(model, X_eval_t[i : i + 1], int(y_eval[i]), criterion)
        for i in range(len(y_eval))
    ]
    init_state = {k: v.clone() for k, v in model.state_dict().items()}

    # Training loop recording every epoch (and batch loss summaries).
    rng = np.random.default_rng(seed)
    history: list[dict[str, Any]] = []
    probe_probs_by_epoch: list[list[float]] = []

    for epoch in range(1, epochs + 1):
        model.train()
        order = rng.permutation(len(y_train_t))
        batch_losses: list[float] = []
        for start in range(0, len(order), batch_size):
            batch_idx = order[start : start + batch_size]
            if len(batch_idx) < 2:
                continue
            xb = X_train_t[batch_idx]
            yb = y_train_t[batch_idx]
            optimizer.zero_grad(set_to_none=True)
            logits = model(xb)
            loss = criterion(logits, yb)
            loss.backward()
            optimizer.step()
            batch_losses.append(_round_float(float(loss.item()), 6))

        train_metrics = _evaluate_model(model, X_train_t, y_train_t, criterion)
        eval_metrics = _evaluate_model(model, X_eval_t, y_eval_t, criterion)
        epoch_probes = [
            _probe_sample(model, X_eval_t[i : i + 1], int(y_eval[i]), criterion)["prob_malicious"]
            for i in range(len(y_eval))
        ]
        probe_probs_by_epoch.append(epoch_probes)
        history.append(
            {
                "epoch": epoch,
                "train_loss": train_metrics["loss"],
                "train_accuracy": train_metrics["accuracy"],
                "eval_loss": eval_metrics["loss"],
                "eval_accuracy": eval_metrics["accuracy"],
                "batch_count": len(batch_losses),
                "batch_losses": batch_losses,
            }
        )

    final_probes = [
        _probe_sample(model, X_eval_t[i : i + 1], int(y_eval[i]), criterion)
        for i in range(len(y_eval))
    ]

    # Deterministic probe selection: prefer first held-out sample that flipped from wrong -> right;
    # otherwise first held-out sample that is finally right with largest probability shift.
    flipped = [
        i
        for i in range(len(y_eval))
        if (not init_probes[i]["correct"]) and final_probes[i]["correct"]
    ]
    if flipped:
        probe_idx = flipped[0]
        selection_rule = "first_held_out_wrong_to_right"
    else:
        probe_idx = max(
            range(len(y_eval)),
            key=lambda i: abs(final_probes[i]["prob_malicious"] - init_probes[i]["prob_malicious"]),
        )
        selection_rule = "largest_held_out_probability_shift"

    before_probe = init_probes[probe_idx]
    after_probe = final_probes[probe_idx]
    probe_meta = eval_meta[probe_idx]

    # Attach exact probe trajectory to each epoch entry.
    for epoch_i, entry in enumerate(history):
        p_mal = probe_probs_by_epoch[epoch_i][probe_idx]
        entry["probe_prob_malicious"] = p_mal
        entry["probe_predicted_class"] = "malicious" if p_mal >= 0.5 else "benign"

    # Compute exact input x gradient on trained model.
    attribution = _compute_input_x_gradient(model, X_eval_raw[probe_idx], X_eval_std[probe_idx])

    # Also compute untrained attribution strictly from init_state for reference comparison.
    init_model = TabularMLP(input_dim=FEATURE_DIM, hidden=hidden, dropout=0.0)
    init_model.load_state_dict(init_state)
    before_top = _compute_input_x_gradient(
        init_model, X_eval_raw[probe_idx], X_eval_std[probe_idx], top_k=5
    )

    parameter_count = sum(p.numel() for p in model.parameters())
    layer_dims = [FEATURE_DIM, *hidden, 1]

    trace: dict[str, Any] = {
        "schema_version": TRACE_SCHEMA_VERSION,
        "purpose": "offline_educational_demo",
        "disclaimer": (
            "Offline educational trace only. This small CPU run is NOT the frozen M1 baseline "
            "(models/sprint4/baseline_v1) and must not be used for benchmark acceptance."
        ),
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "provenance": provenance,
        "model": {
            "class": "TabularMLP",
            "module": "src/models/tabular.py",
            "input_dim": FEATURE_DIM,
            "hidden_dims": list(hidden),
            "layer_dims": layer_dims,
            "dropout": 0.0,
            "parameter_count": int(parameter_count),
            "device": "cpu",
        },
        "training": {
            "seed": seed,
            "optimizer": "Adam",
            "loss_function": "BCEWithLogitsLoss",
            "learning_rate": lr,
            "epochs": epochs,
            "batch_size": batch_size,
            "train_rows": int(len(y_train)),
            "eval_rows": int(len(y_eval)),
            "train_per_class": train_per_class,
            "eval_per_class": eval_per_class,
            "standardization": "train_only_zscore_clipped_[-10,10]",
            "initial_train_metrics": init_metrics_train,
            "initial_eval_metrics": init_metrics_eval,
            "final_train_metrics": {
                "loss": history[-1]["train_loss"],
                "accuracy": history[-1]["train_accuracy"],
            },
            "final_eval_metrics": {
                "loss": history[-1]["eval_loss"],
                "accuracy": history[-1]["eval_accuracy"],
            },
            "history": history,
        },
        "probe": {
            "eval_index": probe_idx,
            "selection_rule": selection_rule,
            "sha256": probe_meta["sha256"],
            "appeared": probe_meta["appeared"],
            "true_label": int(probe_meta["label"]),
            "true_class": "malicious" if int(probe_meta["label"]) == 1 else "benign",
            "feature_dim": FEATURE_DIM,
            "nonzero_features": int(np.count_nonzero(X_eval_raw[probe_idx])),
            "group_summary": _group_summary(X_eval_raw[probe_idx]),
        },
        "before": before_probe,
        "after": {
            **after_probe,
            "prob_malicious_delta": _round_float(
                after_probe["prob_malicious"] - before_probe["prob_malicious"], 6
            ),
            "logit_delta": _round_float(after_probe["logit"] - before_probe["logit"], 6),
            "loss_delta": _round_float(after_probe["loss"] - before_probe["loss"], 6),
        },
        "attribution_before_preview": {
            "method": before_top["method"],
            "top_features": before_top["top_features"],
        },
        "attribution": attribution,
    }
    return trace


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an offline educational TabularMLP training trace JSON for /dashboard/."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Destination JSON path (default: docs/results/training_demo_trace.json).",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=None,
        help="Optional local EMBER2018 raw directory (defaults to resolve_ember_source()).",
    )
    parser.add_argument(
        "--source-file",
        default=DEFAULT_SOURCE_FILE,
        help=f"Raw EMBER2018 JSONL filename to sample (default: {DEFAULT_SOURCE_FILE}).",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Use clearly labeled synthetic demo data instead of real EMBER2018 records.",
    )
    parser.add_argument("--seed", type=int, default=SEED, help=f"Random seed (default: {SEED}).")
    parser.add_argument("--epochs", type=int, default=DEFAULT_EPOCHS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--lr", type=float, default=DEFAULT_LR)
    parser.add_argument("--train-per-class", type=int, default=DEFAULT_TRAIN_PER_CLASS)
    parser.add_argument("--eval-per-class", type=int, default=DEFAULT_EVAL_PER_CLASS)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args(argv)
    trace = generate_training_trace(
        source_dir=args.source_dir,
        source_file=args.source_file,
        synthetic=args.synthetic,
        seed=args.seed,
        train_per_class=args.train_per_class,
        eval_per_class=args.eval_per_class,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
    )
    write_json_atomic(args.output, trace)
    logger.info(
        "Wrote training demo trace to %s (data=%s, probe=%s, before=%.4f, after=%.4f, eval_acc=%.4f)",
        args.output,
        trace["provenance"]["data_source"],
        trace["probe"]["true_class"],
        trace["before"]["prob_malicious"],
        trace["after"]["prob_malicious"],
        trace["training"]["final_eval_metrics"]["accuracy"],
    )
    # Also ensure output is valid strict JSON with no NaN/Inf.
    json.loads(
        args.output.read_text(encoding="utf-8"),
        parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

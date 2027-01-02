"""Colab-ready Phase 2 CIC-IDS-2017 defense runner reusing ``src/defenses/``.

Stages (each independently resumable and checkpointed to ``--models-dir``):
  baselines          -- TabularMLP, TabularCNN, HistGBDT, optional LightGBM
  at                 -- Madry AT + policy & unconstrained Linf + CW-L2 attacks
  ensemble_distill   -- 3-family ensemble, cross-family transfer, distillation T=20->1
  sanitizer_detector -- InputSanitizer (no-DAE/+DAE), standalone detector, BPDA
  ablation           -- 8-config fail-closed DefensePipeline, replay vs adaptive, latency
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
import torch
from scipy.special import expit, logit
from sklearn.ensemble import HistGradientBoostingClassifier
from src.attacks.constraints import FeaturePolicy
from src.attacks.transfer import directional_metrics
from src.config import ROOT, SEED
from src.data.loader import load_cicids2017
from src.data.preprocessing import sha256_file, write_json_atomic
from src.defenses.adversarial_training import pgd_batch, policy_bounds_tensors
from src.defenses.cicids_protocol import (
    CICIDS_POLICY_RELPATH,
    build_cicids_report,
    fit_signed_log_scaler,
    load_cicids_cohort,
    load_cicids_policy,
    scale_in_chunks,
    verify_cicids_splits_manifest,
)
from src.defenses.detector import AdversarialDetector, DetectorConfig
from src.defenses.ensemble import DiverseEnsemble, sklearn_member, torch_member
from src.defenses.pipeline import DefensePipeline
from src.defenses.sanitizer import InputSanitizer, SanitizerConfig
from src.evaluation.attacks import attack_metrics
from src.evaluation.binary import binary_metrics, threshold_at_tpr
from src.models.export import check_onnx_availability
from src.models.frozen import transform  # noqa: F401
from src.models.sampling import index_hash, sample_indices, validation_partitions
from src.models.tabular import TabularCNN, TabularMLP
from src.models.tuning import fit_temperature, probability_metrics
from src.utils.provenance import package_version, resolve_device
from src.utils.seed import set_seed
from torch import nn

logger = logging.getLogger(__name__)
STAGES = ("baselines", "at", "ensemble_distill", "sanitizer_detector", "ablation")


def _prob_to_logit(probs: np.ndarray) -> np.ndarray:
    return logit(np.clip(np.asarray(probs, dtype=np.float64), 1e-6, 1.0 - 1e-6))


def _predict_logits(model: nn.Module, X: np.ndarray, *, device: str, batch_size: int = 2048):
    first_param = next(model.parameters(), None)
    original_device = first_param.device if first_param is not None else torch.device("cpu")
    target_device = torch.device(device)
    moved = original_device != target_device
    if moved:
        model.to(target_device)
    model.eval()
    chunks = []
    try:
        with torch.inference_mode():
            for start in range(0, len(X), batch_size):
                xb = torch.from_numpy(
                    np.asarray(X[start : start + batch_size], dtype=np.float32)
                ).to(target_device)
                chunks.append(model(xb).reshape(-1).cpu().numpy())
    finally:
        if moved:
            model.to(original_device)
    return np.concatenate(chunks)


def _predict_labels(model: nn.Module, X: np.ndarray, *, temperature: float = 1.0, device="cpu"):
    logits = _predict_logits(model, X, device=device)
    probs = expit(logits.astype(np.float64) / temperature)
    return (probs >= 0.5).astype(np.int64), probs


def _train_torch_classifier(
    model: nn.Module,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_sel: np.ndarray,
    y_sel: np.ndarray,
    *,
    epochs: int,
    batch_size: int,
    lr: float,
    weight_decay: float,
    device: str,
    seed: int,
    soft_targets: np.ndarray | None = None,
    temperature: float = 1.0,
) -> tuple[nn.Module, list[dict[str, float]], int]:
    set_seed(seed)
    model = model.to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(epochs, 1))
    xt = torch.from_numpy(np.asarray(X_train, dtype=np.float32)).to(device)
    yt = torch.from_numpy(
        np.asarray(soft_targets if soft_targets is not None else y_train, dtype=np.float32)
    ).to(device)
    xs = torch.from_numpy(np.asarray(X_sel, dtype=np.float32)).to(device)
    ys = np.asarray(y_sel, dtype=np.float64)
    gen = torch.Generator().manual_seed(seed)
    drop_last = len(xt) % batch_size == 1
    best_nll, best_state, best_ep = float("inf"), None, 1
    history = []

    for ep in range(epochs):
        model.train()
        order = torch.randperm(len(xt), generator=gen).to(device)
        limit = len(order) - (len(order) % batch_size if drop_last else 0)
        total, count = 0.0, 0
        for start in range(0, limit, batch_size):
            idx = order[start : start + batch_size]
            opt.zero_grad(set_to_none=True)
            logits = model(xt[idx]).reshape(-1) / temperature
            loss = nn.functional.binary_cross_entropy_with_logits(logits, yt[idx])
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite training loss")
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total += float(loss.item()) * len(idx)
            count += len(idx)
        sched.step()
        model.eval()
        with torch.inference_mode():
            sel_logits = torch.cat(
                [model(xs[s : s + 2048]).reshape(-1) for s in range(0, len(xs), 2048)]
            ).cpu()
        sl = sel_logits.numpy().astype(np.float64)
        sel_nll = float(np.mean(np.logaddexp(0, sl) - ys * sl))
        sel_acc = float(np.mean((sl >= 0.0) == ys))
        history.append(
            {
                "epoch": ep + 1,
                "train_loss": total / max(count, 1),
                "selection_nll": sel_nll,
                "selection_accuracy": sel_acc,
            }
        )
        if sel_nll < best_nll:
            best_nll = sel_nll
            best_ep = ep + 1
            best_state = copy.deepcopy({k: v.cpu() for k, v in model.state_dict().items()})
    assert best_state is not None
    model.cpu()
    model.load_state_dict(best_state)
    return model, history, best_ep


def _torch_fgsm_pgd(
    model: nn.Module,
    X_raw: np.ndarray,
    X_scaled: np.ndarray,
    y: np.ndarray,
    mean: np.ndarray,
    scale: np.ndarray,
    *,
    epsilon: float,
    steps: int,
    step_size: float,
    policy: FeaturePolicy | None,
    device: str,
    temperature: float = 1.0,
) -> np.ndarray:
    """Fast GPU FGSM/PGD with optional policy projection in raw feature space."""
    if epsilon <= 0:
        return np.asarray(X_scaled, dtype=np.float32).copy()
    model_t = model.to(device).eval()
    mask_t = low_t = high_t = None
    if policy is not None:
        m, lo, hi = policy_bounds_tensors(policy, mean, scale)
        mask_t, low_t, high_t = m.to(device), lo.to(device), hi.to(device)
    x_adv = torch.from_numpy(np.asarray(X_scaled, dtype=np.float32)).to(device)
    y_t = torch.from_numpy(np.asarray(y, dtype=np.float32)).to(device)

    class _ScaledModel(nn.Module):
        def __init__(self, inner: nn.Module, temp: float):
            super().__init__()
            self.inner = inner
            self.temp = temp

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.inner(x) / self.temp

    wrapped = _ScaledModel(model_t, temperature)
    x0_t = torch.from_numpy(np.asarray(X_scaled, dtype=np.float32)).to(device)
    for _ in range(max(steps, 1)):
        x_next = pgd_batch(
            wrapped,
            x_adv,
            y_t,
            epsilon=epsilon,
            steps=1,
            step_size=epsilon if steps == 1 else min(step_size, epsilon),
            random_start=False,
            mask=mask_t,
            low=low_t,
            high=high_t,
        )
        if policy is not None:
            proj = policy.project(x_next.cpu().numpy(), X_raw, mean, scale, epsilon)
            x_adv = torch.from_numpy(proj).to(device)
        else:
            x_adv = x0_t + torch.clamp(x_next - x0_t, -epsilon, epsilon)
    model_t.cpu()
    return x_adv.cpu().numpy().astype(np.float32)


def _cw_l2_logit_margin(
    model: nn.Module,
    X_raw: np.ndarray,
    X_scaled: np.ndarray,
    y: np.ndarray,
    mean: np.ndarray,
    scale: np.ndarray,
    *,
    policy: FeaturePolicy | None = None,
    iterations: int = 80,
    lr: float = 0.02,
    const: float = 1.0,
    confidence: float = 0.0,
    device: str = "cpu",
) -> np.ndarray:
    """Batched logit-margin CW-L2 attack (works even under T=20 distillation)."""
    model_t = model.to(device).eval()
    x0 = torch.from_numpy(np.asarray(X_scaled, dtype=np.float32)).to(device)
    y_sign = torch.from_numpy(np.where(y == 1, 1.0, -1.0).astype(np.float32)).to(device)
    delta = torch.zeros_like(x0, requires_grad=True)
    mask_t = low_t = high_t = None
    if policy is not None:
        m, lo, hi = policy_bounds_tensors(policy, mean, scale)
        mask_t, low_t, high_t = m.to(device), lo.to(device), hi.to(device)
    opt = torch.optim.Adam([delta], lr=lr)
    best_adv = x0.detach().clone()
    best_l2 = torch.full((len(x0),), float("inf"), device=device)

    for _ in range(iterations):
        opt.zero_grad(set_to_none=True)
        d = delta * mask_t if mask_t is not None else delta
        cand = x0 + d
        if low_t is not None and high_t is not None:
            cand = torch.clamp(cand, min=low_t, max=high_t)
        logits = model_t(cand).reshape(-1)
        margin = torch.clamp(y_sign * logits + confidence, min=0.0)
        l2_sq = torch.sum((cand - x0) ** 2, dim=1)
        loss = torch.mean(l2_sq + const * margin)
        loss.backward()
        opt.step()
        with torch.no_grad():
            flipped = (y_sign * logits) < 0
            better = flipped & (l2_sq < best_l2)
            best_l2 = torch.where(better, l2_sq, best_l2)
            best_adv[better] = cand[better]
    model_t.cpu()
    result = best_adv.cpu().numpy().astype(np.float32)
    if policy is not None:
        result = policy.project(result, X_raw, mean, scale, epsilon=None)
    return result


def _bpda_pgd(
    model: nn.Module,
    sanitizer: InputSanitizer,
    X_scaled: np.ndarray,
    y: np.ndarray,
    *,
    epsilon: float = 0.2,
    steps: int = 10,
    step_size: float = 0.03,
    device: str = "cpu",
) -> np.ndarray:
    """Adaptive Straight-Through BPDA-PGD crafting directly through ``sanitizer``."""
    model_t = model.to(device).eval()
    x0 = torch.from_numpy(np.asarray(X_scaled, dtype=np.float32)).to(device)
    y_t = torch.from_numpy(np.asarray(y, dtype=np.float32)).to(device)
    x_adv = x0.clone()
    criterion = nn.BCEWithLogitsLoss()
    for _ in range(steps):
        x_san_np = sanitizer.transform(x_adv.detach().cpu().numpy())
        x_san = torch.from_numpy(x_san_np).to(device).detach().requires_grad_(True)
        loss = criterion(model_t(x_san).reshape(-1), y_t)
        grad = torch.autograd.grad(loss, x_san)[0]
        x_next = x_adv.detach() + step_size * grad.sign()
        x_adv = x0 + torch.clamp(x_next - x0, -epsilon, epsilon)
    model_t.cpu()
    return x_adv.cpu().numpy().astype(np.float32)


def _eval_attack(
    model: nn.Module,
    X_clean: np.ndarray,
    X_adv: np.ndarray,
    y: np.ndarray,
    *,
    temperature: float = 1.0,
    device: str = "cpu",
) -> dict[str, Any]:
    before, _ = _predict_labels(model, X_clean, temperature=temperature, device=device)
    after, _ = _predict_labels(model, X_adv, temperature=temperature, device=device)
    return {
        "metrics": attack_metrics(y, before, after, X_clean, X_adv),
        "outcomes": directional_metrics(y, before, after),
        "classification": binary_metrics(y, after.astype(np.float64), 0.5),
    }


def _load_bundle(models_dir: Path, hidden_default: tuple[int, ...] = (256, 128, 64)):
    meta = json.loads((models_dir / "meta.json").read_text(encoding="utf-8"))
    with np.load(models_dir / "scaler.npz", allow_pickle=False) as sc:
        mean, scale = sc["mean"].copy(), sc["scale"].copy()
    dim = int(meta["feature_dim"])
    hidden = tuple(meta["mlp_hidden"]) if "mlp_hidden" in meta else hidden_default
    mlp = TabularMLP(dim, hidden, float(meta.get("dropout", 0.2)))
    mlp.load_state_dict(
        torch.load(models_dir / "mlp_clean.pt", map_location="cpu", weights_only=True)
    )
    mlp.eval()
    return meta, mean, scale, mlp


def _load_dataset_arrays(
    data_dir: Path,
    mean: np.ndarray,
    scale: np.ndarray,
    *,
    max_train: int | None,
    max_val: int | None,
    seed: int,
):
    train = load_cicids2017("train", root=data_dir, mmap_mode="r")
    val = load_cicids2017("val", root=data_dir, mmap_mode="r")
    tr_idx = sample_indices(train.y, max_train, seed)
    va_idx = sample_indices(val.y, max_val, seed)
    X_tr = scale_in_chunks(train.X, mean, scale, tr_idx)
    y_tr = np.asarray(train.y[tr_idx], dtype=np.int64)
    X_va = scale_in_chunks(val.X, mean, scale, va_idx)
    y_va = np.asarray(val.y[va_idx], dtype=np.int64)
    return X_tr, y_tr, X_va, y_va, tr_idx, va_idx


def run_baselines(args: argparse.Namespace) -> dict[str, Any]:
    started = time.perf_counter()
    device = resolve_device(args.device)
    data_dir, models_dir, results_dir = (
        Path(args.data_dir),
        Path(args.models_dir),
        Path(args.results_dir),
    )
    manifest = verify_cicids_splits_manifest(data_dir, ("train", "val", "test"))
    train = load_cicids2017("train", root=data_dir, mmap_mode="r")
    val = load_cicids2017("val", root=data_dir, mmap_mode="r")
    test = load_cicids2017("test", root=data_dir, mmap_mode="r")
    tr_idx = sample_indices(train.y, args.max_train, args.seed)
    va_idx = sample_indices(val.y, args.max_val, args.seed)
    sel, cal, op = validation_partitions(val.y[va_idx], args.seed)
    sel_idx, cal_idx, op_idx = va_idx[sel], va_idx[cal], va_idx[op]
    mean, scale = fit_signed_log_scaler(train.X, tr_idx)
    X_tr = scale_in_chunks(train.X, mean, scale, tr_idx)
    y_tr = np.asarray(train.y[tr_idx], dtype=np.int64)
    X_sel = scale_in_chunks(val.X, mean, scale, sel_idx)
    y_sel = np.asarray(val.y[sel_idx], dtype=np.int64)
    X_cal = scale_in_chunks(val.X, mean, scale, cal_idx)
    y_cal = np.asarray(val.y[cal_idx], dtype=np.int64)
    X_op = scale_in_chunks(val.X, mean, scale, op_idx)
    y_op = np.asarray(val.y[op_idx], dtype=np.int64)
    X_te = scale_in_chunks(test.X, mean, scale)
    y_te = np.asarray(test.y, dtype=np.int64)

    models_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    np.savez(models_dir / "scaler.npz", mean=mean, scale=scale)
    (models_dir / "features.json").write_bytes((data_dir / "feature_names.json").read_bytes())

    dim = int(X_tr.shape[1])
    hidden = (256, 128, 64)
    models_out: dict[str, Any] = {}
    temps: dict[str, float] = {}

    for name, model, lr in (
        ("tabular_mlp", TabularMLP(dim, hidden, 0.2), 1e-3),
        ("tabular_cnn", TabularCNN(dim, 0.2), 1e-3),
    ):
        t0 = time.perf_counter()
        trained, hist, best_ep = _train_torch_classifier(
            model,
            X_tr,
            y_tr,
            X_sel,
            y_sel,
            epochs=args.epochs,
            batch_size=args.batch_size,
            lr=lr,
            weight_decay=1e-4,
            device=device,
            seed=args.seed,
        )
        cal_logits = _predict_logits(trained, X_cal, device="cpu")
        temp = fit_temperature(cal_logits, y_cal)
        op_logits = _predict_logits(trained, X_op, device="cpu")
        te_logits = _predict_logits(trained, X_te, device="cpu")
        thr = threshold_at_tpr(y_op, expit(op_logits / temp))
        fname = "mlp_clean.pt" if name == "tabular_mlp" else "cnn.pt"
        torch.save(trained.state_dict(), models_dir / fname)
        temps[name] = temp
        models_out[name] = {
            "status": "completed",
            "best_epoch": best_ep,
            "history": hist,
            "temperature": temp,
            "operating_threshold": thr,
            "val_metrics": probability_metrics(y_op, op_logits, temp),
            "test_metrics": probability_metrics(y_te, te_logits, temp),
            "test_operating_point": binary_metrics(y_te, expit(te_logits / temp), thr),
            "checkpoint_sha256": sha256_file(models_dir / fname),
            "training_seconds": float(time.perf_counter() - t0),
        }

    t0 = time.perf_counter()
    gbdt = HistGradientBoostingClassifier(
        max_iter=args.gbdt_max_iter,
        learning_rate=0.05,
        max_leaf_nodes=63,
        random_state=args.seed,
        early_stopping=True,
    )
    gbdt.fit(X_tr, y_tr)
    cal_l = _prob_to_logit(gbdt.predict_proba(X_cal)[:, 1])
    temp_g = fit_temperature(cal_l, y_cal)
    op_l = _prob_to_logit(gbdt.predict_proba(X_op)[:, 1])
    te_l = _prob_to_logit(gbdt.predict_proba(X_te)[:, 1])
    thr_g = threshold_at_tpr(y_op, expit(op_l / temp_g))
    joblib.dump(gbdt, models_dir / "hist_gbdt.joblib")
    models_out["hist_gbdt"] = {
        "status": "completed",
        "temperature": temp_g,
        "operating_threshold": thr_g,
        "val_metrics": probability_metrics(y_op, op_l, temp_g),
        "test_metrics": probability_metrics(y_te, te_l, temp_g),
        "test_operating_point": binary_metrics(y_te, expit(te_l / temp_g), thr_g),
        "checkpoint_sha256": sha256_file(models_dir / "hist_gbdt.joblib"),
        "training_seconds": float(time.perf_counter() - t0),
    }

    if package_version("lightgbm") is not None:
        import lightgbm as lgb

        t0 = time.perf_counter()
        lgbm = lgb.LGBMClassifier(
            n_estimators=args.lgbm_estimators,
            learning_rate=0.05,
            num_leaves=128,
            random_state=args.seed,
            n_jobs=args.threads,
            verbose=-1,
        )
        lgbm.fit(
            X_tr,
            y_tr,
            eval_set=[(X_sel, y_sel)],
            callbacks=[lgb.early_stopping(stopping_rounds=40, verbose=False)],
        )
        cal_l = _prob_to_logit(lgbm.predict_proba(X_cal)[:, 1])
        temp_l = fit_temperature(cal_l, y_cal)
        op_l = _prob_to_logit(lgbm.predict_proba(X_op)[:, 1])
        te_l = _prob_to_logit(lgbm.predict_proba(X_te)[:, 1])
        thr_l = threshold_at_tpr(y_op, expit(op_l / temp_l))
        joblib.dump(lgbm, models_dir / "lightgbm.joblib")
        models_out["lightgbm"] = {
            "status": "completed",
            "temperature": temp_l,
            "operating_threshold": thr_l,
            "val_metrics": probability_metrics(y_op, op_l, temp_l),
            "test_metrics": probability_metrics(y_te, te_l, temp_l),
            "test_operating_point": binary_metrics(y_te, expit(te_l / temp_l), thr_l),
            "checkpoint_sha256": sha256_file(models_dir / "lightgbm.joblib"),
            "training_seconds": float(time.perf_counter() - t0),
        }
    else:
        models_out["lightgbm"] = {"status": "skipped_not_installed"}

    meta = {
        "feature_dim": dim,
        "mlp_hidden": list(hidden),
        "dropout": 0.2,
        "seed": args.seed,
        "temperatures": temps,
        "train_rows": int(len(tr_idx)),
        "val_rows": int(len(va_idx)),
        "test_rows": int(len(y_te)),
        "train_indices_sha256": index_hash(tr_idx),
        "manifest_sha256": sha256_file(data_dir / "manifest.json"),
        "split_strategy": manifest.get("split_strategy"),
    }
    write_json_atomic(models_dir / "meta.json", meta)
    report = build_cicids_report(
        stage="baselines",
        title=f"CIC-IDS-2017 Phase 2 Baselines ({args.tag})",
        manifest_path=data_dir / "manifest.json",
        manifest=manifest,
        device=device,
        wall_time_seconds=time.perf_counter() - started,
        seed=args.seed,
        payload={
            "tag": args.tag,
            "train_rows": int(len(tr_idx)),
            "val_rows": int(len(va_idx)),
            "test_rows": int(len(y_te)),
            "models": models_out,
        },
    )
    out = results_dir / f"cicids_baselines_{args.tag}.json"
    write_json_atomic(out, report)
    logger.info("Saved baselines report -> %s", out)
    return report


def run_at(args: argparse.Namespace) -> dict[str, Any]:
    started = time.perf_counter()
    device = resolve_device(args.device)
    data_dir, models_dir, results_dir = (
        Path(args.data_dir),
        Path(args.models_dir),
        Path(args.results_dir),
    )
    manifest = verify_cicids_splits_manifest(data_dir, ("train", "val", "test"))
    policy, policy_rec, policy_hashes = load_cicids_policy(Path(args.policy))
    meta, mean, scale, mlp_clean = _load_bundle(models_dir)
    X_tr, y_tr, X_va, y_va, _, _ = _load_dataset_arrays(
        data_dir, mean, scale, max_train=args.max_at_train, max_val=args.max_val, seed=args.seed
    )
    mask_np, lo_np, hi_np = policy_bounds_tensors(policy, mean, scale)
    mask_t, lo_t, hi_t = mask_np.to(device), lo_np.to(device), hi_np.to(device)
    hidden = tuple(meta["mlp_hidden"])
    set_seed(args.seed)
    hardened = TabularMLP(int(meta["feature_dim"]), hidden, 0.3).to(device)
    opt = torch.optim.AdamW(hardened.parameters(), lr=5e-4, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(args.at_epochs, 1))
    xt = torch.from_numpy(X_tr).to(device)
    yt = torch.from_numpy(y_tr.astype(np.float32)).to(device)
    gen = torch.Generator().manual_seed(args.seed)
    eps_sched = (0.05, 0.1, 0.15, 0.2)
    at_history = []
    for ep in range(args.at_epochs):
        pos = ep / max(args.at_epochs - 1, 1) * (len(eps_sched) - 1)
        lo_i = int(np.floor(pos))
        hi_i = min(lo_i + 1, len(eps_sched) - 1)
        eps = float((1.0 - (pos - lo_i)) * eps_sched[lo_i] + (pos - lo_i) * eps_sched[hi_i])
        order = torch.randperm(len(xt), generator=gen).to(device)
        total, count = 0.0, 0
        for start in range(0, len(order), args.batch_size):
            idx = order[start : start + args.batch_size]
            if len(idx) < 2:
                continue
            xb, yb = xt[idx], yt[idx]
            half = max(1, len(xb) // 2)
            x_adv = pgd_batch(
                hardened,
                xb[half:],
                yb[half:],
                epsilon=eps,
                steps=args.at_pgd_steps,
                random_start=True,
                mask=mask_t,
                low=lo_t,
                high=hi_t,
            )
            mixed_x = torch.cat([xb[:half], x_adv], dim=0)
            hardened.train()
            opt.zero_grad(set_to_none=True)
            loss = nn.functional.binary_cross_entropy_with_logits(hardened(mixed_x).reshape(-1), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(hardened.parameters(), 1.0)
            opt.step()
            total += float(loss.item()) * len(yb)
            count += len(yb)
        sched.step()
        _, probs_va = _predict_labels(hardened, X_va, device=device)
        m = binary_metrics(y_va, probs_va, 0.5)
        at_history.append(
            {
                "epoch": ep + 1,
                "epsilon": eps,
                "train_loss": total / max(count, 1),
                "val_acc": m["accuracy"],
                "val_fpr": m["false_positive_rate"],
            }
        )
    hardened.cpu()
    torch.save(hardened.state_dict(), models_dir / "hardened_mlp.pt")

    evaluations = []
    temp_clean = float(meta["temperatures"].get("tabular_mlp", 1.0))
    for seed in args.seeds:
        cohort = load_cicids_cohort(
            data_dir, mean, scale, split="test", cohort_size=args.cohort_size, seed=seed
        )
        for model_name, model, temp in (
            ("mlp_clean", mlp_clean, temp_clean),
            ("hardened_mlp", hardened, 1.0),
        ):
            for mode, pol, eps_list in (
                ("policy_scalar", policy, (0.01, 0.05, 0.1, 0.2)),
                ("linf_unconstrained", None, (0.05, 0.1, 0.2, 0.3, 0.5)),
            ):
                for eps in eps_list:
                    for atk, steps in (("FGSM", 1), ("PGD-10", 10), ("PGD-20", 20)):
                        if mode == "linf_unconstrained" and atk == "PGD-20":
                            continue
                        adv = _torch_fgsm_pgd(
                            model,
                            cohort.X_raw,
                            cohort.X_scaled,
                            cohort.y,
                            mean,
                            scale,
                            epsilon=eps,
                            steps=steps,
                            step_size=max(eps / max(steps, 1) * 1.5, 1e-4),
                            policy=pol,
                            device=device,
                            temperature=temp,
                        )
                        res = _eval_attack(
                            model, cohort.X_scaled, adv, cohort.y, temperature=temp, device=device
                        )
                        evaluations.append(
                            {
                                "seed": seed,
                                "cohort_size": len(cohort.y),
                                "cohort_indices_sha256": cohort.indices_sha256,
                                "model": model_name,
                                "mode": mode,
                                "attack": atk,
                                "epsilon": eps,
                                **res,
                            }
                        )
            for mode, pol in (("policy_scalar", policy), ("unconstrained", None)):
                adv_cw = _cw_l2_logit_margin(
                    model,
                    cohort.X_raw,
                    cohort.X_scaled,
                    cohort.y,
                    mean,
                    scale,
                    policy=pol,
                    iterations=args.cw_iterations,
                    device=device,
                )
                res_cw = _eval_attack(
                    model, cohort.X_scaled, adv_cw, cohort.y, temperature=temp, device=device
                )
                evaluations.append(
                    {
                        "seed": seed,
                        "cohort_size": len(cohort.y),
                        "cohort_indices_sha256": cohort.indices_sha256,
                        "model": model_name,
                        "mode": mode,
                        "attack": "CW-L2-logit",
                        "epsilon": None,
                        **res_cw,
                    }
                )

    report = build_cicids_report(
        stage="adversarial_training",
        title="CIC-IDS-2017 Madry Adversarial Training & Stress Evaluation",
        manifest_path=data_dir / "manifest.json",
        manifest=manifest,
        device=device,
        wall_time_seconds=time.perf_counter() - started,
        policy_hashes=policy_hashes,
        policy_record=policy_rec,
        seed=args.seed,
        payload={
            "at_train_rows": int(len(X_tr)),
            "at_epochs": args.at_epochs,
            "at_pgd_steps": args.at_pgd_steps,
            "seeds": list(args.seeds),
            "at_history": at_history,
            "hardened_checkpoint_sha256": sha256_file(models_dir / "hardened_mlp.pt"),
            "evaluations": evaluations,
        },
    )
    out = results_dir / "cicids_at.json"
    write_json_atomic(out, report)
    logger.info("Saved AT report -> %s", out)
    return report


def run_ensemble_distill(args: argparse.Namespace) -> dict[str, Any]:
    started = time.perf_counter()
    device = resolve_device(args.device)
    data_dir, models_dir, results_dir = (
        Path(args.data_dir),
        Path(args.models_dir),
        Path(args.results_dir),
    )
    manifest = verify_cicids_splits_manifest(data_dir, ("train", "val", "test"))
    policy, policy_rec, policy_hashes = load_cicids_policy(Path(args.policy))
    meta, mean, scale, mlp_clean = _load_bundle(models_dir)
    dim = int(meta["feature_dim"])
    hidden = tuple(meta["mlp_hidden"])
    hardened = TabularMLP(dim, hidden, 0.3)
    hardened.load_state_dict(
        torch.load(models_dir / "hardened_mlp.pt", map_location="cpu", weights_only=True)
    )
    cnn = TabularCNN(dim, 0.2)
    cnn.load_state_dict(torch.load(models_dir / "cnn.pt", map_location="cpu", weights_only=True))
    gbdt = joblib.load(models_dir / "hist_gbdt.joblib")

    ensemble = DiverseEnsemble(
        [
            torch_member("hardened_mlp", "mlp", hardened, temperature=1.0),
            torch_member("tabular_cnn", "cnn", cnn, temperature=1.0),
            sklearn_member("hist_gbdt", "gbdt", gbdt),
        ]
    )
    cohort = load_cicids_cohort(
        data_dir, mean, scale, split="test", cohort_size=args.cohort_size, seed=args.seed
    )
    hard_clean = ensemble.hard_vote(cohort.X_scaled)
    soft_probs = ensemble.soft_average(cohort.X_scaled)
    votes_sum = hard_clean["vote_counts"]
    agreement = {
        "unanimous_0": int(np.sum(votes_sum == 0)),
        "split_1_of_3": int(np.sum(votes_sum == 1)),
        "split_2_of_3": int(np.sum(votes_sum == 2)),
        "unanimous_3": int(np.sum(votes_sum == 3)),
        "disagreement_rate": float(np.mean((votes_sum == 1) | (votes_sum == 2))),
    }
    clean_models = {
        "ensemble_3_hard": binary_metrics(cohort.y, hard_clean["votes"].astype(np.float64), 0.5),
        "ensemble_3_soft": binary_metrics(cohort.y, soft_probs, 0.5),
    }

    # Cross-family transfer matrices (unconstrained + policy PGD-10 eps=0.2)
    members_dict = {"hardened_mlp": hardened, "tabular_cnn": cnn, "hist_gbdt": gbdt}
    transfer_matrices = {}
    for label, pol in (("unconstrained_pgd10_eps0p2", None), ("policy_pgd10_eps0p2", policy)):
        sources = ["hardened_mlp", "tabular_cnn", "hist_gbdt"]
        rows = []
        for src in sources:
            if src == "hist_gbdt":
                rows.append(
                    [{"target": tgt, "status": "n/a_non_differentiable"} for tgt in sources]
                )
                continue
            adv = _torch_fgsm_pgd(
                members_dict[src],
                cohort.X_raw,
                cohort.X_scaled,
                cohort.y,
                mean,
                scale,
                epsilon=0.2,
                steps=10,
                step_size=0.03,
                policy=pol,
                device=device,
            )
            src_row = []
            for tgt in sources:
                if tgt == "hist_gbdt":
                    b_probs = gbdt.predict_proba(cohort.X_scaled)[:, 1]
                    a_probs = gbdt.predict_proba(adv)[:, 1]
                    before = (b_probs >= 0.5).astype(np.int64)
                    after = (a_probs >= 0.5).astype(np.int64)
                else:
                    before, _ = _predict_labels(members_dict[tgt], cohort.X_scaled, device=device)
                    after, _ = _predict_labels(members_dict[tgt], adv, device=device)
                am = attack_metrics(cohort.y, before, after, cohort.X_scaled, adv)
                src_row.append({"target": tgt, "status": "completed", **am})
            rows.append(src_row)
        transfer_matrices[label] = {"sources": sources, "matrix": rows}

    # Papernot defensive distillation check (T=20 -> 1)
    X_tr, y_tr, X_va, y_va, _, _ = _load_dataset_arrays(
        data_dir,
        mean,
        scale,
        max_train=args.max_distill_train,
        max_val=args.max_val,
        seed=args.seed,
    )
    T = float(args.distill_temp)
    teacher, t_hist, _ = _train_torch_classifier(
        TabularMLP(dim, hidden, 0.2),
        X_tr,
        y_tr,
        X_va,
        y_va,
        epochs=args.distill_epochs,
        batch_size=args.batch_size,
        lr=5e-4,
        weight_decay=1e-2,
        device=device,
        seed=args.seed,
    )
    soft_t = expit(_predict_logits(teacher, X_tr, device=device) / T)
    student, s_hist, _ = _train_torch_classifier(
        TabularMLP(dim, hidden, 0.2),
        X_tr,
        y_tr,
        X_va,
        y_va,
        epochs=args.distill_epochs,
        batch_size=args.batch_size,
        lr=5e-4,
        weight_decay=1e-2,
        device=device,
        seed=args.seed + 1,
        soft_targets=soft_t,
        temperature=T,
    )
    torch.save(teacher.state_dict(), models_dir / "distilled_teacher.pt")
    torch.save(student.state_dict(), models_dir / "distilled_student.pt")

    def _mean_grad_norm(mod: nn.Module, temp: float) -> float:
        mod_t = mod.to(device).eval()
        xb = torch.from_numpy(cohort.X_scaled[: min(256, len(cohort.X_scaled))]).to(device)
        yb = torch.from_numpy(cohort.y[: len(xb)].astype(np.float32)).to(device)
        xb.requires_grad_(True)
        loss = nn.functional.binary_cross_entropy_with_logits(mod_t(xb).reshape(-1) / temp, yb)
        grad = torch.autograd.grad(loss, xb)[0]
        mod_t.cpu()
        return float(torch.linalg.norm(grad, dim=1).mean().item())

    adv_t1 = _torch_fgsm_pgd(
        student,
        cohort.X_raw,
        cohort.X_scaled,
        cohort.y,
        mean,
        scale,
        epsilon=0.2,
        steps=10,
        step_size=0.03,
        policy=None,
        device=device,
        temperature=1.0,
    )
    adv_t20 = _torch_fgsm_pgd(
        student,
        cohort.X_raw,
        cohort.X_scaled,
        cohort.y,
        mean,
        scale,
        epsilon=0.2,
        steps=10,
        step_size=0.03,
        policy=None,
        device=device,
        temperature=T,
    )
    adv_cw = _cw_l2_logit_margin(
        student,
        cohort.X_raw,
        cohort.X_scaled,
        cohort.y,
        mean,
        scale,
        policy=None,
        iterations=args.cw_iterations,
        device=device,
    )
    distill_payload = {
        "temperature": T,
        "teacher_history": t_hist,
        "student_history": s_hist,
        "mean_grad_norm_student_T1": _mean_grad_norm(student, 1.0),
        "mean_grad_norm_student_T20": _mean_grad_norm(student, T),
        "student_pgd10_T1_unscaled": _eval_attack(
            student, cohort.X_scaled, adv_t1, cohort.y, device=device
        ),
        "student_pgd10_T20_rescaled": _eval_attack(
            student, cohort.X_scaled, adv_t20, cohort.y, device=device
        ),
        "student_cw_l2_logit": _eval_attack(
            student, cohort.X_scaled, adv_cw, cohort.y, device=device
        ),
    }

    report = build_cicids_report(
        stage="ensemble_distillation",
        title="CIC-IDS-2017 3-Family Ensemble, Transfer & Defensive Distillation",
        manifest_path=data_dir / "manifest.json",
        manifest=manifest,
        device=device,
        wall_time_seconds=time.perf_counter() - started,
        policy_hashes=policy_hashes,
        policy_record=policy_rec,
        seed=args.seed,
        payload={
            "cohort_size": len(cohort.y),
            "cohort_indices_sha256": cohort.indices_sha256,
            "ensemble_clean_metrics": clean_models,
            "ensemble_clean_agreement": agreement,
            "transfer_matrices": transfer_matrices,
            "distillation": distill_payload,
        },
    )
    out = results_dir / "cicids_ensemble_distill.json"
    write_json_atomic(out, report)
    logger.info("Saved ensemble/distillation report -> %s", out)
    return report


def run_sanitizer_detector(args: argparse.Namespace) -> dict[str, Any]:
    started = time.perf_counter()
    device = resolve_device(args.device)
    data_dir, models_dir, results_dir = (
        Path(args.data_dir),
        Path(args.models_dir),
        Path(args.results_dir),
    )
    manifest = verify_cicids_splits_manifest(data_dir, ("train", "val", "test"))
    policy, policy_rec, policy_hashes = load_cicids_policy(Path(args.policy))
    meta, mean, scale, mlp_clean = _load_bundle(models_dir)
    dim = int(meta["feature_dim"])
    hidden = tuple(meta["mlp_hidden"])
    hardened = TabularMLP(dim, hidden, 0.3)
    hardened.load_state_dict(
        torch.load(models_dir / "hardened_mlp.pt", map_location="cpu", weights_only=True)
    )
    cnn = TabularCNN(dim, 0.2)
    cnn.load_state_dict(torch.load(models_dir / "cnn.pt", map_location="cpu", weights_only=True))

    X_tr, y_tr, X_va, y_va, _, _ = _load_dataset_arrays(
        data_dir,
        mean,
        scale,
        max_train=args.max_sanitizer_fit,
        max_val=args.max_val,
        seed=args.seed,
    )
    san_nodae = InputSanitizer(
        SanitizerConfig(stages=("clip", "iqr_clamp", "squeeze"), seed=args.seed)
    )
    san_nodae.fit(X_tr, train_dae=False)
    san_full = InputSanitizer(
        SanitizerConfig(
            stages=("clip", "iqr_clamp", "squeeze", "dae"),
            dae_hidden_dim=min(64, max(16, dim)),
            dae_bottleneck_dim=min(32, max(8, dim // 2)),
            dae_epochs=args.dae_epochs,
            dae_noise_std=0.08,
            seed=args.seed,
        )
    )
    san_full.fit(X_tr, train_dae=True)
    san_nodae.save(models_dir / "sanitizer_nodae")
    san_full.save(models_dir / "sanitizer_full")

    # Train standalone pickle-free AdversarialDetector on train-split clean vs mixed PGD/FGSM
    det_n = min(args.max_detector_train, len(X_tr))
    X_det_clean = X_tr[:det_n]
    y_det = y_tr[:det_n]
    X_det_adv = _torch_fgsm_pgd(
        hardened,
        X_det_clean,
        X_det_clean,
        y_det,
        mean,
        scale,
        epsilon=0.2,
        steps=5,
        step_size=0.06,
        policy=None,
        device=device,
    )
    cal_n = min(1000, len(X_va))
    X_cal_clean = X_va[:cal_n]
    X_cal_adv = _torch_fgsm_pgd(
        hardened,
        X_cal_clean,
        X_cal_clean,
        y_va[:cal_n],
        mean,
        scale,
        epsilon=0.2,
        steps=5,
        step_size=0.06,
        policy=None,
        device=device,
    )
    det_full = AdversarialDetector(
        DetectorConfig(feature_mode="sanitizer_only", target_fpr=0.05, seed=args.seed)
    )
    det_full.fit(
        X_det_clean, X_det_adv, sanitizer=san_full, X_clean_cal=X_cal_clean, X_adv_cal=X_cal_adv
    )
    det_nodae = AdversarialDetector(
        DetectorConfig(feature_mode="sanitizer_only", target_fpr=0.05, seed=args.seed)
    )
    det_nodae.fit(
        X_det_clean, X_det_adv, sanitizer=san_nodae, X_clean_cal=X_cal_clean, X_adv_cal=X_cal_adv
    )
    det_full.save(models_dir / "detector_standalone")

    cohort = load_cicids_cohort(
        data_dir, mean, scale, split="test", cohort_size=args.cohort_size, seed=args.seed
    )
    attacks = {
        "dense_fgsm_eps0p1": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.1,
            steps=1,
            step_size=0.1,
            policy=None,
            device=device,
        ),
        "dense_fgsm_eps0p2": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=1,
            step_size=0.2,
            policy=None,
            device=device,
        ),
        "dense_pgd10_eps0p2": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=None,
            device=device,
        ),
        "policy_fgsm_eps0p2": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=1,
            step_size=0.2,
            policy=policy,
            device=device,
        ),
        "policy_pgd10_eps0p2": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=policy,
            device=device,
        ),
        "policy_cw_l2": _cw_l2_logit_margin(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            policy=policy,
            iterations=args.cw_iterations,
            device=device,
        ),
        "unseen_cw_l2_logit": _cw_l2_logit_margin(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            policy=None,
            iterations=args.cw_iterations,
            device=device,
        ),
        "unseen_cnn_transfer_pgd10": _torch_fgsm_pgd(
            cnn,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=None,
            device=device,
        ),
        "adaptive_bpda_pgd10_full": _bpda_pgd(
            hardened,
            san_full,
            cohort.X_scaled,
            cohort.y,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            device=device,
        ),
        "adaptive_bpda_pgd10_nodae": _bpda_pgd(
            hardened,
            san_nodae,
            cohort.X_scaled,
            cohort.y,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            device=device,
        ),
    }

    det_evals = []
    for name, X_adv in attacks.items():
        ev_full = det_full.evaluate(cohort.X_scaled, X_adv, sanitizer=san_full)
        ev_nodae = det_nodae.evaluate(cohort.X_scaled, X_adv, sanitizer=san_nodae)
        san_acc_full = _eval_attack(
            hardened,
            san_full.transform(cohort.X_scaled),
            san_full.transform(X_adv),
            cohort.y,
            device=device,
        )["metrics"]["attacked_accuracy"]
        san_acc_nodae = _eval_attack(
            hardened,
            san_nodae.transform(cohort.X_scaled),
            san_nodae.transform(X_adv),
            cohort.y,
            device=device,
        )["metrics"]["attacked_accuracy"]
        det_evals.append(
            {
                "id": name,
                "detector_full_roc_auc": ev_full["roc_auc"],
                "detector_full_tpr": ev_full["tpr"],
                "detector_full_fpr": ev_full["fpr"],
                "detector_nodae_roc_auc": ev_nodae["roc_auc"],
                "detector_nodae_tpr": ev_nodae["tpr"],
                "detector_nodae_fpr": ev_nodae["fpr"],
                "hardened_san_full_acc": san_acc_full,
                "hardened_san_nodae_acc": san_acc_nodae,
            }
        )

    clean_san = {
        "mlp_clean_raw": _eval_attack(
            mlp_clean, cohort.X_scaled, cohort.X_scaled, cohort.y, device=device
        )["classification"],
        "mlp_clean_nodae": _eval_attack(
            mlp_clean,
            san_nodae.transform(cohort.X_scaled),
            san_nodae.transform(cohort.X_scaled),
            cohort.y,
            device=device,
        )["classification"],
        "mlp_clean_full": _eval_attack(
            mlp_clean,
            san_full.transform(cohort.X_scaled),
            san_full.transform(cohort.X_scaled),
            cohort.y,
            device=device,
        )["classification"],
        "hardened_raw": _eval_attack(
            hardened, cohort.X_scaled, cohort.X_scaled, cohort.y, device=device
        )["classification"],
        "hardened_nodae": _eval_attack(
            hardened,
            san_nodae.transform(cohort.X_scaled),
            san_nodae.transform(cohort.X_scaled),
            cohort.y,
            device=device,
        )["classification"],
        "hardened_full": _eval_attack(
            hardened,
            san_full.transform(cohort.X_scaled),
            san_full.transform(cohort.X_scaled),
            cohort.y,
            device=device,
        )["classification"],
    }

    report = build_cicids_report(
        stage="sanitizer_detector",
        title="CIC-IDS-2017 Input Sanitizer, Standalone Detector & BPDA",
        manifest_path=data_dir / "manifest.json",
        manifest=manifest,
        device=device,
        wall_time_seconds=time.perf_counter() - started,
        policy_hashes=policy_hashes,
        policy_record=policy_rec,
        seed=args.seed,
        payload={
            "cohort_size": len(cohort.y),
            "cohort_indices_sha256": cohort.indices_sha256,
            "sanitizer_fit_rows": int(len(X_tr)),
            "detector_train_rows": int(det_n),
            "detector_threshold_full": float(det_full.threshold),
            "detector_threshold_nodae": float(det_nodae.threshold),
            "clean_metrics": clean_san,
            "detector_evaluations": det_evals,
        },
    )
    out = results_dir / "cicids_sanitizer_detector.json"
    write_json_atomic(out, report)
    logger.info("Saved sanitizer/detector report -> %s", out)
    return report


def _score_pipeline(pipeline: DefensePipeline, X: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    t0 = time.perf_counter()
    result = pipeline.run(X)
    ms_per_sample = (time.perf_counter() - t0) * 1000.0 / max(len(X), 1)
    counts = {"Benign": 0, "Malware": 0, "Suspicious": 0, "Unavailable": 0}
    preds = np.zeros(len(X), dtype=np.int64)
    for idx, label in enumerate(result.final_labels):
        counts[label] += 1
        if label in {"Malware", "Suspicious"}:
            preds[idx] = 1
    valid_mask = np.array([lbl != "Unavailable" for lbl in result.final_labels], dtype=bool)
    acc = float(np.mean(preds[valid_mask] == y[valid_mask])) if valid_mask.any() else 0.0
    benign = y == 0
    fpr = float(np.mean(preds[benign] == 1)) if benign.any() else 0.0
    return {
        "status": result.status,
        "accuracy": acc,
        "benign_fpr": fpr,
        "label_counts": counts,
        "ms_per_sample": float(ms_per_sample),
    }


def _benchmark_torchscript(model: nn.Module, dim: int) -> dict[str, Any]:
    model_cpu = model.cpu().eval()
    sample = torch.randn((16, dim), dtype=torch.float32)
    with torch.inference_mode():
        traced = torch.jit.trace(model_cpu, sample[:1]).eval()
        eager_out = model_cpu(sample).numpy()
        ts_out = traced(sample).numpy()
    max_diff = float(np.max(np.abs(eager_out - ts_out)))
    timings: dict[str, dict[str, dict[str, float]]] = {"eager_pytorch": {}, "torchscript": {}}
    for label, mod in (("eager_pytorch", model_cpu), ("torchscript", traced)):
        for bs in (1, 8, 32):
            xb = torch.randn((bs, dim), dtype=torch.float32)
            for _ in range(5):
                with torch.inference_mode():
                    mod(xb)
            samples = []
            for _ in range(40):
                t0 = time.perf_counter()
                with torch.inference_mode():
                    mod(xb)
                samples.append((time.perf_counter() - t0) * 1000.0)
            arr = np.asarray(samples, dtype=np.float64)
            timings[label][str(bs)] = {
                "p50_ms": float(np.percentile(arr, 50)),
                "p95_ms": float(np.percentile(arr, 95)),
                "p99_ms": float(np.percentile(arr, 99)),
                "throughput_rows_per_sec": float(bs / (np.median(arr) / 1000.0)),
            }
    return {
        "max_abs_logit_diff": max_diff,
        "parity_passed": max_diff <= 1e-5,
        "latency_ms": timings,
        "onnx": check_onnx_availability(),
    }


def run_ablation(args: argparse.Namespace) -> dict[str, Any]:
    started = time.perf_counter()
    device = resolve_device(args.device)
    data_dir, models_dir, results_dir = (
        Path(args.data_dir),
        Path(args.models_dir),
        Path(args.results_dir),
    )
    manifest = verify_cicids_splits_manifest(data_dir, ("train", "val", "test"))
    policy, policy_rec, policy_hashes = load_cicids_policy(Path(args.policy))
    meta, mean, scale, mlp_clean = _load_bundle(models_dir)
    dim = int(meta["feature_dim"])
    hidden = tuple(meta["mlp_hidden"])
    hardened = TabularMLP(dim, hidden, 0.3)
    hardened.load_state_dict(
        torch.load(models_dir / "hardened_mlp.pt", map_location="cpu", weights_only=True)
    )
    cnn = TabularCNN(dim, 0.2)
    cnn.load_state_dict(torch.load(models_dir / "cnn.pt", map_location="cpu", weights_only=True))
    gbdt = joblib.load(models_dir / "hist_gbdt.joblib")
    san_nodae, _ = InputSanitizer.load(models_dir / "sanitizer_nodae")
    san_full, _ = InputSanitizer.load(models_dir / "sanitizer_full")
    detector, _ = AdversarialDetector.load(models_dir / "detector_standalone")

    m_clean = torch_member("mlp_clean", "mlp", mlp_clean)
    m_hard = torch_member("hardened_mlp", "mlp", hardened)
    ensemble = DiverseEnsemble(
        [
            m_hard,
            torch_member("tabular_cnn", "cnn", cnn),
            sklearn_member("hist_gbdt", "gbdt", gbdt),
        ]
    )
    cohort = load_cicids_cohort(
        data_dir, mean, scale, split="test", cohort_size=args.cohort_size, seed=args.seed
    )

    replay = {
        "policy_pgd10": _torch_fgsm_pgd(
            mlp_clean,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=policy,
            device=device,
        ),
        "linf_pgd10": _torch_fgsm_pgd(
            mlp_clean,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=None,
            device=device,
        ),
        "fgsm_eps0p2": _torch_fgsm_pgd(
            mlp_clean,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=1,
            step_size=0.2,
            policy=None,
            device=device,
        ),
        "cw_l2_logit": _cw_l2_logit_margin(
            mlp_clean,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            policy=None,
            iterations=args.cw_iterations,
            device=device,
        ),
        "cnn_transfer_pgd10": _torch_fgsm_pgd(
            cnn,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=None,
            device=device,
        ),
    }
    adaptive_hard = {
        "policy_pgd10": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=policy,
            device=device,
        ),
        "linf_pgd10": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            policy=None,
            device=device,
        ),
        "fgsm_eps0p2": _torch_fgsm_pgd(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            epsilon=0.2,
            steps=1,
            step_size=0.2,
            policy=None,
            device=device,
        ),
        "cw_l2_logit": _cw_l2_logit_margin(
            hardened,
            cohort.X_raw,
            cohort.X_scaled,
            cohort.y,
            mean,
            scale,
            policy=None,
            iterations=args.cw_iterations,
            device=device,
        ),
        "bpda_pgd10_nodae": _bpda_pgd(
            hardened,
            san_nodae,
            cohort.X_scaled,
            cohort.y,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            device=device,
        ),
        "bpda_pgd10_full": _bpda_pgd(
            hardened,
            san_full,
            cohort.X_scaled,
            cohort.y,
            epsilon=0.2,
            steps=10,
            step_size=0.03,
            device=device,
        ),
    }

    configs = [
        (
            "baseline_raw",
            DefensePipeline(
                classifier=m_clean,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="baseline_raw",
            ),
            False,
        ),
        (
            "hardened_only",
            DefensePipeline(
                classifier=m_hard,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="hardened_only",
            ),
            True,
        ),
        (
            "sanitizer_only_nodae",
            DefensePipeline(
                classifier=m_clean,
                sanitizer=san_nodae,
                enable_sanitizer=True,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="sanitizer_only_nodae",
            ),
            False,
        ),
        (
            "sanitizer_only_dae",
            DefensePipeline(
                classifier=m_clean,
                sanitizer=san_full,
                enable_sanitizer=True,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="sanitizer_only_dae",
            ),
            False,
        ),
        (
            "hardened_plus_san_nodae",
            DefensePipeline(
                classifier=m_hard,
                sanitizer=san_nodae,
                enable_sanitizer=True,
                enable_detector=False,
                enable_ensemble=False,
                pipeline_id="hardened_plus_san_nodae",
            ),
            True,
        ),
        (
            "hardened_plus_ensemble",
            DefensePipeline(
                classifier=m_hard,
                ensemble=ensemble,
                enable_sanitizer=False,
                enable_detector=False,
                enable_ensemble=True,
                pipeline_id="hardened_plus_ensemble",
            ),
            True,
        ),
        (
            "full_stacked_nodae",
            DefensePipeline(
                classifier=m_hard,
                sanitizer=san_nodae,
                detector=detector,
                detector_sanitizer=san_full,
                ensemble=ensemble,
                enable_sanitizer=True,
                enable_detector=True,
                enable_ensemble=True,
                pipeline_id="full_stacked_nodae",
            ),
            True,
        ),
        (
            "full_stacked_dae",
            DefensePipeline(
                classifier=m_hard,
                sanitizer=san_full,
                detector=detector,
                ensemble=ensemble,
                enable_sanitizer=True,
                enable_detector=True,
                enable_ensemble=True,
                pipeline_id="full_stacked_dae",
            ),
            True,
        ),
    ]

    ablation_rows = []
    for cid, pipe, is_hard in configs:
        clean_res = _score_pipeline(pipe, cohort.X_scaled, cohort.y)
        src = adaptive_hard if is_hard else replay
        bpda_key = "bpda_pgd10_full" if "dae" in cid and "nodae" not in cid else "bpda_pgd10_nodae"
        ablation_rows.append(
            {
                "id": cid,
                "clean": clean_res,
                "replay_policy_pgd10": _score_pipeline(pipe, replay["policy_pgd10"], cohort.y),
                "adaptive_policy_pgd10": _score_pipeline(pipe, src["policy_pgd10"], cohort.y),
                "replay_linf_pgd10": _score_pipeline(pipe, replay["linf_pgd10"], cohort.y),
                "adaptive_linf_pgd10": _score_pipeline(pipe, src["linf_pgd10"], cohort.y),
                "adaptive_fgsm_eps0p2": _score_pipeline(pipe, src["fgsm_eps0p2"], cohort.y),
                "adaptive_cw_l2_logit": _score_pipeline(pipe, src["cw_l2_logit"], cohort.y),
                "cnn_transfer_pgd10": _score_pipeline(pipe, replay["cnn_transfer_pgd10"], cohort.y),
                "adaptive_bpda_pgd10": (
                    _score_pipeline(pipe, adaptive_hard[bpda_key], cohort.y)
                    if is_hard and ("san" in cid or "full" in cid)
                    else None
                ),
            }
        )

    # Explicit fail-closed verification: missing required detector returns Unavailable (never Benign)
    fail_closed_pipe = DefensePipeline(
        classifier=m_hard,
        sanitizer=san_full,
        detector=None,
        enable_sanitizer=True,
        enable_detector=True,
        pipeline_id="fail_closed_check",
    )
    fc_res = fail_closed_pipe.run(cohort.X_scaled[:4])
    fail_closed_ok = fc_res.status == "error" and all(
        lbl == "Unavailable" for lbl in fc_res.final_labels
    )
    latency = {
        "mlp_clean": _benchmark_torchscript(mlp_clean, dim),
        "hardened_mlp": _benchmark_torchscript(hardened, dim),
    }

    report = build_cicids_report(
        stage="ablation_and_latency",
        title="CIC-IDS-2017 8-Config Fail-Closed Pipeline Ablation & Latency Benchmark",
        manifest_path=data_dir / "manifest.json",
        manifest=manifest,
        device=device,
        wall_time_seconds=time.perf_counter() - started,
        policy_hashes=policy_hashes,
        policy_record=policy_rec,
        seed=args.seed,
        payload={
            "cohort_size": len(cohort.y),
            "cohort_indices_sha256": cohort.indices_sha256,
            "fail_closed_missing_detector_passed": fail_closed_ok,
            "ablation": ablation_rows,
            "latency_benchmark": latency,
        },
    )
    out = results_dir / "cicids_ablation_and_latency.json"
    write_json_atomic(out, report)
    logger.info("Saved ablation/latency report -> %s", out)
    return report


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", choices=STAGES, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--models-dir", type=Path, required=True)
    p.add_argument("--results-dir", type=Path, required=True)
    p.add_argument("--policy", type=Path, default=ROOT / CICIDS_POLICY_RELPATH)
    p.add_argument("--tag", default="stratified")
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--seeds", type=int, nargs="+", default=[42, 1337, 2026])
    p.add_argument("--cohort-size", type=int, default=1000)
    p.add_argument("--max-train", type=int)
    p.add_argument("--max-val", type=int)
    p.add_argument("--max-at-train", type=int)
    p.add_argument("--max-distill-train", type=int)
    p.add_argument("--max-sanitizer-fit", type=int, default=100_000)
    p.add_argument("--max-detector-train", type=int, default=10_000)
    p.add_argument("--epochs", type=int, default=12)
    p.add_argument("--at-epochs", type=int, default=10)
    p.add_argument("--at-pgd-steps", type=int, default=5)
    p.add_argument("--distill-epochs", type=int, default=10)
    p.add_argument("--distill-temp", type=float, default=20.0)
    p.add_argument("--dae-epochs", type=int, default=6)
    p.add_argument("--batch-size", type=int, default=1024)
    p.add_argument("--gbdt-max-iter", type=int, default=250)
    p.add_argument("--lgbm-estimators", type=int, default=500)
    p.add_argument("--cw-iterations", type=int, default=80)
    return p.parse_args(argv)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO)
    args = parse_args(argv)
    torch.set_num_threads(args.threads)
    handlers = {
        "baselines": run_baselines,
        "at": run_at,
        "ensemble_distill": run_ensemble_distill,
        "sanitizer_detector": run_sanitizer_detector,
        "ablation": run_ablation,
    }
    try:
        handlers[args.stage](args)
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        logging.error("CIC-IDS-2017 stage %s failed: %s", args.stage, error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

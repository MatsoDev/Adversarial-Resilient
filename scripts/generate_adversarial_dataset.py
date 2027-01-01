"""Generate a versioned offline adversarial EMBER feature dataset, manifest, and plots.

Frozen baseline is required by default. Explicit ``--allow-candidate`` mode
runs only on verified full-data blocked candidates and their operating-validation
partition, labeling all artifacts ``candidate_exploratory``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import torch  # Import before native dataframe/plotting libraries on Windows.
from src.attacks.dataset import generate_adversarial_dataset, generate_dataset_plots
from src.attacks.runner import AttackConfig
from src.config import (
    ADVERSARIAL_DIR,
    DATA_MANIFESTS_DIR,
    EMBER_PROCESSED_DIR,
    FIGURES_DIR,
    FROZEN_BASELINE_DIR,
    SEED,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=EMBER_PROCESSED_DIR)
    parser.add_argument("--bundle", type=Path, default=FROZEN_BASELINE_DIR)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument(
        "--output-dir", type=Path, default=ADVERSARIAL_DIR / "ember2018_candidate_v1"
    )
    parser.add_argument(
        "--manifest-out",
        type=Path,
        default=DATA_MANIFESTS_DIR / "adversarial_ember_v1.json",
    )
    parser.add_argument("--figures-dir", type=Path, default=FIGURES_DIR)
    parser.add_argument("--cohort-size", type=int, default=256)
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--epsilon", type=float, nargs="+", default=[0.01, 0.05, 0.1])
    parser.add_argument("--pgd-step-size", type=float, default=0.01)
    parser.add_argument("--pgd-iterations", type=int, default=10)
    parser.add_argument("--cw-iterations", type=int, default=20)
    parser.add_argument("--cw-binary-search-steps", type=int, default=3)
    parser.add_argument("--skip-cw", action="store_true")
    parser.add_argument("--skip-plots", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument(
        "--allow-candidate",
        action="store_true",
        help="Explicit exploratory mode; full-data blocked candidate, operating validation only",
    )
    parser.add_argument(
        "--candidate-reason",
        default="Sprint 8 P1-04 candidate/exploratory adversarial dataset on operating validation (M1 blocked < 93%)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    torch.set_num_threads(args.threads)

    configs = [AttackConfig("FGSM", eps) for eps in args.epsilon]
    configs += [
        AttackConfig("PGD", eps, step_size=args.pgd_step_size, iterations=args.pgd_iterations)
        for eps in args.epsilon
    ]
    if not args.skip_cw:
        configs.append(
            AttackConfig(
                "CW-L2",
                iterations=args.cw_iterations,
                binary_search_steps=args.cw_binary_search_steps,
            )
        )

    try:
        manifest, norm_arrays = generate_adversarial_dataset(
            args.data_dir,
            args.bundle,
            args.policy,
            configs,
            args.output_dir,
            manifest_out=args.manifest_out,
            cohort_size=args.cohort_size,
            split=args.split,
            seed=args.seed,
            allow_candidate=args.allow_candidate,
            candidate_reason=args.candidate_reason,
        )
        if not args.skip_plots:
            acc_path, norm_path = generate_dataset_plots(manifest, norm_arrays, args.figures_dir)
            logging.info("Generated plots: %s, %s", acc_path, norm_path)
    except (OSError, ValueError, KeyError) as error:
        logging.error("Adversarial dataset generation blocked/failed: %s", error)
        return 1

    logging.info(
        "Generated %d configurations for %d rows -> %s (manifest: %s)",
        len(manifest["configurations"]),
        manifest["cohort_size"],
        args.output_dir,
        args.manifest_out,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

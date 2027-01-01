"""Phase 2 defenses and locked evaluation protocol (Sprint 9+)."""

from src.defenses.adversarial_training import (
    AdversarialTrainer,
    AdversarialTrainingConfig,
    load_hardened_bundle,
    pgd_batch,
)
from src.defenses.protocol import (
    LOCKED_COHORT_INDICES_SHA256,
    LOCKED_COHORT_SIZE,
    LOCKED_EPSILONS,
    PROTOCOL_ID,
    PROTOCOL_RULES,
    LockedCohort,
    assert_no_cohort_leakage,
    build_defense_report,
    evaluate_classifier_on_arrays,
    load_locked_cohort,
    run_linf_stress_check,
)

__all__ = [
    "AdversarialTrainer",
    "AdversarialTrainingConfig",
    "LOCKED_COHORT_INDICES_SHA256",
    "LOCKED_COHORT_SIZE",
    "LOCKED_EPSILONS",
    "LockedCohort",
    "PROTOCOL_ID",
    "PROTOCOL_RULES",
    "assert_no_cohort_leakage",
    "build_defense_report",
    "evaluate_classifier_on_arrays",
    "load_hardened_bundle",
    "load_locked_cohort",
    "pgd_batch",
    "run_linf_stress_check",
]

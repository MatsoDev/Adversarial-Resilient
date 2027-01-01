# Sprint 8 | Phase 1 performance report

Review draft for the team and supervisor. M2 remains open.

## EMBER results

The [recorded experiment](results/attack_reference.json) uses 128 EMBER2018 v2
operating-validation rows, seed 42, and an unfrozen development model. The
recorded policy covers a single numeric feature; technical Security review is
pending. The table counts decisions on the same 128 rows in each configuration.

| Evaluation | Configurations | Correct / 128 | Accuracy | Induced errors / 122 initially correct |
|---|---:|---:|---:|---:|
| Original features | Shared control | 122 | 95.31% | — |
| FGSM, zero budget | 1 | 122 | 95.31% | 0 |
| FGSM, positive budgets | 3 | 121 each | 94.53% | 1 each |
| PGD, zero budget | 4 | 122 each | 95.31% | 0 |
| PGD, positive budgets | 12 | 121 each | 94.53% | 1 each |
| CW-L2, after projection | 1 | 122 | 95.31% | 0 |

FGSM and PGD positive-budget configurations show a **0.78 percentage-point**
drop. The recorded CleverHans cross-check is complete for all 21
configurations. Counts are per configuration, and reusing the same cohort means
the rows are not independent across configurations. These results cover the
recorded scalar constraint. They cannot establish executable validity or
general detector robustness.

For the recorded FGSM example at ε = 0.05, the before/after confusion
matrices use benign and malicious order on both axes. Rows are known labels
and columns are predictions.

| Stage | True benign, predicted benign | True benign, predicted malicious | True malicious, predicted benign | True malicious, predicted malicious |
|---|---:|---:|---:|---:|
| Before | 46 | 0 | 6 | 76 |
| After | 46 | 0 | 7 | 75 |

The [cohort analysis](results/sprint7_cohort_analysis.md) documents how these
counts were recovered. It includes the [confusion matrix and L0 figure](results/sprint7-cohort/cohort_example.png)
and [all 21 aggregate results](results/sprint7-cohort/cohort_summary.json).
The Attack comparison defaults to accuracy change from clean (percentage points)
versus ε for recorded FGSM and PGD, with optional zoomed accuracy, ASR and
perturbation-norm views. Positive L2 and L∞ distributions are unavailable in
the saved evidence.

The model used above reached **92.1778%** on all 22,500 operating-validation
rows. The later GPU candidate reached **92.5778%** on that validation
partition, and the local CPU candidate (`models/sprint4/cpu_candidate_v1/`)
reached **90.9467%** (`status: "blocked_validation_accuracy"`). None passed
the **93%** M1 freeze gate, and the official test split remains unopened. See
the [training follow-up](sprint6_report.md#baseline-training-follow-up--2026-11-21).

## P1-03 candidate transfer measurements (`candidate_exploratory`)

The committed [transfer reference](results/transfer_reference.json) (served via
`/v1/transfers` and `/v1/attacks`) evaluates offline surrogate-to-target
transfer under the reviewed 18-feature scalar policy
([sprint8_reviewed_scalar_policy.json](sprint8_reviewed_scalar_policy.json),
`problem_space_validated: false`) on 128 operating-validation rows (`seed: 42`,
`indices_sha256: c252bc576c9bad2be032ec5ade689b6ec3cb834169467762d359bfa7a15cf081`):

- **Source surrogate:** ignored `models/sprint4/cpu_surrogate_v1/` (1-epoch
  `TabularCNN`, identical `seed`, `partitions`, and fitted scaler; **73.6178%**
  operating-validation accuracy overall, **89 / 128 = 69.53%** clean on cohort).
- **Target detector:** ignored `models/sprint4/cpu_candidate_v1/` (`TabularMLP`,
  **90.9467%** operating-validation accuracy overall, **119 / 128 = 92.97%** clean
  on cohort).
- **Transferred attacks (9 configs: FGSM `ε ∈ {0, 0.01, 0.05, 0.1}`, PGD
  `ε ∈ {0, 0.01, 0.05, 0.1}` with `step_size=0.01, iterations=10`, CW-L2 with
  `iterations=15, binary_search_steps=5`):** **0 / 89** source flips and
  **0 / 119** transferred target flips across every configuration
  (`conditional_transfer.denominator = 0`, `rate = null`).
- **Matched target white-box comparator:** **1 / 119** flip (**0.84%** ASR,
  **92.19%** accuracy; malware evasion `1 / 76`) at `ε = 0.1` for both FGSM and
  PGD; **0 / 119** for `ε ∈ {0, 0.01, 0.05}` and post-projected CW-L2.

Two honest limits explain the zero transfer count: the 18-feature scalar policy
tightly constrains mutations (mostly nondecreasing integer counts with `L∞ ≤ 0.1`),
and the 1-epoch CPU `TabularCNN` surrogate is undertrained (**73.62%** vs
**90.95%** target MLP).

## P1-04 versioned adversarial dataset and plots (`candidate_exploratory`)

The [adversarial EMBER v1 data card](data_cards/adversarial_ember_v1.md) and
[manifest](data/manifests/adversarial_ember_v1.json) version 256 deterministic
operating-validation rows across 7 ART configurations (`FGSM`/`PGD` at
`ε ∈ {0.01, 0.05, 0.1}` plus post-projected `CW-L2` at `iterations=20,
binary_search_steps=3`) against `cpu_candidate_v1` (**234 / 256 = 91.4062%**
clean). Full `.npz` arrays stay in ignored
`data/adversarial/ember2018_candidate_v1/` (6.1 MB, verified with
`allow_pickle=False`). Both `FGSM` and `PGD` at `ε = 0.1` induce **1 / 234**
malware evasion flip (**91.0156%** accuracy, **0.4274%** ASR); smaller budgets
and post-projected `CW-L2` induce **0 / 234** flips. Real per-row distributions
are committed as [accuracy vs. ε](figures/sprint7_accuracy_vs_eps.png) and
[perturbation norm distributions](figures/sprint7_perturbation_norms.png).

## Demo and review

Follow the [Phase 1 walkthrough](sprint8_demo.md). Have a second team member
repeat it on their checkout, compare the CSV to the report, and record the
commit, environment, and any mismatches. Review the
[threat model v1.0](threat_model_v1.0.md) (superseding [v0.1](threat_model_v0.1.md)),
[reviewed scalar policy](sprint8_reviewed_scalar_policy.json),
[feature feasibility review](feature_feasibility.md), and
[proposed mappings](sprint6_mappings.md). Schedule the supervisor presentation
after independent internal reproduction.

| Acceptance item | State |
|---|---|
| Verified frozen baseline and live authenticated prediction | **Blocked (M1)** — 92.5778% GPU / 90.9467% CPU < 93%; official test unopened |
| Recorded ART/CleverHans feature-space comparison | Available (`attack_reference.json`, exploratory) |
| Case index, CSV and cohort analysis | Available, aggregate evidence |
| Real transfer measurements (surrogate → candidate) | Available, `candidate_exploratory` ([transfer_reference.json](results/transfer_reference.json)) |
| Versioned adversarial feature dataset + plots | Available, `candidate_exploratory` ([manifest](data/manifests/adversarial_ember_v1.json) · [data card](data_cards/adversarial_ember_v1.md)) |
| Threat model v1.0 and scalar policy review | Completed for scalar feature-space bounds only ([threat model v1.0](threat_model_v1.0.md)) |
| Independent demo reproduction and supervisor presentation | Pending |

Use the [defense workshop draft](sprint8_defense_workshop.md) to agree on the
Phase 2 comparison contract and owners before Sprint 9.

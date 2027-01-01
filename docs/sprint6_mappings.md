# Sprint 6 — ATLAS / OWASP ML mappings (SS-C reviewed)

**Status: technical SS-C review completed (2026-12-31).** Reviewed by SS-C
against MITRE ATLAS v5.6.0 (`f56c1468731d6428e5bf875263b4643b46d67437`) and
OWASP ML Top 10 2023 draft (`eb418d2b5c202d74b58e41f3195f9aaaa93e0563`).
These are research-method mappings, not vulnerability certifications or evidence
of executable malware evasion.

## Authoritative pinned references

Consulted 2026-11-18 and verified in SS-C technical review on 2026-12-31:

- MITRE's own [ATLAS dataset, version 5.6.0](https://github.com/mitre-atlas/atlas-data/blob/f56c1468731d6428e5bf875263b4643b46d67437/dist/ATLAS.yaml),
  revision `f56c1468731d6428e5bf875263b4643b46d67437`.
  This pins the actual taxonomy rather than a moving technique page.
- OWASP's own **2023 draft**, [ML01:2023 Input Manipulation Attack](https://github.com/OWASP/www-project-machine-learning-security-top-10/blob/eb418d2b5c202d74b58e41f3195f9aaaa93e0563/docs/ML01_2023-Input_Manipulation_Attack.md),
  revision `eb418d2b5c202d74b58e41f3195f9aaaa93e0563`.
  The [project homepage](https://owasp.org/www-project-machine-learning-security-top-10/)
  explicitly describes the work as draft; this is not OWASP Web Top Ten or LLM Top Ten.

The structured API context `sprint8-reviewed-v1` (`review_status:
"reviewed_ss_approved"`) pins these same sources in
`src/evaluation/threat_context.py`, matching
[Threat model v1.0](threat_model_v1.0.md#9-framework-mappings-ss-c-reviewed--pinned).
Future taxonomy changes need an explicit context revision and review, not silent
relabelling of historical measurements.

## Attack-specific mapping

| Method | Reviewed ATLAS | Reviewed OWASP ML | Rationale and limitation |
|---|---|---|---|
| FGSM white-box | AML.T0043.000 White-Box Optimization | ML01:2023 | One gradient-based optimization step manipulates inference inputs on the attacked model. A projected failed attempt is still this method, not successful evasion. |
| PGD white-box | AML.T0043.000 White-Box Optimization | ML01:2023 | Iterated source/target gradients with per-step scalar projection; no random starts. Bounds do not establish PE feasibility. |
| CW-L2 white-box | AML.T0043.000 White-Box Optimization | ML01:2023 | Direct gradient optimization with L2 objective, followed by policy projection. Not an epsilon sweep or a constrained optimum. |
| FGSM transfer | AML.T0043.002 Black-Box Transfer | ML01:2023 | Craft FGSM on a distinct white-box surrogate, then score fixed examples on the target without target feedback during crafting. |
| PGD transfer | AML.T0043.002 Black-Box Transfer | ML01:2023 | Craft iterative projected examples on the surrogate only, then replay unchanged on the target. Target is not queried for optimization or row selection. |
| CW-L2 transfer | AML.T0043.002 Black-Box Transfer | ML01:2023 | Surrogate CW plus post-projection is transferred as-is; source success and target success remain separate until measured on EMBER surrogates. |

ATLAS's parent **AML.T0043 Craft Adversarial Data** supplies the shared context.
**AML.T0015 Evade AI Model** describes the intended malware-evasion use case only
for malicious-label rows changed from detected to benign (`malware_evasion`);
benign false-positive induction is **not malware evasion**. No feature-only
result establishes executable evasion or preserved malicious behavior.

**AML.T0044 Full AI Model Access** describes the assumed white-box access for
direct optimization (source only for transfer), not a demonstrated model theft.
Proxy training may relate to **AML.T0005 Create Proxy AI Model**, but no new
surrogate training occurred here, and no extraction/replication is claimed.

Do **not** map ordinary adversarial-example transfer to
[ML07:2023 Transfer Learning Attack](https://github.com/OWASP/www-project-machine-learning-security-top-10/blob/eb418d2b5c202d74b58e41f3195f9aaaa93e0563/docs/ML07_2023-Transfer_Learning_Attack.md):
that category concerns malicious knowledge transferred through training/
fine-tuning, not replaying perturbed inputs on an independently trained target.
Input manipulation is the relevant ML01 umbrella.

HopSkipJump/ZOO would be candidates for **AML.T0043.001 Black-Box Optimization**
and ML01 if separately implemented and measured under bounded query protocols.
They are **not implemented or run**, so they are not delivered attack evidence.

## Technical Security review record (2026-12-31)

- **Reviewer & scope:** SS-A and SS-C technical Security review completed
  **2026-12-31** across:
  1. Scalar feature-space bounds and integer/monotonicity constraints in
     [`sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json)
     and [`feature_feasibility.md`](feature_feasibility.md)
     (`reviewed_scalar_feature_space`; historical
     [`sprint5_size_probe_policy.json`](sprint5_size_probe_policy.json)
     kept untouched for `attack_reference.json` provenance).
  2. Pinned MITRE ATLAS v5.6.0 and OWASP ML Top 10 2023 draft mappings above,
     method-vs-intent-vs-outcome separation (`malware_evasion` vs
     `false_positive_induction` vs `preexisting_errors`), and explicit
     exclusion of `ML07:2023` and unimplemented `AML.T0043.001`.
  3. Updated API context `sprint8-reviewed-v1` in
     `src/evaluation/threat_context.py` (`review_status: "reviewed_ss_approved"`,
     `realism.scalar_feasibility: "reviewed_scalar_feature_space"`,
     `realism.security_review: "reviewed_scalar_feature_space"`), while
     keeping `coupled_structural_consistency`, `executable_realizability`,
     and `preserved_behavior` explicitly `"not_established"`.
- **Verification notes:** Checked pinned revision hashes against
  `src/evaluation/threat_context.py`, verified `Threat model v1.0`
  cross-references, and verified that `src/evaluation/attack_results.py` and
  `src/attacks/experiment.py` enforce `problem_space_validated: false`. Real
  EMBER transfer measurements (`P1-03`) and isolated-lab PE checks remain
  separate operational/research evidence items.

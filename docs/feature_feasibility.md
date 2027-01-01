# Sprint 3 feature-feasibility table

This is a research planning artifact for constrained feature-space attacks. It
does not claim that a changed feature produces a valid executable. The security
team must review each concrete operation before it is treated as an accepted
benchmark constraint. The separately authorized Sprint 5 scalar probe below is
not technical review or problem-space validation.

| EMBER feature group | Candidate change | Initial status | Reason / validation needed |
|---|---|---|---|
| `section` | Add a section or append data | Conditionally modifiable | Must preserve a valid PE and remain functionality-preserving; validate only in an isolated lab with benign test files. |
| `imports` | Add an existing library/function reference | Conditionally modifiable | Requires a realizable PE edit and may change behavior; feature-only perturbations are insufficient evidence. |
| `general` | File size / import/export counts | Conditionally modifiable | May follow a valid structural edit; never claim a realizable independent edit without a problem-space check. |
| `histogram` / `byteentropy` | Append bytes | Conditionally modifiable | Must be tied to a valid append operation and valid ranges; these groups are normalized summaries. |
| `strings` | Statistics changed by appended content | Conditionally modifiable | Counts, averages, distributions and entropy must be recomputed together from a realizable edit. |
| `header` | Timestamp or header fields | Review required | Many fields are structural or loader-sensitive; keep immutable until the security review approves a concrete operation. |
| `exports` | Add or remove exports | Review required | Must preserve a valid PE and intended behavior; use only as a documented experiment. |
| `datadirectories` | Change addresses/sizes | Non-modifiable for baseline attacks | Direct edits can invalidate the file; derive changes from a valid structural transformation instead. |

For CIC-IDS-2017, timing and packet-size fields may be conditionally
modifiable in a network simulation; identifiers, labels, and fields that would
require changing the protocol state remain non-modifiable until SS-B documents
a safe simulation. All attacks report whether evidence is feature-space only,
problem-space validated, or unavailable.

## Constraints for the attack implementation

All group offsets refer to the raw feature vector before standardization; use
the [2381-dimensional layout](data/ember_feature_layout.md). Hashed coordinates
may be signed and collide, so a hashed bin cannot be treated as an independent
PE field. Integer scalar counts must remain integral and nonnegative;
normalized histogram groups must retain their normalization constraints. A
feature-space mask is only a research approximation, never proof of a valid
executable. Do not enable a mutation solely because a column is numeric.

| Network feature family | Initial policy | Required evidence |
|---|---|---|
| Timing / inter-arrival statistics | Conditional; immutable until validated | Consistent session duration, rates and direction-specific aggregates in a simulation |
| Packet/byte counts and sizes | Conditional; immutable until validated | Protocol-valid relationships, bounds, and unchanged intended session behavior |
| Flags / header-dependent counts | Immutable initially | Protocol-state and aggregate consistency review by SS-B |
| Labels, hashes, IDs and dataset metadata | Immutable; exclude from attack inputs | Preserve ground truth and sample identity |

SS-A and SS-B originally drafted this table as a planning proposal. For the
primary EMBER2018 v2 domain, Sprint 5 first implemented scalar projection and
recorded an
[owner-authorized size-only sensitivity probe](sprint5.md#run-measured-experiments-offline):
only raw feature 616 (`general.size`) may increase integrally by at most 64 KiB;
all other coordinates stay fixed. That Sprint 5 policy explicitly retains
`security_review: "pending"` and `problem_space_validated: false` in its
committed report (`docs/results/attack_reference.json`), and must remain
unmodified to preserve provenance hashing.

## Sprint 8 technical Security scalar review (2026-12-31)

Technical Security review (SS-A / SS-C) completed a scalar feature-space review
and published [`sprint8_reviewed_scalar_policy.json`](sprint8_reviewed_scalar_policy.json)
with `status: "reviewed_feature_space"` and
`security_review: "reviewed_scalar_feature_space"` bound to the EMBER2018 v2
schema hash `2776432ba73c53078886c62beacd9453607a8b004fff5c80318e548919e591a1`:

- **Reviewed scalar allowlist (18 coordinates):** covers only the scalar
  `strings` (`512`–`514`, `611`–`615`), `general` (`616`, `617`, `619`, `620`,
  `625`), and `section` count (`688`–`692`) indices supported by
  `src/attacks/experiment.py`'s `FeaturePolicy` projector, with `integer: true`
  for all count/size coordinates (`integer: false` only for `513`
  `strings.avlength` and `611` `strings.entropy`), finite bounds covering
  observed EMBER2018 train/val/test ranges, nondecreasing constraints on
  monotonic additive counts/sizes, and explicit `max_increase` budgets.
- **Immutable coordinates:** normalized `histogram`/`byteentropy` (`0`–`511`),
  normalized `printabledist` (`515`–`610`), binary `general` flags (`618`,
  `621`–`624`), all `header` fields (`626`–`687`), hashed `section`/`imports`/
  `exports` vectors (`693`–`2350`), and `datadirectories` (`2351`–`2380`)
  remain strictly fixed.
- **Remaining coupled & problem-space PE validity gaps:** this review covers
  **scalar feature-space bounds only**. Coupled structural consistency (e.g.,
  recomputing `histogram`, `byteentropy`, `printabledist`, `section` hashes,
  and `datadirectories` jointly from a real PE edit), loader-valid PE binary
  realizability, and preserved program behavior remain **unestablished**
  (`problem_space_validated: false`). No problem-space PE mutation, isolated-lab
  execution, or live malware handling is implemented or authorized.
- **CIC-IDS-2017 status:** network IDS remains inactive/excluded from Phase 1
  and Phase 2 scope; the network table above is retained only as historical
  Sprint 3 design context.

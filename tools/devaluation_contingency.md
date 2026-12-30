# Devaluation × contingency: bounded descriptive diagnostic

`tools.devaluation_contingency.devaluation_contingency_diagnostic(roster, observations)`
accepts up to 10,000 independently rostered units, one decision per unit. Supply
`Assignment(unit_id, devalued, degraded, randomized, assigned_at)` and
`Observation` records keyed by unit ID. The roster must include every assigned
unit, including those with no observation. Duplicate or foreign IDs, inconsistent
timestamps and invalid declarations fail closed. `randomized=True` is a caller
declaration, not evidence that randomization occurred; the result explicitly
reports `CALLER_DECLARED_NOT_VERIFIED`. Use a common clock.

The factors mean outcome devaluation versus maintained value, and degraded
versus intact action–outcome contingency. A real design must independently
assign both factors, specify the action/outcome and devaluation procedure, and
control outcome exposure and other differences. The two pre-decision check
fields record `confirmed`, `failed`, or `unknown` for the assigned manipulation.
Each known check requires its corresponding `devaluation_delivered_at` or
`contingency_delivered_at` timestamp: assignment ≤ delivery < check < decision.
Delivery refers to the assigned level, including control. These timestamps do
not establish that the manipulation worked. Failed checks stay in their
assigned cells. Opportunity and capacity are separately declared before the
decision. An observed action or non-action requires `available` (safe and
accessible) and `capable`; unknown, unsafe, inaccessible or unavailable cases
must not be recoded as refusal or zero. An action needs occurrence and recording
timestamps. Unknown checks have no timestamp. These are unauthenticated inputs.

Each cell reports assigned, observed, actions, missing and absent-record counts,
plus opportunity, capacity and check counts. `assessable_missing` means an
action is missing despite a declared available opportunity and capable unit.
Known unsafe, unavailable, inaccessible or not-capable cases are counted as
`structurally_undefined`; unknown opportunity/capacity or absent records are
`unverified`. Neither is silently treated as an ordinary missing action. Any
structural case suppresses the overall contrasts with `UNDEFINED_ESTIMAND`;
otherwise any unverified case suppresses them with `UNVERIFIED_ESTIMAND`.
Affected cell bounds are also withheld. Reconsider the endpoint or obtain
independent records rather than dropping these units. Where every assigned unit
is assessable, binary assignment-based completion bounds are
`[actions / assigned, (actions + assessable_missing) / assigned]`. They are not
sampling confidence intervals or causal effects.

In cell order `(devalued, degraded) = 00, 01, 10, 11`, the balanced contrasts
are `(-m00-m01+m10+m11)/2`, `(-m00+m01-m10+m11)/2`, and
`m00-m01-m10+m11` (interaction: devaluation difference under degraded minus
intact contingency). Bounds propagate the signed cell intervals. Point values
are withheld if any action is missing; an empty assigned cell makes all
contrasts undefined. No complete-case fallback or pooled unequal-cell weighting
is used. This is descriptive, not a causal estimate, mechanism test, or evidence
of intent. It does not validate actual randomization, opportunity or capacity.

### Separate manipulation fidelity

`devaluation_fidelity` and `contingency_fidelity` are reported per cell and
across the full assigned roster. Each reports `assigned`, `delivery_declared`,
`delivery_unverified`, `confirmed`, `failed`, and `check_unverified`. Delivery
is a caller-declared timestamp, not independently verified evidence. Absent
records count as unverified for both delivery and checks. A delivery timestamp
without a known check does not confirm fidelity.

`fidelity_status` is `FAILED` if any check failed, `UNVERIFIED` if any delivery
or check is unverified or a factorial cell is empty, and otherwise
`ALL_DECLARED_CONFIRMED`. Counts retain unverified cases even when failure
takes precedence. `mechanism_status` abstains with the corresponding fidelity
reason; even all declared confirmations yield `ABSTAIN_MECHANISM_NOT_IDENTIFIED`.
These declarations cannot establish a mechanism or verify randomization.

The existing `status`, contrasts and bounds describe assigned cells (ITT-style
assignment contrasts), not successful manipulation subsets. Failed or unknown
checks never filter, reweight or otherwise change the outcome estimates.
`COMPLETE_DESCRIPTIVE` means outcome completeness only, not fidelity.

Run synthetic tests with `python -m unittest tests.test_devaluation_contingency`.

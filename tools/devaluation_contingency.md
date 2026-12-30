# Devaluation × contingency: bounded descriptive diagnostic

`tools.devaluation_contingency.devaluation_contingency_diagnostic(roster, observations)`
accepts up to 10,000 independently rostered units, one decision per unit. Supply
`Assignment(unit_id, devalued, degraded, randomized, assigned_at)` and
`Observation` records keyed by unit ID. The roster must include every assigned
unit, including those with no observation. Duplicate or foreign IDs, inconsistent
timestamps and invalid declarations fail closed. Randomization is a caller
declaration, not independently verified. Use a common clock.

The factors mean outcome devaluation versus maintained value, and degraded
versus intact action–outcome contingency. A real design must independently
assign both factors, specify the action/outcome and devaluation procedure, and
control outcome exposure and other differences. The two pre-decision check
fields record `confirmed`, `failed`, or `unknown` for the assigned manipulation;
they do not establish that the manipulation worked. Failed checks stay in their
assigned cells. Opportunity and capacity are separately declared before the
decision. An observed action or non-action requires `available` (safe and
accessible) and `capable`; unknown, unsafe, inaccessible or unavailable cases
must not be recoded as refusal or zero. An action needs occurrence and recording
timestamps. Unknown checks have no timestamp. These are unauthenticated inputs.

Each cell reports assigned, observed, actions, missing and absent-record counts,
plus opportunity, capacity and check counts. Missing actions and absent records
remain in the assigned denominator. For binary action, the assignment-based
ITT completion bounds are `[actions / assigned, (actions + missing) / assigned]`.
No missing action is imputed as zero. These bounds require a meaningful binary
endpoint for every assigned unit. If action under the intended opportunity is
undefined for some units, the bounds are only sensitivity ranges over hypothetical
completions, not identified effects; report the opportunity/capacity counts and
reconsider the endpoint. They are not sampling confidence intervals.

In cell order `(devalued, degraded) = 00, 01, 10, 11`, the balanced contrasts
are `(-m00-m01+m10+m11)/2`, `(-m00+m01-m10+m11)/2`, and
`m00-m01-m10+m11` (interaction: devaluation difference under degraded minus
intact contingency). Bounds propagate the signed cell intervals. Point values
are withheld if any action is missing; an empty assigned cell makes all
contrasts undefined. No complete-case fallback or pooled unequal-cell weighting
is used. This is descriptive, not a causal estimate, mechanism test, or evidence
of intent. It does not validate actual randomization, opportunity or capacity.

Run synthetic tests with `python -m unittest tests.test_devaluation_contingency`.

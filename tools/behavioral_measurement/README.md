# Offline behavioral measurement

Both guarded transfer entry points require `assignment_roster` containing
independently recorded `PairAssignment(pair_id, pretested)` entries for every
assigned pair. Records must match this roster exactly. Missing outcomes belong
in counts for defined opportunities. A dropped pair cannot silently reduce the
denominator. The caller must establish roster provenance independently.

`paired_inference.paired_no_pretest_bounds` adds conservative simultaneous
Hoeffding rate bounds to the guarded full-pair HT contract. The independent
pair is the unit. The target averages over the fair role coin and no-pretest
potential outcomes under the specified yoke. Eight coordinates and two tails
share alpha. Signed action bounds follow from the same simultaneous event.
Missing defined responses may vary arbitrarily in [0,1]. Structural opportunity
failures and boundary rates cause abstention. The marginal d′ contrast is not
mean individual d′. These float diagnostics can be very wide and do not verify
randomization, yoking or counterfactual availability. Run
`python -m unittest tests.test_paired_behavioral_inference` for synthetic tests.

### Factorial attrition diagnostics

`attrition.factorial_attrition` reconciles `FactorialAssignment` records to an
independent full assignment roster using the same contract as
`assigned_factorial_contrasts`. Each cell reports assigned, observed and missing
counts, missing fraction and [0,1] completion bounds for the common endpoint.
An absent assigned cell has undefined bounds. An all-missing populated cell
has bounds [0,1]. Missing endpoints must be supplied as `None`, including when
the probe was not delivered. These bounds allow informative missingness and do
not quantify sampling uncertainty. The endpoint must be defined in every
assignment; structural unavailability requires a separate contract. Roster
independence and actual randomization remain caller obligations.

Run `python -m unittest tests.test_factorial_attrition` for synthetic tests.

### Guarded no-pretest transfer diagnostics

`guarded_transfer.no_pretest_contract` accepts a full roster of pairs, fixed
per-role protocol denominators and separate counts of yes, no, missing and
unavailable opportunities. The caller must establish that opportunities are
defined under both role assignments and that pair pretest coins are independent
Bernoulli draws. Yoking permits within-pair interference. Cross-pair interference
invalidates the stated target. Fixed-count allocation is unsupported.
The caller also asserts `role_design="independent_fair_pair_coins"` and
`opportunities_defined_under_all_roles=True`. These assertions do not verify
the actual randomization or counterfactual availability.

The target is the full fixed pair population under no pretest, averaging over
role assignment and the specified yoking regime. Pretested pairs contribute zero
to the realized Horvitz–Thompson statistic and remain in its denominator. This
differs from the contrast among the realized no-pretest subset. HT completion
ranges may exceed probability limits. They are diagnostics for missing outcomes,
not confidence intervals. Do not transform their endpoints to d′. Construct
simultaneous rate inference separately before applying the d′ transformation.

Missing responses at defined opportunities are bounded in [0,1]. Unsafe,
inaccessible, unavailable or unknown opportunities force abstention for the
affected endpoint. The design assertion cannot establish that opportunities
exist under unobserved assignments. If this cannot be justified, define a
meaningful composite endpoint separately or abstain. No realized no-pretest
rows also forces abstention. Outputs remain DIAGNOSTIC_FLOAT_ONLY and cannot
promote scientific status. Run `python -m unittest tests.test_guarded_transfer`
from the repository root for synthetic known-answer tests.

Synthetic, standard-library utilities only. These functions do not infer experience,
clinical status, or attainment. They do not read datasets or perform network access.

- `signal_detection` estimates equal-variance yes/no SDT d′ and criterion
  among valid responses. Log-linear correction adds 0.5 to each cell, including
  non-extreme rates. The estimate therefore depends on both class denominators,
  even when raw hit and false-alarm rates match. With one miss in one target
  trial and nine correct rejections, both raw rates are zero, but corrected d′
  is about 0.9704. Counts remain available so sparse unequal classes are visible.
  Without correction, extreme rates return no estimate. Missing classes also return no
  estimate. Omissions and invalid responses are counted separately.
- `confidence_summary` expects probabilities of correctness. Brier score is
  a proper scoring rule combining calibration and resolution, not pure
  calibration. Mean confidence and accuracy permit a coarse calibration check.
  Type-2 AUC measures discrimination of correct from incorrect responses and
  is undefined without both classes. It is not meta-d′.
- `report_contrast` compares a bounded outcome measured in both report-request
  arms. Bounds allow all missing outcomes anywhere in [0,1]. These are
  identification bounds, not sampling intervals. Assignment, clustering,
  timing, carryover and missingness must be handled in the study design.
  If a hypothetical outcome is undefined, do not use the bounds.

Run the known-answer tests from the repository root with
`python -m unittest tests.test_behavioral_measurement tests.test_prospective_behavioral_measurement`.

No empirical validation or report-free d′ is implied. Report requests must be
randomized to support a causal interpretation. Preserve participant IDs and
assignment denominators for clustered inference outside these descriptive helpers.

## Prospective offline contract

`prospective.py` validates up to 10,000 explicitly supplied `ProspectiveTrial`
records. It generates no data or randomization. Assign the focal subjective
report and the confidence probe independently (a 2×2 design):

| Focal report | Confidence | Interpretation |
|---|---|---|
| Off | Off | No subjective probe assigned |
| Off | On | Confidence-only report, **not** no-report |
| On | Off | Focal report only |
| On | On | Both probes |

Confidence is itself a report: a probability of objective response correctness,
not the focal experience rating. The objective task response is a separate
behavioral measure. Only the off/off assignment is a no-subjective-probe
assignment; a missing answer or failed delivery is not an omitted assignment.
Each probe independently records `not_delivered`, `delivered` or `unknown`,
with separate delivery and answer timestamps. Unknown delivery is not evidence
of no report. A delivered probe may have no answer. Off-assignment delivery and
on-assignment non-delivery are retained as protocol deviations, not silently
excluded or reassigned. An off/off assignment does not guarantee no actual probe.

Use a common clock per participant. Assignment precedes stimulus, then an
objective response (if observed), then delivered probes in recorded order,
then the action decision. Both probe answers must precede the decision and
any feedback. Recorded
feedback follows the decision. Either probe may be delivered after the
stimulus when the objective response is missing; confidence then has no
scorable correctness label. This contract is for
**pre-action** probes; it does not validate retrospective designs. If both
probes are delivered, their order must be explicit and answers cannot overlap
the next probe. Record and counterbalance order in the protocol if estimating
order effects. Timestamps are caller declarations, not verified event logs.

Use canonical participant/episode IDs and contiguous zero-based steps. Episodes
cannot overlap for a participant. `prior_history` exposes only the immediately
preceding opportunity, action and outcome within an episode; missing values
stay missing. Known opportunities must be recorded before the decision.
Observed actions and outcomes require separate recording timestamps; prior
records and feedback must precede the next assignment. An observed false
action is non-action, not evidence of refusal or intent. Explicit refusal
requires a separately recorded refusal at an available opportunity; it is
never inferred from non-action or unavailability.

`assigned_report_contrast` requires an independent `assignment_roster` of
caller-declared randomized `ReportAssignment` records. Supply exactly one
`(assignment, endpoint_or_None)` record per roster unit. Missing, extra,
duplicate and contradictory assignments are rejected; explicitly use `None`
for an unobserved endpoint. Crossovers remain in their assigned arms. The
caller must obtain the roster independently of endpoint availability; the
helper cannot verify its completeness or the randomization flag.
A measured endpoint must be an
`ObservedEndpoint(value, observed_at, recorded_at, unit_id)` bound to the
assigned unit on the assignment clock. Its observation must follow assignment and its
recording cannot precede observation. Use `None` for missing endpoints, not
zero or an untimed value. These timestamps are declarations, not authenticated
event logs. A later export timestamp is not an observation timestamp.
This is a **post-assignment** estimand, not a post-probe effect: an endpoint
may precede delivery or occur without delivery. A post-probe analysis needs a
separately specified delivery-anchored window and a design addressing
non-delivery; these helpers do not provide one.
A recorded action requires a declared available, safe, accessible opportunity;
an action outcome requires a selected action and a later timestamp. A zero
outcome is not substituted for non-action or refusal. Missing action is not
refusal. Opportunity and safety are caller-declared, not assessed here.

## Factorial assignment contrasts

`factorial.assigned_factorial_contrasts` requires the same independent
`assignment_roster` reconciliation using `FactorialAssignment` IDs, the two
assigned probe flags, a caller-declared joint randomization flag and assignment
time, plus one unit-bound common `ObservedEndpoint` (or `None`) per assigned
unit. Untimed values and observations at or before assignment are rejected.
This too is post-assignment, not post-delivery.
The required endpoint name is a declaration of a shared definition, not
evidence that the endpoint was measured equivalently. Do not use confidence or
focal ratings when they are structurally undefined in an off arm. Assignment,
not delivery or completion, determines the cell.

Writing cell means as m(report, confidence), the report marginal is
[(m10 − m00) + (m11 − m01)]/2; the confidence marginal is
[(m01 − m00) + (m11 − m10)]/2. The interaction is
m11 − m10 − m01 + m00 (a difference in differences, not half that value).
Marginals weight the other assignment equally even with unequal cell sizes.
Complete-case contrasts use observed cell means and are not missingness-robust.
Assigned bounds allow each missing endpoint to range freely over [0,1],
using all assigned units in each cell. An empty assigned cell makes all three
contrasts undefined; a nonempty all-missing cell remains bounded. Bounds are
not sampling intervals or causal proof. The helper does not verify the
randomization, endpoint validity, timing, or absence of interference. Use
appropriate participant-clustered inference separately.

## Descriptive trial summaries

`summarize_trials` reports pooled descriptive SDT and confidence plus all four
assignment cells, with delivery counts, opportunity, observed action, outcome
and report support. Confidence summaries include observed crossover probes;
they are descriptive, not assignment effects. Action rates use observed actions at available opportunities,
not all assigned trials. Conditioning on availability or observation can bias
contrasts. Pooled d′ or confidence discrimination can differ from within-person
values; use participant-level analyses for inference. Confidence is structurally
unavailable without its probe; do not impute it in unprobed cells.

Randomize assignments before stimulus, conceal them until delivery where
feasible, match task/motor demands and track carryover. Analyze assignment
effects and interactions on common outcomes, not only completed reports; a
probe can change subsequent action and a known assignment can change task
performance. `report_contrast` bounds require an endpoint defined for every
assigned unit. The validator checks recorded order, not randomization,
compliance, measurement validity or safety. Analyze participants as clusters.
These helpers do not establish clinical benefit, subjective experience or a mechanism.

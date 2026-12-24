# Offline behavioral measurement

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
records. No files, network, random assignment, or labels are generated. Use a
canonical participant/episode ID and contiguous zero-based steps. Assignment
precedes decision; a requested subjective report, if observed, must fall between
assignment and decision. A recorded action requires a declared available, safe,
accessible opportunity; an outcome requires an observed action and a later
timestamp. Missing action is not refusal. Unknown, unsafe, inaccessible and
unavailable opportunities must not be coded as negative actions. These are
caller-declared conditions, not independently verified capacity assessments.

`prior_history` exposes only the immediately preceding opportunity, action and
outcome within an episode. Previous observations must be available before the
next assignment; missing values stay missing. Do not use current outcomes as
predictors. Episode boundaries reset history; choose them before analysis.

`summarize_trials` reports pooled SDT, confidence and separate request-arm
counts, including opportunity, observed action, outcome and report support.
Action rates are among observed actions at available opportunities, not all
assigned trials; conditioning on availability or observation can bias contrasts.
The objective response is distinct from a subjective report. A report-omitted
trial cannot contain a subjective report or confidence probe; confidence is
therefore not estimable in that arm. Confidence is probability of objective
response correctness, not the subjective report. Report values and outcomes
are separately bounded to [0,1]; no missing values are imputed.

For a prospective study, randomize and log report requests before decisions;
counterbalance cues and reversals, match task/motor demands and record actual
opportunities, missingness and carryover. The validator checks recorded order,
not randomization, compliance, measurement validity or safety. A causal
report-request contrast needs a common endpoint defined in both arms and a
design-aware analysis; `report_contrast` bounds only apply when that endpoint
is defined for every assigned unit. Analyze participants as clusters and
report assignment denominators. These helpers do not establish clinical benefit,
subjective experience or a mechanism.

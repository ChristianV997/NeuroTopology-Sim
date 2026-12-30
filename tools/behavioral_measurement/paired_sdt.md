# Participant-paired SDT: sensitivity versus criterion

This offline slice compares two conditions on a yes/no task. It addresses a
specific rival explanation: a change in response rate can arise from a shift
in response criterion, sensitivity, or both. It does not identify a cognitive
mechanism or subjective state. The executable example generates synthetic
counts only; there is no dataset reader or network access.

Run from the repository root:

```sh
python -m tools.behavioral_measurement.paired_sdt --seed 0
python -m unittest tests.test_paired_sdt
```

The API takes an independently specified `TrialSpec` roster and exactly one
`TrialResponse` per `(participant, trial_id)`. Trial IDs must be unique across
conditions within participant. Record an omission explicitly as `None`;
missing, duplicate, extra, or non-Boolean response rows are rejected. The
caller must establish roster completeness and identity independently; the
software cannot authenticate either. Condition labels and IDs are exact,
case-sensitive strings without surrounding whitespace.

Each participant receives separate reference and comparison SDT summaries,
using the existing log-linear half-cell correction. Differences are comparison
minus reference, and the estimand is the equally weighted mean of participant
differences, not pooled-trial d′ or criterion. Equal-variance Gaussian SDT is
an assumption. Finite-sample corrections depend on class counts: unequal or
sparse denominators can produce apparent differences even at equal raw rates.
The four assigned condition-by-target counts must match within each participant.
An absent class or unequal count suppresses the paired contrast and decision;
the separate SDT summaries remain visible. Any omission also prevents a
decision rather than silently selecting complete people. This check cannot
detect a participant or factorial stratum omitted from the supplied roster.

For at least five participant pairs, the procedure computes both a
whole-pair percentile bootstrap (resampling pairs with replacement using a
deterministic seed) and the equal-weight paired Student-t interval
(`mean ± t_{df=n-1, 0.9875} · s / √n`, computed exactly via the regularized
incomplete beta function with no external dependencies), using 1.25% and
98.75% tails for each of two contrasts (Bonferroni nominal 95% family
coverage). Each reported endpoint interval is the conservative outer envelope
of the two (`[min(boot_lo, t_lo), max(boot_hi, t_hi)]`). Using only the
percentile bootstrap under-covers substantially at small sample sizes (for
example, empirical single-endpoint coverage around 88% at `n = 5` instead of
97.5% on Gaussian differences); enclosing the Student-t interval prevents
small-N under-coverage under normality while keeping wider asymmetric
bootstrap tails when present. These intervals still omit within-participant
sampling and design uncertainty. Independence of participants is required.
Five is a computational floor, not a power justification. The decision also
requires at least 10 assigned trials per participant-condition-class and no
zero SDT count (hit, miss, false alarm or correct rejection). These are
conservative screening rules, not validated sample-size or coverage
guarantees. A zero-width interval for either endpoint suppresses both
intervals and the decision; identical participant summaries do not establish
equivalence.

The caller prespecifies nonnegative practical margins in d′ and criterion
units. An interval wholly outside its margin is `different`; one wholly inside
is `equivalent`; otherwise it is `uncertain`. The result distinguishes
`SENSITIVITY_ONLY`, `CRITERION_ONLY`, `BOTH_DIFFER`, and `PRACTICAL_TIE`,
or abstains. These are descriptions of mean contrasts, not proof that a rival
mechanism is absent. Opposite effects across participants can cancel; inspect
the paired summaries. A causal interpretation additionally requires a valid
assignment, comparable tasks, timing and carryover controls. Missingness,
response validity, unequal variance and measurement invariance require separate
design checks. No clinical or scientific pass is produced.

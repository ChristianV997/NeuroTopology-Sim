# Constrained-rival identifiability

Offline synthetic binary-choice benchmark. No participant data or network access.
Run from the repository root with
`python -m tools.rival_identifiability.benchmark --seed 731921 --repetitions 20`.

## Scope and provenance

The generator uses seeded Python randomness and fixed parameter grids.
Value and information are supplied features, not inferred psychological
quantities. Training and transfer contexts are generated separately. Fit uses
training rows only; transfer likelihood is evaluated without refitting.

The `ai` and `information_rl` implementations deliberately share logits and
nuisance grids. A leading member of this pair is reported as ABSTAIN even if
externally supplied scores differ. This is a restricted example, not a test
of entire theoretical families. A common logit offset cancels under softmax.
Reward-only means a fixed value-only policy; information may have instrumental
value in richer reward learners.

The generator correlates value and information in training and reverses their
relationship at transfer, with randomized action orientation. Temperature,
information weight and lapse are fitted on the same grids for both information
policies; reward-only fixes the weight to zero.

`observational_classes` groups policy indices with identical action contrasts
and lapse on the supplied contexts; uniform policies also agree across lapse
values. This is a sufficient equality certificate, not an exhaustive search
for equal nonuniform laws with different lapses. Adding transfer contexts can
split a class. The benchmark reports class counts on held-out contexts.

`design_minimax_diagnostics` reports the minimum, over sampled independent
nuisance pairs, of maximum total variation across a fixed set of contexts.
The grid distance is a sampled diagnostic, not a certified minimax result.
`exact_zero_witness` records an exactly equal action-contrast pair with
equal lapse, or two uniform policies regardless of lapse, on this design.
A missing witness does not establish separation over a
continuous domain. The positive-weight comparison excludes zero-weight overlap
on its sampled grid.

## Nested held-out comparison

Run `python -m tools.rival_identifiability.nested --seed 731921`.
Reward-only fixes the information weight to zero; the larger predictor adds
a nonnegative information-feature weight. Both fit the same temperature,
observed nuisance, side-bias and lapse grids on training participants only.
The simulator varies unobserved participant parameters, correlates nuisance
and information, and changes value/information correlation at transfer.
Test participants must be disjoint. Scores are participant-balanced log
probabilities in nats/trial; the increment is information minus reward.
Participant IDs are case-sensitive after stripping surrounding whitespace;
the same canonical IDs govern split checks, grouping and bootstrap order.
Legacy likelihood ties within `TIE_TOL` prefer smaller weight, then smaller
beta and lapse, rather than treating uninformative training as evidence.

The paired participant bootstrap interval is conditional on the fitted models
and excludes training uncertainty. A prespecified margin (default 0.01
nats/trial) requires the whole interval above or below the margin for a
directional prediction result. An interval inside the equivalence band yields
`ABSTAIN_PRACTICAL_TIE`; other overlaps yield `ABSTAIN_UNCERTAIN`. These are
predictive decisions for this simulation, not identification of AIF versus RL.

The original confusion table is sensitive to feature scaling, generator
assumptions, grid boundaries, lapse, sample size and transfer design.
`TIE_TOL` is numerical only. Neither output establishes biological
implementation or phenomenality. No clinical inference or scientific pass is
emitted. Independent data and further misspecification checks remain necessary.

Both likelihood paths compute binary log probabilities from the signed logit
directly, including the uniform lapse mixture in log space. They do not
subtract a rounded probability from one or floor rare-choice probabilities.

Required Checks registers the synthetic test file in its core isolated
test list. This is separate from the Round 6 candidate mappings.

## Sequential synthetic recovery

Run from the repository root:

```sh
python -B -m tools.rival_identifiability.sequential_recovery --seed 731921 --repetitions 10 --hazard 0.15 --reliability 0.8
python -B -m unittest tests.test_sequential_recovery
```

The fixed-rate policy updates toward the last binary evidence; the Bayesian
policy filters a two-state environment whose state is redrawn uniformly with
the specified hazard (a redraw need not switch state). Evidence is exogenous,
revealed after each choice, and available regardless of choice. Hazard and
reliability are known, not fitted; both policies use the same choice link and
beta/lapse grids, fitted separately on training participants only. Held-out
participants are disjoint; scores weight participants equally.

The seeded output counts predictive decisions and abstentions, not recovered
mechanisms. Both model families include the same constant-0.5 no-update control
(`beta = 0.0`) during fitting, so neither is forced to track irrelevant
evidence. Zero hazard, identical forecasts, insufficient participants,
short-horizon aliases, unsupported training extrapolation and candidate winners
that fail to beat the uniform chance baseline (`-ln(2)` nats/trial, 95%
participant bootstrap lower bound `> 0`) trigger abstention.
The paired participant bootstrap conditions on the fitted policies and omits
training uncertainty; the default 0.01 nats/trial margin is a practical rule,
not a significance test. Finite grids, rate–temperature–lapse confounding and
model misspecification limit interpretation. No general identifiability or
empirical validity is established.

`evaluate` now requires a `SplitDeclaration`: distinct stream IDs, an explicit
independence declaration and a source trajectory ID for every participant in
each split. Source IDs must be unique, including after participant renaming.
The bundled `synthetic_split` derives separate reproducible PRNG streams and
supplies the declaration; `run_recovery` uses it. Reusing a seed/repetition
reproduces the split, and truth conditions intentionally share random numbers
for paired simulations. These are deterministic stream labels, not proof of
statistical independence or authenticated provenance.

An exact cross-split match of the complete choice/evidence trajectory at 16 or
more steps is rejected for inspection even with different IDs. This conservative
guard can reject genuine collisions; shorter identical sequences are allowed
with distinct declared origins. Forged IDs, short clones, and cropped or
modified copies cannot be reliably detected from binary outcomes alone.

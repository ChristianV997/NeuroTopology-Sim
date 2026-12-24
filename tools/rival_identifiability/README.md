# Constrained-rival identifiability

Offline synthetic binary-choice benchmark. No participant data or network access.
Run from the repository root with
`python -m tools.rival_identifiability.benchmark --seed 731921 --repetitions 20`.

## Scope and provenance

The generator is specified in benchmark.py, with Python's seeded random
.Random instance and fixed parameter grids. Choices are synthetic. Value and
information are supplied features, not inferred psychological quantities.
The train and transfer contexts are generated separately. Fit uses training
rows only; transfer log likelihood is evaluated without refitting.

The AI and information-bonus RL implementations deliberately share
logits. This is a restricted equivalence example, not a test of entire
theoretical families. A common logit offset cancels under softmax. Reward-only
RL here means a fixed value-only policy; information may have instrumental
value in richer reward learners. A tie is reported as ABSTAIN. Exact ties use
a numerical tolerance and do not exhaust practical non-identifiability.

The confusion table is a synthetic recovery diagnostic. It is sensitive to
feature scaling, generator assumptions, grid boundaries, lapse, sample size,
and transfer design. It cannot establish biological implementation or
phenomenality. No clinical inference or scientific pass is emitted.

# Synthetic oscillator adaptation rival

Run `python -m tools.oscillator_adaptation_rival --seed 7` from the repository
root. The command prints JSON; it does not access datasets or the network.
Run `python -m pytest -q tests/test_oscillator_adaptation_rival.py` for controls.

## Design

This is an independently specified toy model, not upstream Coherence Lattice
code or a reproduction of its theorems. Nodes form an undirected ring. With
phase differences `d_ij = theta_j - theta_i`, the phase drift is intrinsic
frequency plus external drive plus the degree-normalized sum of
`J_ij sin(d_ij)`. The update adds Gaussian angular increments of standard
deviation `noise_sd * sqrt(dt)`. Plastic edges follow
`J_ij <- clip(J_ij + dt * learning_rate * (cos(d_ij) - J_ij), 0, Jmax)`.
Both updates use the old state. All units and parameters are synthetic.

## Numerical domain

The explicit Euler step requires `0 < dt <= 0.2`,
`dt * learning_rate <= 1`, and `dt * max_coupling <= 0.25`. The last bound
conservatively limits the degree-normalized phase Jacobian's infinity norm
times `dt` to 0.5; it avoids the demonstrated stiff linear-mode blow-up, not
all nonlinear or stochastic accuracy problems. Couplings are nonnegative and
bounded by `max_coupling`. Nonfinite arithmetic is rejected rather than
reported as a result. Extreme finite forcing can still overflow and be rejected.
`pulse_rad` must be in `[-π, π]`, the principal interval representing every
distinct phase kick. Larger inputs are rejected: reduction against a rounded
float64 `2π` can substantially change the kick for large arguments. Supply a
reliably reduced phase yourself if needed. Each drift, noise and combined phase increment
must have magnitude at most `π` radians per step; larger steps are rejected
as unresolved rather than silently wrapped.
Check step refinement at matched physical durations and, for stochastic runs,
coupled Brownian increments before interpreting results. The guard does not
certify accuracy for arbitrary forcing or noise scales.

The training prefix evolves one plastic network. At the test boundary all
arms start with its exact phase and coupling. Frozen holds those couplings
fixed; adaptive continues updating them. Yoked replays the adaptive
**unshocked** coupling trajectory in both its pulsed and unpulsed twins.
At step t it uses the reference J(t) for the phase update, then the
reference's J(t+1) for the next step and energy readout. The shocked replay
never updates the reference. Replay is streamed, not stored as dense history.
The unshocked replay is checked against the reference at every step.
Each arm has a pulse on node zero and a
no-pulse twin with identical exogenous forcing and noise. The edge-phase RMS
compares each pulsed trajectory to its own twin, modulo global rotation.
The reported mean excludes the initial pulse sample. Negative adaptive-minus-
frozen values mean smaller simulated phase disturbance, not a fitted advantage.
The same explicit test drive and Gaussian increment arrays are used for every
arm and twin, with their digests reported. Training and test use separate RNG
streams. The zero-learning and zero-pulse controls test equivalence and null
response, respectively.

Adaptive minus frozen includes autonomous coupling drift and shock-dependent
updates. Yoked minus frozen compares time-varying unshocked coupling with
fixed coupling; adaptive minus yoked measures the effect of allowing the
shocked trajectory to alter its own coupling in this model. These are
differences of scalar RMS summaries, not an additive decomposition of phase
trajectories or proof of a general feedback advantage. The yoke is a
counterfactual control using an available simulated unshocked twin, not
necessarily an experimentally accessible biological control.

The energy-like readout `-sum_edges J_ij cos(d_ij)` is a diagnostic only:
drive, noise, damping implicit in adaptation, and changing couplings prevent
interpreting it as conserved energy or measured thermodynamic work. Identical
forcing is an experimental convenience, not a guarantee of equal energy use.
The adaptive arm has additional dynamic state and a learning-rate parameter;
no resource or parameter-budget superiority is established. No parameters
are selected on the test pulse, but this is a generative comparison, not a
held-out predictive fit or evidence for a biological mechanism. Common drive,
observation mixing and alternative fixed networks can mimic apparent coherence.
The yoke controls autonomous drift only within the specified equations and
paired forcing; it does not identify a biological mechanism. Test alternative
models and pre-register independent perturbations before making
claims about EEG, cognition, or intelligence.

MIND-EEG is a separate frozen EEG feature model, not a coupling mechanism.
No checkpoint is used here. Its reported pretraining includes ds005620,
so that dataset cannot establish independent MIND generalization.
See [MIND-EEG](https://arxiv.org/abs/2612.24072) and the
[Coherence Lattice conjecture](https://github.com/project-89/coherence-lattice/blob/main/INTELLIGENCE_CONJECTURE.md).

The upstream [joint ascent theorem](https://github.com/project-89/Foundation/blob/ed27b49b32482ef6e32e59a56f8c2878c891894c/Foundation/Rung0_Substrate/JointCoherenceAscent.lean)
is for a specified deterministic phase and mobility-weighted bond flow under
stated assumptions, including positive couplings. This discrete, clipped,
driven and noisy ring is not an implementation of that theorem: its coupling
update differs and can reach zero. Neither the theorem nor the energy-like
proxy certifies ascent, thermodynamic dissipation, or neural intelligence here.
The upstream [research methodology](https://github.com/project-89/coherence-lattice/blob/1e673812bb50a6284df8d13dd5aeaa1b5f62dba7/RESEARCH_METHODOLOGY.md)
motivates the frozen, yoked and adaptive controls, not a biological conclusion.

## Matched causal-cut control

Run `python -m tools.oscillator_adaptation_rival.causal_cut` for a bounded
synthetic experiment. The source is node zero. The cut permanently zeros both
edges at the boundary of its radius; the original degree denominator is kept
in both topologies. Each mode compares a touched and untouched twin with the
same drive and noise. The yoked mode uses the unshocked adaptive coupling
before each update. Results are nodewise phase-chord magnitudes, including
the immediate kick and each post-update sample.

The cut tests propagation within these equations, not causal connectivity in
EEG. In this synchronous local ring, outside-cut response should vanish and
an intact distance-two response cannot precede two updates. Zero kick,
zero coupling and zero learning are separate controls. Frozen nonlinear
coupling can propagate a pulse too: propagation is not evidence of plasticity.
The toy does not reproduce the upstream Lean theorem or establish a general
feedback advantage. No pretrained model, participant data or network is used.

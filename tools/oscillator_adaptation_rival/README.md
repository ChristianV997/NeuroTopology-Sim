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

The training prefix evolves one plastic network. At the test boundary both
arms start with its exact phase and coupling. One freezes those couplings;
the other continues updating them. Each arm has a pulse on node zero and a
no-pulse twin with identical exogenous forcing and noise. The edge-phase RMS
compares each pulsed trajectory to its own twin, modulo global rotation.
The reported mean excludes the initial pulse sample. Negative adaptive-minus-
frozen values mean smaller simulated phase disturbance, not a fitted advantage.
The zero-learning and zero-pulse controls test equivalence and null response.

The energy-like readout `-sum_edges J_ij cos(d_ij)` is a diagnostic only:
drive, noise, damping implicit in adaptation, and changing couplings prevent
interpreting it as conserved energy or measured thermodynamic work. Identical
forcing is an experimental convenience, not a guarantee of equal energy use.
The adaptive arm has additional dynamic state and a learning-rate parameter;
no resource or parameter-budget superiority is established. No parameters
are selected on the test pulse, but this is a generative comparison, not a
held-out predictive fit or evidence for a biological mechanism. Common drive,
observation mixing and alternative fixed networks can mimic apparent coherence.
Test those rivals and pre-register independent perturbations before making
claims about EEG, cognition, or intelligence.

MIND-EEG is a separate frozen EEG feature model, not a coupling mechanism.
The existing `tools/neurotech_benchmark/mind_features.py` already covers its
offline probe; no checkpoint is used here. Its reported pretraining includes
ds005620, so that dataset cannot establish independent MIND generalization.
See [MIND-EEG](https://arxiv.org/abs/2612.24072) and the
[Coherence Lattice conjecture](https://github.com/project-89/coherence-lattice/blob/main/INTELLIGENCE_CONJECTURE.md).

# Synthetic two-pulse order interaction

Run from the repository root:

    python -m tools.oscillator_adaptation_rival.two_pulse
    python -m tools.oscillator_adaptation_rival.two_pulse --simultaneous
    python -m pytest -q tests/test_oscillator_two_pulse.py

This is a separate bounded toy experiment, not an EEG or biological model.
The #506 training prefix supplies the initial phases and coupling. Test
forcing (including the explicit Gaussian increments) is identical across
all schedules and modes. A kicks node 0 and B kicks adjacent node 1.
The first slot is at test step 0; the second is at step `gap`, before that
step's update. The simultaneous control sets `gap=0`.

For each order, run its timing-matched single pulses as well as the common
no-pulse twin. AB uses A0 and 0B; BA uses B0 and 0A. At each post-step
sample let v be the vector of oriented edge phase differences. Report the
RMS of I_AB = v_AB - v_A0 - v_0B + v_00 and the analogous I_BA, plus
RMS(I_AB - I_BA) and RMS(v_AB - v_BA). The last raw contrast includes
single-pulse timing effects, even for linear dynamics. The means start at
the first post-step sample after the second pulse. These are norms of
vector contrasts, not contrasts of norms.

`adaptive_yoked_vector_difference_rms` reports per-step RMS of
`I_adaptive - I_yoked` for AB, BA and the order vector `I_AB - I_BA`.
Both modes use the same oriented edge lifts. The
`post_second_adaptive_yoked_vector_difference_rms` summary pools squared
differences over edges and post-second samples before taking the square root;
it is not a difference of RMS values or the mean of per-step RMS values.
These nonnegative magnitudes do not give the direction of an effect.

Adaptive updates each schedule's coupling from its own phases. Yoked
replays the adaptive 00 coupling at each pre-step time for every schedule;
frozen holds the trained coupling fixed. The linear control instead uses
fixed coupling and linear diffusive phase differences. All test phases
are continuous lifts and the edge readout is unwrapped, so the linear
control obeys superposition up to roundoff. The lift is invariant to a
common phase shift, not arbitrary independent winding changes; it is not
a circular phase distance. Training uses the original wrapped phase model.

Simultaneous kicks commute, but nonlinear interaction can still be nonzero.
Fixed nonlinear sine coupling can also produce order interaction: neither
an interaction nor an order effect establishes plasticity. The yoke is a
simulated counterfactual, and these contrasts do not establish a general
feedback advantage, biological mechanism, or thermodynamic claim. Results
depend on the chosen seed, timing, pulse amplitudes and model. Small bounds
on nodes and steps keep this a synthetic demonstration, not a population
estimate or a step-size accuracy certificate.

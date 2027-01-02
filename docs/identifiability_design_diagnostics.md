# Synthetic identifiability and design diagnostics

`tools.nuisance_projected_design` projects a history contrast off the span of
intercept and reward contrast under an iid linear Gaussian model with known
variance. Its squared residual divided by variance is local efficient
information; the profiled KL for a target coefficient beta is beta² I/2.
The four-cell allocation search is bounded and assumes equal cost.

`tools.switch_gain_probe` contrasts immediate and relaxing gains. An unrestricted
dynamic gain reproduces the relaxation exactly, so a switch is not by itself
evidence for a unique mechanism. `tools.rotating_ou_response_probe` gives two
stationary OU models with equal scalar passive covariance and opposite responses
to an input entering the second coordinate. The input and observation maps must
be calibrated for this distinction to be meaningful.

These are synthetic diagnostic models, not fitted human or neural results.
Run the three matching `tests.test_*` modules with unittest. HOLD / CONDITIONAL;
scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

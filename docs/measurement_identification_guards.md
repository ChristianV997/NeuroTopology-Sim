# Measurement identification guards

The synthetic helpers demonstrate distinct failure modes, not an empirical
correction pipeline. A binary observed rate is r = s p + f (1-p); recovering
p requires known sensitivity s and false-positive rate f with s != f. A change
in calibration can reverse the observed sign. The selection bounds retain the
assigned denominator and omit sampling uncertainty; conditioning on a collider
can create an association even when the unadjusted difference is zero.

The mixing fixture shows that invertible changes of source coordinates can
preserve sensors. The covariance example requires stable mixing and distinct
variance ratios; sensor drift can mimic a latent shift. The reconstruction toy
separates signal MSE from frozen decision preservation. None identifies a neural
source or validates an intervention in real data.

Run the five matching unittest modules from the repository root. No external
data or dependencies are required. HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

# Frozen SPD decision-preservation probe

This adapter extends the matched SPD feature maps with a train-only frozen
nearest-centroid decoder. Supply paired, strictly positive-definite measured
and reconstructed covariance stacks, in the same channel order, reference and
units. Fit on separate participants, then call `audit` on aligned held-out
rows with matching unique ordered row IDs for both stacks. These IDs must come
from independent upstream lineage; matching declarations alone cannot prove
alignment. It reports covariance MSE, prediction flips, and introduced/corrected
errors separately, first within participant and then with equal participant
weight. Covariance MSE is in squared covariance units, not signal MSE.

`decoder.distances()` returns squared feature-centroid distances **relative to
class 0**, divided by the training mean squared feature deviation, matching the
parent benchmark. Scores can be negative; class 0 is zero. The common squared
test norm is cancelled algebraically before evaluation, so distant test points
do not lose class contrasts by squaring large offsets. Unrepresentable scores
are rejected rather than silently clipped.
The origin, numerical span and scale are fitted on training rows only and
frozen. A common positive rescaling of training and evaluation covariances
therefore leaves these distances unchanged up to floating-point error (within
the supported numerical range). The separately reported covariance MSE remains
unit-dependent. If all training features coincide, distances are tied at zero;
prediction uses the first sorted class, not evidence of a learned distinction.
Nonfinite features, scales or distances are rejected.

The caller must establish row alignment, upstream training isolation and
reconstruction provenance; IDs are declarations, not authenticated evidence.
Regularization and feature maps affect results. This is a descriptive probe,
not a claim that a particular reconstruction or clinical model is validated.
No data or weights are fetched. The SPD map implementation is supplied by the
parent draft; the waveform audit is a separate task and cannot substitute.

The decoder estimand is `train_scaled_class0_relative_distance_v3`. Earlier
absolute distances are not numerically comparable; subtracting the class-0
distance preserves argmin and softmax. The training normalization changes
softmax temperature relative to unscaled scores. Common unit scaling
does not imply invariance to channel-specific transforms.

HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

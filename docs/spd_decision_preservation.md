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

The caller must establish row alignment, upstream training isolation and
reconstruction provenance; IDs are declarations, not authenticated evidence.
Regularization and feature maps affect results. This is a descriptive probe,
not a claim that a particular reconstruction or clinical model is validated.
No data or weights are fetched. The SPD map implementation is supplied by the
parent draft; the waveform audit is a separate task and cannot substitute.

HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

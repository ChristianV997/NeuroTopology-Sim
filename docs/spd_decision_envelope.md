# Optional SPD decision envelope

`tools.spd_decision_preservation.envelope.audit_bound` runs the existing
frozen decision audit and returns its report and a separate SHA-256 envelope.
It binds the ordered row/channel IDs, participant IDs, labels, declared
reference/units and reconstruction ID, canonical validated float64 covariance
arrays, frozen decoder state and the exact canonical JSON report. The binding
includes the fitted log-scale exponent and decoder halving mode in the decoder
state (v2); v1 envelopes must be regenerated, not silently promoted. Array hashes
use C-order little-endian float64 bytes with shape and dtype included. The
binding is to the validated, symmetrized representation, not the original files.

`verify_bound` recomputes the audit and compares the envelope. This detects
changes relative to a retained envelope. A caller can replace both inputs and
envelope, so external retention or an independently trusted digest is needed
for tamper evidence across trust boundaries. Identity declarations, upstream
training isolation, reconstruction provenance and execution are not verified.
This adapter does not change the score or establish scientific validity.

HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

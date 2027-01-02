# Rational inverse enclosure

`tools.rational_inverse_enclosure.enclose_inverse(A, K, order)` accepts square
matrices up to 8 by 8, rational intervals for A, and exact rational entries for
K. It bounds R = I - AK in the induced infinity norm. If the bound r is at least
one, the function raises rather than returning a certificate. Otherwise the
inverse is K times the Neumann series in R. The order-n tail has norm at most
`||K||_inf r^(n+1)/(1-r)`; this bound is added to each interval entry of the
partial sum. Interval dependencies can make the enclosure conservative.

The certificate is conditional on exact input intervals containing the intended
matrix. It does not certify a floating-point preprocessing step, statistical
identification, or any neural interpretation. Use `Fraction`, integer, or bounded
integer/fraction strings; floats are rejected. Series order is limited to 12.
Run `python -m unittest tests.test_rational_inverse_enclosure` from the repo root.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY remains the project-wide numerical posture.

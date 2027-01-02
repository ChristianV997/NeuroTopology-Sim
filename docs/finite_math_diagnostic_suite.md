# Finite mathematical diagnostic fixtures

These independent, synthetic helpers exercise finite percolation connectivity,
Lorentzian spectral smoothing and inverse participation, coordinate pinching,
2x2 noncommutation, periodic local-average variation, and diagonal PSD cutoffs.
Run the corresponding `tests.test_*_fixture` modules plus `tests.test_finite_maximal_tv`.
No network, recordings, or optional packages are required.

The percolation calculation assumes independent edges and is limited to 18 edges.
The spectral quantities depend on smoothing and finite volume; they do not establish
infinite-volume spectral type. Pinching averages are not operator-norm paving.
The matrix field helper bounds trial-division work to moduli at most 10 million.
The cutoff test examines supplied eigenvalues, not a many-body Hamiltonian proof.
The periodic variation ratio is undefined for constant input. None of these
fixtures establishes an empirical neural mechanism or a source theorem.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.

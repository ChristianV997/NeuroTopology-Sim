# Mathematical integration: semantic boundaries

This is an opt-in, offline diagnostic layer. It does not implement Langlands
reciprocity or assert an isomorphism between neural data and arithmetic objects.
The existing research-claim gate still handles claim-language review; its
admissibility is not scientific validation. `HOLD / CONDITIONAL`,
`scientific_pass=false`, the asaṅkhata firewall and `DIAGNOSTIC_FLOAT_ONLY`
remain in force.

`estimator_cards(support_id=..., charge_unit=..., epsilon=..., q0=...)`
describes the existing legacy ratio, floored ratio and Level T per-row excess
separately. The ratio parameters are bound in the IDs as binary64 hex. The
parameters must remain positive and finite after binary64 conversion; values
that underflow to zero or overflow are rejected. The
legacy formula uses `abs(mean(Qz))`, not `mean(abs(Qz))`; the latter would
change the estimand. Level T may round inputs and output. A support ID is a
caller declaration, not proof of equal windows or masks. `compare_cards`
rejects mismatched declarations, including abstention conditions, and requires
review for different implementations;
even a declared match is not a verified parity result. The cards do not migrate
existing producers or change historical values. `diagnostic_cards` keeps PCIst
and sheaf scalar readout distinct.

`audit_pcist` checks finite unmasked input, ordered uniform clock, windows and
parameters before calling the existing backend. It abstains on zero because
the backend uses zero for both legitimate and failed/degenerate cases. Positive
outputs are diagnostic only. This adapter cannot establish a genuine stimulus,
backend correctness, or the scientific validity of PCIst; it does not change
the legacy API. A fully disambiguated backend is still needed.

`audit_edge_reorientation` checks signed-permutation covariance of both
incidence maps and the chain condition. The Euler rank identity alone cannot
detect an incorrectly oriented edge. Vertex and face orientations are held
fixed; this is not a test of arbitrary sheaf morphisms or physical energy.

`review_obligations` separates syntax, semantics and empirical obligations.
References are declarations, not verified proofs or data; even three declared
obligations produce `REVIEW_REQUIRED`, never a scientific pass.

Run from the checkout root with existing NumPy and pytest:

```text
python -B -m pytest -q tests/test_semantic_estimand_audit.py
```

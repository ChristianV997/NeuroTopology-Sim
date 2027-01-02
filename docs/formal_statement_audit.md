# Formal statement receipt boundary

`tools.formal_statement_audit.audit_statement` checks a declared receipt against
the exact supplied source bytes, statement excerpt and theorem identifier. The
caller supplies an explicit axiom allowlist (empty by default). The receipt
must identify the checker, proof status, axioms and semantic review status.
An omitted semantic reference remains unverified, including when equivalence
is declared.
An incomplete proof, `sorryAx`, an unapproved axiom or declared semantic
mismatch is rejected. Missing, malformed or unbound material abstains.

This is **not** a Lean parser, compiler, axiom collector or proof verifier.
Substring membership does not establish that an excerpt is the theorem's
elaborated type, nor that the listed axioms are complete. A checker name and
semantic reference are not authenticated. In particular, a `sorry` elsewhere
in a source file is not evidence that this theorem depends on `sorryAx`.
Use an independently reproduced pinned checker run, its dependency/axiom output,
and a separately reviewed mapping to the intended mathematical statement.

Even a well-formed, declared-equivalent receipt returns `REVIEW_REQUIRED` with
`scientific_pass=false`. No external code is executed and no empirical claim
is established. HOLD / CONDITIONAL and the asaṅkhata firewall remain intact.

# Draft release-evidence inventory

This offline contract links a declared source version and digest to a #563
scope draft, descriptive claim links and unresolved blockers. The stacked
scope contract is required. It does not fetch sources, inspect source content,
verify a reviewer's identity, decide whether a statement is true, or authorize
release. A clean inventory is structural consistency only. Keep blockers,
including empty/unknown evidence and outstanding independent review, in the
human release process. An empty blocker tuple is not a release decision.

Source digests must be supplied from the exact reviewed artifact. Scope digests
bind the complete validated draft via the versioned canonical JSON convention.
Claim IDs and canonical claim digests must have been explicitly reviewed
against the source and locators by a human. Changed wording or locators
invalidate the binding. At least one unresolved review blocker is required. The allowlist restricts claim categories; it cannot detect a false
sentence disguised as a descriptive claim. Review the text and exact source
location before any use. No clinical efficacy, diagnosis, safety approval,
deployment or attainment claims are supported.

Bowen et al. 2014 https://doi.org/10.1001/jamapsychiatry.2013.4546 compared
aftercare packages after initial substance-use treatment. Self-report and
limited biological verification do not identify moment-level mechanisms.
Garland et al. 2022 https://doi.org/10.1001/jamainternmed.2022.0033 compared
MORE and supportive psychotherapy in chronic pain with opioid misuse on
long-term opioid therapy. The misuse index combines report, interview and
urine screening; attrition limits follow-up interpretation. Neither package
comparison establishes a universal mechanism or safety.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. No new scoring or clinical decision support.

## Byte and review binding

Pass a mapping of source ID to the exact reviewed artifact bytes via
`inspect_inventory(inventory, source_bytes=...)`. The SHA-256 is computed
locally over those bytes. A review digest binds the exact claim, source ID,
citation, version, locator, content digest and validated scope digest. Changing
any of these invalidates the previous binding, even if the new scope digest
is correctly recomputed. Use `review_digest` only after independent review.
A caller can construct a digest without reviewing anything. This is a consistency
check, not authentication, proof of reading, or release authorization.
## Currentness gate

Historical consistency does not establish current source status. For a
current-release review call `inspect_current_inventory` with a separately
obtained current-source snapshot. Each inventoried source must be active and
match the snapshot's version and exact-byte digest. Missing, disputed,
superseded or mismatched entries fail this gate. The caller must independently
establish snapshot authority and freshness. A clean result grants no approval.

A paired decision audit such as #586 describes task outcomes under declared
decoder and data identities. It supplies neither clinical evidence nor an
authenticated source snapshot. Record it as a distinct artifact with its own
scope and provenance; do not interpret its task error as clinical efficacy.
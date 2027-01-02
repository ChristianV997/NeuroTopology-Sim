# Reference anatomy handoff

`buildReferenceAnatomyHandoff` in `static/anatomy_provenance_handoff.mjs`
accepts committed GLB and manifest bytes plus the existing
`NTSAnatomyProvenance` and `NTSAnatomyHierarchyLOD` validators. Supply
Web Crypto `subtle` where the host does not expose it. It snapshots the bytes,
checks SHA-256 against the validator's pins, and checks the manifest/mesh
alignment. It returns a serializable `REFERENCE_ONLY` handoff or
`UNAVAILABLE`. The host may display reference anatomy only.

The handoff retains source counts, source-specific atlas credits and terms,
the HCP acknowledgment where applicable, and the attribution file path.
See `anatomy/ATTRIBUTION.md` for the full credits, source terms and
modifications. The GLB is a modified teaching asset. Its scene uses glTF
metres, Y-up, with orientation unspecified for registration. Observed axis
signs do not establish RAS/LPS or MNI coordinates.

The existing registration bridge's readiness check remains authoritative.
External orientation certification, a computed transform to the exact target,
quantitative validation with uncertainty, a digest-pinned contract and
independent anatomical verification are missing. The handoff never enables
an overlay. A matching digest does not verify a transform or individual anatomy.

Run `node --test apps/awareness_studio/tests/test_anatomy_provenance_handoff.mjs`
from the repository root. `NTS_ANATOMY_TEST_ROOT` may point at a clean
checkout containing the committed reference assets and validators.
HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.

# Paired comparison report

`tools.research_comparison_report` compares participant-level scalar summaries
on an explicitly declared roster. Differences are candidate minus baseline.
Missing values are omitted from mappings and reported as missing. Incomplete
coverage abstains; the observed-pair mean is descriptive and may be selected.

`report_matched(result, candidate=..., expected_participants=..., metric=...)`
accepts a `MatchedResult` or its `asdict` form and compares the selected model
with `spectral`. Select `accuracy` (default) or `balanced_accuracy`.
Undefined balanced scores remain missing. Supply the expected participant roster
independently of the result. The caller must verify the matched benchmark's
manifest and data identity before interpreting the comparison.

`compare_spd_audit` accepts outputs of the SPD decision-preservation audit,
checking declared decoder identity, metric kind and units. Callers must establish
identical decoder fitted state, evaluation rows, provenance and metric meaning
independently. Matching strings alone cannot establish these conditions.

All paired entry points accept `baseline_binding` and `candidate_binding`.
For `report_matched`, supply `data_sha256` and `manifest_sha256` from the
matched result. Both declarations must match the result's own fields. The data
digest covers ordered input values, participant IDs, labels and optional nuisance
values; it is not an independent external row-ID attestation. The manifest
binds declared configurations and folds, not fitted model weights. Models are
separately fitted by fold and need not share weights.

For `compare_spd_audit` and `compare_participants`, supply
`evaluation_rows_sha256` and `decoder_sha256`. Bind ordered row identities,
labels and participant IDs and the actual frozen decoder state upstream.
The SPD audit output does not itself expose a fitted-state digest. Matching
decoder names or caller-supplied hashes cannot establish identical fitted state.
Missing, malformed or unequal declarations abstain without paired differences.
These are declarations: the reporter does not hash inputs or verify provenance.

No p-values or scientific promotion are produced. Shared training folds,
missingness and dependent participants require a separately justified design.
All outputs retain HOLD / CONDITIONAL and DIAGNOSTIC_FLOAT_ONLY.

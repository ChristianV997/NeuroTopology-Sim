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
Each must declare lowercase SHA-256 strings under `evaluation_rows_sha256`
and `decoder_sha256`. The first should identify the ordered evaluation roster,
labels and row identities, the second the fitted decoder or shared scoring
contract as appropriate. Use the same canonicalization on both sides. Missing,
malformed or unequal declarations abstain without emitting paired differences.
For matched models, a common scoring-contract digest does not assert that the
models have identical fitted weights. These are caller declarations: the
reporter does not hash the inputs, verify provenance, or establish that the
declared bytes were used. Bind and verify those upstream before interpretation.

No p-values or scientific promotion are produced. Shared training folds,
missingness and dependent participants require a separately justified design.
All outputs retain HOLD / CONDITIONAL and DIAGNOSTIC_FLOAT_ONLY.

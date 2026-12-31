# Paired comparison report

`tools.research_comparison_report` compares participant-level scalar summaries
on an explicitly declared roster. Differences are candidate minus baseline.
Missing values are omitted from mappings and reported as missing. Incomplete
coverage abstains; the observed-pair mean is descriptive and may be selected.

`compare_spd_audit` accepts outputs of the SPD decision-preservation audit,
checking declared decoder identity, metric kind and units. Callers must establish
identical decoder fitted state, evaluation rows, provenance and metric meaning
independently. Matching strings alone cannot establish these conditions.

No p-values or scientific promotion are produced. Shared training folds,
missingness and dependent participants require a separately justified design.
All outputs retain HOLD / CONDITIONAL and DIAGNOSTIC_FLOAT_ONLY.

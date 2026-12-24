# NeuralBench split and checkpoint audit

This offline helper checks **supplied** release-bundle metadata, not signals or
benchmark performance. It neither downloads nor executes models. It does not
add a checkpoint registry. The format is based on the pinned
[release exporter](https://github.com/facebookresearch/neuroai/blob/40e71f7e363a052a0f211fb0a13574b26daf96bf/neuralbench-repo/neuralbench/scripts/release_bundle.py)
and [release documentation](https://facebookresearch.github.io/neuroai/stable/neuralbench/run_benchmark.html).
The exporter hashes decompressed `triggers.csv.gz` text, not gzip container
bytes. Its recording tables may contain the same recording in multiple splits;
that alone is not a trigger-level leak. Conversely, recording separation does
not imply subject or stimulus separation.

Call `audit_split_item` with the original `item.json` bytes, the selected
group's files keyed by basename, the exact device/task/dataset, group index,
held-out unit, and an **independently pinned** item SHA-256. It checks file
hashes, row/count consistency, and test versus train/validation overlap at the
requested unit. A mismatched or incomplete artifact raises rather than passing.
The caller must verify that the item and group are the intended upstream
release; a hash supplied alongside an untrusted file is not independent
provenance. A `disjoint` result applies only to that unit and group.

`audit_checkpoint` optionally accepts a separately pinned NTS JSON evidence
declaration with `checkpoint_sha256`, `identity` (device/task/dataset list),
`item_sha256`, `group_folder`, `subject_namespace` (`item_recordings_subject`),
`source_url`, `subject_ids`, boolean `complete`, `license`,
`license_source_url`, `dataset_license`, and `dataset_license_source_url`.
Supply the accepted checkpoint and dataset licenses and explicit use
(`academic_noncommercial` or `commercial`). Subject IDs must share the
item's namespace. Manual-review eligibility here is for participant-disjoint
evaluation: subject overlap blocks it even if the chosen split unit is finer.
Missing, incomplete, unrecognized or incompatible terms and
unknown exposure block manual-review eligibility. A complete declaration with
nonempty subject IDs is required for a declared-disjoint result. The helper
does not fetch or authenticate source URLs, establish the truth/completeness
of the declaration, or check subject aliases and cross-dataset identities.
Review checkpoint identity, actual terms and data rights independently.
Even `eligible_for_manual_review` is **not** legal authorization, official
NeuralBench certification, a clean pretraining holdout, or scientific clearance.
No real data or weights are included in the tests.

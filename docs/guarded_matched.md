# Guarded matched evaluation

`tools.neurotech_benchmark.guarded_matched.compare_guarded` checks ordered window
identities, participant partitions, recording ownership and declared half-open
intervals before invoking the existing matched evaluator. The guard is for
new-person evaluation only. Within-person temporal splits are a different
estimand. The receipt checks declarations, not authenticity or holdout
authorization. The unguarded evaluator remains available for callers without
this metadata; its output must not be described as guarded.

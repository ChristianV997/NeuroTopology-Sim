# Finite cut-metric diagnostic

`tools.cut_metric_diagnostic.cut_distortion` compares a supplied nonnegative
combination of cuts to shortest-path distances of a finite connected weighted
graph. It checks every pair, not just edges. It reports the smallest and largest
distance ratios and their quotient, or `COLLAPSED_PAIR` with no finite distortion.
Use rational weights for exact intended values. This is a small-graph diagnostic
with cubic shortest-path cost, not an optimizer or a proof of a uniform bound.

Source motivation: [bounded-treewidth L1 embeddings](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/L1-Embeddings-of-Graphs-of-Bounded-Treewidth-September-23-2026/build/01-introduction.tex).
That result assumes a bounded bag size and asserts existence of a size-independent
constant. This implementation only evaluates a supplied finite embedding.

For a proposed state graph, freeze graph, edge lengths and cuts on training data;
compare held-out predictive loss against raw distance and a non-geometric baseline.
No biological or causal interpretation follows from metric fit. Governance:
HOLD / CONDITIONAL, scientific_pass=false, asankhata_firewall_intact=true,
DIAGNOSTIC_FLOAT_ONLY.

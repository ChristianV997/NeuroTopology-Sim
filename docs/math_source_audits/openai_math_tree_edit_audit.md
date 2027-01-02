# 196 · Tree constructions for binary edit distortion

[Pinned theorem](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Tree-Constructions-for-the-l1-Distortion-of-Binary-Edit-Distance-September-27-2026/build/sections/introduction.tex). Selective source and formal-target audit.

There exist absolute c>0,d₀ such that every integer d≥d₀ admits a finite W of at least two binary words of one common length 1≤n≤d with c₁(W,ED)≥exp(c√(log d log log d)). The distance is unit-cost Levenshtein; c₁ is infimal ℓ1 distortion over injective maps.

Shared alignment lemmas feed finite-tree and torus constructions. Cheap shifts constrain Fourier weights while root displacement stays expensive. Depth k gives log distortion Ω(k log k) against log length O(k² log k); cap inversion is needed for all large d. [Lean target](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/TreeEdit.lean) and [scope](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/docs/099.md) cover selected lower bounds, not the companion upper theorem. No kernel or comparator run performed.

For frozen NTS symbolic trace encoding, compute D(F)=(max ||F(s)−F(t)||₁/ED(B(s),B(t)))(max ED(B(s),B(t))/||F(s)−F(t)||₁) over distinct encoded traces. Reject collisions, distinguish observed pairs from universal claims, and check whether a source witness embeds isometrically. No neural mechanism follows. HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
The comparator targets `OAI.TreeEdit.binary_torus`; the separate finite solution proves `binary_finite`. The source-only scan of 30 project modules found no literal `sorry`, `admit` or `axiom` in the solution closure. The companion upper bound and stronger binary conversion are not covered by these selected targets.

# 193 · Doubling Hilbert subset without finite-dimensional bi-Lipschitz embedding

[Pinned manuscript](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/A-doubling-Hilbert-subset-with-no-finite-dimensional-bi-Lipschitz-embedding-September-25-2026/build/main.tex). Selective proof trace, not independent certification.

The source constructs a fixed S⊂ℓ₂ with doubling constant ≤76800, such that no f:S→R^k has finite bi-Lipschitz distortion for any finite k. The metric is the original Hilbert distance, not its snowflake. A separate corollary transfers compact obstructions to arbitrary infinite-dimensional real Banach spaces using Dvoretzky and finite witnesses.

The construction uses rapidly separated scales r_j=1000^−j and colored horizontal/vertical sheets. Coarse coordinates coincide in small balls, one intermediate level has bounded labels, and the fine tail is geometrically small. Assuming an embedding, extremal derivative estimates on sheets lead to arbitrarily large separated families in a bounded Euclidean ball, contradicting finite-dimensional packing. The full derivative and crossing argument is not independently certified. No formal target verified in this pass.

For a finite NTS embedding f, report D(f)=max_{i<j} ||f(x_i)-f(x_j)||/d_ij divided by min_{i<j} of the same ratio, treating collisions as unbounded. Compare held-out pairs, task loss, and declared distance scales. This finite diagnostic cannot establish the infinite-space obstruction or a universal finite-dimensional embedding. Snowflaking changes the metric and is not a solution to the original problem. HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

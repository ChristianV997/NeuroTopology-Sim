# 192 · Euclidean Steinitz–Bergström bound

[Pinned introduction](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/The-Euclidean-Steinitz-Bergstrom-theorem-September-24-2026/build/introduction.tex). Selective source trace, not proof certification.

The source states an absolute C such that for any finite ordered sequence of Euclidean unit-ball vectors in R^d, a single choice of signs bounds every signed prefix norm by C√d. For zero-sum indexed families, a permutation likewise bounds every unsigned prefix by C√d. Choices can depend on the full sequence; this is not an online or efficient algorithm.

The proof uses convex-body Dirichlet-energy and adaptive-shift signing constructions, with Brownian and matrix inputs. The ordering conclusion follows by choosing a minimizing order with bound b, splitting positive and negative indices and reversing the negative block. The new bound is (b+C√d)/2, hence b≤C√d. The analytic signing theorem has not been independently certified; no formal target verified.

For a finite set of synthetic NTS residual vectors, compare max_k ||Σ_{i≤k} ε_i v_i|| across a declared offline balancing scheme and a frozen online baseline. Normalization and availability of future vectors must be explicit. This does not imply online control, improved task performance or neural balancing. HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

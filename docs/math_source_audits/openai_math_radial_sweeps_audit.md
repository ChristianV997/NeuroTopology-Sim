# 200 · Finite triangular approximation of radial sweeps

[Pinned manuscript](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Finite-triangular-approximation-of-radial-sweeps-September-27-2026/main.pdf) · [TeX introduction](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Finite-triangular-approximation-of-radial-sweeps-September-27-2026/build/introduction.tex).

## Statement

Let P be a Euclidean plane through zero in R³, e a unit normal, a,b independent in P, κ=|det_P(a,b)|, p₀∈P, J=[α,β] nondegenerate, R:J→[0,∞) continuous, w:J→P continuously differentiable, L>0. Assume w′(t)=λ(t)(a+tb) for continuous λ on J. For every finite partition and every choice of tags cᵢ∈Iᵢ, the compact sweep S={p₀+ρ(a+tb)+s(e+w(t)): t∈J, 0≤ρ≤R(t), |s|≤L} is covered by one cylinder per interval with axis e+w(cᵢ) and nondegenerate compact triangular perpendicular base. Uniformly over partitions and tags as mesh tends to zero, bases can be chosen with summed area tending to A=κ∫ⱼ R(t)²/[2√(1+||w(t)||²)]dt. The actual projected sweeps also have this limiting summed area, not necessarily the same finite areas.

## Proof dependencies and scope

[Freezing proof](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Finite-triangular-approximation-of-radial-sweeps-September-27-2026/build/freezing.tex): writing the frozen intercept p₀+ua+vb gives v−tu=s∫_{cᵢ}^t λ(ξ)(ξ−t)dξ, a uniform O(|Iᵢ|²) transverse error, while radial displacement is O(|Iᵢ|). A triangle with a negative radial collar covers even the apex. Projecting scales area by 1/√(1+||w(cᵢ)||²). The sum of collar errors vanishes since Σ|Iᵢ|²≤mesh·|J|. The unperturbed radial sector at s=0 supplies the lower bound for actual projected bases by its Jacobian κρ. Uniform continuity gives convergence, not a rate for arbitrary continuous R.

The [tetrahedron construction](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Finite-triangular-approximation-of-radial-sweeps-September-27-2026/build/tetrahedron.tex) uses two overlapping aligned sweeps and a separate coverage argument. A negative quadratic cost coefficient permits fixing small tilt first and then taking a sufficiently fine finite partition. The general radial theorem alone does not prove tetrahedral coverage. Supplementary beam and footprint constructions have distinct finite costs.

The pinned formalization catalogue did not identify a manuscript-specific entry in this audit. Related cylinder challenges do not by their names establish this precise tagged triangular statement. No Lean build or independent kernel certification was performed.

## Conditional NTS equation

For a separately justified Euclidean radial chart and perpendicular-area cost, test the finite cover and report C_δ=Σ area(Bᵢ), with target A above. Check w′∧(a+tb)=0 and continuity, full coverage including ρ=0, and the chosen cost convention. Without the chart or alignment, abstain: neither a neural manifold nor a biological mechanism is established. HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

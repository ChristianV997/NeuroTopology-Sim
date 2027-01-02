# 190 · Exact semidefinite lift of a nonspectrahedral hyperbolicity cone

[Pinned theorem](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/An-Exact-Semidefinite-Lift-of-a-Nonspectrahedral-Hyperbolicity-Cone-October-5-2026/build/sections/introduction.tex). Selective source audit, not full proof certification.

For the particular cone K in Sym(4)×Sym(4)×R³ defined by p(X,Z,y)=det((det X)Z−Φ_y(adj X)), the source asserts fixed real symmetric 100×100 matrices A₁…A₂₃ and B₁…B₃₀₇ such that x∈K iff ∃v∈R³⁰⁷: Σx_i A_i+Σv_j B_j≽0. The cone is closed, including singular X. The sizes are upper bounds, not minimality claims. The companion 189 supplies the non-spectrahedral comparison in original coordinates.

The [lift construction](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/An-Exact-Semidefinite-Lift-of-a-Nonspectrahedral-Hyperbolicity-Cone-October-5-2026/build/sections/lift.tex) uses angular slice pencils and a finite trigonometric moment functional; matching and singular-boundary arguments are essential. These global positivity steps and the companion have not been independently certified. No formal target verified.

For a declared NTS convex constraint, sup_v λ_min(Σx_i A_i+Σv_j B_j)>0 implies feasibility; at supremum zero, attainment matters. More safely require an explicit witness v and verify its residual. A finite SDP relaxation alone does not prove exactness or infeasibility. This special cone does not imply arbitrary NTS constraints admit such lifts. HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

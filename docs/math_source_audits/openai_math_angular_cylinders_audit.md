# Manuscript 197 — finite angular cylinder covers

OpenAI, *Finite angular cylinder covers below the half-area bound*, September 27, 2026. [Pinned PDF](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Finite-angular-cylinder-covers-below-the-half-area-bound-September-27-2026/main.pdf) · [inventory](openai_math_pinned_inventory.tsv). Commit `a2bbc6fd79ca59f967fa6599169d1e688ca75185`. The inventory identifies the paper; the PDF, not the inventory or another manuscript, supplies the mathematical claims below.

## Statement and quantifiers

Let $H=\sqrt2$ and $K=\{(x,y,Ht):0\le t\le1,\ |x|\le1-t,\ |y|\le t\}$. For a unit vector $u$, let $\pi_{u^\perp}$ be orthogonal projection; $A_{\min}(K)=\min_{\|u\|=1}|\pi_{u^\perp}K|=H$. For **every** $0<\varepsilon\le1/2000$, put $n=\lceil2/\varepsilon^2\rceil$. There exist $2n$ unit axes $u_i$ and compact triangular bases $B_i\subset u_i^\perp$ such that $K\subset\bigcup_i(B_i+\mathbb R u_i)$ and

$$\left|\frac{\sum_i|B_i|}{H}-\left(\frac12-\frac{13}{6000}\varepsilon^2\right)\right|\le2\varepsilon^4,\qquad \sum_i|B_i|<A_{\min}(K)/2.$$

The count is finite for each tilt, not uniformly bounded as tilt vanishes. Similarities extend this absolute bound to every regular tetrahedron. Corollary 1.2 separately gives, for **every** nondegenerate tetrahedron $T$, a finite triangular-base cover with $\sum_i |B_i|/|\pi_{u_i^\perp}T|<1/2$. This directionwise ratio, not the minimum-shadow inequality, is affine invariant; the regular-tetrahedron absolute result must not be transferred unchanged under arbitrary affine maps.

## Proof dependencies

PDF §§2–4 (pp. 4–10): Lemma 2.1 uses the four face-area vectors $(0,\pm H,-1),(\pm H,0,1)$ and the half-sum of absolute projections. The resulting shadow $\max(H|u_x|,|u_z|)+\max(H|u_y|,|u_z|)$ is at least $H$, attained on the $x$ axis. Partition $[-1,1]$ into $n$ equal intervals $[a,b]$, $\Delta=2/n\le\varepsilon^2$. Set $\alpha=(1+ab)/4$, $\beta=(a+b)/4$, $d(q)=q^2(1+q^2)/16$, $M=1/1000+\max_{[a,b]}d$, $T=1/2+\varepsilon^2 M$. The lower intercept triangle is $(0,y_0,Ht_0)$, $0\le t_0\le T$, $at_0\le y_0\le bt_0$, with axis $(1,\varepsilon\alpha,H\varepsilon\beta)$; the upper is $(x_0,0,H(1-s_0))$, $0\le s_0\le T$, $as_0\le x_0\le bs_0$, with axis $(-\varepsilon\alpha,1,H\varepsilon\beta)$. Project intercept triangles to their perpendicular planes: the cylinders are unchanged.

Proposition 3.1 uses exact endpoint matching $\alpha-q\beta=(1-q^2)/4$ at each endpoint. First crossing of the displaced boundary values selects a sector in each family, even without monotonicity. If both caps fail, the intercept heights exceed $1/2$; complementary first-order shifts cancel. The radial identity (3.5), $|x|+|y|\le1$, and $d(p)+d(q)-(p^2+q^2+2p^2q^2)/16=(p^2-q^2)^2/16\ge0$ contradict simultaneous failure via (3.7). Non-strict sector membership includes faces, edges and vertices. Corollary 3.2 records a sufficient budget $2\eta-(2+2\eta)\tau-\tau^2/4\ge0$ for $0<\tau<1$, $\eta\ge0$, $\Delta\le\tau^2$ and the stated secant construction.

Proposition 4.1 sums the exact projected areas: $S/H=\sum_{[a,b]}\Delta T^2[1+\varepsilon^2(\alpha^2+2\beta^2)]^{-1/2}$. Taylor bounds and mesh-to-integral errors are weighted by $\Delta$, not by the number of cells. The quadratic coefficient is $2\eta+\int_{-1}^1[d(q)-((1+q^2)^2/16+q^2/2)/8]dq=2\eta-1/240$. With $\eta=1/1000$ this is $-13/6000$; the remainder is at most $2\varepsilon^4$, giving strict saving. Section 5's fixed-positive-margin, uniform-error generalization and §6's vanishing-margin construction are separate statements; §6 uses the explicit budget, not uniform application of Theorem 5.1 as $\eta\to0$. Neither is needed for Theorem 1.1.

## Conditional NTS equation and non-transfer

Only if an independently justified NTS representation identifies a reachable set with this Euclidean $K$ (or a similarity), and its additive cost with perpendicular base area counting multiplicity, does the construction yield the conditional equation

$$\frac{C_{\rm NTS}(\varepsilon)}{A_{\min}(K)}=\sum_i\frac{|B_i|}{H}=\sum_{[a,b]}\frac{\Delta(1/2+\varepsilon^2 M)^2}{\sqrt{1+\varepsilon^2(\alpha^2+2\beta^2)}}=\frac12-\frac{13}{6000}\varepsilon^2+R,\quad |R|\le2\varepsilon^4.$$

This is the cost of the constructed cover, not the optimum or an observed neural quantity. The directionwise cost is a different sum with individual shadow denominators. No identification of neural states, dynamics, admissible cylinders, measure, causal interventions or empirical saving follows. If the geometry or cost differs, recompute rather than import the coefficient.

## Lean and verification limits

[Dedicated challenge](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/TriangularCovering.lean) names `OAI.TriangularCovering.main`; its [configuration](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/TriangularCovering.json) points to `OAI.Geometry.TriangularCovering.Main`. The [solution](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Geometry/TriangularCovering/Main.lean) states `A_min = H ∧ MainAsymptotic ∧ NormalizedCounterexample`. Its asymptotic proof uses existence of a positive threshold and constant 14, with strict upper threshold, not the PDF's explicit remainder constant 2 over the closed upper endpoint. The separate [aggregate challenge](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/CylinderCovering.lean) states `AngularExplicitStatement` within a larger conjunction; that statement explicitly uses 2 and the closed endpoint. Do not treat the dedicated theorem alone as certification of that stronger bound or of §5–6.

Inspected [CoordinateCover](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Geometry/TriangularCovering/CoordinateCover.lean) (crossing, radial exclusion), [Shadows](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Geometry/TriangularCovering/Shadows.lean) (projection minimum), and [Asymptotics](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Geometry/TriangularCovering/Asymptotics.lean) (uniform scalar sum) at the pin. This is source-level inspection and mathematical tracing, not a Lean build, comparator execution, kernel or axiom check, nor an exhaustive independent audit of transitive imports or all appendices.

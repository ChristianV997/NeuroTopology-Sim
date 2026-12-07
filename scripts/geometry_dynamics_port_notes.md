# Three-port separation: manuscript working note

Status: synthetic mathematical example, not an empirical neural or contemplative result. Companion to `geometry_dynamics_port_benchmark.mjs`; this is not the proposed ten-check NumPy suite.

## Four-node construction

Two blocks of two vertices are connected by two edges, each of conductance ε/2. Internal conductances are w₀. The normalized block contrast u=(1,1,-1,-1)/2 and internal mode v=(1,-1,1,-1)/2 satisfy Δu=εu and Δv=(2w₀+ε)v. For B=uᵀ and D_M=1, the geometric accessibility is ||BΔ^{+1/2}||=ε^{-1/2} for ε>0. At ε=0 the kernel changes dimension; this limit cannot be obtained by substituting zero into the positive-ε inverse.

Consider J=-μI-κΔ+Kuvᵀ, μ,κ>0. In the invariant (u,v) coordinates it is [[-a,K],[0,-d]], where a=μ+κε and d=μ+κ(2w₀+ε). The remaining two modes have negative eigenvalues, so J is Hurwitz. For independent noises with diffusion D, the stationary modal covariance is C₂₂=D/d, C₁₂=KC₂₂/(a+d), C₁₁=(D+KC₁₂)/a. Thus the nonnormal coupling contributes to the soft variance; C₁₁=D/a holds only for K=0.

The soft-mode gluing energy is εC₁₁/2 and its product with the squared geometric accessibility is exactly C₁₁/2. If μ>0 and K remains bounded, both C₁₁ and this product stay bounded as ε→0; the soft-mode energy tends to zero linearly. This is not by itself a statement about total energy across all modes or an equality with observed information.

The response to an initial v perturbation at time t is (K(e^{-at}-e^{-dt})/(d-a), e^{-dt}) in the (u,v) coordinates. For bounded K and fixed μ>0 this response and the calculated one-step conditional information remain finite as ε→0 in this model. The benchmark numerically integrates the transition-noise covariance with Simpson quadrature.

## Boundaries and counterexamples

A damping floor or Hurwitz eigenvalues alone do not bound nonnormal gain uniformly across a family: K(ε)=1/ε preserves the two eigenvalues while producing a divergent finite-time response. A sufficiently strong uniform semigroup or coefficient bound is needed. Conversely, under bounded J(ε), fixed-time response cannot diverge merely because μ(ε)→0: ||exp(Jt)||≤exp(t||J||). A static susceptibility or response integrated over increasingly long times can diverge in a critical limit, but that is a different observable. No claim of a universal information ceiling follows without a specified observation model and noise assumptions.

The previously proposed skew-coupled generator J=-μI-κΔ+A with Aᵀ=-A satisfies ||exp(Jt)||₂≤exp(-μt). It may support currents and component redistribution, but not growth of the full Euclidean state norm above its initial value.

## Three-port proposition and susceptibility: repaired formulation

Fix the matrix dimension. For a family of real matrices with ||J(ε)||₂≤M and spectral abscissa at most -μ<0 uniformly, and uniformly bounded diffusion, the finite-time propagator, inverse, and stationary covariance are uniformly bounded. One justification is compactness of the closure of the bounded family together with continuity of the Lyapunov solution on the uniformly Hurwitz set. Equivalently, a uniform semigroup estimate exists with any smaller exponential rate, e.g. ||exp(Jt)||≤C exp(-μt/2), where C can depend on M, μ, and dimension. A bound C exp(-μt) at the exact spectral rate is not automatic: J=[[-μ,1],[0,-μ]] has a t exp(-μt) term.

For a specified observation channel, a uniform information bound additionally needs bounded readout and nondegenerate observation noise (and the stated independence and regularity assumptions). The companion computes I(Z₁(t+τ); Z₂(t) | Z₁(t)) for the two-dimensional hidden model; it does not simulate a separate M observation channel. Boundedness does not imply convergence or saturation without further assumptions such as convergence of the coefficients.

For the benchmark's bounded-coupling critical family, take μ(ε)=ε, κ=1/2, w₀=1, K=6/(1+ε). Its exact soft and fast decay rates are a=3ε/2 and d=1+3ε/2. In the invariant block,

    exp(Jt) = [[exp(-at), K(exp(-at)-exp(-dt))/(d-a)], [0, exp(-dt)]],
    -J⁻¹    = [[1/a, K/(ad)], [0, 1/d]].

Thus the fixed-t propagator remains bounded, while the susceptibility norm grows at least as 1/a and the soft variance grows proportionally to 1/a for the specified nonzero noise and bounded limiting K,d. These are properties of this family, not necessary and sufficient conditions for every network. A condition of the form spectral abscissa ≤-μ(ε), with μ(ε)→0, is only a weakening lower bound: J=diag(-1,-2) satisfies it for all small ε while its susceptibility is constantly 1. Even when the decay rate approaches zero, an eigenvalue -ε+iω with nonzero fixed ω gives bounded zero-frequency susceptibility. For an invertible finite matrix, ||J⁻¹||₂≥1/min|λ(J)|; divergence follows if an eigenvalue itself approaches zero, not merely if its real part does. Variance divergence further depends on noise excitation and on the mode measured.

For this triangular family, the critical sweep ε=0.1,0.01,0.001 gives fixed-time propagator norms approximately 2.256, 2.584, 2.620 and susceptibility norms approximately 32.33, 395.84, 4045.33. The separate one-step hidden-coordinate information values remain finite in this example; that is not a general theorem for arbitrary readout/noise scalings.

## DC poles, resonant modes, and biorthogonal variance gates

For an invertible real J, the exact DC criterion is ||J⁻¹||₂=1/σ_min(J). An eigenvalue tending to zero is sufficient for DC divergence, but not necessary: J=[[-1,ε⁻¹],[0,-1]] has fixed eigenvalues and a divergent inverse because its entries and nonnormality grow without bound. Conversely the normal oscillator J=[[-ε,-ω₀],[ω₀,-ε]] has DC norm (ε²+ω₀²)⁻¹/²→1/ω₀, while the complex frequency-domain resolvent has norm 1/ε at either resonant frequency ±ω₀. Resonant divergence concerns this specified normal oscillator and norm, not an arbitrary measured input–output channel.

For a real simple eigenvalue λ=-a<0 with real left and right eigenvectors normalized ℓᵀr=1, projection of JC+CJᵀ+2D=0 gives the exact identity ℓᵀCℓ=(ℓᵀDℓ)/a. With a uniformly separated stable complement, uniformly bounded spectral projectors, diffusion, and readout, the observed covariance has leading critical contribution

    B C Bᵀ = ((ℓᵀDℓ)/a) (Br)(Br)ᵀ + O(1).

The O(1) assertion relies on those uniform hypotheses; it does not hold automatically near another degeneracy or for unbounded projectors. If the noise and readout projections approach strictly nonzero limits, this term diverges like 1/a. Mere strict positivity or nonzero overlap at each ε is not enough: for J=diag(-ε,-1), B=(1,0), D=diag(ε,0), the variance is exactly 1 even though ℓᵀDℓ=ε>0. Equally, D=diag(1,0) with B=(√ε,0) gives variance 1 despite Br≠0 for every ε>0. Whether the full observed variance diverges depends on the scaling of all contributions; zero projection onto one critical mode does not suppress unrelated divergent modes.

Complex critical eigenvalues require conjugate-transpose covariance projections and treatment of the conjugate pair; the real rank-one formula above is not directly applicable. Conditional one-step information remains bounded if the required conditional covariance, propagation and readout coefficients are uniformly bounded and the relevant conditional noise covariance is uniformly positive definite; no general result follows simply from the phrase “conditioning absorbs the mode.”

For the normal two-dimensional oscillator with J=[[-α,-ω],[ω,-α]], D=diag(d₁,d₂), the exact stationary entries are C₁₁=(d₁+d₂)/(2α)+(d₁-d₂)α/[2(α²+ω²)], C₂₂ with the opposite sign on the second term, and C₁₂=(d₁-d₂)ω/[2(α²+ω²)]. The benchmark checks the Lyapunov residual; at fixed nonzero ω the unequal-noise correction is bounded while the first term grows as 1/α.

Do not infer an exceptional point from ω→0 alone. The normal family J=[[-α,-ω],[ω,-α]] has bounded rank-one projectors as ω→0 and becomes a semisimple repeated eigenvalue at ω=0. At a defective collision individual eigenprojectors can become unbounded, but the Riesz projector onto the whole isolated critical pair may remain bounded (in a two-dimensional example it is simply the identity). As a distinct exact Jordan example, J=[[-α,1],[0,-α]] and D=I yield C₁₁=1/α+1/(2α³). Noise and observation projections determine which divergence is visible.

For J_EP(δ)=[[-1,1],[-δ²,-1]], the individual projector norm is (δ+δ⁻¹)/2 and the eigenvalue gap is 2δ, so the leading divergence is inverse in the gap. It is inverse-square-root in the perturbation parameter δ² instead. The distinct family J_semi(δ)=[[-1,δ],[-δ³,-1]] approaches the semisimple matrix -I while its individual projector norms also diverge as (δ+δ⁻¹)/2; the cluster projector remains I. Thus semisimplicity of the limiting matrix alone is not sufficient to guarantee bounded individual eigenprojectors without further conditions on the approach.

The companion checks a nonnormal feedforward example J=[[-ε,K],[0,-1]], ℓ=(1,K/(1-ε)), r=(1,0), demonstrating that noise applied only to the fast coordinate can excite the slow left mode and appear in the slow readout. This is an exact synthetic example, not a claim of empirical brain dynamics.

## Fixed-q crossover

For q=η²γτ held fixed as η→∞, expansion of the supplied OU model gives

    Iτ = ½ log(1+q/4) + [q/(2(4+q))] (1-2q-q²/3) η⁻² + O(η⁻⁴).

The remainder is at fixed q, not uniform for arbitrarily growing q. At q=100 the signed leading coefficient is approximately -1698.24. The script tests convergence of the scaled signed error, rather than treating a finite-η approximation as exact.

The original OU model also has two distinct short-time scales at large η: appreciable information per sample occurs for γτ∼η⁻², while the hidden-channel transition-noise contribution becomes comparable to the direct contribution for γτ∼η⁻¹ (more precisely ηγτ∼√3 in its small-u leading ratio). These are model-specific crossover statements, not universal sampling laws.

## Evidence boundary

The parameters and coupling K=6/(1+ε) are chosen examples. The model does not identify consciousness, establish a biological mechanism, or equate conditioned physical dynamics with an unconditioned state. Proposed connections to awareness require additional explicit assumptions and independent evidence.

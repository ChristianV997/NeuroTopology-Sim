# Synthetic Identifiability Counterexamples

**Status**: HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

This note documents four minimal synthetic constructions that demonstrate observational equivalence or separation failures under explicit mathematical assumptions. All examples are synthetic, use floating-point diagnostics only, and do not establish physical, biological, or ontological claims.

## 1. Static Gaussian precision weighting vs multiplicative gain

**Analytic assumption**: Log-odds vector $\ell \in \mathbb{R}^k$. Static precision $\pi > 0$ and multiplicative gain $g > 0$ act as
$$
p_i = \mathrm{softmax}(\pi \ell)_i = \mathrm{softmax}(g \ell)_i
$$
when $\pi = g$. Under this parameterization the two are observationally equivalent on any finite set of choices.

**Numerical diagnostic**: Generate random $\ell$, set $\pi = g = 2.0$, compute softmax probabilities, verify $\|p_\pi - p_g\|_\infty < 10^{-10}$ across seeds.

**Positive control (fails when assumption violated)**: If gain is applied after a nonlinear transform that is not a positive scalar multiple, or if precision is state-dependent while gain is constant, the probabilities diverge.

**Unsupported generalization**: Choice likelihoods alone do not identify whether the scalar is "precision" or "gain".

## 2. Dynamic gain mimics switching trajectories

**Analytic assumption**: A switching trajectory is a sequence of log-odds $\ell(t)$ for $t=1\dots T$. An unconstrained dynamic gain $g(t) > 0$ can be set to $g(t) = \pi$ on the support of the observed choices, reproducing any static-precision switch sequence exactly.

**Numerical diagnostic**: Construct a two-policy switch at $t=5$. Fit both a static-precision model and a dynamic-gain model. Held-out likelihoods match to machine precision when $g(t)$ is free.

**Positive control**: When $g(t)$ is constrained to be constant, the dynamic model cannot match a true switch.

**Unsupported generalization**: Temporal data do not uniquely identify active inference or any particular latent parameterization.

## 3. Nontrivial holonomy without necessary dissipation

**Analytic assumption**: Discrete SO(2) connection on a triangular plaquette. Holonomy is the product of edge rotations. A pure-gauge connection can have nontrivial holonomy on a contractible loop after gauge fixing while the associated linear map remains normal (eigenvalues on the unit circle) and admits a non-dissipative Langevin embedding (zero entropy production when noise is balanced).

**Numerical diagnostic**: Construct rotations $R_1, R_2, R_3 \in \mathrm{SO}(2)$ with product $\neq I$. Verify loop product angle nonzero. Embed in a linear system $A$ with $A^\top A = I$ (normal) and check that the Lyapunov equation for entropy production yields zero when diffusion equals contraction.

**Positive control**: Adding a non-conservative force (asymmetric $A$) produces positive entropy production while holonomy can remain the same.

**Unsupported generalization**: Holonomy or $H^1$ does not imply physical heat or dissipation without an explicit thermodynamic embedding.

## 4. Equal stationary covariance, different probability currents (linear OU)

**Analytic assumption**: Linear Ornstein-Uhlenbeck process
$$dx = Ax\,dt + \sigma dW$$
Stationary covariance $C$ solves the Lyapunov equation $AC + CA^\top + \sigma\sigma^\top = 0$. Probability current depends on the antisymmetric part of $A$. Two matrices $A_1, A_2$ with the same symmetric part but different antisymmetric parts can share $C$ while having different currents.

**Numerical diagnostic**: Construct $A_1$ (normal) and $A_2 = A_1 + S$ where $S$ is skew-symmetric and chosen so that the Lyapunov solution remains identical. Verify $C_1 = C_2$ within $10^{-8}$ while the probability current (or the imaginary part of the spectrum) differs.

**Positive control**: When the diffusion matrix is changed incompatibly, covariances diverge.

**Unsupported generalization**: Matching second moments does not identify the drift or the probability current.

## Falsifiers

- If an implementation reports a finite static-precision likelihood that cannot be reproduced by any dynamic gain under the stated parameterization, the equivalence claim fails.
- If holonomy is reported as dissipation without a thermodynamic functional that is nonzero when the linear map is normal, the claim is unsupported.
- If equal covariance is taken to imply equal currents without checking the antisymmetric component, the identification fails.

All diagnostics are floating-point and seed-dependent within stated tolerances. They are not rigorous certificates.

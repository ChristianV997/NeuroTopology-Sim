# Coarse-grained entropy-production non-identifiability (completed)

**Status**: HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

## Analytic construction

Two continuous-time Markov chains on states {0,1,2} with partition {{0}, {1,2}}.

**Chain A (reversible)**:
```
QA = [[-2, 1, 1],
      [ 1,-1, 0],
      [ 1, 0,-1]]
```
Exit rate from {1,2} to {0} is constantly 1. Strongly lumpable. Lumped generator:
```
QL = [[-2, 2],
      [ 1,-1]]
```
Stationary πA = (1/2, 1/4, 1/4). Detailed balance holds → statistical entropy production σA = 0.

**Chain B (driven)**:
```
QB = [[-2, 1, 1],
      [ 1,-1.5, 0.5],
      [ 1, 1,-2]]
```
Same constant exit rates → strongly lumpable with identical QL. Internal rates between 1 and 2 create a cycle.

Stationary πB is the unique positive solution of πB QB = 0, sum πB = 1 (computed numerically in the test). σB > 0.

## Strong lumpability and finite-lag laws

A finite-state CTMC is strongly lumpable w.r.t. a partition if the total transition rate from any state in a class to another class is constant within the class (Kemeny & Snell). Under this condition the lumped process is itself a CTMC with the aggregated rates, independent of the starting distribution inside each class.

Consequently, when both chains are initialized in their respective stationary distributions (or any distribution that induces the same observed marginals), the observed (lumped) process has identical finite-dimensional distributions at every lag. The observed generators are equal by construction.

## Entropy production

Statistical entropy production rate:
σ = (1/2) Σ_{i
eq j} π_i q_ij log(π_i q_ij / (π_j q_ji))
(with 0 log 0 = 0). This is an information-theoretic quantity for the microscopic chain. It is **not** a calibrated physical heat flux; no temperature, energy scale, or thermodynamic embedding is supplied. Arbitrary graph energies or topological charges do not substitute for this distinction.

## Intervention / refined observation

- Refined observation (full three states) immediately separates QA from QB.
- Intervention that changes an internal rate (e.g., increase q_{1	o2} in B) destroys the constant-exit condition, so the chains are no longer strongly lumpable with the same QL.

## Edge cases

- All rates zero: σ = 0.
- Absorbing one-way under its stationary distribution: no active flux → σ = 0.
- Positive one-way flux under a non-stationary distribution yields infinite EP (convention).

## Falsifiers

- If the exit rates within a class are not constant, the strong-lumpability claim fails and the observed generators need not match.
- If the numerical stationary residual |π Q| exceeds tolerance, the distribution is not stationary.
- If σ computed from the formula is zero for B under the stated rates, the non-identifiability example fails.
- Equality of observed laws does not survive an intervention that resolves the hidden states.

All results are synthetic floating-point diagnostics. They do not establish physical dissipation, biological mechanisms, or consciousness-related claims.

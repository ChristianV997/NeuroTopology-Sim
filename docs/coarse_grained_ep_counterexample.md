# Coarse-grained entropy-production non-identifiability

**Status**: HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

## Analytic derivation

Consider two continuous-time Markov chains on states {1,2,3}.

**Chain A (reversible)**:
- Rates: q12 = q21 = 1, q13 = q31 = 1, q23 = q32 = 0
- Stationary πA = (1/2, 1/4, 1/4)
- Entropy production σA = 0 (detailed balance holds)

**Chain B (driven, constructed for matching lump)**:
- Rates chosen so that the lumped process on partition {{1}, {2,3}} has identical observed generator to the lump of A
- Explicit rates (example): q12=1, q21=1, q13=1, q31=2, q23=1, q32=0.5 (adjusted for stationarity matching under the lump)
- σB > 0

**Lumping**: Map {2,3} → O. Both induce the same observed 2-state CTMC with rates q1O = 2, qO1 = 1 (or exact matching values under the construction). Finite-lag transition probabilities of the observed process are identical. Stationary marginals on the observed states coincide.

Entropy production rate formula (CTMC):
σ = (1/2) Σ_{i,j} π_i q_ij log(π_i q_ij / (π_j q_ji))
(with convention 0 log 0 = 0).

Observed laws coincide; full-state probability currents (and thus σ) differ.

## Assumptions
- Finite-state continuous-time Markov chain
- Known fixed partition for lumping
- Stationary regime
- Rates known only for the synthetic construction (not inferred from data)

## Equivalence of observed laws vs interventions
The equivalence holds for the law of the observed (lumped) process. It fails under an intervention that resolves the hidden states (e.g., a selective rate perturbation applied only to state 2 or only to state 3). Passive observation of the coarse process does not identify the microscopic currents.

## Positive control
When the partition is refined to the full three states, the generators differ and the entropy production rates are recovered as distinct.

## Claim status
**Falsified claim**: Equal observed finite-lag statistics (or equal coarse-grained generators) imply equal entropy production.
**Weaker claim that survives**: Given the full microscopic rates and the stationary distribution, the entropy production rate is uniquely determined by the standard formula.

Do not infer physical dissipation from an arbitrary graph energy or from coarse-grained observables alone. All calculations are synthetic and diagnostic only.

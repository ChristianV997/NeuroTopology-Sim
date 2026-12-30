# Coarse-grained entropy-production non-identifiability

**Status**: HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.

This note is a synthetic falsification. It does not use rotational OU (#574), Schur/Hankel elimination (#574/#579), or sequential rival recovery (#567). Statistical entropy production is not calibrated physical heat. No geometric or topological quantity here establishes consciousness, dissipation, or a biological mechanism.

## Generators

States {0,1,2}, partition {{0}, {1,2}}.

```
QA = [[-2, 1, 1],
      [ 1,-1, 0],
      [ 1, 0,-1]]

QB = [[-2,  1,   1],
      [ 1, -1.5, 0.5],
      [ 1,  1,  -2]]
```

Exit rate from every state in {1,2} to {0} is 1, and the only state in {0} exits to {1,2} at rate 2. Both chains are strongly lumpable (Kemeny–Snell: the rate from each state of a class into each other class is constant) with the same lumped generator

```
QL = [[-2, 2],
      [ 1,-1]]
```

## Stationary distributions

`pi Q = 0` and `sum pi = 1` give exactly

- pi_A = (1/3, 1/3, 1/3)
- pi_B = (1/3, 2/5, 4/15)

The vector (1/2, 1/4, 1/4) is **not** stationary for QA: its residual has absolute entry 1/2. Both stationary distributions project to the lumped stationary law (1/3, 2/3). SVD residuals on these generators are at floating-point roundoff. A chain with two closed classes has a higher-dimensional kernel; the solver abstains instead of picking one stationary distribution. Reducibility alone does not imply non-uniqueness: a single absorbing state reachable from a transient state still has a unique stationary distribution.

## Observed finite-lag laws

Strong lumpability makes the lumped process a CTMC with generator QL for every initial distribution. Its law depends on the initial distribution of the partition only, not on the conditional distribution inside a class.

Checked at lags 0.25, 1, and 2 by a scaling-and-squaring exponential, against `expm(QL t)`:

- starts on state 1 and on state 2 induce the same class occupancy for QA and for QB;
- QA and QB agree with each other and with QL whenever the initial class masses agree;
- a start on state 0 does **not** match a start inside {1,2}.

Equality of observed laws therefore requires equal initial partition masses. It does not require the chains to be started at stationarity, and it does not survive unequal partition masses.

## Statistical entropy production

With J_ij = pi_i q_ij,

```
sigma = sum_{i<j} (J_ij - J_ji) log(J_ij / J_ji)
```

which equals `sum_{i != j} J_ij log(J_ij / J_ji)`. A one-half in front of the ordered-pair sum undercounts by two. Positive one-way flux is treated as infinite; vanishing flux pairs are omitted.

Under the stationary distributions above, an independent unordered-pair evaluation gives sigma_A = 0 (detailed balance) and sigma_B = 0.04620981203732969 nats per unit time. The ordered-pair sum matches that value. Zero rates give sigma = 0. The unique stationary distribution of a one-way absorbing chain also has sigma = 0, because there is no stationary flux; the same rates with mass on the transient state are infinite under the one-way convention.

This sigma is an information-theoretic functional of (pi, Q). No temperature, energy unit, or heat bath is specified, so it is not physical heat. Matching coarse-grained transition laws does not identify it.

## Interventions

- Changing an internal rate inside {1,2}, while restoring the row sum, leaves every exit rate to {0} unchanged. Strong lumpability and QL survive. An internal edit is not a falsifier of lumpability.
- Raising q_{1 to 0} and lowering the diagonal makes the exit rates from {1,2} unequal. Strong lumpability fails. That is the exit intervention.
- Reading all three states separates QA from QB even while the lumped generators agree.

## Falsifiers

- Non-constant exit rates from a class.
- Stationary residual above tolerance, or a claim that (1/2, 1/4, 1/4) is stationary for QA.
- sigma_B equal to 0, or an ordered-pair sum that disagrees with the unordered-pair value above.
- Observed class laws that differ between QA and QB at equal partition-level initial conditions, or that stay equal after those initial class masses are changed.
- Treating an internal rate change as destruction of strong lumpability.
- Reading sigma, a graph energy, holonomy, or a topological charge as calibrated heat or as evidence of consciousness.

All numerical checks are diagnostic floats (`DIAGNOSTIC_FLOAT_ONLY`), not certificates. scientific_pass remains false.

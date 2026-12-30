# Schur/Hankel observation counterexamples

This is an offline, deterministic extension to the synthetic identifiability
tools. It audits specified linear systems, not neural data, theories of
consciousness, physical sites, or a Langlands correspondence. No scientific or
mechanistic pass is emitted. Run from the checkout root:

```text
python -m tools.identifiability_math_audit
python -m pytest -q tests/test_identifiability_math_audit.py
```

## Contract and algebra

Assume finite-dimensional, time-invariant, discrete-time, noiseless systems
with common ordered input/output channels, zero initial state, and arbitrary
input sequences: x[t+1] = A x[t] + B u[t], y[t] = C x[t] + D u[t]. Entries
are integers or exact `Fraction`s; there is no estimated rank or noise
threshold. Input at t affects y[t] through D and y[t+k+1] through
M[k] = C A^k B. Equality means equality of these specified linear maps,
not equality of observed finite samples or probability laws with unknown noise.

* For invertible T, the twin (T A T^-1, T B, C T^-1, D) has identical M[k]
  by cancellation. Nonzero initial states must also transform as x' = T x.
  A coordinate change alone does not designate a different physical mechanism.
* The block Hankel matrix H[p,q] has blocks M[i+j], zero-based. It factors
  into stacked C A^i and concatenated A^j B, so its exact rank is at most
  the state dimension and is a lower bound on any realization dimension of
  the same sequence. A small finite rank is not an upper bound: delayed modes
  can appear later. D is checked separately.
* Comparing two systems of dimensions n and m, equality of D and the first
  n+m Markov blocks suffices for equality at all horizons: apply
  Cayley-Hamilton to the block-diagonal difference realization of dimension
  n+m. This is a sufficient bound, not necessarily the smallest one. A shorter
  matching prefix returns `ABSTAIN_BEYOND_HORIZON`; a mismatch distinguishes
  the specified passive maps. This does not certify equivalence of arbitrary
  unknown systems of unbounded dimension.

## Schur elimination

Partition the state into visible s and hidden f coordinates. At rational z
where the required inverses exist, let Rf = (zI - Aff)^-1. Then

```text
Ae = Ass + Asf Rf Afs       Be = Bs + Asf Rf Bf
Ce = Cs  + Cf  Rf Afs      De = D  + Cf  Rf Bf
G(z) = De + Ce (zI - Ae)^-1 Be = D + C (zI - A)^-1 B
```

`schur_audit` checks this identity at a specified z using exact arithmetic.
It abstains if a required inverse is singular, even when the full resolvent
exists but the chosen hidden pivot does not. One z is not a transfer-function
identity test. The z=1 evaluation, when defined, is a static gain, not the
whole temporal kernel. The partition is a supplied coordinate choice, not a
discovered physical boundary.

## Counterexamples and limits

`hidden_twins` has A = diag(1/2,h), B = (1,1)^T, C = (1,0), D = 0, with
h = 1/4 or 3/4. Both have M[k] = (1/2)^k and passive Hankel rank one, despite
different hidden decay. In the same fixed coordinates, `expose_hidden` adds
1/2 to A[0,1]. Now M[2] = 1/4 + 1/4 + h/2 differs. This is a specified change
to the system, not an intervention inferred from passive observations. Under
similarity, transform the perturbation as T deltaA T^-1 as well; applying the
same coordinate entry after a basis change generally means a different action.
No claim is made that such an intervention is physically available.

## Covariance versus entropy production

`rotational_ou` constructs the exact synthetic family J = -g I + w R,
R = [[0,-1],[1,0]], D = d I, with g,d > 0. Its stationary covariance
is (d/g) I for every w, since R is skew-symmetric. The stationary current
velocity is w R x; under the stated even-parity overdamped diffusion convention
the entropy-production rate is E[vᵀ D⁻¹ v] = 2 w²/g. Rotation reversal
changes current direction but not this rate. This is not a heat measurement
or a general formula for EEG. Different parity or diffusion conventions require
their own derivation. All matrix calculations here use exact rational inputs.

`delayed_system(h)` has h initial zero blocks and its first nonzero block at
index h. It matches a zero system over that prefix but not after it. The
example also shows why finite Hankel rank can understate dimension.

Noise, unknown initial conditions, nonlinearities, time variation, partial
input access and uncertain intervention targets require additional assumptions
and tests. Exact synthetic equality does not establish empirical equivalence;
finite noisy estimates cannot certify exact equality by this procedure. Even
successful separation under a specified intervention does not identify a
unique hidden realization or a physical carrier. Abstain on those claims.

"""Exact, synthetic discrete-time LTI observation audits (no external data)."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

Matrix = tuple[tuple[Fraction, ...], ...]


def matrix(rows) -> Matrix:
    """Accept only nonempty rectangular integer/rational matrices."""
    rows = tuple(tuple(row) for row in rows)
    if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("nonempty rectangular matrix required")
    if any(type(x) not in (int, Fraction) for row in rows for x in row):
        raise ValueError("entries must be integers or Fractions")
    return tuple(tuple(Fraction(x) for x in row) for row in rows)


def eye(n: int) -> Matrix:
    if type(n) is not int or n < 1:
        raise ValueError("positive dimension required")
    return matrix(tuple(tuple(int(i == j) for j in range(n)) for i in range(n)))


def mul(a: Matrix, b: Matrix) -> Matrix:
    a, b = matrix(a), matrix(b)
    if len(a[0]) != len(b):
        raise ValueError("incompatible product")
    return tuple(tuple(sum((x * y for x, y in zip(row, col)), Fraction(0))
                       for col in zip(*b)) for row in a)


def add(a: Matrix, b: Matrix, scale=1) -> Matrix:
    a, b = matrix(a), matrix(b)
    if (len(a), len(a[0])) != (len(b), len(b[0])):
        raise ValueError("incompatible sum")
    if type(scale) not in (int, Fraction):
        raise ValueError("rational scale required")
    return tuple(tuple(x + scale * y for x, y in zip(r, s)) for r, s in zip(a, b))


def _reduce(a: Matrix, pivot_columns: int) -> tuple[Matrix, int]:
    rows = [list(row) for row in matrix(a)]
    pivot = 0
    for col in range(pivot_columns):
        found = next((i for i in range(pivot, len(rows)) if rows[i][col]), None)
        if found is None:
            continue
        rows[pivot], rows[found] = rows[found], rows[pivot]
        divisor = rows[pivot][col]
        rows[pivot] = [v / divisor for v in rows[pivot]]
        for i in range(len(rows)):
            if i != pivot:
                factor = rows[i][col]
                rows[i] = [v - factor * w for v, w in zip(rows[i], rows[pivot])]
        pivot += 1
        if pivot == len(rows):
            break
    return tuple(tuple(row) for row in rows), pivot


def rank(a: Matrix) -> int:
    a = matrix(a)
    return _reduce(a, len(a[0]))[1]


def inverse(a: Matrix) -> Matrix:
    a = matrix(a)
    n = len(a)
    if len(a[0]) != n:
        raise ValueError("square matrix required")
    augmented = tuple(r + s for r, s in zip(a, eye(n)))
    reduced, pivots = _reduce(augmented, n)
    if pivots != n:
        raise ValueError("singular matrix")
    return tuple(row[n:] for row in reduced)


@dataclass(frozen=True)
class System:
    """x[t+1]=A x[t]+B u[t]; y[t]=C x[t]+D u[t]."""
    A: Matrix
    B: Matrix
    C: Matrix
    D: Matrix

    def __post_init__(self):
        for name in ("A", "B", "C", "D"):
            object.__setattr__(self, name, matrix(getattr(self, name)))
        n, m, p = len(self.A), len(self.B[0]), len(self.C)
        if (len(self.A[0]) != n or len(self.B) != n or len(self.C[0]) != n
                or len(self.D) != p or len(self.D[0]) != m):
            raise ValueError("inconsistent state-space dimensions")


def similarity(s: System, t: Matrix) -> System:
    """Change state coordinates x' = T x; transform inputs and outputs too."""
    t = matrix(t)
    ti = inverse(t)
    return System(mul(mul(t, s.A), ti), mul(t, s.B), mul(s.C, ti), s.D)


def markov(s: System, count: int) -> tuple[Matrix, ...]:
    """Strictly proper coefficients C A^k B, k=0,...,count-1 (D separate)."""
    if type(count) is not int or count < 1:
        raise ValueError("positive coefficient count required")
    state = s.B
    out = []
    for _ in range(count):
        out.append(mul(s.C, state))
        state = mul(s.A, state)
    return tuple(out)


def hankel(s: System, block_rows: int, block_cols: int) -> Matrix:
    """Block Hankel H[i,j]=C A^(i+j) B; D is excluded."""
    if any(type(k) is not int or k < 1 for k in (block_rows, block_cols)):
        raise ValueError("positive block dimensions required")
    seq = markov(s, block_rows + block_cols - 1)
    return tuple(tuple(x for j in range(block_cols) for x in seq[i + j][r])
                 for i in range(block_rows) for r in range(len(s.C)))


def compare_passive(a: System, b: System, count: int) -> dict:
    """Compare D and count Markov blocks; certify all horizons only with a bound."""
    if (len(a.B[0]), len(a.C)) != (len(b.B[0]), len(b.C)):
        raise ValueError("matching input/output dimensions required")
    aa, bb = markov(a, count), markov(b, count)
    bound = len(a.A) + len(b.A)
    mismatch = -1 if a.D != b.D else next((k for k, (x, y) in enumerate(zip(aa, bb))
                                           if x != y), None)
    if mismatch is not None:
        decision = "DISTINGUISHED"
    elif count >= bound:
        decision = "EQUAL_ALL_PASSIVE_HORIZONS"
    else:
        decision = "ABSTAIN_BEYOND_HORIZON"
    return {"decision": decision, "first_mismatch": mismatch,
            "mismatch_index": "-1 denotes D; k >= 0 denotes C A^k B",
            "coefficients_checked": count, "sufficient_count": bound}


def _block(a: Matrix, r0: int, r1: int, c0: int, c1: int) -> Matrix:
    return tuple(row[c0:c1] for row in a[r0:r1])


def schur_transfer(s: System, z: int | Fraction, visible: int) -> Matrix:
    """Evaluate D+C(zI-A)^-1 B by eliminating the hidden block.

    Raises ValueError if either required inverse is singular, even if the
    full transfer exists. Use schur_audit for an explicit abstention.
    """
    n = len(s.A)
    if type(z) not in (int, Fraction) or type(visible) is not int or not 0 < visible < n:
        raise ValueError("rational z and nontrivial state partition required")
    v = visible
    ass, asf = _block(s.A, 0, v, 0, v), _block(s.A, 0, v, v, n)
    afs, aff = _block(s.A, v, n, 0, v), _block(s.A, v, n, v, n)
    bs, bf = s.B[:v], s.B[v:]
    cs = tuple(row[:v] for row in s.C)
    cf = tuple(row[v:] for row in s.C)
    rf = inverse(add(tuple(tuple(z * x for x in row) for row in eye(n-v)), aff, -1))
    ae = add(ass, mul(mul(asf, rf), afs))
    be = add(bs, mul(mul(asf, rf), bf))
    ce = add(cs, mul(mul(cf, rf), afs))
    de = add(s.D, mul(mul(cf, rf), bf))
    rs = inverse(add(tuple(tuple(z * x for x in row) for row in eye(v)), ae, -1))
    return add(de, mul(mul(ce, rs), be))


def schur_audit(s: System, z: int | Fraction, visible: int) -> dict:
    """Compare Schur and full resolvent at one rational z, not a causal test."""
    try:
        reduced = schur_transfer(s, z, visible)
        zi = tuple(tuple(z * x for x in row) for row in eye(len(s.A)))
        full = add(s.D, mul(mul(s.C, inverse(add(zi, s.A, -1))), s.B))
    except ValueError as exc:
        if str(exc) != "singular matrix":
            raise
        return {"decision": "ABSTAIN_SINGULAR_RESOLVENT", "transfer": None}
    return {"decision": "EXACT_MATCH" if reduced == full else "MISMATCH", "transfer": reduced}


def hidden_twins() -> tuple[System, System]:
    """Distinct hidden decay rates, same passive scalar input/output law."""
    def make(h):
        return System(((Fraction(1, 2), 0), (0, h)), ((1,), (1,)), ((1, 0),), ((0,),))
    return make(Fraction(1, 4)), make(Fraction(3, 4))


def expose_hidden(s: System) -> System:
    """Specified synthetic intervention: add 1/2 to A[0,1] in fixed coordinates."""
    if len(s.A) != 2:
        raise ValueError("two-state intervention required")
    return System(add(s.A, ((0, Fraction(1, 2)), (0, 0))), s.B, s.C, s.D)


def delayed_system(horizon: int) -> System:
    """First nonzero strictly proper coefficient is at k=horizon."""
    if type(horizon) is not int or horizon < 1:
        raise ValueError("positive horizon required")
    n = horizon + 1
    a = tuple(tuple(int(i == j + 1) for j in range(n)) for i in range(n))
    b = tuple((int(i == 0),) for i in range(n))
    c = (tuple(int(i == n - 1) for i in range(n)),)
    return System(a, b, c, ((0,),))

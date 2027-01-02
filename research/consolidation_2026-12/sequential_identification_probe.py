"""Exact local likelihood rank for the small routing HMM; synthetic only.

Forward sensitivities via dual numbers. Rank is local to the supplied interior
parameter point and finite set of randomized designs; not global identification.
"""
from fractions import Fraction as F
from itertools import product

N = 6  # initial, persistence, refresh, action increment, sensitivity, false alarm


class Dual:
    def __init__(self, value, grad=None):
        self.v = F(value)
        self.d = tuple(grad) if grad is not None else (F(0),)*N
        if len(self.d) != N:
            raise ValueError('invalid derivative dimension')

    def __add__(self, other):
        other = lift(other)
        return Dual(self.v+other.v, (a+b for a,b in zip(self.d,other.d)))

    __radd__ = __add__

    def __neg__(self):
        return Dual(-self.v, (-a for a in self.d))

    def __sub__(self, other):
        return self + -lift(other)

    def __rsub__(self, other):
        return lift(other) + -self

    def __mul__(self, other):
        other = lift(other)
        return Dual(self.v*other.v, (a*other.v+self.v*b for a,b in zip(self.d,other.d)))

    __rmul__ = __mul__


def lift(x):
    return x if isinstance(x,Dual) else Dual(x)


def variables(theta):
    if len(theta) != N or not all(0 < F(x) < 1 for x in theta) or F(theta[3]) >= F(1,2):
        raise ValueError('interior parameters required')
    return [Dual(x, (F(int(i == j)) for j in range(N))) for i,x in enumerate(theta)]


def bern(p, y):
    return p if y else 1-p


def probability_and_gradient(design, outcomes, theta):
    initial, persist, refresh, g, sens, false = variables(theta)
    alpha = [1-initial, initial]
    if len(design) != len(outcomes):
        raise ValueError('design and outcome lengths differ')
    for (probe, relevant),(report, action) in zip(design,outcomes):
        if probe not in (0,1) or relevant not in (0,1) or action not in (0,1):
            raise ValueError('binary design and action required')
        if (probe and report not in (0,1)) or (not probe and report is not None):
            raise ValueError('invalid report support')
        weights = []
        for m in (0,1):
            rp = bern(sens if m else false,report) if probe else Dual(1)
            ap = bern(F(1,2)+m*relevant*g,action)
            weights.append(alpha[m]*rp*ap)
        pnext = (refresh if probe else Dual(0), persist)
        alpha = [sum(weights[m]*bern(pnext[m],z) for m in (0,1)) for z in (0,1)]
    total = sum(alpha)
    return total.v,total.d


def matrix_rank(rows):
    a = [list(map(F,r)) for r in rows]
    if not a:
        return 0
    if any(len(r) != len(a[0]) for r in a):
        raise ValueError('ragged matrix')
    rank = 0
    for col in range(len(a[0])):
        pivot = next((i for i in range(rank,len(a)) if a[i][col]),None)
        if pivot is None:
            continue
        a[rank],a[pivot] = a[pivot],a[rank]
        scale = a[rank][col]
        a[rank] = [v/scale for v in a[rank]]
        for i in range(rank+1,len(a)):
            scale = a[i][col]
            if scale:
                a[i] = [v-scale*w for v,w in zip(a[i],a[rank])]
        rank += 1
        if rank == len(a):
            break
    return rank


def design_rank(designs, theta):
    grads = []
    for design in designs:
        options = [[(r,a) for r in ((0,1) if probe else (None,)) for a in (0,1)]
                   for probe,_ in design]
        for outcomes in product(*options):
            p, grad = probability_and_gradient(design,outcomes,theta)
            if p > 0:
                grads.append(grad)
    return matrix_rank(grads)


THETA = (F(1,2),F(4,5),F(1,2),F(1,4),F(9,10),F(1,10))

if __name__ == '__main__':
    for name,designs in (
        ('no_probe', [((0,1),)*3]),
        ('probe_irrelevant', [((1,0),)*3]),
        ('crossed', [((0,1),(1,1),(0,1)), ((1,1),(0,1),(1,0)), ((1,0),(0,1),(1,1))])):
        print(name, design_rank(designs,THETA), 'of', N)

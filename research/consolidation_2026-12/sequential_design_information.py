"""Local expected Fisher information for independent reset synthetic runs.

All entries are exact rationals. A run is a complete sequence, not an
independent collection of trials. Design scores depend on parameter units.
"""
from fractions import Fraction as F
from itertools import product
from sequential_identification_probe import N, probability_and_gradient


def information(design, theta):
    if not design or len(design) > 5:
        raise ValueError('bounded nonempty sequence required')
    options = [[(r,a) for r in ((0,1) if probe else (None,)) for a in (0,1)]
               for probe,_ in design]
    out = [[F(0) for _ in range(N)] for _ in range(N)]
    mass = F(0)
    for outcome in product(*options):
        p, grad = probability_and_gradient(design,outcome,theta)
        mass += p
        if p:
            for i in range(N):
                for j in range(N):
                    out[i][j] += grad[i]*grad[j]/p
        elif any(grad):
            raise ValueError('nonregular boundary outcome')
    if mass != 1:
        raise ArithmeticError('outcome probabilities do not sum to one')
    return out


def add_information(*matrices):
    if not matrices or any(len(m) != N or any(len(r) != N for r in m) for m in matrices):
        raise ValueError('fixed-size matrices required')
    return [[sum(m[i][j] for m in matrices) for j in range(N)] for i in range(N)]


def determinant(matrix):
    a = [list(map(F,row)) for row in matrix]
    if not a or any(len(row) != len(a) for row in a):
        raise ValueError('square matrix required')
    det = F(1)
    for col in range(len(a)):
        pivot = next((i for i in range(col,len(a)) if a[i][col]),None)
        if pivot is None:
            return F(0)
        if pivot != col:
            a[col],a[pivot] = a[pivot],a[col]
            det = -det
        p = a[col][col]
        det *= p
        for i in range(col+1,len(a)):
            scale = a[i][col]/p
            for j in range(col,len(a)):
                a[i][j] -= scale*a[col][j]
    return det


if __name__ == '__main__':
    from sequential_identification_probe import THETA, matrix_rank
    designs = [((0,1),(1,1),(0,1)), ((1,1),(0,1),(1,0)), ((1,0),(0,1),(1,1))]
    matrices = [information(d,THETA) for d in designs]
    combined = add_information(*matrices)
    print('individual ranks', [matrix_rank(m) for m in matrices])
    print('combined rank', matrix_rank(combined), 'determinant', determinant(combined))

"""Linear forward-model ambiguity, not a neural source reconstruction.

Y=L X with no measurement noise. For any invertible G, X'=G X and
L'=L G^-1 give identical sensors. Rational matrices make the example exact.
Source partitions, causal interpretations and interventions need not agree.
"""
from fractions import Fraction as F


def matmul(a, b):
    if not a or not b or any(len(row) != len(b) for row in a):
        raise ValueError("incompatible dimensions")
    if not b[0] or any(len(row) != len(b[0]) for row in b):
        raise ValueError("rectangular matrices required")
    return [[sum((F(x)*F(y) for x, y in zip(row, col)), F(0))
             for col in zip(*b)] for row in a]


def inverse2(a):
    if len(a) != 2 or any(len(row) != 2 for row in a):
        raise ValueError("2x2 matrix required")
    (u,v),(w,z) = [[F(x) for x in row] for row in a]
    det = u*z-v*w
    if not det:
        raise ValueError("singular matrix")
    return [[z/det,-v/det],[-w/det,u/det]]


def demo():
    lead = [[1, 2], [2, 1]]
    change = [[1, 1], [0, 1]]
    transformed_lead = matmul(lead, inverse2(change))
    old = [[3], [1]]
    new = matmul(change, old)
    return {"scope": "exact_synthetic_coordinate_alias",
            "original_sensor": matmul(lead, old),
            "transformed_sensor": matmul(transformed_lead, new),
            "transformed_lead": transformed_lead,
            "source_before": old, "source_after": new}


if __name__ == '__main__':
    import json
    print(json.dumps(demo(), default=str, indent=2))

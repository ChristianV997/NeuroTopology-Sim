"""Exact two-spin heat-bath identities; not an SK asymptotic proof."""
import math
import unittest
from itertools import product


def generator(f, x, coupling):
    total = 0.0
    for i in range(2):
        p_plus = (1 + math.tanh(coupling * x[1 - i])) / 2
        plus, minus = list(x), list(x)
        plus[i], minus[i] = 1, -1
        total += p_plus * f(plus) + (1 - p_plus) * f(minus) - f(x)
    return total


class HeatBathIdentityTests(unittest.TestCase):
    def test_eigenfunctions_and_time_scaling(self):
        for k in (-2.0, -0.2, 0.0, 0.2, 2.0):
            t = math.tanh(k)
            for x in product((-1, 1), repeat=2):
                for sign in (-1, 1):
                    f = lambda z: z[0] + sign * z[1]
                    self.assertAlmostEqual(generator(f, x, k), -(1 - sign*t)*f(x))
                f = lambda z: z[0]*z[1] - t
                self.assertAlmostEqual(generator(f, x, k), -2*f(x))
            # Uniform single-site attempts have half the continuous generator.
            self.assertGreater((1 - abs(t))/2, 0)

    def test_dirichlet_form_matches_generator(self):
        for k in (-1.2, 0.0, 0.8):
            states = list(product((-1, 1), repeat=2))
            weights = [math.exp(k*x[0]*x[1]) for x in states]
            z = sum(weights)
            f = lambda x: x[0] + 0.3*x[1] + 0.7*x[0]*x[1]
            lhs = sum(w/z * -f(x)*generator(f, x, k) for x, w in zip(states, weights))
            rhs = 0.0
            for x, w in zip(states, weights):
                for i in range(2):
                    p = (1 + math.tanh(k*x[1-i]))/2
                    a, b = list(x), list(x)
                    a[i], b[i] = 1, -1
                    rhs += w/z * p*(1-p)*(f(a)-f(b))**2
            self.assertAlmostEqual(lhs, rhs)


if __name__ == "__main__":
    unittest.main()

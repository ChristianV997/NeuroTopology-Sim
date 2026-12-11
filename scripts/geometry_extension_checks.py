"""Independent synthetic extension checks; not Gemini's missing ten-check suite.

Run: python scripts/geometry_extension_checks.py
The alpha expression is evaluated as algebra only, not validated as a physical
critical point or renormalization-group prediction.
"""

import math
import unittest


def cost(delta, angle):
    return 4 * math.asinh(math.sinh(delta / 2) * abs(math.sin(angle))) ** 2


def restricted_energy(delta):
    return 3 * cost(delta, math.pi / 6) + 75 * (delta - 2.5) ** 2


def restricted_gradient(delta):
    x = math.sinh(delta / 2) / 2
    edge_derivative = 4 * math.asinh(x) * math.cosh(delta / 2) / 2 / math.sqrt(1 + x * x)
    return 3 * edge_derivative + 150 * (delta - 2.5)


def root_bisect():
    lo, hi = 0.0, 2.5
    assert restricted_gradient(lo) < 0 < restricted_gradient(hi)
    for _ in range(100):
        mid = (lo + hi) / 2
        if restricted_gradient(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def printed_alpha(eta):
    base = 2 + (eta * eta - eta ** -2) / 2
    return 4 / (base + math.sqrt(base * base + 2 * eta * eta))


class ExtensionChecks(unittest.TestCase):
    def test_stationary_root_and_energies(self):
        d = root_bisect()
        self.assertAlmostEqual(d, 2.458013554486, places=11)
        self.assertAlmostEqual(restricted_energy(d), 6.318661206401, places=10)
        localized = cost(d, math.pi / 2) + 75 * (d - 2.5) ** 2
        self.assertAlmostEqual(localized, 6.174045254554, places=10)
        self.assertLess(localized, restricted_energy(d))

    def test_gradient_against_energy_difference(self):
        h = 1e-5
        for d in (0.3, 1.2, 2.45):
            finite_difference = (restricted_energy(d + h) - restricted_energy(d - h)) / (2 * h)
            self.assertAlmostEqual(restricted_gradient(d), finite_difference, places=6)

    def test_local_curvature_does_not_imply_global(self):
        delta, x, h = 2.35, math.pi / 6, 1e-4
        curvature = (cost(delta, x + h) - 2 * cost(delta, x) + cost(delta, x - h)) / h ** 2
        self.assertGreater(curvature, 1.8)
        self.assertGreater(3 * cost(delta, x), cost(delta, math.pi / 2))

    def test_alpha_formula_arithmetic_only(self):
        self.assertAlmostEqual(printed_alpha(1), 2 * (math.sqrt(6) - 2), places=12)
        self.assertAlmostEqual(printed_alpha(4), 0.186648, places=6)
        self.assertAlmostEqual(printed_alpha(8), 0.057292, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)

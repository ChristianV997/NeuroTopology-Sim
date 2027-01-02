import unittest
from fractions import Fraction as F
from metric_conductivity_diagnostic import energy_diagonal


class MetricEnergyTests(unittest.TestCase):
    def test_coordinate_pullback(self):
        # Pullback of Euclidean metric by diag(2,1,1).
        self.assertEqual(energy_diagonal((4, 1, 1)), (F(1, 2), 2, 2))

    def test_three_dimensional_scalar_conversion(self):
        # g=gamma² I gives sqrt(det(g))*g^-1 = gamma I.
        self.assertEqual(energy_diagonal((4, 4, 4)), (2, 2, 2))

    def test_invalid_or_nonrational_fixture(self):
        for g in ((1, 0, 1), (1, 1), (1, 1, 2), (1, True, 1)):
            with self.assertRaises(ValueError):
                energy_diagonal(g)

import unittest
from tools.paving_energy_fixture import offdiagonal_energy, exact_color_average


class PavingTests(unittest.TestCase):
    def test_exact_expectation(self):
        x = [[1, 2, 3], [2, 4, 5], [3, 5, 6]]
        for r in (1, 2, 3, 4):
            self.assertEqual(exact_color_average(x, r) * r, offdiagonal_energy(x))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            offdiagonal_energy([[1, 2]])
        with self.assertRaises(ValueError):
            exact_color_average([[1]], 0)

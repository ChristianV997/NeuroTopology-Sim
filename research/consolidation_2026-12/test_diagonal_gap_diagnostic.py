import unittest
from diagonal_gap_diagnostic import diagonal_gap_bound


class GapTests(unittest.TestCase):
    def test_scalar_shift_and_nonuniform_perturbation(self):
        shifted = diagonal_gap_bound([0., 2., 4.], [100., 100., 100.])
        self.assertEqual(shifted["lower_bound"], 2.)
        self.assertEqual(shifted["perturbed_gap"], 2.)
        for e in ([1., -1., 0.], [-2., 0., 3.], [0., 0., 0.]):
            result = diagonal_gap_bound([0., 2., 4.], e)
            self.assertGreaterEqual(result["perturbed_gap"], result["lower_bound"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            diagonal_gap_bound([0., 1.], [0., float("nan")])

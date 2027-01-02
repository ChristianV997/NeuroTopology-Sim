import math
import unittest

from spectral_scale_probe import spectral_dimension


class SpectralScaleTests(unittest.TestCase):
    def test_two_modes(self):
        for t in (0.01, 0.1, 1, 2, 10):
            self.assertAlmostEqual(spectral_dimension([0, 1], t), 2*t/(1+math.exp(t)))

    def test_rescaling_and_permutation(self):
        self.assertAlmostEqual(spectral_dimension([3, 0, 6], 0.4),
                               spectral_dimension([0, 1, 2], 1.2))

    def test_no_zero_mode(self):
        self.assertAlmostEqual(spectral_dimension([1000, 1001], 10),
                               20000 + 20/(1+math.exp(10)))

    def test_invalid(self):
        for spectrum, t in (([], 1), ([-1], 1), ([float('nan')], 1), ([0], 0)):
            with self.assertRaises(ValueError):
                spectral_dimension(spectrum, t)


if __name__ == '__main__':
    unittest.main()

import unittest
import numpy as np
from finite_metric_distortion import distortion


def distances(x):
    x = np.asarray(x, dtype=float)
    return abs(x[:, None]-x[None, :])


class DistortionTests(unittest.TestCase):
    def test_scale_and_permutation(self):
        x = distances([0, 1, 3])
        r = distortion(x, 4*x)
        self.assertEqual(r['multiplicative_distortion'], 1)
        self.assertEqual(r['scale'], 4)
        p = [2, 0, 1]
        self.assertEqual(distortion(x[np.ix_(p,p)], (4*x)[np.ix_(p,p)]), r)

    def test_distortion(self):
        r = distortion(distances([0, 1, 3]), distances([0, 2, 3]))
        self.assertAlmostEqual(r['multiplicative_distortion'], 4.)

    def test_invalid(self):
        x = distances([0, 1, 3])
        for y in (distances([0, 0, 1]), [[0, 1, 5], [1, 0, 1], [5, 1, 0]],
                  [[0, 1, 1], [1, 0, np.nan], [1, 1, 0]]):
            with self.assertRaises(ValueError):
                distortion(x, y)

    def test_ratio_underflow_abstains(self):
        with self.assertRaises(ValueError):
            distortion(distances([0, 1e200]), distances([0, 1e-200]))

    def test_mask_rejected(self):
        x = distances([0, 1])
        with self.assertRaises(ValueError):
            distortion(np.ma.array(x, mask=False), x)


if __name__ == '__main__':
    unittest.main()

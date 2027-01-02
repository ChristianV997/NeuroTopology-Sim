import unittest
from sensor_drive_equivalence import bath_heat_rate, spectra


class SensorDriveTests(unittest.TestCase):
    def test_equal_observed_laws_and_independent_sensor(self):
        for w in (0., .1, 1., 100.):
            x = spectra(w, 1, 2, 3, .5, .7, 1)
            self.assertEqual(x["physical_drive_spectrum"], x["sensor_contaminated_spectrum"])
            self.assertAlmostEqual(x["physical_drive_spectrum"] -
                                   x["independent_sensor_cross_spectrum"], x["excess_spectrum"])

    def test_heat_requires_boundary(self):
        self.assertAlmostEqual(bath_heat_rate(1, 1, 1, 1, 2), 2/3)
        self.assertEqual(bath_heat_rate(1, 0, 1, 1, 2), 0)
        with self.assertRaises(ValueError):
            bath_heat_rate(0, 1, 1, 1, 2)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            spectra(0, 1e100, 1e100, 1, 1, 1, 1)
        with self.assertRaises(ValueError):
            bath_heat_rate(2, 1, 1, 1e308, 1e308)
        with self.assertRaises(ValueError):
            spectra(0, 1e-200, 1, 1, 1, 1, 1)
        with self.assertRaises(ValueError):
            spectra(float('nan'), 1, 1, 1, 1, 1, 1)
        with self.assertRaises(ValueError):
            spectra(0, 0, 1, 1, 1, 1, 1)

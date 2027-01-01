import unittest

import numpy as np

from tests.pcist_boundary_adapter import MeasurementAbstain, guarded_pcist


class PCIstBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(-10., 11.)
        self.x = np.ones((2, len(self.t)))
        self.kw = dict(baseline_window=(-9., -1.), response_window=(0., 9.))

    def test_nonfinite_never_calls_implementation(self):
        for bad in (np.nan, np.inf, -np.inf):
            x = self.x.copy()
            x[0, 0] = bad
            with self.assertRaises(MeasurementAbstain):
                guarded_pcist(lambda *a, **k: self.fail("called"), x, self.t, **self.kw)

    def test_invalid_clock_window_and_result(self):
        for t in (self.t[::-1], np.full_like(self.t, np.nan)):
            with self.assertRaises(MeasurementAbstain):
                guarded_pcist(lambda *a, **k: 1., self.x, t, **self.kw)
        with self.assertRaises(MeasurementAbstain):
            guarded_pcist(lambda *a, **k: np.nan, self.x, self.t, **self.kw)
        with self.assertRaises(MeasurementAbstain):
            guarded_pcist(lambda *a, **k: 1., self.x, self.t,
                          baseline_window=(-30., -1.), response_window=(0., 9.))
        with self.assertRaises(MeasurementAbstain):
            guarded_pcist(lambda *a, **k: 1., np.ma.masked_array(self.x), self.t, **self.kw)

    def test_valid_zero_is_not_evidence_of_absence(self):
        self.assertEqual(guarded_pcist(lambda *a, **k: 0., self.x, self.t, **self.kw), 0.)

"""Synthetic-only tests; run with unittest discover (no shared test hooks)."""

import importlib.util
import subprocess
import sys
import unittest
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

from tools.pyriemann_covariance import PyRiemannTangentBaseline, shrink_covariances


@unittest.skipIf(np is None, "numpy is optional")
class CovarianceTests(unittest.TestCase):
    def test_trace_target_and_singular_psd(self):
        cov = np.array([[[4., 0.], [0., 0.]]])
        actual = shrink_covariances(cov, 0.2)
        np.testing.assert_allclose(actual, [[[3.6, 0.], [0., 0.4]]])
        np.testing.assert_allclose(cov, [[[4., 0.], [0., 0.]]])
        np.linalg.cholesky(actual)

    def test_invalid_covariances_are_not_repaired(self):
        for cov in (
            [[[0., 0.], [0., 0.]]],
            [[[1., 2.], [2., 1.]]],
            [[[1., 0.1], [0., 1.]]],
            [[[1., 0.], [0., float("nan")]]],
            [[[1., 0., 0.], [0., 1., 0.]]],
        ):
            with self.subTest(cov=cov), self.assertRaises(ValueError):
                shrink_covariances(cov, 0.2)

    def test_invalid_shrinkage(self):
        for alpha in (0, 1, -0.1, float("nan"), float("inf"), True):
            with self.subTest(alpha=alpha), self.assertRaises(ValueError):
                PyRiemannTangentBaseline(alpha)

    def test_optional_backend_failure_is_explicit(self):
        X = np.arange(16.).reshape(2, 2, 4)
        with patch.dict(sys.modules, {"pyriemann": None, "pyriemann.estimation": None}):
            with self.assertRaisesRegex(ImportError, "optional pyriemann"):
                PyRiemannTangentBaseline().fit(X, [0, 1], ["a", "b"], channel_ids=["L", "R"])


class ImportTests(unittest.TestCase):
    def test_import_without_site_packages(self):
        subprocess.run(
            [sys.executable, "-B", "-S", "-c",
             "import sys; import tools.pyriemann_covariance; "
             "assert 'pyriemann' not in sys.modules and 'numpy' not in sys.modules"],
            check=True,
        )


@unittest.skipIf(np is None or importlib.util.find_spec("pyriemann") is None,
                 "optional numpy/pyriemann backend not installed")
class BackendTests(unittest.TestCase):
    @staticmethod
    def data(seed):
        rng = np.random.default_rng(seed)
        X = rng.normal(size=(12, 3, 80))
        y = np.arange(12) % 2
        X[y == 0, 0, :] *= 3
        X[y == 1, 1, :] *= 3
        return X, y

    def setUp(self):
        self.train, self.y = self.data(11)
        self.test, self.test_y = self.data(12)
        self.train_ids = ["train-a"] * 6 + ["train-b"] * 6
        self.test_ids = ["test-a"] * 6 + ["test-b"] * 6
        self.channels = ["L", "C", "R"]
        self.model = PyRiemannTangentBaseline(0.1).fit(
            self.train, self.y, self.train_ids, channel_ids=self.channels)

    def test_heldout_prediction_and_fixed_reference(self):
        tangent = self.model._state[1]
        reference = tangent.reference_.copy()
        features = self.model.transform(self.test, self.test_ids, channel_ids=self.channels)
        self.assertEqual(features.shape, (12, 6))
        single = self.model.transform(self.test[:1], self.test_ids[:1], channel_ids=self.channels)
        np.testing.assert_allclose(single[0], features[0], atol=1e-10)
        np.testing.assert_array_equal(reference, tangent.reference_)
        predicted = self.model.predict(self.test, self.test_ids, channel_ids=self.channels)
        np.testing.assert_array_equal(predicted, self.test_y)

    def test_overlap_and_channel_reordering_rejected(self):
        ids = self.test_ids.copy()
        ids[0] = " train-a "
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.model.transform(self.test, ids, channel_ids=self.channels)
        with self.assertRaisesRegex(ValueError, "identities/order"):
            self.model.predict(self.test, self.test_ids, channel_ids=["R", "C", "L"])

    def test_invalid_input_and_failed_refit(self):
        invalid = self.test.copy()
        invalid[0, 0, 0] = np.nan
        with self.assertRaisesRegex(ValueError, "finite"):
            self.model.transform(invalid, self.test_ids, channel_ids=self.channels)
        with self.assertRaises(ValueError):
            self.model.fit(self.train, self.y, self.train_ids, channel_ids=["L", "L", "R"])
        with self.assertRaises(RuntimeError):
            self.model.predict(self.test, self.test_ids, channel_ids=self.channels)

    def test_zero_variance_epoch_rejected(self):
        invalid = self.test.copy()
        invalid[0] = 1
        with self.assertRaisesRegex(ValueError, "zero-energy"):
            self.model.transform(invalid, self.test_ids, channel_ids=self.channels)


if __name__ == "__main__":
    unittest.main()

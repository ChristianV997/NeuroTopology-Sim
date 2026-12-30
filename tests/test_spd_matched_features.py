"""Synthetic tests for train-only SPD feature maps (no data or network)."""

import unittest
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose

from tools.spd_matched_benchmark.features import fit_feature_map


class FeatureMapTests(unittest.TestCase):
    def test_training_power_of_two_log_units_preserve_small_contrasts(self):
        x = np.array([np.eye(2), np.diag([1. + 1e-14, 1.])])
        for kind, edges in (("log_euclidean", ()), ("sheaf", (((0,), (0, 1)),))):
            base = fit_feature_map(x, kind, edges, normalize_log_scale=True).transform(x)
            for unit in (1e-200, 1e200):
                scaled = x * unit
                mapped = fit_feature_map(scaled, kind, edges, normalize_log_scale=True).transform(scaled)
                self.assertGreater(np.linalg.norm(mapped[1] - mapped[0]), 0)
                assert_allclose(mapped[1] - mapped[0], base[1] - base[0], rtol=.04, atol=1e-16)

    def test_euclidean_and_log_vectorization(self):
        x = np.array([[[2., 1.], [1., 2.]]])
        euclidean = fit_feature_map(x, "euclidean")
        assert_allclose(euclidean.transform(x), [[2, np.sqrt(2), 2]])
        logmap = fit_feature_map(x, "log_euclidean")
        expected = [[np.log(3) / 2, np.log(3) / np.sqrt(2), np.log(3) / 2]]
        assert_allclose(logmap.transform(x), expected, atol=1e-14)
        self.assertIsNone(logmap.reference)

    def test_airm_diagonal_mean_and_train_only(self):
        train = np.array([np.diag([1., 4.]), np.diag([9., 1.])])
        model = fit_feature_map(train, "airm")
        assert_allclose(model.reference, np.diag([3., 2.]), atol=1e-8)
        ref = model.reference
        ref[:] = 0  # Public reference is a copy.
        test = np.array([np.diag([6., 8.])])
        with patch("tools.spd_matched_benchmark.features._karcher_mean",
                   side_effect=AssertionError("test fitting")):
            assert_allclose(model.transform(test), [[np.log(2), 0, np.log(4)]], atol=1e-8)
        assert_allclose(model.reference, np.diag([3., 2.]), atol=1e-8)

    def test_airm_noncommuting_mean_residual(self):
        from tools.spd_matched_benchmark.features import _airm_logs

        x = np.array([[[3., 1.], [1., 2.]], [[1., .2], [.2, 4.]],
                      [[2., -.5], [-.5, 1.]]])
        model = fit_feature_map(x, "airm")
        self.assertLess(np.linalg.norm(_airm_logs(model.reference, x).mean(axis=0)), 1e-8)
        assert_allclose(model.transform(model.reference[None]), 0, atol=1e-12)

    def test_sheaf_restricts_node_log_sections(self):
        x = np.array([[[2., .8, 0.], [.8, 2., .4], [0., .4, 2.]]])
        edges = [((0, 1), (1, 2))]
        model = fit_feature_map(x, "sheaf", edges=edges)
        features = model.transform(x)
        self.assertEqual(features.shape, (1, 7))
        from tools.spd_matched_benchmark.features import _log, _svec

        left = _log(x[:, :2, :2])
        right = _log(x[:, 1:, 1:])
        assert_allclose(features[:, :3], _svec(left))
        assert_allclose(features[:, 3:6], _svec(right))
        assert_allclose(features[:, 6], left[:, 1, 1] - right[:, 0, 0])
        self.assertGreater(abs(features[0, 6]), 1e-4)
        # Canonical channel ordering, independent of order within each group.
        reordered = fit_feature_map(x, "sheaf", edges=[((1, 0), (2, 1))])
        assert_allclose(reordered.transform(x), features)

    def test_large_common_scale_airm(self):
        x = np.array([np.eye(2), np.eye(2)]) * 1e308
        fitted = fit_feature_map(x, "airm")
        assert_allclose(fitted.reference / 1e308, np.eye(2), rtol=1e-12)
        assert_allclose(fitted.transform(x), 0, atol=1e-12)

    def test_invalid_inputs(self):
        good = np.eye(2)[None]
        for bad in (np.ma.array(good), np.array([[[1., 2.], [0., 1.]]]),
                    np.array([[[1., 0.], [0., 0.]]]),
                    np.array([[[1., 0.], [0., -1.]]]),
                    np.array([[[1., 0.], [0., np.nan]]]),
                    np.zeros((0, 2, 2)), np.eye(2), good.astype(complex)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    fit_feature_map(bad, "euclidean")
                with self.assertRaises(ValueError):
                    fit_feature_map(good, "euclidean").transform(bad)
        with self.assertRaises(ValueError):
            fit_feature_map(good, "unknown")
        with self.assertRaises(ValueError):
            fit_feature_map(good, "euclidean").transform(np.eye(3)[None])
        with self.assertRaises(ValueError):
            fit_feature_map(good, "airm", edges=[((0,), (1,))])

    def test_invalid_edges(self):
        x = np.eye(3)[None]
        for edges in ([], [((0,), (1,))], [((0, 1), (0, 1))],
                      [((0, 0), (0, 1))], [((0, 3), (0, 1))],
                      [((0, 1), (1, 2)), ((1, 2), (0, 1))]):
            with self.subTest(edges=edges), self.assertRaises(ValueError):
                fit_feature_map(x, "sheaf", edges=edges)

    def test_mean_failure_is_not_silently_used(self):
        from tools.spd_matched_benchmark.features import _karcher_mean

        with self.assertRaises(RuntimeError):
            _karcher_mean(np.array([np.eye(2), 4 * np.eye(2)]), max_iter=0)


if __name__ == "__main__":
    unittest.main()

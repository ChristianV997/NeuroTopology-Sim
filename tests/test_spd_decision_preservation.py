import unittest
from dataclasses import replace
from pathlib import Path
import runpy

import numpy as np

from tools.spd_decision_preservation import audit, fit_decoder


class SPDDecisionTests(unittest.TestCase):
    def setUp(self):
        self.x = np.array([np.diag([4., 1.]), np.diag([1., 4.])] * 2)
        self.labels = ("a", "b", "a", "b")
        self.channels = ("C1", "C2")
        self.meta = dict(channel_ids=self.channels, reference="average", covariance_units="V2")

    def fit(self, x=None, kind="log_euclidean"):
        return fit_decoder(self.x if x is None else x, self.labels,
                           ("t1", "t1", "t2", "t2"), decoder_id="frozen", kind=kind, **self.meta)

    def score(self, model, x, y, **kw):
        args = dict(measured_channel_ids=self.channels, reconstructed_channel_ids=self.channels,
                    measured_row_ids=("r1", "r2", "r3", "r4"),
                    reconstructed_row_ids=("r1", "r2", "r3", "r4"),
                    reference="average", covariance_units="V2", reconstruction_id="fixture")
        args.update(kw)
        return audit(model, x, y, self.labels, ("p1", "p1", "p1", "p2"), **args)

    def test_frozen_decision_errors_separate_from_mse(self):
        model = self.fit()
        bad = self.x.copy()
        bad[0] = self.x[1]
        result = self.score(model, self.x, bad)
        self.assertAlmostEqual(result["participant_mean"]["flip_rate"], 1 / 6)
        self.assertAlmostEqual(result["participant_mean"]["introduced_error_rate"], 1 / 6)
        self.assertEqual(result["participant_mean"]["corrected_error_rate"], 0.)
        self.assertFalse(result["scientific_pass"])
        self.assertEqual(result["decoder_estimand_version"], "train_scaled_class0_relative_distance_v3")

    def test_identity_all_feature_maps(self):
        for kind in ("euclidean", "log_euclidean", "airm"):
            with self.subTest(kind=kind):
                result = self.score(self.fit(kind=kind), self.x, self.x)
                self.assertEqual(result["participant_mean"]["covariance_mse"], 0.)
                self.assertEqual(result["participant_mean"]["flip_rate"], 0.)

    def test_unit_scaling_euclidean_and_log(self):
        for kind in ("euclidean", "log_euclidean"):
            a, b = self.fit(kind=kind), self.fit(self.x * 1e-12, kind)
            self.assertEqual(a.predict(self.x), b.predict(self.x * 1e-12))

    def test_distances_invariant_under_common_rescaling(self):
        from tools.spd_matched_benchmark.benchmark import _centroid_distances

        test = self.x.copy()
        test[0] = np.diag([3., 1.5])
        for kind in ("euclidean", "log_euclidean", "airm"):
            with self.subTest(kind=kind):
                model = self.fit(kind=kind)
                expected, _ = _centroid_distances(model._map.transform(self.x),
                                                  model._map.transform(test),
                                                  np.array(self.labels), model.classes)
                # Also works with the older absolute-distance parent during stacking.
                expected = expected - expected[:, :1]
                np.testing.assert_allclose(model.distances(test), expected, rtol=1e-12, atol=1e-12)
                for factor in (1e-12, 1e12):
                    scaled = self.fit(self.x * factor, kind)
                    np.testing.assert_allclose(scaled.distances(test * factor), expected,
                                               rtol=1e-10, atol=1e-10)
                    self.assertEqual(scaled.predict(test * factor), model.predict(test))

    def test_far_test_contrasts_survive_cancellation_and_square_overflow(self):
        from tools.spd_matched_benchmark.benchmark import _centroid_distances

        train = np.array([np.diag([1., 1.]), np.diag([2., 1.])] * 2)
        model = self.fit(train, "euclidean")
        for far in (1e20, 1e200):
            test = np.array([np.diag([far, 1.])])
            for factor in (1e-12, 1., 1e12):
                with self.subTest(far=far, factor=factor):
                    scaled = self.fit(train * factor, "euclidean")
                    d = scaled.distances(test * factor)
                    self.assertEqual(d[0, 0], 0.)
                    self.assertTrue(np.isfinite(d).all())
                    self.assertLess(d[0, 1], 0.)
                    self.assertEqual(scaled.predict(test * factor), ("b",))
                    np.testing.assert_allclose(d, model.distances(test), rtol=1e-12)
        # Parent and adapter must agree on class-relative scores at ordinary range.
        test = np.array([np.diag([3., 1.]), np.diag([1., 1.])])
        parent, _ = _centroid_distances(model._map.transform(train), model._map.transform(test),
                                        np.array(self.labels), model.classes)
        np.testing.assert_allclose(model.distances(test), parent - parent[:, :1])

    def test_opposite_extreme_training_offsets_are_halved(self):
        from tools.spd_decision_preservation.audit import _fit_distances

        origin, span, scale, centers, halved = _fit_distances(
            np.array([[-1e308], [1e308]]), ("a", "b"), ("a", "b"))
        self.assertTrue(halved)
        np.testing.assert_array_equal(origin, [-5e307])
        self.assertEqual(span, 1e308)
        self.assertEqual(scale, .25)
        np.testing.assert_array_equal(centers, [[0.], [1.]])

    def test_degenerate_training_distances_are_tied(self):
        model = self.fit(np.repeat(self.x[:1], 4, axis=0), "euclidean")
        np.testing.assert_array_equal(model.distances(self.x), np.zeros((4, 2)))
        self.assertEqual(model.predict(self.x), ("a",) * 4)
        with self.assertRaises(ValueError):
            model.distances(self.x * np.nan)

    def test_sheaf_distances_are_common_scale_invariant(self):
        def fitted(x):
            return fit_decoder(x, self.labels, ("t1", "t1", "t2", "t2"), decoder_id="frozen",
                               kind="sheaf", edges=(((0,), (0, 1)),), **self.meta)

        base = fitted(self.x)
        scaled = fitted(self.x * 1e-12)
        np.testing.assert_allclose(scaled.distances(self.x * 1e-12), base.distances(self.x),
                                   rtol=1e-10, atol=1e-10)
        self.assertEqual(scaled.predict(self.x * 1e-12), base.predict(self.x))

    def test_invalid_numeric_distances_are_rejected(self):
        from tools.spd_decision_preservation.audit import _stable_mean

        for value in (np.nan, np.inf, -np.inf):
            bad = self.x.copy()
            bad[0, 0, 0] = value
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.fit(bad)
                with self.assertRaises(ValueError):
                    self.fit().distances(bad)
                with self.assertRaises(ValueError):
                    _stable_mean([value])
        tiny = self.fit(self.x * 1e-200, "euclidean")
        with self.assertRaisesRegex(ValueError, "distance outside numerical range"):
            tiny.distances(self.x * 1e200)
        with self.assertRaises(ValueError):
            _stable_mean([])

    def test_reject_overlap_metadata_masks_and_nonspd(self):
        model = self.fit()
        for kw in (dict(reference="other"), dict(covariance_units="uV2"),
                   dict(reconstructed_channel_ids=self.channels[::-1])):
            with self.assertRaises(ValueError):
                self.score(model, self.x, self.x, **kw)
        for bad in (np.ma.array(self.x, mask=False), self.x * -1,
                    [np.ma.array(self.x[0]), *self.x[1:]]):
            with self.assertRaises(ValueError):
                self.score(model, self.x, bad)
        with self.assertRaisesRegex(ValueError, "overlap"):
            audit(model, self.x, self.x, self.labels, ["t1"] * 4,
                  measured_channel_ids=self.channels, reconstructed_channel_ids=self.channels,
                  measured_row_ids=("r1", "r2", "r3", "r4"),
                  reconstructed_row_ids=("r1", "r2", "r3", "r4"),
                  reference="average", covariance_units="V2", reconstruction_id="fixture")

    def test_centers_cannot_be_made_writable(self):
        with self.assertRaises(ValueError):
            self.fit()._centers.setflags(write=True)
        with self.assertRaises(ValueError):
            self.fit()._origin.setflags(write=True)
        with self.assertRaises(ValueError):
            self.fit(kind="airm")._map._reference.setflags(write=True)
        with self.assertRaisesRegex(ValueError, "fit_decoder"):
            replace(self.fit(), training_participants=())

    def test_reordered_rows_rejected(self):
        with self.assertRaisesRegex(ValueError, "row IDs"):
            self.score(self.fit(), self.x, self.x[::-1],
                       reconstructed_row_ids=("r4", "r3", "r2", "r1"))

    def test_large_finite_aggregate(self):
        from tools.spd_decision_preservation.audit import _stable_mean
        self.assertEqual(_stable_mean(np.full(100, 1e308)), 1e308)

    def test_small_covariance_error_can_flip_frozen_spd_decisions(self):
        x = np.array([np.diag([1., 1e-4]), np.diag([1., 2e-4])] * 2)
        model = self.fit(x, kind="euclidean")
        flipped = x.copy()
        flipped[:, 1, 1] = x[[1, 0, 3, 2], 1, 1]
        nuisance = x.copy()
        nuisance[:, 0, 0] += .1
        a, b = self.score(model, x, flipped), self.score(model, x, nuisance)
        self.assertLess(a["participant_mean"]["covariance_mse"], b["participant_mean"]["covariance_mse"])
        self.assertEqual(a["participant_mean"]["flip_rate"], 1.)
        self.assertEqual(b["participant_mean"]["flip_rate"], 0.)

    def test_parent_feature_change_selects_adapter_tests(self):
        root = Path(__file__).resolve().parents[1]
        registry = runpy.run_path(str(root / ".github/workflows/round6_experimental_tests.py"))
        selected = registry["select_components"]({"tools/spd_matched_benchmark/features.py"})
        self.assertIn("spd_decision_preservation", selected)





class LargeScaleMSETests(unittest.TestCase):
    def test_nonzero_covariance_error_cannot_report_zero_at_tiny_units(self):
        for scale in (1e-200, 1e-160):
            with self.subTest(scale=scale):
                x = np.array([np.diag([4., 1.]), np.diag([1., 4.])]) * scale
                model = fit_decoder(x, ("a", "b"), ("train-a", "train-b"),
                                    decoder_id="fixture", channel_ids=("C1", "C2"),
                                    reference="average", covariance_units="tiny", kind="euclidean")
                metadata = dict(measured_channel_ids=("C1", "C2"),
                                reconstructed_channel_ids=("C1", "C2"),
                                measured_row_ids=("r1", "r2"), reconstructed_row_ids=("r1", "r2"),
                                reference="average", covariance_units="tiny", reconstruction_id="fixture")
                same = audit(model, x, x, ("a", "b"), ("test-a", "test-b"), **metadata)
                self.assertEqual(same["participant_mean"]["covariance_mse"], 0.)
                y = x.copy()
                y[0, 0, 0] *= 0.5
                with self.assertRaisesRegex(ValueError, "MSE"):
                    audit(model, x, y, ("a", "b"), ("test-a", "test-b"), **metadata)

    def test_representable_mean_square(self):
        x = np.array([np.eye(2), np.diag([2., 1.])])
        model = fit_decoder(x, ("a", "b"), ("t1", "t2"), decoder_id="d",
                            channel_ids=("a", "b"), reference="r", covariance_units="v", kind="euclidean")
        a = np.array([np.eye(2) * 1.5e154])
        b = np.array([np.eye(2)])
        result = audit(model, a, b, ("a",), ("p",), measured_channel_ids=("a", "b"),
                       reconstructed_channel_ids=("a", "b"), measured_row_ids=("r",),
                       reconstructed_row_ids=("r",), reference="r", covariance_units="v", reconstruction_id="z")
        self.assertTrue(np.isfinite(result["participant_mean"]["covariance_mse"]))


if __name__ == "__main__":
    unittest.main()

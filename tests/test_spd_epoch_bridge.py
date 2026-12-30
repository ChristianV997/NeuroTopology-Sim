"""Synthetic-only integration tests for aligned epoch covariance conversion."""

import unittest
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose

from tools.pyriemann_covariance.adapter import shrink_covariances
from tools.spd_epoch_bridge import compare_epoch_loso, epoch_covariances
from tools.spd_matched_benchmark import compare_loso


class EpochBridgeTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(31)
        self.x = rng.normal(size=(18, 4, 32))
        self.labels = ["a", "b"] * 9
        self.people = [f"p{i // 6}" for i in range(18)]
        self.kw = dict(channel_ids=("C1", "C2", "P1", "P2"), reference="average",
                       unit="V", shrinkage=0.1)
        self.edges = (((0, 1, 2), (1, 2, 3)),)

    def test_matches_centered_sample_covariance_and_fixed_shrinkage(self):
        expected = shrink_covariances(np.stack([np.cov(e, ddof=1) for e in self.x]), 0.1)
        assert_allclose(epoch_covariances(self.x, **self.kw), expected, atol=1e-14)

    def test_translation_and_time_permutation_invariance(self):
        before = epoch_covariances(self.x, **self.kw)
        after = epoch_covariances((self.x + np.arange(4)[None, :, None])[..., ::-1], **self.kw)
        assert_allclose(before, after, atol=1e-14)

    def test_large_dc_offsets_preserve_fractional_epoch_means(self):
        # All differences remain exactly representable after adding the DC
        # offsets; the mean of [0, 2, 2] itself is not representable at 1e16.
        x = np.array([[[0., 2., 2.], [0., 2., 0.]],
                      [[2., 0., 2.], [2., 2., 0.]]])
        kw = self.kw | {"channel_ids": ("C1", "C2")}
        expected = epoch_covariances(x, **kw)
        for offset in (1e16, -1e16, np.array([[[1e16], [-1e16]]])):
            with self.subTest(offset=offset):
                actual = epoch_covariances(x + offset, **kw)
                assert_allclose(actual, expected, rtol=1e-14, atol=1e-14)
        # Check the covariance independently on the small, unshifted signal.
        direct = shrink_covariances(np.stack([np.cov(epoch, ddof=1) for epoch in x]), 0.1)
        assert_allclose(expected, direct, rtol=1e-14, atol=1e-14)

    def test_rank_deficiency_is_regularized_but_zero_variance_rejected(self):
        x = np.repeat(self.x[:, :1], 4, axis=1)
        self.assertTrue(np.all(np.linalg.eigvalsh(epoch_covariances(x, **self.kw)) > 0))
        with self.assertRaises(ValueError):
            epoch_covariances(np.ones_like(x), **self.kw)

    def test_invalid_inputs_fail_closed(self):
        for x in (np.ma.array(self.x, mask=False), self.x.astype(complex),
                  np.full_like(self.x, np.nan), self.x[:, :, :1], self.x[:0]):
            with self.subTest(shape=x.shape, dtype=x.dtype), self.assertRaises(ValueError):
                epoch_covariances(x, **self.kw)
        for change in ({"channel_ids": ("C1", "C1", "P1", "P2")},
                       {"channel_ids": ("C1", "C2")}, {"reference": ""},
                       {"unit": " V"}, {"shrinkage": 0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                epoch_covariances(self.x, **(self.kw | change))

    def test_loso_matches_existing_comparison_and_marks_declarations_unverified(self):
        cov = epoch_covariances(self.x, **self.kw)
        expected = compare_loso(cov, self.labels, self.people, edges=self.edges)
        with patch("tools.spd_epoch_bridge.bridge.compare_loso", wraps=compare_loso) as call:
            result = compare_epoch_loso(self.x, self.labels, self.people, edges=self.edges, **self.kw)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(result["comparison"], expected)
        self.assertFalse(result["input_declarations"]["provenance_verified"])
        self.assertFalse(result["scientific_pass"])

    def test_heldout_change_does_not_change_other_epoch_covariances(self):
        before = epoch_covariances(self.x, **self.kw)
        changed = self.x.copy()
        changed[-1] *= 20
        assert_allclose(before[:-1], epoch_covariances(changed, **self.kw)[:-1])

    def test_invalid_loso_not_silently_replaced_with_pooled_fit(self):
        with self.assertRaises(ValueError):
            compare_epoch_loso(self.x, self.labels, ["one"] * len(self.x),
                               edges=self.edges, **self.kw)





class ScaleSafetyTests(unittest.TestCase):
    def test_unrepresentable_covariance_rejected(self):
        x = np.array([[[1e154, -1e154], [-1e154, 1e154]]])
        with self.assertRaises((ValueError, FloatingPointError)):
            epoch_covariances(x, channel_ids=("a", "b"), reference="r", unit="V", shrinkage=.1)


if __name__ == "__main__":
    unittest.main()

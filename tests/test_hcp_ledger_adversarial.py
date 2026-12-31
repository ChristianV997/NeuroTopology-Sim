"""Synthetic regressions for declared HCP identity and frame-clock accounting."""
import unittest

import numpy as np

from tools.hcp_connectomics.ledger import audit_records, pair_releases
from tools.hcp_connectomics.preprocess import prepare_paired_timeseries


def row(release="left", acquisition="a", **changes):
    result = dict(record_id=f"{release}-{acquisition}", participant="p", family="f",
                  visit="v", session="s", run="r", acquisition=acquisition,
                  release=release, pipeline="pipe", modality="MRI",
                  qc="pass", qc_reason="synthetic")
    result.update(changes)
    return result


class LedgerAdversarialTests(unittest.TestCase):
    def test_site_alias_rejected(self):
        result = audit_records([row(site="site１")])
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertIn("INVALID_SITE", {issue["code"] for issue in result["issues"]})

    def test_roster_rejects_unexpected_and_retains_missing_both(self):
        rows = [row(), row("right"), row(acquisition="extra")]
        result = pair_releases(rows, left="left", right="right", left_pipeline="pipe",
                               right_pipeline="pipe", expected_acquisitions=["a", "absent-acq"])
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertEqual(result["unexpected_acquisitions"], ["extra"])
        self.assertEqual(result["counts"], {"PAIRED": 1, "MISSING_BOTH": 1})

    def test_roster_rejects_duplicate_ids(self):
        with self.assertRaises(ValueError):
            pair_releases([row()], left="left", right="right", left_pipeline="pipe",
                          right_pipeline="pipe", expected_acquisitions=["a", "a"])

    def test_large_or_reversed_clock_rejected(self):
        x = np.arange(9, dtype=float).reshape(3, 3)
        binding = dict(acquisition="a", clock="c", parcel_order_digest="d",
                       unit="u", reference="r")
        common = dict(left_fd=np.zeros(3), right_fd=np.zeros(3),
                      left_valid=np.ones(3, dtype=bool), right_valid=np.ones(3, dtype=bool),
                      left_tr=.72, right_tr=.72, retained_frames=3,
                      left_binding=binding, right_binding=binding)
        for ids in (np.array([2**64-1, 0, 1], dtype=np.uint64),
                    np.array([2, 1, 3]), np.array([-1, 0, 1])):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                prepare_paired_timeseries(x, x, left_frame_ids=ids, right_frame_ids=ids, **common)

    def test_distinct_large_clocks_not_equal_after_float_coercion(self):
        x = np.arange(9, dtype=float).reshape(3, 3)
        binding = dict(acquisition="a", clock="c", parcel_order_digest="d",
                       unit="u", reference="r")
        with self.assertRaises(ValueError):
            prepare_paired_timeseries(
                x, x, left_fd=np.zeros(3), right_fd=np.zeros(3),
                left_valid=np.ones(3, dtype=bool), right_valid=np.ones(3, dtype=bool),
                left_frame_ids=np.array([2**53, 2**53+1, 2**53+2], dtype=np.int64),
                right_frame_ids=np.array([2**53, 2**53+2, 2**53+3], dtype=np.uint64),
                left_tr=.72, right_tr=.72, retained_frames=3,
                left_binding=binding, right_binding=binding)


if __name__ == "__main__":
    unittest.main()

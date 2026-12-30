"""Synthetic binding checks for the local SPD decision envelope."""
import copy
import unittest

import numpy as np

from tools.spd_decision_preservation import fit_decoder
from tools.spd_decision_preservation.envelope import audit_bound, verify_bound


class EnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.x = np.array([np.diag([4., 1.]), np.diag([1., 4.])])
        self.model = fit_decoder(self.x, ("a", "b"), ("train1", "train2"),
                                 decoder_id="d", channel_ids=("C1", "C2"),
                                 reference="ref", covariance_units="V2", kind="airm")
        self.meta = dict(measured_channel_ids=("C1", "C2"),
                         reconstructed_channel_ids=("C1", "C2"),
                         measured_row_ids=("r1", "r2"),
                         reconstructed_row_ids=("r1", "r2"),
                         reference="ref", covariance_units="V2", reconstruction_id="recon")
        self.args = (self.model, self.x, self.x, ("a", "b"), ("p1", "p2"))

    def test_roundtrip_and_canonical_layout(self):
        result, envelope = audit_bound(*self.args, **self.meta)
        self.assertFalse(result["scientific_pass"])
        self.assertEqual(verify_bound(*self.args, envelope=envelope, **self.meta), result)
        _, other = audit_bound(self.model, self.x.copy(order="F"), self.x,
                               ("a", "b"), ("p1", "p2"), **self.meta)
        self.assertEqual(envelope, other)

    def test_changed_inputs_even_when_result_unchanged(self):
        _, envelope = audit_bound(*self.args, **self.meta)
        meta = dict(self.meta, measured_row_ids=("s1", "s2"),
                    reconstructed_row_ids=("s1", "s2"))
        with self.assertRaisesRegex(ValueError, "envelope mismatch"):
            verify_bound(*self.args, envelope=envelope, **meta)
        changed = self.x.copy()
        changed[0, 0, 0] += .01
        with self.assertRaisesRegex(ValueError, "envelope mismatch"):
            verify_bound(self.model, self.x, changed, ("a", "b"), ("p1", "p2"),
                         envelope=envelope, **self.meta)

    def test_decoder_and_report_tampering(self):
        _, envelope = audit_bound(*self.args, **self.meta)
        other = fit_decoder(self.x, ("b", "a"), ("train1", "train2"),
                            decoder_id="d", channel_ids=("C1", "C2"),
                            reference="ref", covariance_units="V2", kind="airm")
        with self.assertRaisesRegex(ValueError, "envelope mismatch"):
            verify_bound(other, *self.args[1:], envelope=envelope, **self.meta)
        for key in ("report_sha256", "inputs_sha256", "decoder_sha256"):
            bad = copy.deepcopy(envelope)
            bad[key] = "0" * 64
            with self.assertRaisesRegex(ValueError, "envelope mismatch"):
                verify_bound(*self.args, envelope=bad, **self.meta)

    def test_rejects_misalignment_and_overlap(self):
        with self.assertRaises(ValueError):
            audit_bound(*self.args, **dict(self.meta, reconstructed_row_ids=("r2", "r1")))
        with self.assertRaises(ValueError):
            audit_bound(*self.args[:-1], ("train1", "p2"), **self.meta)


if __name__ == "__main__":
    unittest.main()

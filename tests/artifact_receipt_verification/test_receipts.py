import unittest

from runs.run_record import RunRecordV1
from tools.artifact_receipt_verification import (
    MODE, digest, make_receipt, receipt_bytes, verify_receipt,
)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.record = RunRecordV1(run_id="fixture", scientific_pass=False,
                                  metrics_are_empirical=False, metric_kind=MODE)
        self.artifacts = {"output.json": b"synthetic"}
        self.receipt = make_receipt(self.record, self.artifacts)

    def test_consistency_is_not_execution(self):
        result = verify_receipt(self.record, self.artifacts, self.receipt)
        self.assertFalse(result["execution_verified"])
        self.assertFalse(result["source_authenticity_verified"])
        self.assertEqual(result["firewall_scope"], "verifier_only")
        self.assertFalse(result["externally_pinned"])
        pin = digest(receipt_bytes(self.receipt))
        self.assertTrue(verify_receipt(self.record, self.artifacts, self.receipt,
                                       expected_digest=pin)["externally_pinned"])

    def test_substitution_and_omission(self):
        for artifacts in ({"output.json": b"Synthetic"}, {"other": b"synthetic"}, {}):
            with self.assertRaises(ValueError):
                verify_receipt(self.record, artifacts, self.receipt)
        self.record.run_id = "changed"
        with self.assertRaises(ValueError):
            verify_receipt(self.record, self.artifacts, self.receipt)

    def test_external_pin_and_watermarks(self):
        with self.assertRaises(ValueError):
            verify_receipt(self.record, self.artifacts, self.receipt, expected_digest="0"*64)
        self.record.scientific_pass = True
        with self.assertRaises(ValueError):
            make_receipt(self.record, self.artifacts)

    def test_restricted_profile(self):
        for value in (float("nan"), 0.5, 2**53, {"é": 1}, chr(0xD800)):
            with self.assertRaises((ValueError, UnicodeError)):
                receipt_bytes(value)
        for name in ("../x", "a/b", "", "C:x"):
            with self.assertRaises(ValueError):
                make_receipt(self.record, {name: b"x"})
        with self.assertRaises(ValueError):
            make_receipt(self.record, {"x": bytearray(b"x")})

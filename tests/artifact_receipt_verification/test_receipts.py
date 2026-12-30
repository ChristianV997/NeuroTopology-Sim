import unittest
from copy import deepcopy
from dataclasses import fields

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
        self.assertIsNone(result["digest_matches_supplied_pin"])
        self.assertFalse(result["external_pin_provenance_verified"])
        pin = digest(receipt_bytes(self.receipt))
        self.assertTrue(verify_receipt(self.record, self.artifacts, self.receipt,
                                       expected_digest=pin)["digest_matches_supplied_pin"])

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

    def test_sim_fields_are_bound(self):
        pin = digest(receipt_bytes(self.receipt))
        changes = {
            "mode": "psi", "repo": "synthetic-repo",
            "git_commit": "synthetic-commit", "argv": ["synthetic"],
            "input": {"source": "synthetic"}, "confounds": ["synthetic"],
            "guardrails": {"reviewed": True},
            "h8_falsifiers": [{"status": "synthetic"}], "notes": "synthetic claim",
        }
        for name, value in changes.items():
            with self.subTest(field=name):
                record = deepcopy(self.record)
                setattr(record, name, value)
                with self.assertRaises(ValueError):
                    verify_receipt(record, self.artifacts, self.receipt, expected_digest=pin)

    def test_all_declared_fields_bind(self):
        # Every field participates, including ones not in to_dict().
        from tools.artifact_receipt_verification import make_receipt
        for field in fields(self.record):
            with self.subTest(field=field.name):
                record = deepcopy(self.record)
                value = getattr(record, field.name)
                if field.name in ("scientific_pass", "metrics_are_empirical", "metric_kind"):
                    replacement = None
                elif isinstance(value, dict):
                    replacement = {"synthetic": True}
                elif isinstance(value, list):
                    replacement = ["synthetic"]
                else:
                    replacement = "synthetic changed"
                setattr(record, field.name, replacement)
                with self.assertRaises(ValueError):
                    verify_receipt(record, self.artifacts, self.receipt)

    def test_recomputed_receipt_cannot_replace_pin(self):
        pin = digest(receipt_bytes(self.receipt))
        changed = {"output.json": b"substitution"}
        forged = make_receipt(self.record, changed)
        with self.assertRaises(ValueError):
            verify_receipt(self.record, changed, forged, expected_digest=pin)
        result = verify_receipt(self.record, changed, forged,
                                expected_digest=digest(receipt_bytes(forged)))
        self.assertTrue(result["digest_matches_supplied_pin"])
        self.assertFalse(result["external_pin_provenance_verified"])
        self.assertFalse(result["execution_verified"])
        self.assertFalse(result["scientific_pass"])

    def test_text_is_not_a_scientific_verdict(self):
        self.record.verdict = "SCIENTIFIC_PASS"
        self.record.notes = "synthetic claim of execution"
        receipt = make_receipt(self.record, self.artifacts)
        result = verify_receipt(self.record, self.artifacts, receipt)
        self.assertFalse(result["scientific_pass"])
        self.assertFalse(result["execution_verified"])
        self.assertFalse(result["source_authenticity_verified"])

    def test_restricted_profile(self):
        for value in (float("nan"), 0.5, 2**53, {"é": 1}, chr(0xD800)):
            with self.assertRaises((ValueError, UnicodeError)):
                receipt_bytes(value)
        for name in ("../x", "a/b", "", "C:x"):
            with self.assertRaises(ValueError):
                make_receipt(self.record, {name: b"x"})
        with self.assertRaises(ValueError):
            make_receipt(self.record, {"x": bytearray(b"x")})

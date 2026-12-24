"""Offline synthetic checks for the bounded foundation-model inventory."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.neurotech_benchmark import model_registry as registry


class ModelRegistryTests(unittest.TestCase):
    def test_inventory_is_bounded_and_license_sources_are_separate(self):
        self.assertEqual(set(registry.MODEL_REGISTRY), {
            "zuna", "zuna-1.1", "reve", "eeg-x", "st-eegformer", "mind-eeg", "universal-brain",
            "neurolm", "clef", "celm", "lbm", "labram", "rush",
        })
        for model in registry.MODEL_REGISTRY.values():
            self.assertTrue(model.code_url.startswith("https://"))
            self.assertTrue(model.weights_url.startswith("https://"))
            self.assertTrue(model.license_source.startswith("https://"))
            self.assertEqual(model.overlap_status, "unknown")
            for pin in model.pins:
                self.assertRegex(pin.revision, r"^[0-9a-f]{40}$")
                self.assertRegex(pin.sha256, r"^[0-9a-f]{64}$")
        self.assertEqual(registry.get_model("MIND_EEG").code_license, "mit")
        self.assertEqual(registry.get_model("MIND_EEG").weight_license, "cc-by-nc-4.0")
        self.assertNotEqual(registry.get_model("lbm"), registry.get_model("labram"))
        with self.assertRaises(TypeError):
            registry.MODEL_REGISTRY["other"] = registry.get_model("zuna")
        with self.assertRaises(KeyError):
            registry.get_model("unlisted-model")

    def test_pin_license_and_use_are_all_required(self):
        model = registry.get_model("mind-eeg")
        pin = model.pins[0]
        kwargs = dict(revision=pin.revision, sha256=pin.sha256,
                      accepted_license=model.weight_license, use="academic_noncommercial")
        auth = registry.authorize_weights(model.model_id, **kwargs)
        self.assertEqual(auth.pin, pin)
        self.assertEqual(auth.overlap_status, "unknown")
        for changes in ({"revision": "main"}, {"revision": "0" * 40},
                        {"sha256": "0" * 64}, {"sha256": pin.sha256.upper()},
                        {"accepted_license": model.code_license}, {"use": None},
                        {"use": "commercial"}):
            with self.subTest(changes=changes), self.assertRaises(registry.AuthorizationError):
                registry.authorize_weights(model.model_id, **(kwargs | changes))

    def test_custom_and_unknown_licenses_fail_closed(self):
        model = registry.get_model("reve")
        pin = model.pins[0]
        kwargs = dict(revision=pin.revision, sha256=pin.sha256,
                      accepted_license=model.weight_license, use="academic_noncommercial")
        with self.assertRaises(registry.AuthorizationError):
            registry.authorize_weights("reve", **kwargs)
        self.assertFalse(registry.authorize_weights("reve", **kwargs,
                                                   custom_license_reviewed=True).complete_weight_bundle)
        with self.assertRaises(registry.AuthorizationError):
            registry.authorize_bundle("reve", revision=pin.revision,
                                      sha256_by_filename={pin.filename: pin.sha256},
                                      accepted_license=model.weight_license,
                                      use="academic_noncommercial", custom_license_reviewed=True)
        for model_id in ("eeg-x", "st-eegformer", "clef", "celm", "lbm", "labram"):
            with self.subTest(model_id=model_id), self.assertRaises(registry.AuthorizationError):
                registry.authorize_weights(model_id, revision="a" * 40, sha256="b" * 64,
                                           accepted_license=registry.get_model(model_id).weight_license,
                                           use="academic_noncommercial", custom_license_reviewed=True)

    def test_zuna11_reconstruction_is_distinct_from_original_and_classifier(self):
        original = registry.get_model("zuna")
        model = registry.get_model("zuna-1.1")
        pin, = model.pins
        self.assertEqual(model.weight_license, "apache-2.0")
        self.assertNotEqual(pin.revision, original.pins[0].revision)
        self.assertEqual(pin.sha256, "295fcddb42ab4623dc1346fba12176798d97ab95389c666907e32cbce23f7f33")
        kwargs = dict(revision=pin.revision, accepted_license="apache-2.0", use="commercial")
        result = registry.authorize_bundle("zuna-1.1", sha256_by_filename={pin.filename: pin.sha256}, **kwargs)
        self.assertEqual(tuple(a.pin for a in result), (pin,))
        for hashes in ({pin.filename: original.pins[0].sha256},
                       {"classifier/" + pin.filename: "480bf0292c4e6c857ebff01343774b87cc5d39eec120d0410a559bb7c1e1b0b2"}):
            with self.subTest(hashes=hashes), self.assertRaises(registry.AuthorizationError):
                registry.authorize_bundle("zuna-1.1", sha256_by_filename=hashes, **kwargs)
        with self.assertRaises(registry.AuthorizationError):
            registry.authorize_bundle("zuna", sha256_by_filename={pin.filename: pin.sha256}, **kwargs)
        audit = registry.audit_dataset_overlap("zuna-1.1", "ds005620")
        self.assertEqual(audit.status, "unknown")
        self.assertFalse(audit.independent_evaluation_cleared)

    def test_converted_st_weights_are_not_cleared_by_code_license_or_pin(self):
        model = registry.get_model("st-eegformer")
        pin, = model.pins
        self.assertEqual(model.code_license, "mit")
        self.assertEqual(model.weight_license, "unknown")
        for use in ("academic_noncommercial", "commercial"):
            with self.subTest(use=use), self.assertRaises(registry.AuthorizationError):
                registry.authorize_bundle(model.model_id, revision=pin.revision,
                    sha256_by_filename={pin.filename: pin.sha256}, accepted_license="mit",
                    use=use, custom_license_reviewed=True)

    def test_bundle_requires_exact_filenames_and_hashes(self):
        model = registry.get_model("neurolm")
        hashes = {p.filename: p.sha256 for p in model.pins}
        kwargs = dict(revision=model.pins[0].revision, accepted_license=model.weight_license,
                      use="academic_noncommercial")
        result = registry.authorize_bundle("neurolm", sha256_by_filename=hashes, **kwargs)
        self.assertEqual(tuple(a.pin for a in result), model.pins)
        for invalid in ({}, hashes | {"extra": "a" * 64},
                        dict(zip(hashes, reversed(tuple(hashes.values()))))):
            with self.subTest(invalid=invalid), self.assertRaises(registry.AuthorizationError):
                registry.authorize_bundle("neurolm", sha256_by_filename=invalid, **kwargs)
        with self.assertRaises(registry.AuthorizationError):
            registry.authorize_bundle("rush", sha256_by_filename={}, **kwargs)

    def test_local_bytes_are_verified_without_deserialization_or_network(self):
        data = b"synthetic fixture, not model weights"
        digest = sha256(data).hexdigest()
        pin = registry.ArtifactPin("fixture.bin", "a" * 40, digest)
        model = replace(registry.get_model("zuna"), pins=(pin,))
        with patch.object(registry, "MODEL_REGISTRY", {"zuna": model}), \
             patch("socket.create_connection", side_effect=AssertionError("network forbidden")):
            auth = registry.authorize_weights("zuna", revision=pin.revision, sha256=pin.sha256,
                                              accepted_license=model.weight_license,
                                              use="academic_noncommercial")
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / pin.filename
                path.write_bytes(data)
                registry.verify_local_artifact(path, auth)
                path.write_bytes(data + b"tampered")
                with self.assertRaises(registry.AuthorizationError):
                    registry.verify_local_artifact(path, auth)

    def test_reported_dataset_overlap_is_not_subject_or_checkpoint_proof(self):
        for dataset_id in ("ds005620", "DS005620", "openneuro:ds005620"):
            with self.subTest(dataset_id=dataset_id):
                audit = registry.audit_dataset_overlap("MIND_EEG", dataset_id)
                self.assertEqual(audit.dataset_id, "ds005620")
                self.assertEqual(audit.status, "known_overlap")
                self.assertEqual(audit.granularity, "dataset")
                self.assertEqual(audit.evidence_scope, "reported_model_family_pretraining_corpus")
                self.assertEqual(audit.source_url, "https://arxiv.org/html/2612.24072v1")
                self.assertIn("Table 9", audit.source_locator)
                self.assertEqual(audit.subject_overlap_status, "unknown")
                self.assertEqual(audit.checkpoint_overlap_status, "unknown")
                self.assertFalse(audit.independent_evaluation_cleared)

    def test_table9_openneuro_positives_are_dataset_scoped(self):
        self.assertEqual(len(registry._MIND_TABLE9_OPENNEURO_IDS), 340)
        for dataset_id in ("ds001784", "ds003885", "ds005620", "ds007864", "ds008711"):
            with self.subTest(dataset_id=dataset_id):
                audit = registry.audit_dataset_overlap("mind-eeg", dataset_id)
                self.assertEqual(audit.status, "known_overlap")
                self.assertEqual(audit.source_url, "https://arxiv.org/html/2612.24072v1")
                self.assertEqual(audit.source_locator, f"Section 5, Table 9, {dataset_id} row")
                self.assertEqual(audit.subject_overlap_status, "unknown")
                self.assertEqual(audit.checkpoint_overlap_status, "unknown")
                self.assertFalse(audit.independent_evaluation_cleared)
        for dataset_id in registry._MIND_TABLE9_OPENNEURO_IDS:
            self.assertEqual(registry.audit_dataset_overlap("mind-eeg", dataset_id).status, "known_overlap")

    def test_absence_and_other_models_never_clear_independence(self):
        for model_id, dataset_id in (("mind-eeg", "ds999999"), ("zuna", "ds005620"),
                                     ("mind-eeg", "other-dataset")):
            with self.subTest(model_id=model_id, dataset_id=dataset_id):
                audit = registry.audit_dataset_overlap(model_id, dataset_id)
                self.assertEqual(audit.status, "unknown")
                self.assertIsNone(audit.source_url)
                self.assertIsNone(audit.source_locator)
                self.assertEqual(audit.subject_overlap_status, "unknown")
                self.assertFalse(audit.independent_evaluation_cleared)
        with self.assertRaises(KeyError):
            registry.audit_dataset_overlap("unlisted-model", "ds005620")
        for invalid in (None, "", "ds005620/sub-01", "openneuro:ds00562"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                registry.audit_dataset_overlap("mind-eeg", invalid)

    def test_reve_appendix_openneuro_disclosures_are_model_specific(self):
        self.assertEqual(len(registry._REVE_APPENDIX_B_OPENNEURO_IDS), 55)
        for dataset_id in ("ds001787", "ds003969", "ds005620"):
            with self.subTest(dataset_id=dataset_id):
                audit = registry.audit_dataset_overlap("reve", dataset_id)
                self.assertEqual(audit.status, "known_overlap")
                self.assertEqual(audit.source_url, "https://arxiv.org/html/2510.21585v1")
                self.assertIn(dataset_id, audit.source_locator)
                self.assertEqual(audit.subject_overlap_status, "unknown")
                self.assertFalse(audit.independent_evaluation_cleared)
        for dataset_id in registry._REVE_APPENDIX_B_OPENNEURO_IDS:
            self.assertEqual(registry.audit_dataset_overlap("reve", dataset_id).status, "known_overlap")
        self.assertEqual(registry.audit_dataset_overlap("reve", "ds008836").status, "unknown")


if __name__ == "__main__":
    unittest.main()

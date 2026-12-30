import json
import unittest
from pathlib import Path

from tools.textual_bridge_validator.cli import main
from tools.textual_bridge_validator.validator import (
    AccessDepth,
    BridgeRecord,
    TextualLayer,
    parse_record,
    validate,
)

URL = "https://www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006.than.html"


def qualified(**overrides):
    payload = dict(
        passage_id="SN36.6",
        edition="Access to Insight, BCBS edition",
        translator="Thanissaro Bhikkhu",
        textual_layer=TextualLayer.NIKAYA,
        access_depth=AccessDepth.EXCERPT,
        source_url=URL,
        interpretation="Physical feeling can remain while added mental pain does not.",
        alternative_reading="The full cessation list elsewhere drops feeling only when contact ceases.",
        operational_analogy="A form may store two separate report fields.",
        bridge_assumption="Assumption: the fields are reports, not the textual feeling.",
        prohibited_inference="No identity with a neural or topological quantity.",
        unresolved_questions="No critical-edition parse in this fixture.",
    )
    payload.update(overrides)
    return BridgeRecord(**payload)


def payload(**overrides):
    raw = {
        "passage_id": "SN36.6",
        "edition": "Access to Insight, BCBS edition",
        "translator": "Thanissaro Bhikkhu",
        "textual_layer": "nikaya",
        "access_depth": "excerpt",
        "source_url": URL,
        "interpretation": "Physical feeling can remain while added mental pain does not.",
        "alternative_reading": "A later list drops feeling only after contact ceases.",
        "operational_analogy": "",
        "bridge_assumption": "",
        "prohibited_inference": "Do not equate the feeling with a neural quantity.",
        "unresolved_questions": "No critical edition was opened.",
    }
    raw.update(overrides)
    return raw


class BridgeValidatorTests(unittest.TestCase):
    def test_qualified_declaration_is_not_textual_verification(self):
        record = qualified()
        self.assertEqual(validate(record), ())
        self.assertIs(record.scientific_pass, False)
        self.assertIs(record.asankhata_firewall_intact, True)
        self.assertIs(record.textual_accuracy_verified, False)

    def test_missing_provenance_fails(self):
        errors = validate(qualified(edition="  ", translator=" ", source_url="http://example.invalid"))
        self.assertIn("edition: nonempty text required", errors)
        self.assertIn("translator: nonempty text required", errors)
        self.assertIn("source url does not match the passage catalog", errors)

    def test_lookalike_and_prefix_urls_fail(self):
        stem = "https://www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006"
        samples = [
            stem + "0.than.html",
            stem + ".than.html.attacker",
            "https://www.accesstoinsight.org.evil.com/tipitaka/sn/sn36/sn36.006.than.html",
            "https://user@www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006.than.html",
            URL + "?next=https://evil.example",
            URL + "#fragment",
            "https://www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006.than.html%2Fevil",
            "https://www.accesstoınsight.org/tipitaka/sn/sn36/sn36.006.than.html",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertIn(
                    "source url does not match the passage catalog",
                    validate(qualified(source_url=sample)),
                )

    def test_passage_id_is_exact(self):
        self.assertIn("unknown passage id", validate(qualified(passage_id="SN36.60")))
        self.assertIn("unknown passage id", validate(qualified(passage_id="SN36")))

    def test_objects_are_not_coerced_to_strings(self):
        record, errors = parse_record(payload(edition={"translator": "forged"}, translator=["list"]))
        self.assertIsNone(record)
        self.assertIn("edition: must be a string", errors)
        self.assertIn("translator: must be a string", errors)
        self.assertNotIn("{", " ".join(errors))

    def test_bool_and_status_are_not_coerced(self):
        _, errors = parse_record(payload(scientific_pass=0, textual_accuracy_verified="false"))
        self.assertIn("scientific_pass must remain false", errors)
        self.assertIn("textual accuracy is not verified by this check", errors)

    def test_identity_claim_and_pali_spelling_fail(self):
        errors = validate(qualified(
            operational_analogy="Taṇhā is identical to a precision scalar.",
            bridge_assumption="Assumption: this wording is the rejected case.",
        ))
        self.assertIn("unsupported identity claim", errors)
        self.assertIn(
            "asankhata must not be a model variable",
            validate(qualified(model_variable="Nibbāna")),
        )
        self.assertIn(
            "asankhata must not be a model variable",
            validate(qualified(model_variable="asaṅkhata")),
        )

    def test_ambiguous_identity_wording_fails_but_negation_does_not(self):
        rejected = validate(qualified(
            operational_analogy="Craving amounts to a neural precision weight.",
            bridge_assumption="Assumption: separate reports only.",
        ))
        self.assertIn("unsupported identity claim", rejected)
        allowed = validate(qualified(
            operational_analogy="Craving is not identical to a neural precision weight.",
            bridge_assumption="Assumption: the reports stay separate from any neural quantity.",
        ))
        self.assertNotIn("unsupported identity claim", allowed)

    def test_measure_without_assumption_fails(self):
        errors = validate(qualified(
            operational_analogy="Compare a topological summary with the added pain.",
            bridge_assumption="",
        ))
        self.assertIn("explicit bridge assumption required", errors)

    def test_nikaya_layer_rejects_commentary_terms(self):
        self.assertIn(
            "conflated textual layers",
            validate(qualified(interpretation="The sutta's bhavaṅga is the luminous mind.")),
        )
        self.assertIn(
            "conflated textual layers",
            validate(qualified(interpretation="The commentary already settled this sentence.")),
        )
        commentary = qualified(
            textual_layer=TextualLayer.COMMENTARY,
            interpretation="A commentarial note reads this as bhavanga, which the sutta does not say.",
        )
        self.assertEqual(validate(commentary), ())

    def test_governance_cannot_be_promoted(self):
        self.assertIn("scientific_pass must remain false", validate(qualified(scientific_pass=True)))
        self.assertIn("firewall must remain intact", validate(qualified(asankhata_firewall_intact=False)))
        self.assertIn(
            "numeric status must remain diagnostic float only",
            validate(qualified(numeric_status="VALIDATED")),
        )

    def test_cli_fixture_stays_structural(self):
        path = Path(__file__).resolve().parents[2] / "tools" / "textual_bridge_validator" / "fixtures" / "qualified_sn36.json"
        self.assertEqual(main([str(path), "--json"]), 0)
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("translation", json.dumps(raw).lower())


if __name__ == "__main__":
    unittest.main()

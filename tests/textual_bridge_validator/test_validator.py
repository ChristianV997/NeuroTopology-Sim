import json
import unittest
from pathlib import Path

from tools.textual_bridge_validator.cli import main
from tools.textual_bridge_validator.validator import (
    AccessDepth,
    BridgeRecord,
    TextualLayer,
    validate,
)


def qualified(**overrides):
    payload = dict(
        passage_id="SN36.6",
        edition="Thanissaro Bhikkhu",
        textual_layer=TextualLayer.NIKAYA,
        access_depth=AccessDepth.EXCERPT,
        source_url="https://www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006.than.html",
        interpretation="Physical feeling can remain while added mental pain does not.",
        alternative_reading="The full cessation list elsewhere drops feeling only when contact ceases.",
        operational_analogy="A form may store two separate report fields.",
        bridge_assumption="Assumption: the fields are reports, not the textual feeling.",
        prohibited_inference="No identity with a neural or topological quantity.",
        unresolved_questions="No critical-edition parse in this fixture.",
    )
    payload.update(overrides)
    return BridgeRecord(**payload)


class BridgeValidatorTests(unittest.TestCase):
    def test_qualified_analogy_is_structural_only(self):
        record = qualified()
        self.assertEqual(validate(record), ())
        self.assertIs(record.scientific_pass, False)
        self.assertIs(record.asankhata_firewall_intact, True)

    def test_missing_provenance_fails(self):
        errors = validate(qualified(edition="  ", source_url="http://example.invalid"))
        self.assertIn("edition/translator required", errors)
        self.assertIn("https source url required", errors)

    def test_unknown_passage_fails(self):
        self.assertIn("unknown passage id", validate(qualified(passage_id="DN99")))

    def test_identity_claim_fails(self):
        errors = validate(qualified(
            operational_analogy="Craving is identical to a precision scalar in the neural model.",
            bridge_assumption="Assumption: this wording is the case being rejected.",
        ))
        self.assertIn("unsupported identity claim", errors)

    def test_measure_without_assumption_fails(self):
        errors = validate(qualified(
            operational_analogy="Compare a neural report channel with the added pain.",
            bridge_assumption="",
        ))
        self.assertIn("explicit bridge assumption required", errors)

    def test_nikaya_layer_rejects_commentary_terms(self):
        errors = validate(qualified(
            interpretation="The sutta's bhavanga is the luminous mind.",
        ))
        self.assertIn("conflated textual layers", errors)

    def test_asankhata_cannot_be_a_variable(self):
        errors = validate(qualified(model_variable="asankhata"))
        self.assertIn("asankhata must not be a model variable", errors)

    def test_governance_cannot_be_promoted(self):
        self.assertIn("scientific_pass must remain false", validate(qualified(scientific_pass=True)))
        self.assertIn("firewall must remain intact", validate(qualified(asankhata_firewall_intact=False)))
        self.assertIn(
            "numeric status must remain diagnostic float only",
            validate(qualified(numeric_status="VALIDATED")),
        )

    def test_cli_fixture(self):
        path = Path(__file__).resolve().parents[2] / "tools" / "textual_bridge_validator" / "fixtures" / "qualified_sn36.json"
        self.assertEqual(main([str(path), "--json"]), 0)


if __name__ == "__main__":
    unittest.main()

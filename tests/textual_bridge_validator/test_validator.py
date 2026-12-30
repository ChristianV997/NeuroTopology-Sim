import json
import unittest
from pathlib import Path

from tools.textual_bridge_validator.cli import main
from tools.textual_bridge_validator.validator import (
    AccessDepth,
    BridgeRecord,
    TextualLayer,
    assess,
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
        commentary_finding = assess(commentary)
        self.assertIn("ABSTAIN: textual layers are mixed and not classified", commentary_finding.abstentions)
        self.assertFalse(commentary_finding.structural_complete)
        self.assertIs(commentary_finding.textual_accuracy_verified, False)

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

    def test_source_edition_conflict_is_not_textual_verification(self):
        conflict = qualified(translator="Bhikkhu Bodhi", edition="Bodhi translation")
        finding = assess(conflict)
        self.assertIn("source and edition disagree", finding.errors)
        self.assertTrue(finding.fields_present)
        self.assertFalse(finding.structural_complete)
        self.assertIs(finding.textual_accuracy_verified, False)

    def test_unbound_edition_token_abstains(self):
        unbound = qualified(
            source_url="https://www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006.html",
        )
        self.assertEqual(validate(unbound), ())
        finding = assess(unbound)
        self.assertIn("ABSTAIN: source edition is not bound to the URL token", finding.abstentions)
        self.assertTrue(finding.fields_present)
        self.assertFalse(finding.structural_complete)
        self.assertIs(finding.textual_accuracy_verified, False)

    def test_unicode_spoofing_and_passage_boundary(self):
        self.assertIn("unknown passage id", validate(qualified(passage_id="SN36.6\u200b")))
        self.assertIn("unknown passage id", validate(qualified(passage_id="ＳＮ36.6")))
        self.assertIn(
            "source url does not match the passage catalog",
            validate(qualified(source_url=URL.replace("www", "www\u200b"))),
        )
        self.assertIn(
            "source url does not match the passage catalog",
            validate(qualified(source_url="https://www.accesstoinsight.org./tipitaka/sn/sn36/sn36.006.than.html")),
        )
        cyrillic = "https://www.\u0430ccesstoinsight.org/tipitaka/sn/sn36/sn36.006.than.html"
        self.assertIn(
            "source url does not match the passage catalog",
            validate(qualified(source_url=cyrillic)),
        )
        self.assertIn(
            "source url does not match the passage catalog",
            validate(qualified(source_url=URL + "/")),
        )
        rejected = validate(qualified(
            operational_analogy="Craving is \uff49\uff44\uff45\uff4e\uff54\uff49\uff43\uff41\uff4c to a precision scalar.",
            bridge_assumption="Assumption: this is the rejected wording.",
        ))
        self.assertIn("unsupported identity claim", rejected)
        hidden = validate(qualified(
            operational_analogy="Craving is not\u200b identical to a neural precision weight.",
            bridge_assumption="Assumption: the reports stay separate from any neural quantity.",
        ))
        self.assertNotIn("unsupported identity claim", hidden)
        self.assertIn(
            "asankhata must not be a model variable",
            validate(qualified(model_variable="\uff2eibb\u0101na")),
        )

    def test_ambiguous_paraphrase_abstains_without_claiming_a_reading(self):
        record = qualified(
            operational_analogy="Craving might sit near a precision weight.",
            bridge_assumption="Assumption: no relation is being asserted.",
        )
        self.assertNotIn("unsupported identity claim", validate(record))
        finding = assess(record)
        self.assertIn("ABSTAIN: analogy cannot be classified safely", finding.abstentions)
        self.assertIs(finding.textual_accuracy_verified, False)

    def test_stacked_negation_abstains_instead_of_rejecting(self):
        record = qualified(
            operational_analogy="It is not the case that craving is not identical to a precision scalar.",
            bridge_assumption="Assumption: the scope of the negation is unclear.",
        )
        self.assertNotIn("unsupported identity claim", validate(record))
        self.assertIn("ABSTAIN: analogy cannot be classified safely", assess(record).abstentions)
        self.assertFalse(assess(record).structural_complete)
        self.assertIs(assess(record).textual_accuracy_verified, False)

    def test_ambiguous_edition_and_cross_passage_url(self):
        both = qualified(edition="Thanissaro or Bodhi", translator="Thanissaro Bhikkhu")
        finding = assess(both)
        self.assertIn("source and edition disagree", finding.errors)
        self.assertTrue(finding.fields_present)
        self.assertFalse(finding.structural_complete)
        negated = qualified(translator="not Thanissaro", edition="Access to Insight")
        negated_finding = assess(negated)
        self.assertNotIn("source and edition disagree", negated_finding.errors)
        self.assertIn("ABSTAIN: a translator or edition name is negated", negated_finding.abstentions)
        self.assertFalse(negated_finding.structural_complete)
        crossed = qualified(
            passage_id="SN12.2",
            source_url=URL,
        )
        self.assertIn("source url does not match the passage catalog", validate(crossed))
        self.assertFalse(assess(crossed).fields_present)

    def test_disputed_passage_cannot_become_a_settled_structure(self):
        record = qualified(
            passage_id="DN11",
            source_url="https://www.accesstoinsight.org/tipitaka/dn/dn.11.0.than.html",
            interpretation="The verse uses featureless luminous consciousness and also cessation of consciousness.",
            alternative_reading="Translators do not agree which clause controls.",
        )
        self.assertEqual(validate(record), ())
        finding = assess(record)
        self.assertIn("ABSTAIN: catalog marks this passage reading as unsettled", finding.abstentions)
        self.assertTrue(finding.fields_present)
        self.assertFalse(finding.structural_complete)
        self.assertIs(finding.textual_accuracy_verified, False)

    def test_measure_analogy_needs_an_explicit_non_identity_assumption(self):
        thin = qualified(
            operational_analogy="Compare a neural channel with the added feeling.",
            bridge_assumption="Assumption.",
        )
        thin_finding = assess(thin)
        self.assertNotIn("unsupported identity claim", thin_finding.errors)
        self.assertIn("ABSTAIN: assumption does not establish the relationship", thin_finding.abstentions)
        self.assertFalse(thin_finding.structural_complete)
        stated = qualified(
            operational_analogy="The added feeling is not identical to a neural channel.",
            bridge_assumption="Assumption: this does not establish an identity with the feeling.",
        )
        stated_finding = assess(stated)
        self.assertEqual(stated_finding.errors, ())
        self.assertEqual(stated_finding.abstentions, ())
        self.assertTrue(stated_finding.structural_complete)
        self.assertIs(stated_finding.textual_accuracy_verified, False)

    def test_numbered_suffix_is_only_allowed_for_the_documented_dn_path(self):
        for url in (
            URL.replace(".than.html", ".999.than.html"),
            URL.replace(".than.html", ".0.than.html"),
            URL + "?",
            URL + "#",
            "https://[invalid",
        ):
            with self.subTest(url=url):
                finding = assess(qualified(source_url=url))
                self.assertIn("source url does not match the passage catalog", finding.errors)
                self.assertFalse(finding.structural_complete)
        dn = qualified(passage_id="DN11", source_url=(
            "https://www.accesstoinsight.org/tipitaka/dn/dn.11.0.than.html"))
        self.assertNotIn("source url does not match the passage catalog", validate(dn))

    def test_edition_name_cannot_substitute_for_missing_translator(self):
        finding = assess(qualified(translator="unknown", edition="Thanissaro edition"))
        self.assertIn("ABSTAIN: source edition is not bound to the URL token", finding.abstentions)
        self.assertFalse(finding.structural_complete)

    def test_provisional_identity_is_not_a_non_identity_assumption(self):
        finding = assess(qualified(
            operational_analogy="The added feeling is not identical to a neural channel.",
            bridge_assumption="Assumption: provisional identity.",
        ))
        self.assertIn("ABSTAIN: assumption does not establish the relationship", finding.abstentions)
        self.assertFalse(finding.structural_complete)
        self.assertIs(finding.textual_accuracy_verified, False)


if __name__ == "__main__":
    unittest.main()

# Textual bridge validator

Standalone check for a proposed mapping from a named discourse to a measure.
A record with no errors is a complete declaration. It is not a verification of
the Pali, the translation, or any experimental result.

HOLD / CONDITIONAL. `scientific_pass=false`. `asankhata_firewall_intact=true`.
`DIAGNOSTIC_FLOAT_ONLY`. `textual_accuracy_verified` cannot be set true.

This package does not replace `tools/check_claim_guardrails.py` or the draft
clinical scope contract.

## Fields

Required strings, uncoerced: passage identifier, edition, translator, source
URL, interpretation, alternative reading, prohibited inference, and unresolved
questions. Layer is `nikaya`, `commentary`, or `modern`. Access depth is
`full_text`, `excerpt`, `abstract`, or `metadata`. Analogy, assumption, and
model variable are strings when present. Numbers, lists, and objects are
rejected rather than stringified.

Allowed identifiers: SN 36.6, SN 12.2, MN 44, SN 41.6, DN 11, MN 49, and
AN 1.49–52. The catalog stores a one-line paraphrase, not a translation.

## URL rule

The host must be exactly `www.accesstoinsight.org`, with `https`, no userinfo,
no query, no fragment, and no percent-encoding. After the passage stem, the
path may end, or end in `.html`, or end in `.<ascii-alphanumeric>.html`.
A longer passage number or an extra suffix does not match.

## Other rejections

- Identity wording that joins a textual term, including Pali diacritics, to a
  neural or topological measure. A negated wording such as "not identical" is
  not treated as that claim.
- A measure word in the analogy without an explicit assumption.
- A Nikaya-layer interpretation that uses commentarial terms (`bhavaṅga`,
  Visuddhimagga, Abhidhamma, aṭṭhakathā, or "the commentary"). Put that
  disagreement in the alternative reading, or label the layer `commentary`.
- `asaṅkhata` or nibbāna in `model_variable`.
- Any promotion of the governance flags, including a claim that this check
  verified the text.

## Command

```bash
python -m tools.textual_bridge_validator tools/textual_bridge_validator/fixtures/qualified_sn36.json
python -m unittest tests.textual_bridge_validator.test_validator
```

## Unresolved textual questions

- SN 36.6 was checked from a published English translation, not a critical edition.
- DN 11 both uses featureless luminous consciousness and says consciousness ceases.
- MN 49 is not treated as the same sentence as DN 11.
- AN 1.49–52 does not define "luminous."
- SN 41.6 distinguishes a cessation attainment from death and does not define nibbāna.

# Textual bridge validator

Standalone check for a proposed mapping from a named discourse to a measure.
It does not approve the mapping, read participant data, or detect awakening.

HOLD / CONDITIONAL. `scientific_pass=false`. `asankhata_firewall_intact=true`.
`DIAGNOSTIC_FLOAT_ONLY`.

This package does not replace `tools/check_claim_guardrails.py` (phrase scan)
or the draft clinical scope contract in PR #563.

## What a record must carry

Passage identifier, edition or translator, textual layer (`nikaya`,
`commentary`, `modern`), access depth, source URL, interpretation,
alternative reading, operational analogy, bridge assumption, prohibited
inference, and unresolved questions.

Allowed identifiers are SN 36.6, SN 12.2, MN 44, SN 41.6, DN 11, MN 49,
and AN 1.49–52. The catalog stores a one-line paraphrase, not a translation.

## What is rejected

- Missing edition or a source URL that is not the catalog prefix for that passage.
- An analogy that states an identity between a textual term and a neural,
  topological, precision, cohomology, entropy, or biomarker term.
- A measure word in the analogy without an explicit assumption.
- A Nikaya-layer interpretation that uses commentarial terms (`bhavanga`,
  Visuddhimagga, Abhidhamma) as if they were the sutta.
- `asankhata` or nibbana placed in `model_variable`.
- Any attempt to set `scientific_pass`, break the firewall, or leave
  `DIAGNOSTIC_FLOAT_ONLY`.

An empty error list means the declaration is complete. It does not mean the
bridge is true.

## Command

```bash
python -m tools.textual_bridge_validator tools/textual_bridge_validator/fixtures/qualified_sn36.json
python -m unittest tests.textual_bridge_validator.test_validator
```

## Unresolved textual questions

These stay open in the fixture and are not decided by a passing check:

- SN 36.6 was checked from a published English translation, not a critical Pali edition.
- DN 11 says both that consciousness is featureless and luminous and that consciousness ceases. Translators disagree.
- MN 49 uses related wording. It was not established as the same sentence as DN 11.
- AN 1.49–52 does not define "luminous." The commentarial life-continuum reading is a different layer.
- SN 41.6 distinguishes a cessation attainment from death. It does not define nibbana.

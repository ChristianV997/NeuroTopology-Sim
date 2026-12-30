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

The host must be exactly `www.accesstoinsight.org` in the authority, with
`https`, no userinfo, no port, no query, no fragment, no percent-encoding, and
no character outside printable ASCII. A trailing dot, a zero-width character,
or a lookalike letter fails. After the passage stem, the path may end, end in
`.html`, or end in `.<ascii-alphanumeric>.html`. Only DN 11 also permits the
`.0.<translator>.html` form. A longer passage number or an extra suffix does not match. `SN36.6` does not match `SN36.60` or a passage id
with an invisible character.

A known filename token (`than`, `bodh`, `wlsh`), including after the Access to
Insight `.0.` segment used by DN 11, must name the same person as the
translator field and any named person in the edition field. An edition name
alone cannot bind an unknown translator. "Thanissaro or Bodhi" disagrees with one token.
"not Thanissaro" is `ABSTAIN`, not a match. A bare `.html` path, or an
unrecognized token, is also `ABSTAIN`.

## Classification, not a canonical reading

Word lists are a brittle screen. They do not prove what a sentence means and
they do not establish a Nikaya, commentarial, or modern reading. The result is
one of:

- `allow` — no identity wording was detected after a single clear negation is set aside
- `reject` — the screen found identity wording, or an unconditioned term in the analogy
- `ABSTAIN` — a textual term and a measure term co-occur without a clear
  relation, a bare `=` is used, or more than one negation makes the scope unsafe

`fields_present` means the required strings, catalog identifier, and URL shape
are present. `structural_complete` also requires a bound translator token, an
unmixed layer, a classifiable analogy, and, where a measure word appears, an
assumption that says the mapping is not an identity. Neither flag verifies the
text. `textual_accuracy_verified` stays false. Disputed catalog rows (DN 11,
MN 49, AN 1.49–52) always abstain. That label records the project's earlier
audit, not a canonical ruling. Exit 0 is only the narrow structural case.
Exit 3 means the lexical screen abstained.

## False positives and false negatives

False positives the screen can still raise:

- An unconditioned word is rejected even in a sentence that denies it, when
  there is only one negation.
- `nothing but` and `amounts to` are treated as identity wording whenever a
  textual root and a measure word are also present.
- Naming two known translators in the edition and translator fields conflicts
  with a single filename token even if one of the names is incidental.

False negatives the screen can still miss:

- A synonym outside the word list, such as "thirst" for craving, can pass.
- A novel paraphrase with neither a listed identity phrase nor both a listed
  textual root and a listed measure word can pass.
- Clearing one exact negation phrase does not understand grammar. The lists are
  not a parser.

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

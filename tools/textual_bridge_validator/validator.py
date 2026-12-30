"""Offline textual-to-measure boundary checks. Not an attainment or science result."""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from urllib.parse import urlsplit


class TextualLayer(str, Enum):
    NIKAYA = "nikaya"
    COMMENTARY = "commentary"
    MODERN = "modern"


class AccessDepth(str, Enum):
    FULL_TEXT = "full_text"
    EXCERPT = "excerpt"
    ABSTRACT = "abstract"
    METADATA = "metadata"


# Identifiers and brief paraphrases only. Not a translation and not a measure.
PASSAGE_CATALOG: dict[str, dict[str, str]] = {
    "SN36.6": {
        "paraphrase": "A bodily feeling can remain while an added mental pain does not.",
        "path_stem": "/tipitaka/sn/sn36/sn36.006",
        "reading": "qualified",
    },
    "SN12.2": {
        "paraphrase": "Feeling is a condition for craving, and craving for clinging.",
        "path_stem": "/tipitaka/sn/sn12/sn12.002",
        "reading": "qualified",
    },
    "MN44": {
        "paraphrase": "Clinging is desire and passion toward the aggregates, not the aggregates themselves.",
        "path_stem": "/tipitaka/mn/mn.044",
        "reading": "qualified",
    },
    "SN41.6": {
        "paraphrase": "In that cessation attainment, life is not ended and heat is not said to dissipate.",
        "path_stem": "/tipitaka/sn/sn41/sn41.006",
        "reading": "qualified",
    },
    "DN11": {
        "paraphrase": "A disputed verse says consciousness is featureless and luminous, and also that consciousness ceases.",
        "path_stem": "/tipitaka/dn/dn.11",
        "reading": "disputed",
    },
    "MN49": {
        "paraphrase": "Consciousness without surface is not said to be experienced through the elements or the all.",
        "path_stem": "/tipitaka/mn/mn.049",
        "reading": "disputed",
    },
    "AN1.49-52": {
        "paraphrase": "The mind is called luminous and is defiled by incoming defilements.",
        "path_stem": "/tipitaka/an/an01/an01.049",
        "reading": "disputed",
    },
}

_ALLOWED_HOST = "www.accesstoinsight.org"
_REQUIRED_STRINGS = (
    "passage_id",
    "edition",
    "translator",
    "source_url",
    "interpretation",
    "alternative_reading",
    "prohibited_inference",
    "unresolved_questions",
)
_OPTIONAL_STRINGS = ("operational_analogy", "bridge_assumption", "model_variable")
_ALLOWED_FIELDS = set(_REQUIRED_STRINGS + _OPTIONAL_STRINGS + (
    "textual_layer",
    "access_depth",
    "scientific_pass",
    "asankhata_firewall_intact",
    "numeric_status",
    "posture",
    "textual_accuracy_verified",
))
_IDENTITY_MARKERS = (
    "identical",
    "equals",
    "equal to",
    "same as",
    "equivalent",
    "amounts to",
    "reduces to",
    "nothing but",
    "stands for",
    "is basically",
    "==",
    "≡",
)
_NEGATIONS = (
    "is not identical",
    "isn't identical",
    "not identical",
    "not the same as",
    "not equal to",
    "not equivalent",
    "does not amount to",
    "doesn't amount to",
    "rather than",
)
_MEASURE_MARKERS = (
    "precision",
    "cohomology",
    "nullspace",
    "entropy",
    "metabolic",
    "eeg",
    "betti",
    "winding",
    "hessian",
    "biomarker",
    "neural",
    "topological",
)
_TEXTUAL_ROOTS = (
    "feeling",
    "craving",
    "clinging",
    "cessation",
    "nibbana",
    "dukkha",
    "tanha",
    "upadana",
    "vinnana",
    "luminous",
)
_COMMENTARY_MARKERS = (
    "bhavanga",
    "visuddhimagga",
    "abhidhamma",
    "atthakatha",
    "the commentary",
    "commentarial",
)
_ASSUMPTION_HEDGES = (
    "not an identity",
    "not identical",
    "does not establish an identity",
    "do not establish an identity",
    "not the same",
)
_UNCONDITIONED = ("asankhata", "nibbana", "unconditioned")


@dataclass(frozen=True)
class BridgeRecord:
    """A proposed text-to-measure note. Validation does not verify the text."""

    passage_id: str
    edition: str
    translator: str
    textual_layer: TextualLayer
    access_depth: AccessDepth
    source_url: str
    interpretation: str
    alternative_reading: str
    operational_analogy: str
    bridge_assumption: str
    prohibited_inference: str
    unresolved_questions: str
    model_variable: str = ""
    scientific_pass: bool = False
    asankhata_firewall_intact: bool = True
    numeric_status: str = "DIAGNOSTIC_FLOAT_ONLY"
    posture: str = "HOLD / CONDITIONAL"
    textual_accuracy_verified: bool = False


def _fold(value: str) -> str:
    """Map compatibility forms, then drop diacritics and invisible characters.

    The result is only a lookup key. It is not a canonical Romanization.
    """
    compatible = unicodedata.normalize("NFKC", value)
    decomposed = unicodedata.normalize("NFKD", compatible)
    kept = []
    for char in decomposed:
        if unicodedata.category(char) in {"Mn", "Cf"}:
            continue
        kept.append(char)
    return "".join(kept).casefold()


def _nonempty(value: str) -> bool:
    return bool(value.strip())


def _strip_negations(folded: str) -> str:
    for phrase in _NEGATIONS:
        folded = folded.replace(phrase, " ")
    return folded


_EDITION_PEOPLE = {
    "thanissaro": "thanissaro",
    "walshe": "walshe",
    "bodhi": "bodhi",
    "wlsh": "walshe",
    "than": "thanissaro",
    "bodh": "bodhi",
}


def _words(text: str) -> tuple[str, ...]:
    folded = _fold(text)
    words: list[str] = []
    token: list[str] = []
    for char in folded:
        if char.isascii() and char.isalpha():
            token.append(char)
        elif token:
            words.append("".join(token))
            token = []
    if token:
        words.append("".join(token))
    return tuple(words)


def _named_people(*parts: str) -> tuple[set[str], bool]:
    """Return named people and whether a person-name is negated or doubled unclearly."""
    found: set[str] = set()
    ambiguous = False
    for part in parts:
        words = _words(part)
        for index, word in enumerate(words):
            person = _EDITION_PEOPLE.get(word)
            if person is None:
                continue
            if index > 0 and words[index - 1] == "not":
                ambiguous = True
                continue
            found.add(person)
    return found, ambiguous


def _negation_hits(folded: str) -> int:
    count = folded.count(" not ") + folded.count(" isn't ")
    count += folded.count(" cannot ") + folded.count(" can't ")
    if folded.startswith("not "):
        count += 1
    return count


def classify_analogy(text: str) -> str:
    """Heuristic label only. This is not a reading of the Pali.

    Returns "allow", "reject", or "abstain".
    """
    if type(text) is not str or not text.strip():
        return "allow"
    folded = _fold(text)
    textual = any(root in folded for root in _TEXTUAL_ROOTS)
    measured = any(marker in folded for marker in _MEASURE_MARKERS)
    unconditioned = any(token in folded for token in _UNCONDITIONED)
    if _negation_hits(folded) >= 2 and ((textual and measured) or unconditioned):
        return "abstain"
    if unconditioned:
        return "reject"
    stripped = _strip_negations(folded)
    if any(marker in stripped for marker in _IDENTITY_MARKERS) and textual and measured:
        return "reject"
    if textual and measured and "=" in stripped and "==" not in folded:
        return "abstain"
    if textual and measured and stripped == folded:
        return "abstain"
    return "allow"


def _has_identity(text: str) -> bool:
    return classify_analogy(text) == "reject"


def _promotes_unconditioned(text: str) -> bool:
    folded = _fold(text)
    return any(token in folded for token in _UNCONDITIONED)


def _maps_to_measure(text: str) -> bool:
    folded = _fold(text)
    return any(marker in folded for marker in _MEASURE_MARKERS)


def _path_rest_ok(rest: str, passage_id: str) -> bool:
    if rest in ("", ".html"):
        return True
    if not rest.endswith(".html") or not rest.startswith("."):
        return False
    parts = rest[1:-5].split(".")
    if len(parts) == 1:
        token = parts[0]
        return bool(token) and token.isascii() and token.isalnum()
    if len(parts) == 2:
        number, token = parts
        return (passage_id == "DN11" and number == "0" and bool(token)
                and token.isascii() and token.isalpha())
    return False


def _url_matches(passage_id: str, url: str) -> bool:
    catalog = PASSAGE_CATALOG.get(passage_id)
    if catalog is None or any(ord(ch) < 33 or ord(ch) > 126 for ch in url):
        return False
    if any(token in url for token in ("%", "\\", "@", "?", "#")):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https" or parts.username or parts.password:
        return False
    if parts.query or parts.fragment or parts.netloc != _ALLOWED_HOST:
        return False
    stem = catalog["path_stem"]
    if not parts.path.startswith(stem):
        return False
    return _path_rest_ok(parts.path[len(stem):], passage_id)



def _url_token(record: BridgeRecord) -> str | None:
    if record.passage_id not in PASSAGE_CATALOG or not _url_matches(record.passage_id, record.source_url):
        return None
    stem = PASSAGE_CATALOG[record.passage_id]["path_stem"]
    rest = urlsplit(record.source_url).path[len(stem):]
    if rest in ("", ".html"):
        return ""
    return rest[1:-5].split(".")[-1].casefold()


def _source_edition_status(record: BridgeRecord) -> str:
    """Return match, conflict, abstain, or skip. Not a claim about the edition's accuracy."""
    token = _url_token(record)
    if token is None:
        return "skip"
    person = _EDITION_PEOPLE.get(token)
    named, ambiguous = _named_people(record.translator, record.edition)
    if token == "" or person is None or not named or ambiguous:
        return "abstain"
    if named != {person}:
        return "conflict"
    translator, _ = _named_people(record.translator)
    if translator != {person}:
        return "abstain"
    return "match"


@dataclass(frozen=True)
class Assessment:
    """A filled form is not a settled reading and not textual accuracy."""

    errors: tuple[str, ...]
    abstentions: tuple[str, ...]
    structural_complete: bool
    fields_present: bool = False
    textual_accuracy_verified: bool = False


_NONSTRUCTURAL = {
    "unsupported identity claim",
    "bridge assumption must not assert identity",
    "source and edition disagree",
    "conflated textual layers",
}


def _assumption_relation(analogy: str, assumption: str) -> str:
    if not _maps_to_measure(analogy):
        return "allow"
    folded = _fold(assumption)
    if "assumption" not in folded or not assumption.strip():
        return "missing"
    if classify_analogy(assumption) != "allow":
        return "abstain"
    if not any(hedge in folded for hedge in _ASSUMPTION_HEDGES):
        return "abstain"
    return "allow"


def _layer_relation(record: BridgeRecord) -> str:
    if type(record.textual_layer) is not TextualLayer:
        return "skip"
    if type(record.interpretation) is not str or type(record.operational_analogy) is not str:
        return "skip"
    blob = _fold(record.interpretation + " " + record.operational_analogy)
    commentary = any(marker in blob for marker in _COMMENTARY_MARKERS)
    cites_early = "nikaya" in blob or "the sutta" in blob
    if record.textual_layer is TextualLayer.NIKAYA and commentary:
        return "conflict"
    if record.textual_layer is not TextualLayer.NIKAYA and commentary and cites_early:
        return "abstain"
    return "allow"


def assess(record: BridgeRecord) -> Assessment:
    errors = validate(record)
    abstentions: list[str] = []
    if type(record) is BridgeRecord:
        catalog = PASSAGE_CATALOG.get(record.passage_id)
        if catalog is not None and catalog.get("reading") == "disputed":
            abstentions.append("ABSTAIN: catalog marks this passage reading as unsettled")
        if type(record.translator) is str and type(record.edition) is str:
            _named, ambiguous = _named_people(record.translator, record.edition)
            if ambiguous:
                abstentions.append("ABSTAIN: a translator or edition name is negated")
            elif _source_edition_status(record) == "abstain":
                abstentions.append("ABSTAIN: source edition is not bound to the URL token")
        if type(record.operational_analogy) is str and classify_analogy(record.operational_analogy) == "abstain":
            abstentions.append("ABSTAIN: analogy cannot be classified safely")
        if (
            type(record.operational_analogy) is str
            and type(record.bridge_assumption) is str
            and _assumption_relation(record.operational_analogy, record.bridge_assumption) == "abstain"
        ):
            abstentions.append("ABSTAIN: assumption does not establish the relationship")
        if _layer_relation(record) == "abstain":
            abstentions.append("ABSTAIN: textual layers are mixed and not classified")
    fields_present = type(record) is BridgeRecord and not any(error not in _NONSTRUCTURAL for error in errors)
    structural = fields_present and not errors and not abstentions
    return Assessment(errors, tuple(abstentions), structural, fields_present, False)


def validate(record: BridgeRecord) -> tuple[str, ...]:
    """Return structural errors. An empty tuple does not verify the passage."""
    if type(record) is not BridgeRecord:
        return ("bridge record required",)
    errors: list[str] = []
    if record.scientific_pass is not False:
        errors.append("scientific_pass must remain false")
    if record.asankhata_firewall_intact is not True:
        errors.append("firewall must remain intact")
    if record.numeric_status != "DIAGNOSTIC_FLOAT_ONLY":
        errors.append("numeric status must remain diagnostic float only")
    if record.posture != "HOLD / CONDITIONAL":
        errors.append("posture must remain HOLD / CONDITIONAL")
    if record.textual_accuracy_verified is not False:
        errors.append("textual accuracy is not verified by this check")
    if type(record.textual_layer) is not TextualLayer:
        errors.append("textual layer must be nikaya, commentary, or modern")
    if type(record.access_depth) is not AccessDepth:
        errors.append("access depth must be full_text, excerpt, abstract, or metadata")
    if record.passage_id not in PASSAGE_CATALOG:
        errors.append("unknown passage id")
    elif not _url_matches(record.passage_id, record.source_url):
        errors.append("source url does not match the passage catalog")
    for name in (
        "edition",
        "translator",
        "interpretation",
        "alternative_reading",
        "prohibited_inference",
        "unresolved_questions",
    ):
        value = getattr(record, name)
        if type(value) is not str or not _nonempty(value):
            errors.append(f"{name}: nonempty text required")
    if type(record.model_variable) is not str:
        errors.append("model_variable must be text")
    elif _promotes_unconditioned(record.model_variable):
        errors.append("asankhata must not be a model variable")
    if type(record.operational_analogy) is not str or type(record.bridge_assumption) is not str:
        errors.append("analogy and assumption must be text")
    else:
        if classify_analogy(record.operational_analogy) == "reject":
            errors.append("unsupported identity claim")
        source_status = _source_edition_status(record)
        if source_status == "conflict":
            errors.append("source and edition disagree")
        if _maps_to_measure(record.operational_analogy):
            if "assumption" not in _fold(record.bridge_assumption) or not record.bridge_assumption.strip():
                errors.append("explicit bridge assumption required")
            if _has_identity(record.bridge_assumption) or _promotes_unconditioned(record.bridge_assumption):
                errors.append("bridge assumption must not assert identity")
    if (
        type(record.textual_layer) is TextualLayer
        and record.textual_layer is TextualLayer.NIKAYA
        and type(record.interpretation) is str
        and type(record.operational_analogy) is str
        and any(
            marker in _fold(record.interpretation + " " + record.operational_analogy)
            for marker in _COMMENTARY_MARKERS
        )
    ):
        errors.append("conflated textual layers")
    return tuple(errors)


def _take_string(payload: dict, key: str, errors: list[str], *, required: bool) -> str:
    if key not in payload:
        if required:
            errors.append(f"{key}: required string")
        return ""
    value = payload[key]
    if type(value) is not str:
        errors.append(f"{key}: must be a string")
        return ""
    return value


def parse_record(payload: object) -> tuple[BridgeRecord | None, tuple[str, ...]]:
    """Parse without coercing objects, numbers, or booleans into strings."""
    if type(payload) is not dict:
        return None, ("record must be an object",)
    errors: list[str] = []
    unknown = sorted(set(payload) - _ALLOWED_FIELDS)
    if unknown:
        errors.append("unknown fields: " + ", ".join(unknown))
    values = {key: _take_string(payload, key, errors, required=True) for key in _REQUIRED_STRINGS}
    for key in _OPTIONAL_STRINGS:
        values[key] = _take_string(payload, key, errors, required=False)
    layer_raw = payload.get("textual_layer")
    depth_raw = payload.get("access_depth")
    layer = TextualLayer(layer_raw) if type(layer_raw) is str and layer_raw in TextualLayer._value2member_map_ else None
    depth = AccessDepth(depth_raw) if type(depth_raw) is str and depth_raw in AccessDepth._value2member_map_ else None
    if layer is None:
        errors.append("textual layer must be nikaya, commentary, or modern")
    if depth is None:
        errors.append("access depth must be full_text, excerpt, abstract, or metadata")
    if "scientific_pass" in payload and payload["scientific_pass"] is not False:
        errors.append("scientific_pass must remain false")
    if "asankhata_firewall_intact" in payload and payload["asankhata_firewall_intact"] is not True:
        errors.append("firewall must remain intact")
    if "numeric_status" in payload and payload["numeric_status"] != "DIAGNOSTIC_FLOAT_ONLY":
        errors.append("numeric status must remain diagnostic float only")
    if "posture" in payload and payload["posture"] != "HOLD / CONDITIONAL":
        errors.append("posture must remain HOLD / CONDITIONAL")
    if "textual_accuracy_verified" in payload and payload["textual_accuracy_verified"] is not False:
        errors.append("textual accuracy is not verified by this check")
    if errors or layer is None or depth is None:
        return None, tuple(errors)
    record = BridgeRecord(
        passage_id=values["passage_id"],
        edition=values["edition"],
        translator=values["translator"],
        textual_layer=layer,
        access_depth=depth,
        source_url=values["source_url"],
        interpretation=values["interpretation"],
        alternative_reading=values["alternative_reading"],
        operational_analogy=values["operational_analogy"],
        bridge_assumption=values["bridge_assumption"],
        prohibited_inference=values["prohibited_inference"],
        unresolved_questions=values["unresolved_questions"],
        model_variable=values["model_variable"],
    )
    return record, validate(record)


def load_records(path: Path) -> tuple[BridgeRecord, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw["records"] if type(raw) is dict else raw
    if type(rows) is not list:
        raise ValueError("records must be a list")
    parsed: list[BridgeRecord] = []
    problems: list[str] = []
    for index, row in enumerate(rows):
        record, errors = parse_record(row)
        if record is None:
            problems.append(f"{index}: " + "; ".join(errors))
        elif errors:
            problems.append(f"{index}: " + "; ".join(errors))
        else:
            parsed.append(record)
    if problems:
        raise ValueError("; ".join(problems))
    return tuple(parsed)

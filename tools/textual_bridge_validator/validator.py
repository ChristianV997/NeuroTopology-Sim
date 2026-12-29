"""Offline textual-to-measure boundary checks. Not an attainment or science result."""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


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
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/sn/sn36/sn36.006",
    },
    "SN12.2": {
        "paraphrase": "Feeling is a condition for craving, and craving for clinging.",
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/sn/sn12/sn12.002",
    },
    "MN44": {
        "paraphrase": "Clinging is desire and passion toward the aggregates, not the aggregates themselves.",
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/mn/mn.044",
    },
    "SN41.6": {
        "paraphrase": "In that cessation attainment, life is not ended and heat is not said to dissipate.",
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/sn/sn41/sn41.006",
    },
    "DN11": {
        "paraphrase": "A disputed verse says consciousness is featureless and luminous, and also that consciousness ceases.",
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/dn/dn.11",
    },
    "MN49": {
        "paraphrase": "Consciousness without surface is not said to be experienced through the elements or the all.",
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/mn/mn.049",
    },
    "AN1.49-52": {
        "paraphrase": "The mind is called luminous and is defiled by incoming defilements.",
        "url_prefix": "https://www.accesstoinsight.org/tipitaka/an/an01/an01.049",
    },
}

_IDENTITY_MARKERS = ("identical", "equals", "equal to", "same as", "==")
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
    "nibba",
    "dukkha",
    "tanha",
    "upadana",
    "vinnana",
    "luminous",
)
_COMMENTARY_MARKERS = ("bhavanga", "bhavaṅga", "visuddhimagga", "abhidhamma")
_UNCONDITIONED = ("asankhata", "asaṅkhata", "asaṅkhata", "nibbana", "nibbāna", "unconditioned")


@dataclass(frozen=True)
class BridgeRecord:
    """A proposed text-to-measure note. Validation does not accept the bridge."""

    passage_id: str
    edition: str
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


def _nonempty(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def _lower(value: str) -> str:
    return value.casefold()


def _has_identity(text: str) -> bool:
    folded = _lower(text)
    if not any(marker in folded for marker in _IDENTITY_MARKERS):
        return False
    textual = any(root in folded for root in _TEXTUAL_ROOTS)
    measured = any(marker in folded for marker in _MEASURE_MARKERS)
    return textual and measured


def _promotes_unconditioned(text: str) -> bool:
    folded = _lower(text)
    return any(token in folded for token in _UNCONDITIONED)


def _maps_to_measure(text: str) -> bool:
    folded = _lower(text)
    return any(marker in folded for marker in _MEASURE_MARKERS)


def validate(record: BridgeRecord) -> tuple[str, ...]:
    """Return structural errors. An empty tuple is not scientific acceptance."""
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
    if type(record.textual_layer) is not TextualLayer:
        errors.append("textual layer must be nikaya, commentary, or modern")
    if type(record.access_depth) is not AccessDepth:
        errors.append("access depth must be full_text, excerpt, abstract, or metadata")
    catalog = PASSAGE_CATALOG.get(record.passage_id)
    if catalog is None:
        errors.append("unknown passage id")
    if not _nonempty(record.edition):
        errors.append("edition/translator required")
    if not _nonempty(record.source_url) or not record.source_url.startswith("https://"):
        errors.append("https source url required")
    elif catalog is not None and not record.source_url.startswith(catalog["url_prefix"]):
        errors.append("source url does not match the passage catalog")
    for name in (
        "interpretation",
        "alternative_reading",
        "prohibited_inference",
        "unresolved_questions",
    ):
        if not _nonempty(getattr(record, name)):
            errors.append(f"{name}: nonempty text required")
    if type(record.model_variable) is not str:
        errors.append("model_variable must be text")
    elif _promotes_unconditioned(record.model_variable):
        errors.append("asankhata must not be a model variable")
    analogy = record.operational_analogy if type(record.operational_analogy) is str else ""
    assumption = record.bridge_assumption if type(record.bridge_assumption) is str else ""
    if type(record.operational_analogy) is not str or type(record.bridge_assumption) is not str:
        errors.append("analogy and assumption must be text")
    if _has_identity(analogy) or _promotes_unconditioned(analogy):
        errors.append("unsupported identity claim")
    if _maps_to_measure(analogy):
        if "assumption" not in _lower(assumption) or not assumption.strip():
            errors.append("explicit bridge assumption required")
        if _has_identity(assumption) or _promotes_unconditioned(assumption):
            errors.append("bridge assumption must not assert identity")
    if (
        type(record.textual_layer) is TextualLayer
        and record.textual_layer is TextualLayer.NIKAYA
        and any(marker in _lower(record.interpretation + " " + analogy) for marker in _COMMENTARY_MARKERS)
    ):
        errors.append("conflated textual layers")
    return tuple(errors)


def record_from_mapping(payload: dict) -> BridgeRecord:
    if type(payload) is not dict:
        raise TypeError("bridge payload must be an object")
    layer = TextualLayer(payload["textual_layer"])
    depth = AccessDepth(payload["access_depth"])
    return BridgeRecord(
        passage_id=str(payload["passage_id"]),
        edition=str(payload["edition"]),
        textual_layer=layer,
        access_depth=depth,
        source_url=str(payload["source_url"]),
        interpretation=str(payload["interpretation"]),
        alternative_reading=str(payload["alternative_reading"]),
        operational_analogy=str(payload.get("operational_analogy", "")),
        bridge_assumption=str(payload.get("bridge_assumption", "")),
        prohibited_inference=str(payload["prohibited_inference"]),
        unresolved_questions=str(payload["unresolved_questions"]),
        model_variable=str(payload.get("model_variable", "")),
        scientific_pass=payload.get("scientific_pass", False),
        asankhata_firewall_intact=payload.get("asankhata_firewall_intact", True),
        numeric_status=str(payload.get("numeric_status", "DIAGNOSTIC_FLOAT_ONLY")),
        posture=str(payload.get("posture", "HOLD / CONDITIONAL")),
    )


def load_records(path: Path) -> tuple[BridgeRecord, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw["records"] if type(raw) is dict else raw
    if type(rows) is not list:
        raise ValueError("records must be a list")
    return tuple(record_from_mapping(row) for row in rows)

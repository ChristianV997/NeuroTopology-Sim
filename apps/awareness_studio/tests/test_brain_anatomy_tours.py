"""Guided tours on the anatomy viewer may only name structures the model has."""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"


def _load(name: str) -> dict:
    return json.loads((STATIC / "anatomy" / name).read_text(encoding="utf-8"))


def _model_labels() -> set[str]:
    """Names in the 3D file itself, which is what the page matches tour steps against."""
    data = (STATIC / "anatomy" / "brain.glb").read_bytes()
    length = struct.unpack("<I", data[12:16])[0]
    nodes = json.loads(data[20 : 20 + length])["nodes"]
    return {node["extras"]["bx_label"] for node in nodes if "mesh" in node}


def test_every_tour_step_names_structures_that_are_in_the_model() -> None:
    labels = {node["label"] for node in _load("manifest.json")["nodes"]} & _model_labels()
    tours = _load("tours.json")["tours"]
    assert tours
    assert len({tour["id"] for tour in tours}) == len(tours)
    for tour in tours:
        assert tour["view"] in {"front", "back", "left", "top"}, tour["id"]
        for step in tour["steps"]:
            assert step["title"] and step["text"] and step["labels"], tour["id"]
            missing = set(step["labels"]) - labels
            assert not missing, (tour["id"], step["title"], missing)


def test_tours_say_so_when_they_mention_a_structure_the_model_does_not_have() -> None:
    # Removed for licence reasons (see ATTRIBUTION.md), or never in the model.
    absent = ("fornix", "commissure", "septum pellucidum", "stria medullaris", "cingulum", "optic radiation")
    for tour in _load("tours.json")["tours"]:
        for step in tour["steps"]:
            assert not [name for name in absent if name in step["title"].lower()], (tour["id"], step["title"])
            for sentence in re.split(r"(?<=[.!?])\s+", step["text"]):
                if any(name in sentence.lower() for name in absent):
                    assert "not drawn" in sentence, (tour["id"], step["title"], sentence)


def test_memory_tour_does_not_present_the_circuit_as_a_settled_one_way_loop() -> None:
    (memory,) = [tour for tour in _load("tours.json")["tours"] if tour["id"] == "memory"]
    text = " ".join(step["text"] for step in memory["steps"])
    assert "simplified" in text
    assert "both directions" in text


def test_viewer_loads_the_tours_and_says_they_are_unchecked() -> None:
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    assert "/static/anatomy/tours.json" in page
    assert "not been checked by an anatomist" in " ".join(page.split())
    assert "381" not in page

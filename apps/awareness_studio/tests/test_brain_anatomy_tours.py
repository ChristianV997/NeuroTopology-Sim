"""Guided tours on the anatomy viewer may only name structures the model has."""

from __future__ import annotations

import json
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"


def _load(name: str) -> dict:
    return json.loads((STATIC / "anatomy" / name).read_text(encoding="utf-8"))


def test_every_tour_step_names_structures_that_are_in_the_model() -> None:
    labels = {node["label"] for node in _load("manifest.json")["nodes"]}
    tours = _load("tours.json")["tours"]
    assert tours
    assert len({tour["id"] for tour in tours}) == len(tours)
    for tour in tours:
        assert tour["view"] in {"front", "back", "left", "top"}, tour["id"]
        for step in tour["steps"]:
            assert step["title"] and step["text"] and step["labels"], tour["id"]
            missing = set(step["labels"]) - labels
            assert not missing, (tour["id"], step["title"], missing)


def test_viewer_loads_the_tours_and_says_they_are_unchecked() -> None:
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    assert "/static/anatomy/tours.json" in page
    assert "not been checked by an anatomist" in " ".join(page.split())

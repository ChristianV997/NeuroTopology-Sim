"""The rhythm lessons page stays credited, self-contained and labelled as a toy."""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"
PAGE = (STATIC / "rhythm_lessons.html").read_text(encoding="utf-8")


def test_says_it_is_not_brain_data():
    assert "It is not brain data" in PAGE


def test_credits_each_idea():
    for name in ("Kuramoto", "Strogatz", "Lachaux", "Nolte", "Complexity Explorables", "Brockmann"):
        assert name in PAGE


def test_loads_nothing_from_outside():
    assert 'src="http' not in PAGE and 'from "http' not in PAGE and "@import" not in PAGE


def test_phase_vortex_page_links_to_it():
    vortex = (STATIC / "vortex_field.html").read_text(encoding="utf-8")
    assert 'href="/static/rhythm_lessons.html"' in vortex

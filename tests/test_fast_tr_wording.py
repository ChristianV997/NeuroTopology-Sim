"""No listed TR reaches 1 Hz, so nothing may call precession at 1-10 Hz resolvable."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_config_states_no_unresolvable_precession_range():
    config = (ROOT / "config/deployment_research.yaml").read_text(encoding="utf-8")
    assert "vortex_precession_hz_range" not in config
    assert "sufficient for vortex precession" not in config


def test_fixture_text_does_not_call_a_tr_ideal_or_correct():
    source = (ROOT / "validation/fast_tr_fixtures.py").read_text(encoding="utf-8")
    for phrase in ("scientifically correct", "ideal for", "IMPERATIVE", "vortex undershear"):
        assert phrase not in source, phrase

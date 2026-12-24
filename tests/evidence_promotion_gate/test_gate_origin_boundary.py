"""Declared origin cannot be inferred from a local path or evidence label."""

import pytest

from tools.evidence_promotion_gate.evaluator import _provenance_status


@pytest.mark.parametrize("origin", [None, "unknown", "fixture", "synthetic", "empirical"])
def test_nonmeasured_provenance_is_incomplete(origin):
    provenance = {"source_id": "test", "dataset_version": "v1", "checksum": "a" * 64, "acquisition": "local_bundle"}
    if origin is not None:
        provenance["origin"] = origin
    assert _provenance_status(provenance) == "incomplete"


def test_measured_requires_hex_checksum():
    provenance = {"source_id": "test", "dataset_version": "v1", "checksum": "z" * 64, "acquisition": "local_bundle", "origin": "measured"}
    assert _provenance_status(provenance) == "invalid"


@pytest.mark.parametrize("field", ["source_id", "acquisition", "dataset_version", "checksum"])
@pytest.mark.parametrize("bad_value", [{"declared": "value"}, ["declared"], 7, True, "", "   "])
def test_required_provenance_fields_reject_nonstring_and_blank_values(field, bad_value):
    provenance = {
        "source_id": "test",
        "dataset_version": "v1",
        "checksum": "a" * 64,
        "acquisition": "local_bundle",
        "origin": "measured",
    }
    provenance[field] = bad_value
    assert _provenance_status(provenance) == "invalid"


@pytest.mark.parametrize("origin", [{"measured": True}, ["measured"], "", "   ", True])
def test_measured_origin_requires_nonblank_string(origin):
    provenance = {
        "source_id": "test",
        "dataset_version": "v1",
        "checksum": "a" * 64,
        "acquisition": "local_bundle",
        "origin": origin,
    }
    assert _provenance_status(provenance) == "incomplete"


def test_complete_measured_provenance_requires_all_string_fields():
    provenance = {
        "source_id": "test",
        "dataset_version": "v1",
        "checksum": "a" * 64,
        "acquisition": "local_bundle",
        "origin": "measured",
    }
    assert _provenance_status(provenance) == "complete"

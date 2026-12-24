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

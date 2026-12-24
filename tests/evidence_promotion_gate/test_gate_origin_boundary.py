"""Declared origin cannot be inferred from a local path or evidence label."""

import json
from pathlib import Path

import pytest

from tools.evidence_promotion_gate.adapters import load_case_dir
from tools.evidence_promotion_gate.evaluator import _provenance_status, evaluate_case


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


@pytest.mark.parametrize("extra", [
    {"dataset_id": "different"}, {"version": "v2"},
    {"checksum_sha256": "b" * 64}, {"acquisition_source": []},
    {"dataset_id": None}, {"source_uri": "  "},
])
def test_aliases_cannot_hide_conflicting_or_malformed_provenance(extra):
    provenance = {"origin": "measured", "source_id": "test", "dataset_version": "v1",
                  "checksum": "a" * 64, "acquisition": "local_bundle", **extra}
    assert _provenance_status(provenance) == "invalid"


def test_locator_may_differ_from_source_id_and_digest_case_is_equivalent():
    provenance = {"origin": "measured", "source_id": "test", "source_uri": "local://test",
                  "dataset_version": "v1", "version": "v1", "checksum": "a" * 64,
                  "checksum_sha256": "A" * 64, "acquisition": "local_bundle"}
    assert _provenance_status(provenance) == "complete"


@pytest.mark.parametrize("extra", [{"dataset_version": "latest"}, {"source_id": "unknown"}, {"checksum": "0" * 64}])
def test_placeholder_provenance_is_not_pinned(extra):
    provenance = {"origin": "measured", "source_id": "test", "dataset_version": "v1",
                  "checksum": "a" * 64, "acquisition": "local_bundle", **extra}
    assert _provenance_status(provenance) == "invalid"


_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_REPO = Path(__file__).resolve().parents[2]


def _evaluate_marked(tmp_path, extra):
    record = json.loads((_FIXTURES / "descriptive_review_ok" / "RunRecord.json").read_text())
    record.update(extra)
    (tmp_path / "RunRecord.json").write_text(json.dumps(record))
    return evaluate_case(load_case_dir(tmp_path))


@pytest.mark.parametrize(
    "extra",
    [
        {"is_synthetic": True},
        {"is_synthetic": "true"},
        {"synthetic": "true"},
        {"synthetic": 1},
        {"synthetic": "partly"},
        {"synthetic": False, "synthetic_demo": True},
        {"data_mode": "simulated"},
        {"synthetic_empirical_origin": "synthetic"},
        {"synthetic_empirical_origin": "fixture"},
        {"fields": {"is_synthetic": True}},
        {"records": [{"synthetic_empirical_origin": "measured"}, {"is_synthetic": True}]},
        {"records": [{"synthetic_empirical_origin": "synthetic"}]},
    ],
)
def test_self_declared_synthetic_record_is_held(tmp_path, extra):
    result = _evaluate_marked(tmp_path, extra)
    assert result.promotion_decision == "HOLD_SYNTHETIC_ONLY"
    assert result.synthetic_demo is True


def test_synthetic_marker_inside_provenance_is_held(tmp_path):
    record = json.loads((_FIXTURES / "descriptive_review_ok" / "RunRecord.json").read_text())
    result = _evaluate_marked(tmp_path, {"provenance": {**record["provenance"], "is_synthetic": True}})
    assert result.promotion_decision == "HOLD_SYNTHETIC_ONLY"


@pytest.mark.parametrize(
    "extra",
    [
        {"synthetic": False},
        {"synthetic": "false"},
        {"is_synthetic": False},
        {"is_synthetic": 0},
        {"synthetic_demo": None},
        {"synthetic_empirical_origin": "measured"},
        {"records": [{"is_synthetic": False, "synthetic_empirical_origin": "measured"}]},
    ],
)
def test_explicit_non_synthetic_markers_stay_admissible(tmp_path, extra):
    result = _evaluate_marked(tmp_path, extra)
    assert result.promotion_decision == "ADMISSIBLE_FOR_DESCRIPTIVE_REVIEW"
    assert result.synthetic_demo is False


def test_required_ci_lists_every_gate_test_file():
    workflow = (_REPO / ".github" / "workflows" / "required-checks.yml").read_text()
    listed = set(workflow.split())
    files = sorted(Path(__file__).resolve().parent.glob("test_*.py"))
    missing = [p.name for p in files if f"tests/evidence_promotion_gate/{p.name}" not in listed]
    assert missing == []

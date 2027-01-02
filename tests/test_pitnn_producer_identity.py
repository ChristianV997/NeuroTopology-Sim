import json

import pytest

from tools.command_center.real_results_adapter import (
    build_pitnn_cohort_persistence_artifact,
    build_pitnn_cohort_spatial_artifact,
)


def _record():
    snap = {
        "channel_coordinates": [[0, 0], [1, 0], [0, 1]],
        "phase": [0, 1, 2],
        "defects": {"triangle_indices": [[0, 1, 2]], "signed_winding": [1]},
    }
    window = {"window": 0, "start_s": 0,
              "cubical_persistence": {"diagrams": {"1": [[0.1, 0.5]]}}}
    return {"subject": "sub-A", "spatial": {"awake": snap},
            "topology_windows": {"awake": [window]}}


@pytest.mark.parametrize("builder", [
    build_pitnn_cohort_spatial_artifact, build_pitnn_cohort_persistence_artifact,
])
@pytest.mark.parametrize("subject", ["sub-B", None, "", " sub-A", ["sub-A"]])
def test_conflicting_or_invalid_subject_rejected(tmp_path, builder, subject):
    (tmp_path / "subjects").mkdir()
    record = _record()
    record["subject"] = subject
    (tmp_path / "subjects/sub-A.json").write_text(json.dumps(record))
    result = builder(tmp_path)
    assert result["status"] == "unavailable"
    assert any("subject identity" in reason for reason in result["rejected_records"])


@pytest.mark.parametrize("builder", [
    build_pitnn_cohort_spatial_artifact, build_pitnn_cohort_persistence_artifact,
])
@pytest.mark.parametrize("legacy", [False, True])
def test_matching_and_legacy_filename_identity(tmp_path, builder, legacy):
    (tmp_path / "subjects").mkdir()
    record = _record()
    if legacy:
        del record["subject"]
    (tmp_path / "subjects/sub-A.json").write_text(json.dumps(record))
    result = builder(tmp_path)
    assert result["status"] == "available"
    assert result["subjects"][0]["subject_id"] == "sub-A"


@pytest.mark.parametrize("builder,section", [
    (build_pitnn_cohort_spatial_artifact, "spatial"),
    (build_pitnn_cohort_persistence_artifact, "topology_windows"),
])
def test_nested_identity_conflict_rejected(tmp_path, builder, section):
    (tmp_path / "subjects").mkdir()
    record = _record()
    nested = record[section]["awake"]
    if isinstance(nested, list):
        nested = nested[0]
    nested["subject_id"] = "sub-B"
    (tmp_path / "subjects/sub-A.json").write_text(json.dumps(record))
    result = builder(tmp_path)
    assert result["status"] == "unavailable"
    assert any("identity conflict" in reason for reason in result["rejected_records"])

import json

import pytest

from dataset_importers.external_sources import (
    SEED_PATH,
    check_use,
    load_records,
    pretraining_overlap,
    summary,
)


def test_every_record_passes_the_candidate_validator():
    records = load_records()
    assert {"ds001787", "ds003969", "ds005620", "ds008836", "ds003816", "ds006644"} <= set(records)
    assert all("transition_export" in r.forbidden_uses for r in records.values())


@pytest.mark.parametrize("dataset_id, research, commercial", [
    ("ds003969", True, True),
    ("ds005620", True, True),       # two permissive licenses disagree
    ("l-fame", True, False),        # non-commercial
    ("ilm-lin", False, False),      # no license recorded
    ("fabus-jhana", False, False),
    ("acam-j-raw", False, False),   # restricted
])
def test_use_gate_fails_closed(dataset_id, research, commercial):
    record = load_records()[dataset_id]
    assert check_use(record, "noncommercial_research").allowed is research
    assert check_use(record, "commercial").allowed is commercial


def test_unrecognised_license_and_use_are_refused(tmp_path):
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    data["datasets"] = [dict(data["datasets"][0], licenses=["CC-BY-SA-4.0"])]
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps(data), encoding="utf-8")
    record = load_records(seed)["ds001787"]
    assert not check_use(record, "noncommercial_research").allowed
    with pytest.raises(ValueError):
        check_use(record, "anything")


def test_duplicate_ids_are_rejected(tmp_path):
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    data["datasets"] = [data["datasets"][0]] * 2
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_records(seed)


def test_overlap_is_disclosed_or_unknown_never_cleared():
    assert pretraining_overlap("ds003969")["mind-eeg"] == "known_overlap"
    assert pretraining_overlap("ds003969")["reve"] == "known_overlap"
    assert set(pretraining_overlap("ds008836").values()) == {"unknown"}
    assert set(pretraining_overlap("l-fame").values()) == {"unknown"}
    statuses = {s for row in summary(load_records()) for s in row["pretraining_overlap"].values()}
    assert statuses == {"known_overlap", "unknown"}

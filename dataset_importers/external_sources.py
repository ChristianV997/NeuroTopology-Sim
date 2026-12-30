"""Version, license, access and pretraining-overlap records for outside datasets.

Metadata only: nothing here downloads, opens or validates a recording. Each entry
becomes a ``DatasetCandidateRecordV1``, so it carries the same forbidden uses as
every other scouting record. Two questions are answered fail-closed:

* ``check_use`` -- do the recorded license and access permit a given use?
* ``pretraining_overlap`` -- is the dataset disclosed in an encoder's corpus?

An undisclosed dataset is reported as ``unknown``, never as independent.

    python -m dataset_importers.external_sources
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from dataset_importers.candidate_record import DatasetCandidateRecordV1
from dataset_importers.validation import validate_candidate_record
from tools.neurotech_benchmark.model_registry import audit_dataset_overlap

SEED_PATH = Path(__file__).with_name("external_sources_seed.json")
SCHEMA = "NeuroTopologySim.ExternalSources.v1"
OVERLAP_MODELS = ("mind-eeg", "reve", "universal-brain")

_PERMISSIVE = frozenset({"CC0", "CC-BY-4.0"})
_NONCOMMERCIAL = frozenset({"CC-BY-NC-4.0"})
_OPENNEURO = re.compile(r"ds[0-9]{6}")


@dataclass(frozen=True)
class UseDecision:
    allowed: bool
    reason: str


def _license_risk(licenses: list[str]) -> str:
    if not licenses:
        return "unknown_high"
    if all(item in _PERMISSIVE for item in licenses):
        return "permissive_low"
    if all(item in _PERMISSIVE | _NONCOMMERCIAL for item in licenses):
        return "proprietary_high"  # closest existing tier for a non-commercial limit
    return "unknown_high"


def load_records(path: str | Path = SEED_PATH) -> dict[str, DatasetCandidateRecordV1]:
    """Read the seed and return validated records keyed by dataset ID."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ValueError("unsupported external source schema")
    checked = datetime.fromisoformat(data["checked_on"]).replace(tzinfo=timezone.utc)
    records: dict[str, DatasetCandidateRecordV1] = {}
    for entry in data["datasets"]:
        key = entry["source_dataset_id"]
        if key in records:
            raise ValueError(f"duplicate dataset ID: {key}")
        licenses = list(entry["licenses"])
        limitations = ["Metadata read on the checked date; recordings were not opened."]
        if entry.get("notes"):
            limitations.append(entry["notes"])
        record = DatasetCandidateRecordV1.make(
            source_catalog=entry["source_catalog"],
            source_dataset_id=key,
            _now=checked,
            display_name=entry["display_name"],
            public_url=entry["public_url"],
            license=" / ".join(licenses) if licenses else "unknown",
            license_risk=_license_risk(licenses),
            access_status=entry["access_status"],
            download_required="true",
            modalities=list(entry["modalities"]),
            subject_count=entry["subject_count"],
            transition_readiness="metadata_only",
            benchmark_role_recommendation="review_needed",
            forbidden_uses=[
                "transition_export",
                "phase_space_export",
                "final_claim_confirmation",
                "clinical_claim",
                "mechanistic_causal_claim",
                "prospective_prediction_claim",
            ],
            risks=["License, version or content can change at the source."],
            limitations=limitations,
            provenance=f"{entry['read_from']}; {data['checked_on']}",
            metadata={
                "version": entry["version"],
                "licenses": licenses,
                "mirrors": list(entry.get("mirrors", [])),
            },
        )
        errors = validate_candidate_record(record)
        if errors:
            raise ValueError(f"{key}: " + "; ".join(errors))
        records[key] = record
    return records


def check_use(record: DatasetCandidateRecordV1, use: str) -> UseDecision:
    """Decide from recorded metadata only. This is a local gate, not legal advice."""
    if use not in ("noncommercial_research", "commercial"):
        raise ValueError("use must be noncommercial_research or commercial")
    if record.access_status in ("restricted", "unknown", "requires_registration"):
        return UseDecision(False, f"access is {record.access_status}")
    licenses = set(record.metadata.get("licenses", []))
    if not licenses:
        return UseDecision(False, "no license recorded")
    if licenses <= _PERMISSIVE:
        credit = " with attribution" if "CC-BY-4.0" in licenses else ""
        return UseDecision(True, f"permitted{credit}")
    if licenses <= _PERMISSIVE | _NONCOMMERCIAL:
        if use == "commercial":
            return UseDecision(False, "license forbids commercial use")
        return UseDecision(True, "non-commercial use with attribution")
    return UseDecision(False, "license not reviewed")


def pretraining_overlap(dataset_id: str) -> dict[str, str]:
    """``known_overlap`` or ``unknown`` per encoder. Never a clearance."""
    if not _OPENNEURO.fullmatch(dataset_id):
        return {model: "unknown" for model in OVERLAP_MODELS}
    return {model: audit_dataset_overlap(model, dataset_id).status for model in OVERLAP_MODELS}


def summary(records: dict[str, DatasetCandidateRecordV1]) -> list[dict]:
    return [
        {
            "dataset_id": key,
            "version": record.metadata["version"],
            "license": record.license,
            "subjects": record.subject_count,
            "research_use": check_use(record, "noncommercial_research").allowed,
            "commercial_use": check_use(record, "commercial").allowed,
            "pretraining_overlap": pretraining_overlap(key),
        }
        for key, record in records.items()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", default=str(SEED_PATH))
    args = parser.parse_args(argv)
    print(json.dumps(summary(load_records(args.seed)), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Read converted window payloads, never reopen the original acquisition path."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from .mne_signal_block_conversion import (
    _canonical_clock, _clock_provenance, _output_watermarks, _source_evidence,
    _canonical_digest, _binding_manifest_digest,
)

_CANONICAL_CSV_MARKERS = {
    "conversion_status", "source_first_samp", "source_sample_index_origin",
    "source_time_reference", "canonical_clock_reference", "signal_storage",
    "window_binding_manifest_sha256",
}
_CANONICAL_SIDECAR_MARKERS = {
    "signal_storage", "conversion_status", "clock_provenance",
    "window_binding_manifest_sha256", "window_metadata", "signal_sha256",
}


def _has_canonical_sidecar_markers(obj: dict) -> bool:
    if _CANONICAL_SIDECAR_MARKERS & obj.keys():
        return True
    windows = obj.get("windows", [])
    records = windows if isinstance(windows, list) else [windows]
    return any(isinstance(record, dict) and _CANONICAL_SIDECAR_MARKERS & record.keys()
               for record in records)


def _load_sidecar(path: Path) -> dict:
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate JSON key")
            obj[key] = value
        return obj

    def reject_constant(value):
        raise ValueError(f"non-finite JSON constant: {value}")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            reject_constant(value)
        return number

    try:
        obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                         parse_constant=reject_constant, parse_float=finite_float)
        if not isinstance(obj, dict):
            raise ValueError("expected JSON object")
        return obj
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"invalid signal sidecar: {path.name}") from exc


def load_canonical_windows(directory: str) -> list[dict] | None:
    """Return None for legacy inventories; reject incomplete canonical bundles."""
    root = Path(directory)
    with (root / "window_inventory.csv").open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or ())
        if len(fields) != len(reader.fieldnames or ()):
            raise ValueError("duplicate signal inventory columns")
        rows = list(reader)
    sidecars = {}
    for name in ("signal_block_inventory.json", "window_signal_values.json"):
        path = root / name
        if path.exists():
            sidecars[name] = _load_sidecar(path)
    canonical_header = bool(_CANONICAL_CSV_MARKERS & fields)
    canonical_sidecar = any(_has_canonical_sidecar_markers(obj) for obj in sidecars.values())
    if not canonical_header and not canonical_sidecar:
        # source_file alone also occurs in older, noncanonical fixtures.
        return None
    if not {"source_file", "conversion_status"} <= fields:
        raise ValueError("canonical inventory columns missing")
    try:
        payload = sidecars["window_signal_values.json"]
        inventory = sidecars["signal_block_inventory.json"]
        if payload["signal_storage"] != "canonical_window_json_v3":
            raise ValueError("unsupported canonical signal storage")
        evidence = payload["source_evidence"]
        expected_evidence = _source_evidence(evidence["declared"], {})
        if (evidence != expected_evidence or any(type(evidence.get(k)) is not bool for k in
                ("synthetic_declared", "metrics_are_empirical", "scientific_pass"))):
            raise ValueError("invalid canonical source evidence")
        marks = _output_watermarks(evidence)
        for obj in (payload, inventory):
            if any(type(obj.get(k)) is not type(v) or obj[k] != v for k, v in marks.items()):
                raise ValueError("conflicting canonical evidence")
        dataset, source = payload["dataset_id"], payload["source_file"]
        if not all(isinstance(x, str) and x.strip() for x in (dataset, source)):
            raise ValueError("invalid canonical source identity")
        if (inventory["dataset_id"], inventory["source_file"]) != (dataset, source):
            raise ValueError("conflicting canonical source identity")
        clock = _clock_provenance(payload["clock_provenance"])
        if (inventory["clock_provenance"] != payload["clock_provenance"]
                or payload["clock_provenance"] != clock or inventory["conversion_status"] != "converted"
                or inventory["n_converted_windows"] != len(rows)):
            raise ValueError("conflicting canonical clock or inventory")
        values = payload["windows"]
        if not isinstance(values, list) or len(values) != len(rows):
            raise ValueError("canonical window count mismatch")
        by_id = {}
        for value in values:
            key = (value["row_id"], value["window_id"])
            if not all(isinstance(x, str) and x.strip() for x in key) or key in by_id:
                raise ValueError("duplicate or invalid canonical window identity")
            by_id[key] = value
        seen_rows, seen_windows = set(), set()
        bindings = []
        for row in rows:
            key = (row["row_id"], row["window_id"])
            if key not in by_id or key[0] in seen_rows or key[1] in seen_windows:
                raise ValueError("canonical window identity mismatch")
            seen_rows.add(key[0]); seen_windows.add(key[1])
            value = by_id[key]
            if any((obj.get("dataset_id"), obj.get("source_file")) != (dataset, source) for obj in (row, value)):
                raise ValueError("canonical window source mismatch")
            for k in ("evidence_class", "run_mode", "metrics_are_empirical", "scientific_pass"):
                csv_expected = str(marks[k]) if isinstance(marks[k], bool) else marks[k]
                if row.get(k) != csv_expected or type(value.get(k)) is not type(marks[k]) or value[k] != marks[k]:
                    raise ValueError("conflicting canonical window evidence")
            names = row["channel_names"].split("|")
            channels = value["signal_values"]
            n, count = int(row["n_samples"]), int(row["n_channels"])
            if (row["canonical_clock_reference"] != "raw_relative"
                    or int(row["source_first_samp"]) != clock["first_samp"]
                    or row["source_sample_index_origin"] != clock["sample_index_origin"]
                    or row["source_time_reference"] != clock["time_reference"]):
                raise ValueError("conflicting canonical window clock")
            _canonical_clock({"sample_start": int(row["sample_start"]), "sample_end": int(row["sample_end"]),
                              "n_samples": n, "sample_rate_hz": float(row["sample_rate_hz"]),
                              "window_start_s": float(row["window_start_s"]),
                              "window_end_s": float(row["window_end_s"])},
                             {"first_samp": 0, "sample_index_origin": "raw_relative", "time_reference": "raw_relative"})
            if (n <= 0 or count <= 0 or len(names) != count or len(set(names)) != count
                    or any(not name.strip() for name in names) or value["channel_names"] != names
                    or not isinstance(channels, list) or len(channels) != count
                    or int(row["sample_end"]) - int(row["sample_start"]) != n):
                raise ValueError("invalid canonical channel or sample inventory")
            for channel in channels:
                if (not isinstance(channel, list) or len(channel) != n
                        or any(type(x) not in (int, float) or not math.isfinite(x) for x in channel)):
                    raise ValueError("invalid canonical signal values")
            # Bind the CSV coordinates and status to the payload, and the payload
            # (including samples) to the inventory. Coherent CSV shifts alone
            # must not relabel a window's data or resurrect a rejected window.
            csv_metadata = {
                "dataset_id": row["dataset_id"], "source_file": row["source_file"],
                "row_id": row["row_id"], "window_id": row["window_id"],
                "window_start_s": float(row["window_start_s"]), "window_end_s": float(row["window_end_s"]),
                "sample_start": int(row["sample_start"]), "sample_end": int(row["sample_end"]),
                "sample_rate_hz": float(row["sample_rate_hz"]), "n_channels": count, "n_samples": n,
                "channel_names": names, "conversion_status": row["conversion_status"],
                "source_first_samp": int(row["source_first_samp"]),
                "source_sample_index_origin": row["source_sample_index_origin"],
                "source_time_reference": row["source_time_reference"],
                "canonical_clock_reference": row["canonical_clock_reference"],
            }
            if (csv_metadata["conversion_status"] != "converted"
                    or _canonical_digest(csv_metadata) != _canonical_digest(value["window_metadata"])
                    or _canonical_digest(channels) != value["signal_sha256"]):
                raise ValueError("canonical window binding mismatch")
            bindings.append({"window_metadata": value["window_metadata"], "signal_sha256": value["signal_sha256"]})
            row.update(**marks, signal_values=channels, canonical_signal=True, file_path=source, status="ok")
        if _binding_manifest_digest(bindings, evidence) != inventory["window_binding_manifest_sha256"]:
            raise ValueError("canonical window manifest mismatch")
        return rows
    except (OSError, KeyError, TypeError, OverflowError, json.JSONDecodeError) as exc:
        raise ValueError("incomplete or invalid canonical signal bundle") from exc


def copy_window_evidence(row, window: dict) -> None:
    """Copy only validated canonical evidence; never infer empirical status."""
    if window.get("canonical_signal"):
        for key in ("evidence_class", "run_mode", "metrics_are_empirical", "scientific_pass", "source_evidence"):
            setattr(row, key, window[key])


def summarize_window_evidence(rows: list[dict]) -> dict:
    """Return the common validated provenance, or no claim for legacy rows."""
    keys = ("evidence_class", "run_mode", "metrics_are_empirical", "scientific_pass", "source_evidence")
    marked = [r for r in rows if r.get("source_evidence")]
    if not marked:
        return {}
    marks = {k: marked[0][k] for k in keys}
    if len(marked) != len(rows) or any(any(r.get(k) != v for k, v in marks.items()) for r in marked):
        raise ValueError("mixed canonical window evidence")
    return marks

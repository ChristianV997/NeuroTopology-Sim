#!/usr/bin/env python3
"""Stream ds005620 (propofol sedation EEG) through PITNN empirical falsification.

Why this tool exists
--------------------
`scripts/run_empirical_falsification.py` already implements the PITNN two-condition
falsification contract, and `scripts/eeg_topology_ds005620.py` already implements the
correct PLV + persistent-H1 topology for THIS dataset (5000 Hz, beta/gamma band,
ripser). What was missing was a way to feed them the REAL cohort: the prior cohort run
found only ONE paired subject because the full dataset is 83 GB and was never fetched.

This driver closes that gap without duplicating any analysis code:

  * subject/recording discovery ....... base_runner.list_s3_subjects + S3 listing
  * bounded ranged download .......... base_runner.sync_s3_subject's byte-range idea,
                                       narrowed here to the TWO recordings we need
  * resume / checkpoint / delete ...... base_runner.run_streaming_loop
  * BrainVision read + montage ........ shared.data_loaders.eeg_bids_loader.read_local_raw
  * graph persistence (H1) ............ topo_monitor.graph_persistence.analyze_adjacency
  * spatial charge .................... topo_monitor.spatial_phase.sensor_spatial_charge
  * PITNN falsification ............... scripts.run_empirical_falsification

Efficiency
----------
ds005620 is 83 GB of `.eeg` across 202 recordings (mean 411 MB, 65 ch @ 5000 Hz,
IEEE_FLOAT_32 MULTIPLEXED). We never download a whole recording. BrainVision binary
is a flat multiplexed array with no length field in the `.vhdr`, so a byte-range
prefix of the `.eeg` is itself a valid, shorter recording that MNE reads normally.
Fetching `--download-seconds` of each of two recordings per subject reduces the
transfer from 83 GB to roughly 2 GB, and `run_streaming_loop` deletes each subject's
raw bytes before the next one, so peak disk stays near one subject's worth.

Pairing rule (explicit, no label inference)
-------------------------------------------
awake   := task-awake_acq-EC          (eyes-closed rest; exactly one per subject)
sedated := task-sed_acq-rest_run-<lowest>, falling back to task-sed2_acq-rest

`acq-tms` recordings are excluded on purpose: TMS-evoked activity is a different
regime and would confound a resting-state contrast. The registry
(configs/btc_icft/dataset_onboarding_registry.json) maps both `sed` and `sed2` to the
`sedated` state; the previous cohort script globbed only `task-sed2`, which silently
dropped most sedation recordings.

Usage
-----
Downloads run only with --allow-network; without it the run exits before any network access.

    python tools/stream_pitnn_cohort_ds005620.py --allow-network \\
        --out outputs/pitnn_cohort/ds005620 --work-root data/ds005620_stream
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.streaming import base_runner
from tools.streaming.brainvision_refs import validate_brainvision_references

_BUCKET = "openneuro.org"
_DATASET = "ds005620"

# Native acquisition parameters, confirmed by direct S3 header inspection:
# NumberOfChannels=65, SamplingInterval=200.0 us (5000 Hz), BinaryFormat=IEEE_FLOAT_32.
_NATIVE_RATE_HZ = 5000.0

# BrainVision `.vhdr` / `.vmrk` are small text sidecars. A hard cap keeps C2/C3
# (UNBOUNDED_REMOTE_MATERIALIZATION) fail-closed before any Body.read().
_HEADER_MAX_BYTES = 1 * 1024 * 1024  # 1 MiB


class RemoteSidecarBoundError(OSError):
    """Raised when a `.vhdr`/`.vmrk` object is missing size metadata or exceeds the sidecar budget."""


# --------------------------------------------------------------------------- #
# Recording selection
# --------------------------------------------------------------------------- #

def _s3_client():
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    return boto3.client(
        "s3",
        config=Config(
            signature_version=UNSIGNED,
            max_pool_connections=16,
            connect_timeout=20,
            read_timeout=120,
            retries={"max_attempts": 5, "mode": "adaptive"},
        ),
    )


def list_recording_keys(client, dataset_id: str = _DATASET) -> dict[str, dict[str, str]]:
    """Map subject -> {"awake": vhdr_key, "sedated": vhdr_key} for paired subjects only.

    Selection is deterministic and documented in the module docstring. A subject
    missing either side is omitted (never substituted), so the cohort n reflects real
    paired availability rather than an inferred pairing.
    """
    keys: list[str] = []
    for page in client.get_paginator("list_objects_v2").paginate(
        Bucket=_BUCKET, Prefix=f"{dataset_id}/sub-"
    ):
        keys.extend(obj["Key"] for obj in page.get("Contents", []) if obj["Key"].endswith(".vhdr"))

    by_subject: dict[str, dict[str, str]] = {}
    run_re = re.compile(r"run-(\d+)")
    for subject in sorted({k.split("/")[1] for k in keys}):
        mine = [k for k in keys if k.split("/")[1] == subject]
        awake = [k for k in mine if "task-awake_acq-EC" in k]
        sed = sorted(
            (k for k in mine if "task-sed_acq-rest" in k),
            key=lambda k: int(run_re.search(k).group(1)) if run_re.search(k) else 0,
        )
        sed2 = sorted(
            (k for k in mine if "task-sed2_acq-rest" in k),
            key=lambda k: int(run_re.search(k).group(1)) if run_re.search(k) else 0,
        )
        sedated = sed or sed2
        if awake and sedated:
            by_subject[subject] = {"awake": awake[0], "sedated": sedated[0]}
    return by_subject


# --------------------------------------------------------------------------- #
# Bounded ranged download
# --------------------------------------------------------------------------- #

_HEADER_FIELDS = {
    "dataorientation": "common infos", "datatype": "common infos", "dataformat": "common infos",
    "numberofchannels": "common infos", "samplinginterval": "common infos",
    "datafile": "common infos", "markerfile": "common infos", "binaryformat": "binary infos",
}


def _brainvision_fields(vhdr_text: str) -> dict[str, str]:
    """Read structural fields only from their declared BrainVision sections."""
    section = ""
    sections: set[str] = set()
    fields: dict[str, str] = {}
    for line in vhdr_text.splitlines():
        line = line.strip().lstrip("\ufeff")
        if not line or line.startswith(";"):
            continue
        if line.startswith("["):
            if not line.endswith("]"):
                raise RemoteSidecarBoundError("invalid BrainVision section")
            section = line[1:-1].strip().casefold()
            if section in sections:
                raise RemoteSidecarBoundError("duplicate BrainVision section")
            sections.add(section)
            continue
        if "=" not in line:
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        name = name.casefold()
        if name not in _HEADER_FIELDS:
            continue
        if section != _HEADER_FIELDS[name] or name in fields or not value:
            raise RemoteSidecarBoundError(f"misplaced, duplicate or empty BrainVision {name}")
        fields[name] = value
    return fields


def _eeg_prefix_bytes(vhdr_text: str, duration_seconds: float, full_size: int, *, require_complete: bool = False) -> int:
    """Bytes of a MULTIPLEXED BrainVision `.eeg` holding `duration_seconds` of data.

    Mirrors `base_runner.sync_s3_subject._required_eeg_bytes`. Truncating on a whole
    -sample boundary is what keeps the prefix a valid recording.
    """
    fields = _brainvision_fields(vhdr_text)

    def field(name: str, *, optional: bool = False) -> str | None:
        value = fields.get(name.casefold())
        if value is None and not optional:
            raise RemoteSidecarBoundError(f"missing BrainVision {name}")
        return value

    if field("DataOrientation") != "MULTIPLEXED":
        raise RemoteSidecarBoundError("bounded EEG requires MULTIPLEXED DataOrientation")
    data_type = field("DataType", optional=True)
    if data_type is not None and data_type.upper() != "TIMEDOMAIN":
        raise RemoteSidecarBoundError("bounded EEG requires TIMEDOMAIN DataType")
    if field("DataFormat", optional=True) not in (None, "BINARY"):
        raise RemoteSidecarBoundError("bounded EEG requires BINARY DataFormat")
    sizes = {"INT_16": 2, "UINT_16": 2, "IEEE_FLOAT_32": 4}
    bytes_per_sample = sizes.get(field("BinaryFormat"))
    if not re.fullmatch(r"[0-9]+", field("NumberOfChannels")) or not re.fullmatch(
        r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", field("SamplingInterval")
    ):
        raise RemoteSidecarBoundError("invalid decimal BrainVision dimensions")
    try:
        channels = int(field("NumberOfChannels"))
        interval_us = float(field("SamplingInterval"))
        valid_duration = type(duration_seconds) in (int, float) and math.isfinite(duration_seconds) and duration_seconds > 0
    except (ValueError, OverflowError) as exc:
        raise RemoteSidecarBoundError("invalid BrainVision dimensions or duration") from exc
    if (not bytes_per_sample or channels <= 0 or not math.isfinite(interval_us) or interval_us <= 0
            or not valid_duration or type(full_size) is not int or full_size <= 0):
        raise RemoteSidecarBoundError("invalid BrainVision dimensions, format or duration")
    frame_bytes = channels * bytes_per_sample
    if full_size % frame_bytes:
        raise RemoteSidecarBoundError("EEG size is not a whole number of multiplexed frames")
    try:
        sample_count = duration_seconds * 1_000_000 / interval_us
        if not math.isfinite(sample_count) or sample_count <= 0:
            raise ValueError("non-positive or non-finite sample count")
        samples = math.ceil(sample_count)
    except (OverflowError, ValueError) as exc:
        raise RemoteSidecarBoundError("invalid BrainVision sample count") from exc
    required = channels * samples * bytes_per_sample
    if require_complete and required > full_size:
        raise RemoteSidecarBoundError("requested EEG prefix exceeds recording size")
    return min(full_size, required)


def _sidecar_content_length(metadata: Any, key: str) -> int:
    size = metadata.get("ContentLength") if isinstance(metadata, dict) else None
    # bool is a subclass of int; treat it as missing rather than 0/1 bytes.
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise RemoteSidecarBoundError(
            f"remote object size is unknown for {key}; refusing transfer"
        )
    return size


def _read_bounded_sidecar(client, key: str, *, max_bytes: int = _HEADER_MAX_BYTES) -> bytes:
    """Fetch a BrainVision sidecar only after a declared ContentLength budget check.

    `head_object` is required so a missing or oversized ContentLength fails closed
    before any `Body.read()`. The following `get_object` uses a Range that covers
    only the declared size (already capped by `max_bytes`).
    """
    metadata = client.head_object(Bucket=_BUCKET, Key=key)
    size = _sidecar_content_length(metadata, key)
    if size > max_bytes:
        raise RemoteSidecarBoundError(
            f"{key} size {size} exceeds sidecar budget {max_bytes}"
        )
    if size == 0:
        return b""
    body = client.get_object(Bucket=_BUCKET, Key=key, Range=f"bytes=0-{size - 1}")["Body"]
    data = body.read(size)
    if not isinstance(data, (bytes, bytearray)) or len(data) != size:
        got = 0 if not isinstance(data, (bytes, bytearray)) else len(data)
        raise IOError(f"incomplete sidecar download for {key}: {got} != {size}")
    return bytes(data)


def fetch_recording(
    client, vhdr_key: str, dest_dir: Path, duration_seconds: float, *, allow_network: bool = False
) -> Path:
    """Download one recording's `.vhdr`, `.vmrk` and a ranged `.eeg` prefix.

    Requires `allow_network=True`; without it the call raises
    `base_runner.NetworkDisabledError` before any request or directory creation.

    The header must land before the range can be computed, so it is fetched first
    rather than concurrently -- the same ordering dependency `sync_s3_subject`
    documents for its metadata/EEG phases. Sidecar fetches are size-bounded
    (`_HEADER_MAX_BYTES`); the `.eeg` path remains a declared byte range.
    """
    base_runner.require_network_opt_in(allow_network, "fetch_recording")
    if not vhdr_key.lower().endswith(".vhdr"):
        raise RemoteSidecarBoundError(f"fetch_recording requires a .vhdr key, got {vhdr_key}")

    dest_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(vhdr_key).name[: -len(".vhdr")]

    header_bytes = _read_bounded_sidecar(client, vhdr_key)
    vhdr_text = header_bytes.decode("utf-8", "replace")
    fields = _brainvision_fields(vhdr_text)
    expected_eeg = stem + ".eeg"
    expected_marker = stem + ".vmrk"
    if fields.get("datafile") != expected_eeg or fields.get("markerfile", expected_marker) != expected_marker:
        raise RemoteSidecarBoundError("BrainVision DataFile/MarkerFile must name the exact recording siblings")
    vhdr_path = dest_dir / f"{stem}.vhdr"
    vhdr_path.write_bytes(header_bytes)

    vmrk_key = vhdr_key[: -len(".vhdr")] + ".vmrk"
    listed = {vhdr_key: {"Size": len(header_bytes)}}
    if fields.get("markerfile") is not None:
        vmrk = _read_bounded_sidecar(client, vmrk_key)
        (dest_dir / f"{stem}.vmrk").write_bytes(vmrk)
        listed[vmrk_key] = {"Size": len(vmrk)}
    elif os.path.lexists(dest_dir / f"{stem}.vmrk"):
        raise RemoteSidecarBoundError("undeclared local BrainVision marker is not permitted")

    eeg_key = vhdr_key[: -len(".vhdr")] + ".eeg"
    metadata_eeg = client.head_object(Bucket=_BUCKET, Key=eeg_key)
    full_size = _sidecar_content_length(metadata_eeg, eeg_key)
    want = _eeg_prefix_bytes(vhdr_text, duration_seconds, full_size, require_complete=True)
    listed[eeg_key] = {"Size": full_size}
    try:
        validate_brainvision_references(eeg_key, vhdr_key, listed, dest_dir,
                                        vhdr_key.rsplit("/", 1)[0] + "/", _HEADER_MAX_BYTES)
    except ValueError as exc:
        raise RemoteSidecarBoundError(str(exc)) from exc

    eeg_path = dest_dir / f"{stem}.eeg"
    partial = eeg_path.with_suffix(".eeg.part")
    try:
        body = client.get_object(Bucket=_BUCKET, Key=eeg_key, Range=f"bytes=0-{want - 1}")["Body"]
        with partial.open("wb") as out:
            while True:
                block = body.read(8 * 1024 * 1024)
                if not block:
                    break
                out.write(block)
        actual_size = partial.stat().st_size if partial.exists() else 0
        if actual_size != want:
            raise IOError(f"incomplete ranged download for {eeg_key}: {actual_size} != {want}")
        partial.replace(eeg_path)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    return vhdr_path



# --------------------------------------------------------------------------- #
# Read + condition matrix
# --------------------------------------------------------------------------- #

def read_condition(
    vhdr_path: Path, *, skip_seconds: float, analyze_seconds: float, target_rate_hz: float
) -> tuple[np.ndarray, float, np.ndarray | None, list[str]]:
    """Return `(samples, channels)` decimated EEG plus rate, montage coordinates, and channel names.

    Decimation is anti-aliased (`scipy.signal.decimate`, zero-phase FIR). 5000 Hz is far
    above what a <=80 Hz analysis needs; decimating to `target_rate_hz` cuts the
    downstream Hilbert/PLV cost by the same factor without touching the passband.
    """
    from scipy.signal import decimate

    from shared.data_loaders.eeg_bids_loader import read_local_raw

    stream = read_local_raw(vhdr_path, preload=False)
    raw = stream.raw
    rate = float(raw.info["sfreq"])

    picks = [i for i, kind in enumerate(raw.get_channel_types()) if kind == "eeg"]
    if len(picks) < 8:
        raise ValueError(f"{vhdr_path.name}: only {len(picks)} EEG channels")
    ch_names = [raw.ch_names[i] for i in picks]
    if len(set(ch_names)) != len(ch_names):
        raise ValueError(f"{vhdr_path.name}: duplicate EEG channel names")

    start = int(round(skip_seconds * rate))
    stop = start + int(round(analyze_seconds * rate))
    if start < 0 or stop > int(raw.n_times):
        raise ValueError(f"{vhdr_path.name}: requested interval exceeds available recording")
    if stop - start < int(round(2.0 * rate)):
        raise ValueError(f"{vhdr_path.name}: fewer than 2 s of usable data after skip")

    data = np.asarray(raw.get_data(start=start, stop=stop, picks=picks), float)  # (ch, samples)
    if data.shape != (len(picks), stop - start):
        raise ValueError(f"{vhdr_path.name}: incomplete requested EEG interval")
    if not np.all(np.isfinite(data)):
        raise ValueError(f"{vhdr_path.name}: non-finite samples")

    factor = int(round(rate / target_rate_hz))
    if factor > 1:
        data = decimate(data, factor, axis=1, ftype="fir", zero_phase=True)
        rate = rate / factor

    montage = stream.metadata.montage_coordinates
    if montage is not None:
        montage = np.asarray(montage, float)[picks]

    # Drop any channel that decimation or acquisition left constant: PITNN's
    # `_normalize` rejects zero-variance channels outright, and a flat channel
    # carries no phase information for PLV either.
    keep = np.std(data, axis=1) > np.finfo(float).eps
    data = data[keep]
    if montage is not None:
        montage = montage[keep]
    ch_names = [c for c, k in zip(ch_names, keep) if k]
    if data.shape[0] < 8:
        raise ValueError(f"{vhdr_path.name}: fewer than 8 non-degenerate channels")

    return data.T, float(rate), montage, ch_names


# --------------------------------------------------------------------------- #
# Topology (PLV -> persistent H1) per window
# --------------------------------------------------------------------------- #

def _plv_matrix(phase: np.ndarray) -> np.ndarray:
    """Phase-locking value matrix from `(channels, samples)` phase.

    Uses the identity `mean_t exp(i(phi_a - phi_b)) = (z @ z^H)/N` with
    `z = exp(i*phi)`, avoiding the `(C, C, N)` intermediate the older scripts
    materialise -- at 65 channels x 5000 samples that difference is ~170 MB per window.
    """
    z = np.exp(1j * phase)
    plv = np.abs(z @ z.conj().T) / phase.shape[1]
    np.fill_diagonal(plv, 0.0)
    return np.clip((plv + plv.T) / 2.0, 0.0, 1.0)


def window_topology(
    data: np.ndarray,
    rate_hz: float,
    montage: np.ndarray | None,
    *,
    band: tuple[float, float],
    window_seconds: float,
    plv_threshold: float,
    landscape_layers: int,
    export_cubical_persistence: bool = False,
    keep_last_plv: bool = False,
) -> tuple[list[dict[str, Any]], np.ndarray, np.ndarray | None]:
    """Per-window PLV persistence + spatial charge for one condition.

    `data` is `(samples, channels)`. Band-limited analytic phase matches the discipline
    in `scripts/eeg_topology_ds005620.py` (a broadband Hilbert phase is not a
    meaningful oscillatory phase). Returns `(rows, phase)` -- the caller needs the
    band-filtered phase array itself (not just the summaries) to build the spatial
    defect snapshot from the same last window these rows already describe, rather
    than recomputing the filter.

    `export_cubical_persistence`, when set, additionally computes GUDHI sub-level
    cubical persistence on the raw PLV *matrix itself* via
    `core.topology.export_persistence_json`. This is a genuinely different summary
    from the ripser Vietoris-Rips diagram `analyze_adjacency` already computes on
    `1 - PLV`: cubical persistence sweeps every PLV threshold on the matrix as a
    2D grid, so it captures amplitude structure the graph-distance view discards.
    `core/persistence_export.py` was built and unit-tested in isolation but never
    exercised on real data before this call.

    `keep_last_plv`, when set, returns the LAST window's raw (unfiltered-channel)
    PLV matrix as the third element (`None` otherwise) -- the caller needs it,
    restricted to the same finite-position channel subset `spatial_defect_snapshot`
    uses, to locate real H1 persistent-loop channel pairs consistently with
    `channel_coordinates`.
    """
    import mne
    from scipy.signal import hilbert

    from topo_monitor.graph_persistence import analyze_adjacency
    from topo_monitor.spatial_phase import sensor_spatial_charge

    x = np.asarray(data, float).T  # (channels, samples)
    x = x - x.mean(axis=1, keepdims=True)
    x = x / np.where(np.std(x, axis=1, keepdims=True) > 0, np.std(x, axis=1, keepdims=True), 1.0)
    filtered = mne.filter.filter_data(x, rate_hz, band[0], band[1], method="iir", verbose="ERROR")
    phase = np.angle(hilbert(filtered, axis=1))

    span = int(round(window_seconds * rate_hz))
    out: list[dict[str, Any]] = []
    last_plv: np.ndarray | None = None
    for index, start in enumerate(range(0, phase.shape[1] - span + 1, span)):
        chunk = phase[:, start : start + span]
        plv = _plv_matrix(chunk)
        if keep_last_plv:
            last_plv = plv
        result = analyze_adjacency(plv, threshold=plv_threshold, n_layers=landscape_layers)
        charge = None
        if montage is not None:
            try:
                charge = sensor_spatial_charge(chunk[:, -1], montage)
            except Exception:
                # Delaunay can also raise QhullError on degenerate sensor layouts;
                # a missing charge is recorded as null rather than fabricated.
                charge = None
        row: dict[str, Any] = {
            "window": index,
            "start_s": float(start / rate_hz),
            "channels": int(chunk.shape[0]),
            "beta1": int(np.max(result.beta_curve)) if result.beta_curve.size else 0,
            "filtration_beta1_max": int(np.max(result.sweep_beta1)) if result.sweep_beta1 is not None else 0,
            "integrated_landscape_area": float(result.integrated_landscape_area),
            "mean_plv": float(plv[np.triu_indices_from(plv, k=1)].mean()),
            "q_spatial": charge,
        }
        if export_cubical_persistence:
            from core.topology import export_persistence_json

            row["cubical_persistence"] = export_persistence_json(plv, max_dimension=1)
        out.append(row)
    return out, phase, last_plv


def _condition_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from core.topology import Q_SIGN_CONVENTION

    charges = [r["q_spatial"] for r in rows if r["q_spatial"] is not None]
    return {
        "windows": len(rows),
        "mean_beta1": float(np.mean([r["filtration_beta1_max"] for r in rows])) if rows else None,
        "mean_landscape_area": float(np.mean([r["integrated_landscape_area"] for r in rows])) if rows else None,
        "mean_plv": float(np.mean([r["mean_plv"] for r in rows])) if rows else None,
        "mean_q_spatial": float(np.mean(charges)) if charges else None,
        "q_sign_convention": Q_SIGN_CONVENTION,
    }


# --------------------------------------------------------------------------- #
# Real H1 persistent-loop channel locations (birth/death cell of each real H1
# feature, restricted to the same finite-position channel subset channel_coordinates
# uses -- so a viewer can draw them at real electrode positions, not fabricated ones)
# --------------------------------------------------------------------------- #

def h1_cycle_channel_locations(plv: np.ndarray, finite_mask: np.ndarray) -> list[dict[str, Any]]:
    """Real H1 birth/death channel-pair locations for one window's PLV matrix,
    restricted to channels with a finite montage position.

    `plv[finite][:, finite]` submatrix indices are, by construction, in the exact
    same order as `xy[finite]` in `spatial_defect_snapshot` -- so the `birth_cell`/
    `death_cell` indices this returns index directly into that same
    `channel_coordinates` array, with no separate remapping step to get wrong.

    A PLV matrix is symmetric (`plv[i,j] == plv[j,i]`), but `extract_h1_cycle_locations`
    treats it as a plain, orientation-aware grid and does not know that -- so it
    reports the mirror-image cell (c, r) as a structurally distinct feature from
    (r, c) even when their birth/death values are identical. This is real, correct
    output of the general function on a symmetric input, not a bug in it; the
    de-duplication belongs here, where the symmetry assumption actually holds
    (PLV specifically, not persistence on an arbitrary field), keeping one
    representative per real, distinct channel-PAIR feature.
    """
    from core.topology import extract_h1_cycle_locations

    finite_mask = np.asarray(finite_mask, dtype=bool)
    restricted = np.asarray(plv, dtype=float)[finite_mask][:, finite_mask]
    if restricted.shape[0] < 3:
        return []
    raw = extract_h1_cycle_locations(restricted)

    seen: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    deduped: list[dict[str, Any]] = []
    for loc in raw:
        br, bc = loc["birth_cell"]
        dr, dc = loc["death_cell"]
        key = (tuple(sorted((br, bc))), tuple(sorted((dr, dc))))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(loc)
    return deduped


def zone_of(ch: str) -> str | None:
    """Map a 10-20 channel name to a coarse scalp zone."""
    c = ch.upper()
    if c.startswith(("T", "FT", "TP")):
        digits = "".join(d for d in c if d.isdigit())
        if digits:
            return "temporal_L" if int(digits[-1]) % 2 == 1 else "temporal_R"
        return "temporal_M"
    if c.startswith(("O", "I")):
        return "occipital"
    if c.startswith("P"):
        return "parietal"
    if c.startswith(("C", "FC")):
        return "central"
    if c.startswith(("F", "AF")):
        return "frontal"
    return None


def build_region_labels(channel_names: list[str]) -> dict[str, str]:
    labels = {}
    for ch in channel_names:
        z = zone_of(ch)
        if z is not None:
            labels[ch] = z
    return labels


# --------------------------------------------------------------------------- #
# Real short multi-channel EEG waveform snippet (for real-time playback)
# --------------------------------------------------------------------------- #

def extract_waveform_snippet(
    data: np.ndarray, rate_hz: float, ch_names: list[str],
    target_rate_hz: float = 125.0, duration_s: float = 4.0,
) -> dict[str, Any] | None:
    """Real short multi-channel EEG segment for a real-time oscilloscope-style trace.

    `data` is `(samples, channels)`, the same array `read_condition` returns before
    any band-limiting -- this is real recorded voltage, not simulated. Picks up to 4
    representative channels (Fz/Cz/Pz/Oz if present in this montage; otherwise the
    first real channel found in each of the frontal/central/parietal/occipital zones
    via `zone_of`), takes a real `duration_s`-second segment from the MIDDLE of this
    condition's analyzed recording (avoiding onset/offset filter-edge artifacts), and
    decimates it to `target_rate_hz` -- downsampled only for a compact payload, not
    smoothed or synthesized; every sample value is real. Returns `None` when no
    channel maps to a known zone at all.
    """
    from scipy.signal import decimate

    preferred = ["Fz", "Cz", "Pz", "Oz"]
    chosen: list[int] = []
    for name in preferred:
        if name in ch_names:
            chosen.append(ch_names.index(name))
    if len(chosen) < 4:
        for zone_target in ("frontal", "central", "parietal", "occipital"):
            if len(chosen) >= 4:
                break
            for i, ch in enumerate(ch_names):
                if i in chosen:
                    continue
                if zone_of(ch) == zone_target:
                    chosen.append(i)
                    break
    if not chosen:
        return None

    n_samples = data.shape[0]
    span = min(n_samples, int(round(duration_s * rate_hz)))
    start = max(0, (n_samples - span) // 2)
    chunk = data[start : start + span, chosen]  # (span, n_chosen)

    factor = max(1, int(round(rate_hz / target_rate_hz)))
    if factor > 1 and chunk.shape[0] > factor * 4:
        chunk = decimate(chunk, factor, axis=0, ftype="fir", zero_phase=True)
        eff_rate = rate_hz / factor
    else:
        eff_rate = rate_hz

    return {
        "channels": [ch_names[i] for i in chosen],
        "sfreq": float(eff_rate),
        "samples": [np.round(chunk[:, k], 3).astype(float).tolist() for k in range(chunk.shape[1])],
    }


# --------------------------------------------------------------------------- #
# Real per-zone EEG band power (delta/theta/alpha/beta/gamma_low), Welch PSD
# --------------------------------------------------------------------------- #

def zone_band_power(
    data: np.ndarray, rate_hz: float, ch_names: list[str], montage: np.ndarray | None = None
) -> dict[str, Any] | None:
    """Real per-zone relative band power for one condition's recording.

    `data` is `(samples, channels)`, the same array `read_condition` returns
    before `window_topology`'s internal 30-80Hz band-limiting -- this computes
    the classic delta/theta/alpha/beta/gamma_low decomposition
    (`sciencer_d.btc_icft.level_m.real_features.compute_band_power`, real
    `scipy.signal.welch` PSD) per channel, then averages each band's real
    relative power across the channels in a coarse scalp zone
    (`dual_engine.anesthesia_signed_winding_pipeline.zone_of`'s 10-20-naming
    zone map -- explicitly a naming convention, not an anatomical atlas).
    Returns `None` (not a fabricated empty dict) when no channel name maps to
    a known zone.

    `montage`, when given, is the same `(n, 3)` array `read_condition` already
    returns (its xy plane is the real sensor 2D projection): this additionally
    computes each zone's real centroid xy position -- the mean position of
    exactly the same real channels this zone's band power was averaged from --
    so a viewer can place a real, honest "which zone is this" marker rather
    than an approximated one.
    """
    from sciencer_d.btc_icft.level_m.real_features import DEFAULT_BANDS, compute_band_power

    labels = build_region_labels(ch_names)

    if not labels:
        return None
    zone_bands: dict[str, dict[str, list[float]]] = {}
    zone_xy: dict[str, list[list[float]]] = {}
    for i, ch in enumerate(ch_names):
        zone = labels.get(ch)
        if zone is None:
            continue
        bp = compute_band_power(data[:, i], rate_hz, bands=DEFAULT_BANDS)
        if not bp:
            continue
        bucket = zone_bands.setdefault(zone, {b: [] for b in DEFAULT_BANDS})
        for band in DEFAULT_BANDS:
            rel = bp.get(f"{band}_power_rel")
            if rel is not None and np.isfinite(rel):
                bucket[band].append(rel)
        if montage is not None and i < len(montage) and np.all(np.isfinite(montage[i][:2])):
            zone_xy.setdefault(zone, []).append([float(montage[i][0]), float(montage[i][1])])
    if not zone_bands:
        return None
    out: dict[str, Any] = {}
    for zone, bands in zone_bands.items():
        entry: dict[str, Any] = {
            "bands_power_rel": {b: (float(np.mean(v)) if v else None) for b, v in bands.items()},
            "n_channels": max((len(v) for v in bands.values()), default=0),
        }
        xy = zone_xy.get(zone)
        entry["centroid_xy"] = [float(np.mean([p[0] for p in xy])), float(np.mean([p[1] for p in xy]))] if xy else None
        out[zone] = entry
    return out


# --------------------------------------------------------------------------- #
# Spatial defect snapshot (closes the command-center `spatial_artifact` gap)
# --------------------------------------------------------------------------- #

def spatial_defect_snapshot(
    phase: np.ndarray,
    montage: np.ndarray | None,
    beta1: int | None = None,
    last_plv: np.ndarray | None = None,
) -> dict[str, Any] | None:
    """Real channel-coordinate defect map from one condition's final window.

    Reuses `validation.montage_topology.signed_defect_map` unmodified -- the same
    tested function `dual_engine/anesthesia_signed_winding_pipeline.py` already
    runs on this dataset for its channel-mean report. `montage` is the `(n, 3)`
    array `read_condition` already extracted; its first two columns are the same
    xy plane `validation.montage_topology.get_channel_xy` would return, since both
    derive from the raw's `standard_1020` fallback montage set in
    `shared.data_loaders.eeg_bids_loader.read_local_raw`.

    Returns `None` (not a fabricated zero-filled record) when there is no montage,
    fewer than three finite positions, or fewer than three triangles survive
    triangulation -- callers must treat absence as absence.

    `last_plv`, when given, additionally computes `h1_cycles`: real H1
    birth/death channel-pair locations via `h1_cycle_channel_locations`, using
    the SAME `finite` mask this function already computes -- so the returned
    channel indices index directly into `channel_coordinates` below, guaranteed
    consistent by construction (one mask, used once, for both).
    """
    from validation.montage_topology import signed_defect_map, triangulate_xy

    if montage is None:
        return None
    xy = np.asarray(montage, float)[:, :2]
    finite = np.all(np.isfinite(xy), axis=1)
    if int(np.count_nonzero(finite)) < 3:
        return None
    xy = xy[finite]
    phase_last = np.asarray(phase, float)[finite, -1]
    amp_last = None  # only the phase snapshot is retained; amplitude masking is skipped, not faked

    try:
        triangles = triangulate_xy(xy)
        defects = signed_defect_map(phase_last, xy, triangles, amp_vec=amp_last, amp_quantile=None)
    except Exception:
        return None

    h1_cycles = None
    if last_plv is not None:
        try:
            h1_cycles = h1_cycle_channel_locations(last_plv, finite)
        except Exception:
            h1_cycles = None  # a degenerate/too-small submatrix is reported as null, not fabricated

    return {
        "channel_coordinates": xy.tolist(),
        "coordinate_frame": "sensor_2d_projection_of_standard_1020_montage",
        "phase": phase_last.tolist(),
        "beta1": beta1,
        "h1_cycles": h1_cycles,
        "defects": {
            "triangle_indices": defects["triangle_indices"].tolist(),
            "signed_winding": defects["signed_winding"].tolist(),
            "centroid_xy": defects["centroid_xy"].tolist(),
            "chirality": defects["chirality"].tolist(),
            "n_valid_triangles": defects["n_valid_triangles"],
        },
        "wave_vectors": None,
        "wave_vectors_note": "not implemented anywhere in this repo; reported null rather than fabricated",
        "quality_control": {
            "n_channels": int(xy.shape[0]),
            "n_channels_finite_position": int(np.count_nonzero(finite)),
            "n_valid_triangles": defects["n_valid_triangles"],
            "all_finite": bool(np.all(np.isfinite(defects["signed_winding"])) and np.all(np.isfinite(defects["centroid_xy"]))),
        },
    }


# --------------------------------------------------------------------------- #
# Per-subject processing
# --------------------------------------------------------------------------- #

def process_subject(subject_root: Path, subject: str, out_dir: Path, cfg: argparse.Namespace) -> dict[str, Any]:
    """Build the paired condition bundle, run PITNN falsification, summarise topology."""
    conditions: dict[str, dict[str, Any]] = {}
    arrays: dict[str, np.ndarray] = {}
    rate_hz: float | None = None
    paired_channels: list[str] | None = None

    for label, state_key in (("awake", "state_a"), ("sedated", "state_b")):
        vhdr = next(iter(sorted((subject_root / label).glob("*.vhdr"))), None)
        if vhdr is None:
            raise FileNotFoundError(f"{subject}: no {label} header fetched")
        data, rate, montage, ch_names = read_condition(
            vhdr,
            skip_seconds=cfg.skip_seconds,
            analyze_seconds=cfg.analyze_seconds,
            target_rate_hz=cfg.target_rate_hz,
        )
        # Both conditions must share a sampling rate: PITNN takes a single
        # `sample_rate_hz` for the concatenated pair, so a silent mismatch would
        # mis-scale one condition's spectrum.
        if rate_hz is not None and abs(rate - rate_hz) > 1e-9:
            raise ValueError(f"{subject}: condition sample rates differ ({rate_hz} vs {rate})")
        rate_hz = rate
        if paired_channels is not None and ch_names != paired_channels:
            raise ValueError(f"{subject}: condition EEG channel names or order differ")
        paired_channels = ch_names
        arrays[state_key] = data
        rows, phase, last_plv = window_topology(
            data,
            rate,
            montage,
            band=(cfg.band_low_hz, cfg.band_high_hz),
            window_seconds=cfg.window_seconds,
            plv_threshold=cfg.plv_threshold,
            landscape_layers=cfg.landscape_layers,
            export_cubical_persistence=cfg.export_persistence,
            keep_last_plv=cfg.export_h1_cycles,
        )
        last_beta1 = rows[-1]["filtration_beta1_max"] if rows else None
        spatial = (
            spatial_defect_snapshot(
                phase[:, :len(rows) * int(round(cfg.window_seconds * rate))]
                if phase is not None else None,
                montage, beta1=last_beta1, last_plv=last_plv if cfg.export_h1_cycles else None,
            )
            if cfg.export_spatial and rows else None
        )
        if spatial is not None:
            # Bind the snapshot where the selected subject and condition are known.
            spatial["subject_id"] = subject
            spatial["condition"] = label
        if spatial is not None and cfg.export_band_power:
            spatial["zone_band_power"] = zone_band_power(data, rate, ch_names, montage=montage)
        if spatial is not None and cfg.export_waveform:
            # Keep the whole analyzed stretch unless a shorter one was asked for,
            # so the signal viewer can scroll through it.
            spatial["eeg_waveform"] = extract_waveform_snippet(
                data, rate, ch_names, duration_s=cfg.waveform_seconds or cfg.analyze_seconds
            )
        conditions[label] = {
            "source_file": vhdr.name,
            "windows": rows,
            "summary": _condition_summary(rows),
            "spatial": spatial,
        }

    # PITNN consumes a two-condition NPZ (`state_a` / `state_b`, samples x channels)
    # through `sim.pitnn.ingest_empirical.ingest_conditions`. Both conditions must
    # Both conditions have already been checked for identical channel ordering.
    widths = (arrays["state_a"].shape[1], arrays["state_b"].shape[1])
    width = min(widths)
    channel_mismatch = widths[0] != widths[1]
    bundle_dir = out_dir / "bundles"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    bundle = bundle_dir / f"{subject}_conditions.npz"
    np.savez_compressed(bundle, state_a=arrays["state_a"][:, :width], state_b=arrays["state_b"][:, :width])

    from scripts.run_empirical_falsification import run_empirical_falsification

    report = run_empirical_falsification(
        input_file=bundle,
        condition_a_label="awake",
        condition_b_label="sedated",
        sample_rate_hz=float(rate_hz),
        output_dir=out_dir / "falsification" / subject,
        fast_tda=cfg.fast_tda,
        seed=cfg.seed,
        rg_block_size=0,
    )

    bottleneck = None
    if cfg.export_persistence:
        try:
            from core.persistence_export import bottleneck_distance, deserialize_diagram

            awake_h1 = deserialize_diagram(
                conditions["awake"]["windows"][-1]["cubical_persistence"]["diagrams"]["1"]
            )
            sedated_h1 = deserialize_diagram(
                conditions["sedated"]["windows"][-1]["cubical_persistence"]["diagrams"]["1"]
            )
            bottleneck = bottleneck_distance(awake_h1, sedated_h1)
        except Exception:
            bottleneck = None  # a missing/degenerate diagram is reported as null, not zero

    record = {
        "subject": subject,
        "sample_rate_hz": float(rate_hz),
        "n_channels": int(width),
        "n_channels_per_condition": {"awake": int(widths[0]), "sedated": int(widths[1])},
        "channel_count_mismatch": bool(channel_mismatch),
        "n_samples_per_condition": int(min(arrays["state_a"].shape[0], arrays["state_b"].shape[0])),
        "band_hz": [cfg.band_low_hz, cfg.band_high_hz],
        "topology": {label: conditions[label]["summary"] for label in conditions},
        "topology_windows": {label: conditions[label]["windows"] for label in conditions},
        "source_files": {label: conditions[label]["source_file"] for label in conditions},
        "spatial": {label: conditions[label]["spatial"] for label in conditions},
        "cubical_h1_bottleneck_distance_last_window": bottleneck,
        "pitnn": {
            "bayes_factor": float(report["bayes_factor"]),
            "delta_aicc": float(report["delta_aicc"]),
            "verdict": report["verdict"],
            "awake": report["conditions"]["awake"]["topology"],
            "sedated": report["conditions"]["sedated"]["topology"],
            "awake_inversion": report["conditions"]["awake"]["inversion"],
            "sedated_inversion": report["conditions"]["sedated"]["inversion"],
        },
    }
    (out_dir / "subjects").mkdir(parents=True, exist_ok=True)
    (out_dir / "subjects" / f"{subject}.json").write_text(
        json.dumps(record, indent=2, sort_keys=True, default=float), encoding="utf-8"
    )
    return {
        "verdict": record["pitnn"]["verdict"],
        "bayes_factor": record["pitnn"]["bayes_factor"],
        "awake_landscape": record["topology"]["awake"]["mean_landscape_area"],
        "sedated_landscape": record["topology"]["sedated"]["mean_landscape_area"],
    }


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=_REPO_ROOT / "outputs" / "pitnn_cohort" / "ds005620")
    p.add_argument("--work-root", type=Path, default=_REPO_ROOT / "data" / "ds005620_stream")
    p.add_argument("--download-seconds", type=float, default=40.0, help="ranged .eeg prefix per recording")
    p.add_argument("--skip-seconds", type=float, default=5.0, help="discard recording onset (settling/artefact)")
    p.add_argument("--analyze-seconds", type=float, default=30.0)
    p.add_argument("--target-rate-hz", type=float, default=500.0, help="decimate from the native 5000 Hz")
    p.add_argument("--window-seconds", type=float, default=10.0)
    p.add_argument("--band-low-hz", type=float, default=30.0)
    p.add_argument("--band-high-hz", type=float, default=80.0)
    p.add_argument("--plv-threshold", type=float, default=0.5)
    p.add_argument("--landscape-layers", type=int, default=3)
    p.add_argument("--fast-tda", action="store_true")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--limit", type=int, default=None, help="bound subjects processed this invocation")
    p.add_argument("--keep-raw", action="store_true")
    p.add_argument(
        "--allow-network", action="store_true",
        help="Permit downloads from the OpenNeuro S3 bucket. Without it the run stops before any network access.",
    )
    p.add_argument(
        "--export-spatial", action="store_true",
        help="save a real channel-coordinate defect map per condition (closes the "
             "command-center spatial_artifact gap); adds one Delaunay triangulation "
             "per condition per subject, negligible cost",
    )
    p.add_argument(
        "--export-persistence", action="store_true",
        help="save GUDHI cubical persistence (H0/H1) of the last window's PLV matrix "
             "per condition, plus the awake-vs-sedated H1 bottleneck distance; "
             "requires the optional gudhi dependency",
    )
    p.add_argument(
        "--export-h1-cycles", action="store_true",
        help="save real H1 birth/death channel-pair locations (via "
             "core.topology.extract_h1_cycle_locations) for the last window's PLV "
             "matrix per condition, restricted to channels with a finite montage "
             "position -- requires --export-spatial (the channel_coordinates these "
             "index into) and the optional gudhi dependency",
    )
    p.add_argument(
        "--export-band-power", action="store_true",
        help="save real per-zone delta/theta/alpha/beta/gamma_low relative band "
             "power (Welch PSD, sciencer_d.btc_icft.level_m.real_features) per "
             "condition, averaged across each 10-20-naming-convention scalp zone "
             "(dual_engine.anesthesia_signed_winding_pipeline.zone_of) -- requires "
             "--export-spatial",
    )
    p.add_argument(
        "--export-waveform", action="store_true",
        help="save a real 4-channel (Fz/Cz/Pz/Oz or zone-based fallback), "
             "125Hz-decimated EEG waveform stretch per condition, for the scrolling "
             "signal viewer -- requires --export-spatial",
    )
    p.add_argument(
        "--waveform-seconds", type=float, default=None,
        help="length of the --export-waveform stretch, taken from the middle of the "
             "analyzed signal (default: all of --analyze-seconds)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    cfg = parser().parse_args(argv)
    if cfg.download_seconds < cfg.skip_seconds + cfg.analyze_seconds:
        parser().error("--download-seconds must cover --skip-seconds + --analyze-seconds")
    if cfg.target_rate_hz <= 2.0 * cfg.band_high_hz:
        parser().error("--target-rate-hz must exceed twice --band-high-hz (Nyquist)")

    if not cfg.allow_network:
        parser().error("downloads from the OpenNeuro S3 bucket need --allow-network")

    client = _s3_client()
    pairs = list_recording_keys(client)
    cfg.out.mkdir(parents=True, exist_ok=True)
    (cfg.out / "pairing.json").write_text(json.dumps(pairs, indent=2, sort_keys=True), encoding="utf-8")
    print(f"{len(pairs)} paired subjects discovered on S3.")

    def sync_subject_fn(subject: str, work_path: Path) -> Path:
        root = work_path / subject
        for label in ("awake", "sedated"):
            fetch_recording(client, pairs[subject][label], root / label, cfg.download_seconds,
                            allow_network=cfg.allow_network)
        return root

    def process_fn(subject_root: Path, subject: str, out_path: Path) -> dict:
        return process_subject(subject_root, subject, out_path, cfg)

    manifest = base_runner.run_streaming_loop(
        sorted(pairs),
        cfg.out,
        cfg.work_root,
        sync_subject_fn,
        process_fn,
        limit=cfg.limit,
        keep_raw=cfg.keep_raw,
        record={
            "source": "tools/stream_pitnn_cohort_ds005620.py", "dataset_id": "ds005620",
            "data_mode": "openneuro",
            "params": {k: v for k, v in vars(cfg).items() if k not in ("out", "work_root", "allow_network")},
        },
    )
    print(
        json.dumps(
            {
                "processed": len(manifest["processed_subjects"]),
                "failed": len(manifest["failed_subjects"]),
                "out": str(cfg.out),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

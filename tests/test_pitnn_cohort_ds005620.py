"""Offline tests for the ds005620 PITNN cohort streaming tool.

Every test here runs without network or MNE: they cover the pure decision logic
(recording pairing, byte-range arithmetic, PLV identity, summary aggregation) that
determines whether the cohort run fetches the right bytes and compares the right
recordings.
"""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

_HAVE_GUDHI = importlib.util.find_spec("gudhi") is not None


from tools import stream_pitnn_cohort_ds005620 as cohort
from tools.streaming.base_runner import NetworkDisabledError
from tools.stream_pitnn_cohort_ds005620 import (
    RemoteSidecarBoundError,
    _HEADER_MAX_BYTES,
    _condition_summary,
    _eeg_prefix_bytes,
    _plv_matrix,
    extract_waveform_snippet,
    fetch_recording,
    h1_cycle_channel_locations,
    list_recording_keys,
    spatial_defect_snapshot,
    zone_band_power,
)

_HEADER = (
    "Brain Vision Data Exchange Header File Version 1.0\n"
    "[Common Infos]\n"
    "DataFile=sub-1010_task-awake_acq-EC_eeg.eeg\n"
    "DataFormat=BINARY\n"
    "DataOrientation=MULTIPLEXED\n"
    "NumberOfChannels=65\n"
    "SamplingInterval=200.0\n"
    "[Binary Infos]\n"
    "BinaryFormat=IEEE_FLOAT_32\n"
)


@pytest.mark.parametrize("value", ["TIMEDOMAIN", "timedomain", "TimeDomain"])
def test_time_domain_declaration_is_case_insensitive(value):
    header = _HEADER.replace("[Common Infos]\n", f"[Common Infos]\nDataType={value}\n")
    assert _eeg_prefix_bytes(header, 1.0, 260 * 10**7) == _eeg_prefix_bytes(_HEADER, 1.0, 260 * 10**7)


@pytest.mark.parametrize("declaration", [
    "DataType=FREQUENCYDOMAIN\n", "DataType=\n",
    "DataType=TIMEDOMAIN\ndatatype=timedomain\n",
])
def test_invalid_or_duplicate_time_domain_declarations_are_rejected(declaration):
    header = _HEADER.replace("[Common Infos]\n", f"[Common Infos]\n{declaration}")
    with pytest.raises(RemoteSidecarBoundError):
        _eeg_prefix_bytes(header, 1.0, 260 * 10**7)


class _FakePaginator:
    def __init__(self, keys: list[str]) -> None:
        self._keys = keys

    def paginate(self, **_kwargs):
        yield {"Contents": [{"Key": k, "Size": 1} for k in self._keys]}


class _FakeClient:
    def __init__(self, keys: list[str]) -> None:
        self._keys = keys

    def get_paginator(self, _name: str) -> _FakePaginator:
        return _FakePaginator(self._keys)


class _FakeBody:
    def __init__(self, data: bytes) -> None:
        self._buf = io.BytesIO(data)
        self.unbounded_reads = 0

    def read(self, n: int | None = None) -> bytes:
        if n is None:
            self.unbounded_reads += 1
            raise AssertionError("unbounded Body.read() is forbidden")
        return self._buf.read(n)


class _FakeObjectStore:
    """In-memory S3 stand-in: head_object + ranged get_object only. No network."""

    def __init__(
        self,
        objects: dict[str, bytes],
        *,
        sizes: dict[str, object] | None = None,
    ) -> None:
        self.objects = objects
        self.sizes = sizes or {}
        self.head_keys: list[str] = []
        self.get_calls: list[tuple[str, str]] = []

    def head_object(self, Bucket: str, Key: str) -> dict:
        self.head_keys.append(Key)
        if Key in self.sizes:
            size = self.sizes[Key]
            if size is _MISSING_SIZE:
                return {}
            return {"ContentLength": size}
        if Key not in self.objects:
            raise KeyError(Key)
        return {"ContentLength": len(self.objects[Key])}

    def get_object(self, Bucket: str, Key: str, Range: str | None = None) -> dict:
        if Range is None:
            raise AssertionError(f"get_object({Key}) must declare Range")
        self.get_calls.append((Key, Range))
        if Key not in self.objects:
            raise KeyError(Key)
        start, end = (int(value) for value in Range.removeprefix("bytes=").split("-"))
        return {"Body": _FakeBody(self.objects[Key][start : end + 1])}


_MISSING_SIZE = object()
_VHDR_KEY = "ds005620/sub-1010/eeg/sub-1010_task-awake_acq-EC_eeg.vhdr"
_VMRK_KEY = _VHDR_KEY[: -len(".vhdr")] + ".vmrk"
_EEG_KEY = _VHDR_KEY[: -len(".vhdr")] + ".eeg"
_MARKER_TEXT = (b"Brain Vision Data Exchange Marker File Version 1.0\n"
                b"[Common Infos]\nDataFile=sub-1010_task-awake_acq-EC_eeg.eeg\n"
                b"[Marker Infos]\nMk1=New Segment,,1,1,0\n")


def _eeg_bytes_for(duration_seconds: float) -> bytes:
    want = _eeg_prefix_bytes(_HEADER, duration_seconds=duration_seconds, full_size=260 * 10**7)
    return b"\x00" * want


def _keys(subject: str) -> list[str]:
    base = f"ds005620/{subject}/eeg/{subject}"
    return [
        f"{base}_task-awake_acq-EC_eeg.vhdr",
        f"{base}_task-awake_acq-EO_eeg.vhdr",
        f"{base}_task-awake_acq-tms_eeg.vhdr",
        f"{base}_task-sed_acq-rest_run-2_eeg.vhdr",
        f"{base}_task-sed_acq-rest_run-1_eeg.vhdr",
        f"{base}_task-sed2_acq-rest_run-1_eeg.vhdr",
    ]


def test_pairing_prefers_eyes_closed_awake_and_lowest_sed_run() -> None:
    """Eyes-closed rest is the awake counterpart; sedation uses the first run."""
    pairs = list_recording_keys(_FakeClient(_keys("sub-1010")))
    assert set(pairs) == {"sub-1010"}
    assert pairs["sub-1010"]["awake"].endswith("task-awake_acq-EC_eeg.vhdr")
    assert pairs["sub-1010"]["sedated"].endswith("task-sed_acq-rest_run-1_eeg.vhdr")


def test_pairing_excludes_tms_acquisition() -> None:
    """TMS-evoked recordings are a different regime and must never be the awake side."""
    pairs = list_recording_keys(_FakeClient(_keys("sub-1010")))
    assert "acq-tms" not in pairs["sub-1010"]["awake"]


def test_pairing_falls_back_to_sed2_when_sed_absent() -> None:
    keys = [k for k in _keys("sub-1016") if "task-sed_acq" not in k]
    pairs = list_recording_keys(_FakeClient(keys))
    assert pairs["sub-1016"]["sedated"].endswith("task-sed2_acq-rest_run-1_eeg.vhdr")


def test_subject_without_sedation_is_dropped_not_substituted() -> None:
    """sub-1037 really has zero sedation recordings; the cohort must lose it, not fake it."""
    keys = [k for k in _keys("sub-1037") if "task-sed" not in k]
    assert list_recording_keys(_FakeClient(keys)) == {}


def test_subject_without_awake_is_dropped() -> None:
    keys = [k for k in _keys("sub-9999") if "task-awake" not in k]
    assert list_recording_keys(_FakeClient(keys)) == {}


def test_eeg_prefix_bytes_lands_on_whole_sample_boundary() -> None:
    """A truncated .eeg is only a valid recording if it holds whole samples."""
    want = _eeg_prefix_bytes(_HEADER, duration_seconds=40.0, full_size=260 * 10**7)
    # 40 s at 200 us interval = 200_000 samples; 65 channels x 4 bytes each.
    assert want == 200_000 * 65 * 4
    assert want % (65 * 4) == 0


def test_eeg_prefix_bytes_never_exceeds_object_size() -> None:
    small = 1234 * 65 * 4
    assert _eeg_prefix_bytes(_HEADER, duration_seconds=10**6, full_size=small) == small


def test_eeg_prefix_bytes_handles_int16_format() -> None:
    header = _HEADER.replace("IEEE_FLOAT_32", "INT_16")
    assert _eeg_prefix_bytes(header, duration_seconds=1.0, full_size=130 * 10**7) == 5000 * 65 * 2


@pytest.mark.parametrize("old,new", [
    ("MULTIPLEXED", "VECTORIZED"),
    ("DataFormat=BINARY", "DataType=FREQUENCYDOMAIN\nDataFormat=BINARY"),
    ("IEEE_FLOAT_32", "UNKNOWN"),
    ("SamplingInterval=200.0", "SamplingInterval=0"),
    ("NumberOfChannels=65", "NumberOfChannels=65\nNumberOfChannels=64"),
    ("NumberOfChannels=65", "NumberOfChannels=6_5"),
    ("SamplingInterval=200.0", "SamplingInterval=2_00.0"),
    ("DataOrientation=MULTIPLEXED", "DataOrientation=MULTIPLEXED\n dataorientation = VECTORIZED"),
    ("BinaryFormat=IEEE_FLOAT_32", "BinaryFormat=IEEE_FLOAT_32\n BINARYFORMAT = INT_16"),
])
def test_prefix_rejects_unsupported_or_ambiguous_format(old, new) -> None:
    with pytest.raises(RemoteSidecarBoundError):
        _eeg_prefix_bytes(_HEADER.replace(old, new), duration_seconds=1.0, full_size=10**9)


@pytest.mark.parametrize("duration,size", [(float("nan"), 2600), (0, 2600), (1.0, 2601)])
def test_prefix_rejects_invalid_duration_or_partial_frame(duration, size) -> None:
    with pytest.raises(RemoteSidecarBoundError):
        _eeg_prefix_bytes(_HEADER, duration_seconds=duration, full_size=size)


def test_prefix_rejects_underflow_to_zero_samples() -> None:
    header = _HEADER.replace("SamplingInterval=200.0", "SamplingInterval=1e300")
    with pytest.raises(RemoteSidecarBoundError, match="sample count"):
        _eeg_prefix_bytes(header, duration_seconds=5e-324, full_size=2600)


def test_prefix_rejects_structural_field_in_wrong_section() -> None:
    header = _HEADER.replace("DataOrientation=MULTIPLEXED\n", "") + "DataOrientation=MULTIPLEXED\n"
    with pytest.raises(RemoteSidecarBoundError, match="misplaced"):
        _eeg_prefix_bytes(header, duration_seconds=1.0, full_size=2600)


@pytest.mark.parametrize("field", ["DataFile=other.eeg", "MarkerFile=other.vmrk"])
def test_fetch_rejects_foreign_sibling_before_eeg_request(tmp_path: Path, field: str) -> None:
    header = _HEADER.replace("[Common Infos]\n", f"[Common Infos]\n{field}\n")
    if field.startswith("DataFile"):
        header = _HEADER.replace("DataFile=sub-1010_task-awake_acq-EC_eeg.eeg", field)
    client = _FakeObjectStore({_VHDR_KEY: header.encode(), _EEG_KEY: bytes(2600)})
    with pytest.raises(RemoteSidecarBoundError):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=0.001, allow_network=True)
    assert all(key != _EEG_KEY for key, _ in client.get_calls)


def test_fetch_recording_rejects_oversized_header(tmp_path: Path) -> None:
    """C2: a .vhdr whose declared ContentLength exceeds the sidecar budget must fail closed."""
    client = _FakeObjectStore(
        {_VHDR_KEY: _HEADER.encode("utf-8")},
        sizes={_VHDR_KEY: _HEADER_MAX_BYTES + 1},
    )
    with pytest.raises(RemoteSidecarBoundError, match="exceeds sidecar budget"):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=0.001, allow_network=True)
    assert client.get_calls == []
    assert not any(tmp_path.glob("*.vhdr"))


def test_fetch_recording_rejects_oversized_markers(tmp_path: Path) -> None:
    """C3: markers stay optional only for missing objects, not for an oversize .vmrk."""
    duration = 0.001
    client = _FakeObjectStore(
        {
            _VHDR_KEY: _HEADER.replace("[Common Infos]\n", "[Common Infos]\nMarkerFile=sub-1010_task-awake_acq-EC_eeg.vmrk\n").encode("utf-8"),
            _VMRK_KEY: _MARKER_TEXT,
            _EEG_KEY: _eeg_bytes_for(duration),
        },
        sizes={_VMRK_KEY: _HEADER_MAX_BYTES + 1},
    )
    with pytest.raises(RemoteSidecarBoundError, match="exceeds sidecar budget"):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=duration, allow_network=True)
    assert all(key != _VMRK_KEY for key, _range in client.get_calls)


def test_fetch_recording_rejects_missing_header_size(tmp_path: Path) -> None:
    """C2: refuse .vhdr transfer when head_object omits ContentLength."""
    client = _FakeObjectStore(
        {_VHDR_KEY: _HEADER.encode("utf-8")},
        sizes={_VHDR_KEY: _MISSING_SIZE},
    )
    with pytest.raises(RemoteSidecarBoundError, match="size is unknown"):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=0.001, allow_network=True)
    assert client.get_calls == []


def test_fetch_recording_rejects_missing_marker_size(tmp_path: Path) -> None:
    """C3: a present .vmrk with no ContentLength is not treated as optional-missing."""
    duration = 0.001
    client = _FakeObjectStore(
        {
            _VHDR_KEY: _HEADER.replace("[Common Infos]\n", "[Common Infos]\nMarkerFile=sub-1010_task-awake_acq-EC_eeg.vmrk\n").encode("utf-8"),
            _VMRK_KEY: _MARKER_TEXT,
            _EEG_KEY: _eeg_bytes_for(duration),
        },
        sizes={_VMRK_KEY: _MISSING_SIZE},
    )
    with pytest.raises(RemoteSidecarBoundError, match="size is unknown"):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=duration, allow_network=True)
    assert all(key != _VMRK_KEY for key, _range in client.get_calls)


def test_fetch_recording_happy_small_header_and_optional_markers(tmp_path: Path) -> None:
    """Small sidecars pass the budget; ranged .eeg still lands; missing markers stay optional."""
    duration = 0.001
    eeg = _eeg_bytes_for(duration)
    client = _FakeObjectStore(
        {
            _VHDR_KEY: _HEADER.encode("utf-8"),
            _EEG_KEY: eeg,
        }
    )
    vhdr_path = fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=duration, allow_network=True)
    assert vhdr_path.read_text(encoding="utf-8") == _HEADER
    assert (tmp_path / Path(_EEG_KEY).name).read_bytes() == eeg
    assert not (tmp_path / Path(_VMRK_KEY).name).exists()
    assert _VHDR_KEY in client.head_keys
    vhdr_gets = [rng for key, rng in client.get_calls if key == _VHDR_KEY]
    assert vhdr_gets == [f"bytes=0-{len(_HEADER) - 1}"]
    eeg_gets = [rng for key, rng in client.get_calls if key == _EEG_KEY]
    assert eeg_gets == [f"bytes=0-{len(eeg) - 1}"]


def test_fetch_recording_writes_small_markers_when_present(tmp_path: Path) -> None:
    duration = 0.001
    eeg = _eeg_bytes_for(duration)
    client = _FakeObjectStore(
        {
            _VHDR_KEY: _HEADER.replace("[Common Infos]\n", "[Common Infos]\nMarkerFile=sub-1010_task-awake_acq-EC_eeg.vmrk\n").encode("utf-8"),
            _VMRK_KEY: _MARKER_TEXT,
            _EEG_KEY: eeg,
        }
    )
    fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=duration, allow_network=True)
    assert (tmp_path / Path(_VMRK_KEY).name).read_bytes() == _MARKER_TEXT
    vmrk_gets = [rng for key, rng in client.get_calls if key == _VMRK_KEY]
    assert vmrk_gets == [f"bytes=0-{len(_MARKER_TEXT) - 1}"]


def test_fetch_recording_rejects_non_vhdr_key(tmp_path: Path) -> None:
    """Must fail closed if the input key is not a .vhdr file."""
    client = _FakeObjectStore({})
    with pytest.raises(RemoteSidecarBoundError, match=r"\.vhdr"):
        fetch_recording(client, "ds005620/sub-1010/eeg/not_a_vhdr.txt", tmp_path, duration_seconds=0.001, allow_network=True)


def test_fetch_recording_rejects_missing_eeg_size(tmp_path: Path) -> None:
    """Must fail closed if .eeg object size cannot be determined."""
    duration = 0.001
    client = _FakeObjectStore(
        {
            _VHDR_KEY: _HEADER.encode("utf-8"),
            _EEG_KEY: _eeg_bytes_for(duration),
        },
        sizes={_EEG_KEY: _MISSING_SIZE},
    )
    with pytest.raises(RemoteSidecarBoundError, match="size is unknown"):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=duration, allow_network=True)


def test_fetch_recording_cleans_up_interrupted_partial_eeg(tmp_path: Path) -> None:
    """If .eeg download is interrupted by an error, the partial file must not remain on disk."""
    duration = 0.001

    class FailingBody:
        def read(self, n=None):
            raise IOError("connection reset during ranged download")

    class InterruptedStore(_FakeObjectStore):
        def get_object(self, Bucket: str, Key: str, Range: str | None = None) -> dict:
            if Key == _EEG_KEY:
                return {"Body": FailingBody()}
            return super().get_object(Bucket, Key, Range)

    client = InterruptedStore(
        {
            _VHDR_KEY: _HEADER.encode("utf-8"),
            _EEG_KEY: _eeg_bytes_for(duration),
        }
    )
    with pytest.raises(IOError, match="connection reset"):
        fetch_recording(client, _VHDR_KEY, tmp_path, duration_seconds=duration, allow_network=True)
    # Ensure no .eeg.part files are left behind
    part_files = list(tmp_path.glob("*.part*"))
    assert part_files == [], f"stale partial files found: {part_files}"


def test_plv_matrix_matches_naive_definition() -> None:

    """The (z @ z^H)/N identity must equal the explicit pairwise-difference mean."""
    rng = np.random.default_rng(0)
    phase = rng.uniform(-np.pi, np.pi, size=(9, 400))
    naive = np.abs(np.mean(np.exp(1j * (phase[:, None, :] - phase[None, :, :])), axis=2))
    np.fill_diagonal(naive, 0.0)
    np.testing.assert_allclose(_plv_matrix(phase), (naive + naive.T) / 2, atol=1e-12)


def test_plv_matrix_is_symmetric_and_bounded() -> None:
    rng = np.random.default_rng(1)
    plv = _plv_matrix(rng.uniform(-np.pi, np.pi, size=(12, 256)))
    np.testing.assert_allclose(plv, plv.T, atol=1e-12)
    assert plv.min() >= 0.0 and plv.max() <= 1.0
    assert np.allclose(np.diag(plv), 0.0)


def test_plv_of_identical_phases_is_one_offdiagonal() -> None:
    phase = np.tile(np.linspace(0.0, 8.0, 300), (5, 1))
    plv = _plv_matrix(phase)
    off = ~np.eye(5, dtype=bool)
    np.testing.assert_allclose(plv[off], 1.0, atol=1e-12)


def test_condition_summary_ignores_missing_spatial_charge() -> None:
    rows = [
        {"filtration_beta1_max": 2, "integrated_landscape_area": 0.5, "mean_plv": 0.4, "q_spatial": None},
        {"filtration_beta1_max": 4, "integrated_landscape_area": 1.5, "mean_plv": 0.6, "q_spatial": 3.0},
    ]
    summary = _condition_summary(rows)
    assert summary["windows"] == 2
    assert summary["mean_beta1"] == pytest.approx(3.0)
    assert summary["mean_landscape_area"] == pytest.approx(1.0)
    assert summary["mean_q_spatial"] == pytest.approx(3.0)  # the null is skipped, not counted as 0


def test_condition_summary_empty_is_null_not_zero() -> None:
    summary = _condition_summary([])
    assert summary["windows"] == 0
    assert summary["mean_landscape_area"] is None
    assert summary["mean_q_spatial"] is None


def _vortex_montage_and_phase(charge: int = 1):
    """8 sensors on a circle + a center, phase = charge * polar angle: a genuine
    integer-winding vortex with a known answer to check the defect map against."""
    angles = np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False)
    xy = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    xy = np.vstack([xy, [0.0, 0.0]])
    montage = np.hstack([xy, np.zeros((9, 1))])
    phase_values = np.concatenate([charge * angles, [0.0]])
    phase = np.tile(phase_values[:, None], (1, 5))  # (channels, samples)
    return montage, phase


def test_spatial_defect_snapshot_recovers_known_vortex_charge() -> None:
    """Total signed winding over all triangles must equal the field's real charge."""
    montage, phase = _vortex_montage_and_phase(charge=1)
    snapshot = spatial_defect_snapshot(phase, montage, beta1=4)
    assert snapshot is not None
    assert snapshot["beta1"] == 4
    assert snapshot["defects"]["n_valid_triangles"] > 0
    assert sum(snapshot["defects"]["signed_winding"]) == pytest.approx(1.0, abs=1e-6)
    assert snapshot["coordinate_frame"] == "sensor_2d_projection_of_standard_1020_montage"
    assert len(snapshot["channel_coordinates"]) == 9
    assert len(snapshot["phase"]) == 9
    assert snapshot["wave_vectors"] is None  # not implemented; must not be fabricated
    assert snapshot["quality_control"]["all_finite"] is True


def test_spatial_defect_snapshot_negative_charge_flips_sign() -> None:
    montage, phase = _vortex_montage_and_phase(charge=-1)
    snapshot = spatial_defect_snapshot(phase, montage)
    assert sum(snapshot["defects"]["signed_winding"]) == pytest.approx(-1.0, abs=1e-6)


def test_spatial_defect_snapshot_none_montage_returns_none() -> None:
    _, phase = _vortex_montage_and_phase()
    assert spatial_defect_snapshot(phase, None) is None


def test_spatial_defect_snapshot_too_few_channels_returns_none() -> None:
    montage, phase = _vortex_montage_and_phase()
    assert spatial_defect_snapshot(phase[:2], montage[:2]) is None


def test_spatial_defect_snapshot_drops_non_finite_positions_not_fabricates() -> None:
    montage, phase = _vortex_montage_and_phase()
    montage = montage.copy()
    montage[3, :2] = np.nan  # one bad sensor position
    snapshot = spatial_defect_snapshot(phase, montage)
    assert snapshot is not None
    assert snapshot["quality_control"]["n_channels_finite_position"] == 8
    assert len(snapshot["channel_coordinates"]) == 8


def test_spatial_defect_snapshot_h1_cycles_none_without_last_plv() -> None:
    """No last_plv passed -> h1_cycles must be null, never a fabricated empty list."""
    montage, phase = _vortex_montage_and_phase()
    snapshot = spatial_defect_snapshot(phase, montage)
    assert snapshot["h1_cycles"] is None


def test_spatial_defect_snapshot_h1_cycles_indices_valid_in_finite_channel_space() -> None:
    """When last_plv is given, h1_cycles' channel indices must be valid indices into
    the SAME channel_coordinates array this snapshot returns -- the whole point of
    computing them from a submatrix restricted to the identical finite mask."""
    montage, phase = _vortex_montage_and_phase()
    rng = np.random.default_rng(0)
    # a real-shaped PLV matrix (symmetric, unit diagonal, off-diagonal in [0,1])
    raw = rng.random((9, 9))
    plv = np.clip((raw + raw.T) / 2.0, 0.0, 1.0)
    np.fill_diagonal(plv, 1.0)
    snapshot = spatial_defect_snapshot(phase, montage, last_plv=plv)
    assert snapshot is not None
    if _HAVE_GUDHI:
        assert snapshot["h1_cycles"] is not None
        n_finite = len(snapshot["channel_coordinates"])
        for cycle in snapshot["h1_cycles"]:
            for r, c in (cycle["birth_cell"], cycle["death_cell"]):
                assert 0 <= r < n_finite and 0 <= c < n_finite
    else:
        assert snapshot["h1_cycles"] is None


def test_spatial_defect_snapshot_h1_cycles_restricted_to_finite_submatrix() -> None:
    """A channel with a non-finite position must never appear in h1_cycles --
    last_plv is the FULL (unfiltered) matrix, so this checks the function actually
    restricts to the finite submatrix rather than indexing the raw one."""
    montage, phase = _vortex_montage_and_phase()
    montage = montage.copy()
    montage[3, :2] = np.nan
    rng = np.random.default_rng(1)
    raw = rng.random((9, 9))
    plv = np.clip((raw + raw.T) / 2.0, 0.0, 1.0)
    np.fill_diagonal(plv, 1.0)
    snapshot = spatial_defect_snapshot(phase, montage, last_plv=plv)
    assert snapshot is not None
    n_finite = len(snapshot["channel_coordinates"])
    assert n_finite == 8
    for cycle in (snapshot["h1_cycles"] or []):
        for r, c in (cycle["birth_cell"], cycle["death_cell"]):
            assert 0 <= r < n_finite and 0 <= c < n_finite


def test_h1_cycle_channel_locations_too_few_channels_returns_empty() -> None:
    plv = np.eye(2)
    mask = np.array([True, True])
    assert h1_cycle_channel_locations(plv, mask) == []


def test_h1_cycle_channel_locations_deduplicates_symmetric_mirror_pairs(monkeypatch) -> None:
    if not _HAVE_GUDHI:
        mock_raw = [
            {"birth_cell": (1, 2), "death_cell": (3, 4)},
            {"birth_cell": (2, 1), "death_cell": (4, 3)},
            {"birth_cell": (0, 1), "death_cell": (2, 3)},
        ]
        import core.topology
        monkeypatch.setattr(core.topology, "extract_h1_cycle_locations", lambda arr: mock_raw)
    """A real symmetric PLV matrix must not report the mirror-image (c, r) cell
    as a second, distinct feature from (r, c) -- exercises the actual bug found
    when this was first run on real data (368 raw features collapsing to far
    fewer real distinct channel-pair features)."""
    rng = np.random.default_rng(3)
    raw = rng.random((7, 7))
    plv = np.clip((raw + raw.T) / 2.0, 0.0, 1.0)
    np.fill_diagonal(plv, 1.0)
    mask = np.ones(7, dtype=bool)
    cycles = h1_cycle_channel_locations(plv, mask)
    keys = set()
    for cycle in cycles:
        br, bc = cycle["birth_cell"]
        dr, dc = cycle["death_cell"]
        key = (tuple(sorted((br, bc))), tuple(sorted((dr, dc))))
        assert key not in keys  # no duplicate (up to channel-pair symmetry) survives
        keys.add(key)


def test_h1_cycle_channel_locations_restricts_before_extracting(monkeypatch) -> None:
    if not _HAVE_GUDHI:
        def mock_extract(arr):
            assert arr.shape == (3, 3)
            return [{"birth_cell": (0, 1), "death_cell": (1, 2)}]
        import core.topology
        monkeypatch.setattr(core.topology, "extract_h1_cycle_locations", mock_extract)
    """Directly verify the submatrix restriction: a 5x5 PLV with only 3 channels
    finite must only ever return indices in [0, 3)."""
    rng = np.random.default_rng(2)
    raw = rng.random((5, 5))
    plv = np.clip((raw + raw.T) / 2.0, 0.0, 1.0)
    np.fill_diagonal(plv, 1.0)
    mask = np.array([True, True, True, False, False])
    cycles = h1_cycle_channel_locations(plv, mask)
    for cycle in cycles:
        for r, c in (cycle["birth_cell"], cycle["death_cell"]):
            assert 0 <= r < 3 and 0 <= c < 3



def test_zone_band_power_recovers_known_dominant_band_per_zone() -> None:
    """A pure 10 Hz (alpha) channel named Fz (frontal) and a pure 40 Hz
    (gamma_low) channel named Pz (parietal) must each show their own real
    band dominating that zone's relative power -- a ground-truth check, not
    just a shape check."""
    sfreq = 250.0
    t = np.arange(int(sfreq * 4)) / sfreq
    fz = np.sin(2 * np.pi * 10.0 * t)
    pz = np.sin(2 * np.pi * 40.0 * t)
    unknown = np.sin(2 * np.pi * 5.0 * t)  # channel name maps to no known zone
    data = np.stack([fz, pz, unknown], axis=1)
    montage = np.array([[1.0, 2.0, 0.0], [3.0, -4.0, 0.0], [0.0, 0.0, 0.0]])
    out = zone_band_power(data, sfreq, ["Fz", "Pz", "EOG1"], montage=montage)
    assert out is not None
    assert set(out.keys()) == {"frontal", "parietal"}
    frontal_bands = out["frontal"]["bands_power_rel"]
    parietal_bands = out["parietal"]["bands_power_rel"]
    assert frontal_bands["alpha"] == max(frontal_bands.values())
    assert parietal_bands["gamma_low"] == max(parietal_bands.values())
    assert out["frontal"]["n_channels"] == 1
    assert out["parietal"]["n_channels"] == 1
    assert out["frontal"]["centroid_xy"] == [1.0, 2.0]
    assert out["parietal"]["centroid_xy"] == [3.0, -4.0]


def test_zone_band_power_without_montage_has_null_centroid() -> None:
    sfreq = 250.0
    t = np.arange(int(sfreq * 4)) / sfreq
    fz = np.sin(2 * np.pi * 10.0 * t)
    out = zone_band_power(fz[:, None], sfreq, ["Fz"])
    assert out is not None
    assert out["frontal"]["centroid_xy"] is None


def test_zone_band_power_no_known_zone_returns_none() -> None:
    sfreq = 250.0
    data = np.random.default_rng(0).standard_normal((1000, 2))
    assert zone_band_power(data, sfreq, ["EOG1", "EMG1"]) is None


def test_zone_band_power_too_short_signal_returns_none() -> None:
    sfreq = 250.0
    data = np.random.default_rng(0).standard_normal((3, 1))
    assert zone_band_power(data, sfreq, ["Fz"]) is None


def test_extract_waveform_snippet_prefers_fz_cz_pz_oz() -> None:
    sfreq = 500.0
    data = np.random.default_rng(0).standard_normal((15000, 6))
    ch_names = ["Fp1", "Fz", "Cz", "Pz", "Oz", "T7"]
    out = extract_waveform_snippet(data, sfreq, ch_names)
    assert out is not None
    assert out["channels"] == ["Fz", "Cz", "Pz", "Oz"]
    assert len(out["samples"]) == 4
    assert out["sfreq"] == pytest.approx(125.0)
    # ~4s at 125Hz
    assert 490 <= len(out["samples"][0]) <= 510


def test_extract_waveform_snippet_falls_back_to_zone_when_no_midline_names() -> None:
    sfreq = 500.0
    data = np.random.default_rng(0).standard_normal((15000, 4))
    ch_names = ["F3", "C3", "P3", "O1"]  # real 10-20 names, none of the preferred midline set
    out = extract_waveform_snippet(data, sfreq, ch_names)
    assert out is not None
    assert set(out["channels"]) == {"F3", "C3", "P3", "O1"}


def test_extract_waveform_snippet_no_known_zone_returns_none() -> None:
    sfreq = 500.0
    data = np.random.default_rng(0).standard_normal((15000, 2))
    assert extract_waveform_snippet(data, sfreq, ["EOG1", "EMG1"]) is None


def test_extract_waveform_snippet_takes_middle_segment_real_values() -> None:
    """The snippet must be a real slice of the input, not fabricated -- verify by
    planting a distinctive marker value only in the middle third of one channel."""
    sfreq = 500.0
    n = 15000
    data = np.zeros((n, 1))
    marker_start, marker_end = n // 3, 2 * n // 3
    data[marker_start:marker_end, 0] = 7.0
    out = extract_waveform_snippet(data, sfreq, ["Fz"], duration_s=1.0, target_rate_hz=500.0)
    assert out is not None
    assert all(v == pytest.approx(7.0) for v in out["samples"][0])


# --- download opt-in ---------------------------------------------------------

@pytest.mark.parametrize("flag", [{}, {"allow_network": False}, {"allow_network": "false"}, {"allow_network": 1}])
def test_fetch_recording_refuses_without_opt_in(tmp_path: Path, flag) -> None:
    client = _FakeObjectStore({_VHDR_KEY: _HEADER.encode("utf-8"), _EEG_KEY: _eeg_bytes_for(0.001)})
    with pytest.raises(NetworkDisabledError, match="allow_network"):
        fetch_recording(client, _VHDR_KEY, tmp_path / "raw", duration_seconds=0.001, **flag)
    assert client.head_keys == [] and client.get_calls == []
    assert list(tmp_path.iterdir()) == []


def test_cli_refuses_without_allow_network(tmp_path: Path, monkeypatch) -> None:
    def no_client():
        raise AssertionError("no S3 client without --allow-network")

    monkeypatch.setattr(cohort, "_s3_client", no_client)
    with pytest.raises(SystemExit) as refused:
        cohort.main(["--out", str(tmp_path / "out"), "--work-root", str(tmp_path / "work")])
    assert refused.value.code == 2
    assert list(tmp_path.iterdir()) == []


def test_cli_allow_network_reaches_the_download(tmp_path: Path, monkeypatch) -> None:
    fetched = []

    def fake_fetch(client, key, dest, seconds, *, allow_network=False):
        fetched.append((key, allow_network))

    monkeypatch.setattr(cohort, "_s3_client", lambda: _FakeClient(_keys("sub-1010")))
    monkeypatch.setattr(cohort, "fetch_recording", fake_fetch)
    monkeypatch.setattr(cohort, "process_subject", lambda *args: {"ok": True})
    seen = {}
    real_loop = cohort.base_runner.run_streaming_loop

    def loop(*args, **kwargs):
        seen.update(kwargs["record"]["params"])
        return real_loop(*args, **kwargs)

    monkeypatch.setattr(cohort.base_runner, "run_streaming_loop", loop)
    assert cohort.main(["--out", str(tmp_path / "out"), "--work-root", str(tmp_path / "work"), "--allow-network"]) == 0
    assert [flag for _key, flag in fetched] == [True, True]
    # A permission is not an analysis parameter: it must not change the run id.
    assert "allow_network" not in seen

def test_waveform_stretch_can_cover_the_whole_analyzed_signal() -> None:
    """The signal viewer scrolls, so the export keeps all 30 s, not only 4."""
    sfreq = 500.0
    data = np.random.default_rng(0).standard_normal((int(30 * sfreq), 4))
    out = extract_waveform_snippet(data, sfreq, ["Fz", "Cz", "Pz", "Oz"], duration_s=30.0)
    assert out is not None
    assert len(out["samples"][0]) == pytest.approx(30 * out["sfreq"], abs=2)


def test_process_subject_binds_each_spatial_snapshot(monkeypatch, tmp_path):
    import json
    import sys
    import types
    from types import SimpleNamespace
    from tools import stream_pitnn_cohort_ds005620 as cohort

    for condition in ("awake", "sedated"):
        (tmp_path / condition).mkdir()
        (tmp_path / condition / "synthetic.vhdr").touch()
    monkeypatch.setattr(cohort, "read_condition", lambda *a, **k: (np.zeros((10, 3)), 100, None, []))
    monkeypatch.setattr(cohort, "window_topology",
                        lambda *a, **k: ([{"filtration_beta1_max": 1}], None, None))
    monkeypatch.setattr(cohort, "spatial_defect_snapshot",
                        lambda *a, **k: {"coordinate_frame": "synthetic"})
    monkeypatch.setattr(cohort, "_condition_summary", lambda rows: {"mean_landscape_area": 0.0})
    runner = types.ModuleType("scripts.run_empirical_falsification")
    metrics = {"topology": {}, "inversion": {}}
    runner.run_empirical_falsification = lambda **kw: {
        "bayes_factor": 1, "delta_aicc": 0, "verdict": "synthetic",
        "conditions": {"awake": metrics, "sedated": metrics},
    }
    monkeypatch.setitem(sys.modules, "scripts.run_empirical_falsification", runner)
    cfg = SimpleNamespace(skip_seconds=0, analyze_seconds=1, target_rate_hz=100,
        band_low_hz=1, band_high_hz=2, window_seconds=1, plv_threshold=0.3,
        landscape_layers=1, export_persistence=False, export_h1_cycles=False,
        export_spatial=True, export_band_power=False, export_waveform=False,
        seed=0, fast_tda=True)
    cohort.process_subject(tmp_path, "sub-synthetic", tmp_path, cfg)
    record = json.loads((tmp_path / "subjects" / "sub-synthetic.json").read_text())
    for condition in ("awake", "sedated"):
        assert record["spatial"][condition]["subject_id"] == "sub-synthetic"
        assert record["spatial"][condition]["condition"] == condition


@pytest.mark.parametrize(
    ("n_samples", "expected_index"), [(12, 9), (10, 9), (4, None)]
)
def test_spatial_snapshot_uses_last_complete_window(
    monkeypatch, tmp_path, n_samples, expected_index
):
    for condition in ("awake", "sedated"):
        (tmp_path / condition).mkdir()
        (tmp_path / condition / "synthetic.vhdr").touch()

    phase = np.arange(3 * n_samples).reshape(3, n_samples)
    rows = [{"filtration_beta1_max": i + 1} for i in range(n_samples // 5)]
    plv = np.eye(3) if rows else None
    monkeypatch.setattr(cohort, "read_condition",
                        lambda *a, **kw: (np.zeros((n_samples, 3)), 10., None, []))
    monkeypatch.setattr(cohort, "window_topology", lambda *a, **kw: (rows, phase, plv))

    def snapshot(p, montage, beta1=None, last_plv=None):
        assert last_plv is plv
        return {"phase": p[:, -1].tolist(), "beta1": beta1}

    monkeypatch.setattr(cohort, "spatial_defect_snapshot", snapshot)
    monkeypatch.setattr(cohort, "_condition_summary", lambda rows: {"mean_landscape_area": 0.})
    runner = types.ModuleType("scripts.run_empirical_falsification")
    metrics = {"topology": {}, "inversion": {}}
    runner.run_empirical_falsification = lambda **kw: {
        "bayes_factor": 1, "delta_aicc": 0, "verdict": "synthetic",
        "conditions": {"awake": metrics, "sedated": metrics},
    }
    monkeypatch.setitem(sys.modules, runner.__name__, runner)
    cfg = SimpleNamespace(skip_seconds=0, analyze_seconds=2, target_rate_hz=10,
        band_low_hz=1, band_high_hz=3, window_seconds=.5, plv_threshold=.3,
        landscape_layers=1, export_persistence=False, export_h1_cycles=True,
        export_spatial=True, export_band_power=False, export_waveform=False,
        seed=0, fast_tda=True)
    cohort.process_subject(tmp_path, "sub-synthetic", tmp_path, cfg)
    record = json.loads((tmp_path / "subjects" / "sub-synthetic.json").read_text())
    for condition in ("awake", "sedated"):
        snap = record["spatial"][condition]
        if expected_index is None:
            assert snap is None
        else:
            assert snap["phase"] == phase[:, expected_index].tolist()
            assert snap["beta1"] == len(rows)
            assert snap["subject_id"] == "sub-synthetic"
            assert snap["condition"] == condition

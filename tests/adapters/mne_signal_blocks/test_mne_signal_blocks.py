"""Focused tests for the in-memory MNE signal-block contract.

Runs without MNE. Optional MNE bridge tests skip when MNE is unavailable.
"""

from __future__ import annotations

import sys
import types
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from adapters.mne_signal_blocks import (
    SCHEMA_VERSION,
    BlockStatus,
    convert_from_mne_object,
    convert_in_memory_block,
    validate_block,
)
from adapters.mne_signal_blocks.fixtures import (
    clone_payload,
    make_channel_order_payload,
    make_empty_block_payload,
    make_event_misaligned_payload,
    make_missing_montage_payload,
    make_missing_reference_payload,
    make_missing_units_payload,
    make_non_finite_payload,
    make_shape_mismatch_payload,
    make_unsupported_channel_type_payload,
    make_valid_block_payload,
)
from adapters.mne_signal_blocks.schema import ReasonCode

try:
    import mne as _mne  # noqa: F401

    _HAS_MNE = True
except ImportError:
    _HAS_MNE = False


def test_valid_in_memory_conversion():
    payload = make_valid_block_payload()
    result = convert_in_memory_block(payload)
    assert result.block.schema_version == SCHEMA_VERSION
    assert result.block.status == BlockStatus.CONVERTED
    assert result.block.reason_codes == (ReasonCode.OK.value,)
    assert result.block.n_channels == 2
    assert result.block.n_samples == 8
    assert result.block.data_shape == (2, 8)
    assert result.block.scientific_pass is False
    assert result.mutated_input is False
    assert result.input_fingerprint


def test_preserves_channel_ordering_and_units():
    payload = make_channel_order_payload()
    original_names = list(payload["channel_names"])
    original_units = list(payload["units"])
    original_row0 = list(payload["data"][0])
    result = convert_in_memory_block(payload)
    assert list(result.block.channel_names) == original_names
    assert list(result.block.units) == original_units
    assert list(result.block.data[0]) == original_row0
    assert result.block.channel_names == ("Fz", "Cz", "Pz")


def test_event_sample_alignment_ok():
    payload = make_valid_block_payload(n_channels=1, n_samples=10)
    payload["events"] = [{"sample": 0, "id": 1}, {"sample": 9, "id": 2}]
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.CONVERTED
    assert result.block.events[1]["sample"] == 9


def test_event_sample_alignment_mismatch():
    result = convert_in_memory_block(make_event_misaligned_payload())
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.EVENT_ALIGNMENT_MISMATCH.value in result.block.reason_codes


def test_shape_mismatch_rejected():
    result = convert_in_memory_block(make_shape_mismatch_payload())
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.CHANNEL_ORDER_MISMATCH.value in result.block.reason_codes or (
        ReasonCode.SHAPE_MISMATCH.value in result.block.reason_codes
    )


def test_non_finite_values_rejected():
    result = convert_in_memory_block(make_non_finite_payload())
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.NON_FINITE_VALUES.value in result.block.reason_codes


def test_absent_units_inconclusive():
    result = convert_in_memory_block(make_missing_units_payload())
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert ReasonCode.MISSING_UNITS.value in result.block.reason_codes
    assert all(u is None for u in result.block.units)


def test_absent_reference_inconclusive():
    result = convert_in_memory_block(make_missing_reference_payload())
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert ReasonCode.MISSING_REFERENCE.value in result.block.reason_codes
    assert result.block.reference is None


def test_absent_montage_inconclusive():
    result = convert_in_memory_block(make_missing_montage_payload())
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert ReasonCode.MISSING_MONTAGE.value in result.block.reason_codes
    assert result.block.montage_name is None
    assert result.block.montage_coordinates is None


def test_null_coordinates_without_montage_name_remain_inconclusive():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["montage_name"] = None
    payload["montage_coordinates"] = [None]
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert ReasonCode.MISSING_MONTAGE.value in result.block.reason_codes


def test_empty_block_rejected():
    result = convert_in_memory_block(make_empty_block_payload())
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.EMPTY_BLOCK.value in result.block.reason_codes


def test_unsupported_channel_type_rejected():
    result = convert_in_memory_block(make_unsupported_channel_type_payload())
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.UNSUPPORTED_CHANNEL_TYPE.value in result.block.reason_codes


def test_does_not_mutate_input_arrays_or_metadata():
    payload = make_valid_block_payload()
    snapshot = clone_payload(payload)
    result = convert_in_memory_block(payload)
    assert payload == snapshot
    if result.block.data is not None:
        result.block.data[0][0] = 9999.0
    assert payload["data"][0][0] == snapshot["data"][0][0]


def test_malformed_non_mapping_errors():
    result = convert_in_memory_block("not-a-mapping")  # type: ignore[arg-type]
    assert result.block.status == BlockStatus.ERROR
    assert ReasonCode.MALFORMED_INPUT.value in result.block.reason_codes


def test_validate_block_roundtrip_metadata():
    result = convert_in_memory_block(make_valid_block_payload())
    meta = result.block.metadata_dict(include_data=True)
    report = validate_block(meta)
    assert report["status"] == BlockStatus.CONVERTED.value
    assert report["scientific_pass"] is False


def test_serialized_validation_requires_shape_when_signal_is_omitted():
    metadata = convert_in_memory_block(make_valid_block_payload()).block.metadata_dict()
    metadata.pop("data_shape")
    report = validate_block(metadata)
    assert report["status"] == BlockStatus.REJECTED.value
    assert ReasonCode.SHAPE_MISMATCH.value in report["reason_codes"]


def test_validate_block_does_not_upgrade_missing_reference_or_montage():
    payload = make_valid_block_payload()
    payload["reference"] = None
    payload["montage_name"] = None
    payload["montage_coordinates"] = None
    result = convert_in_memory_block(payload)
    report = validate_block(result.block.metadata_dict(include_data=True))
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert report["status"] == BlockStatus.INCONCLUSIVE.value
    assert ReasonCode.MISSING_REFERENCE.value in report["reason_codes"]
    assert ReasonCode.MISSING_MONTAGE.value in report["reason_codes"]


def test_validate_block_does_not_upgrade_declared_state_or_scientific_claim():
    result = convert_in_memory_block(make_valid_block_payload())
    metadata = result.block.metadata_dict(include_data=True)
    metadata["status"] = BlockStatus.REJECTED.value
    report = validate_block(metadata)
    assert report["status"] == BlockStatus.REJECTED.value
    metadata["scientific_pass"] = True
    report = validate_block(metadata)
    assert report["status"] == BlockStatus.ERROR.value
    assert report["scientific_pass"] is False


def test_malformed_declared_status_fails_closed_without_throwing():
    metadata = convert_in_memory_block(make_valid_block_payload()).block.metadata_dict()
    metadata["status"] = [BlockStatus.REJECTED.value]
    report = validate_block(metadata)
    assert report["status"] == BlockStatus.ERROR.value
    assert ReasonCode.MALFORMED_INPUT.value in report["reason_codes"]
    assert report["scientific_pass"] is False


def test_malformed_event_record_fails_closed_without_throwing():
    metadata = convert_in_memory_block(make_valid_block_payload()).block.metadata_dict(include_data=True)
    metadata["events"] = ["not-an-event-record"]
    report = validate_block(metadata)
    assert report["status"] == BlockStatus.REJECTED.value
    assert ReasonCode.MALFORMED_INPUT.value in report["reason_codes"]


def test_inconsistent_sample_bounds_are_rejected():
    payload = make_valid_block_payload(n_channels=1, n_samples=8)
    payload["block_start_sample"] = 5
    payload["block_end_sample"] = 14  # declared span is 9 samples, data contains 8
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.INVALID_SAMPLE_BOUNDS.value in result.block.reason_codes


def test_invalid_montage_coordinates_fail_closed_without_throwing():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["montage_coordinates"] = [(0.0, float("inf"), 1.0)]
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.NON_FINITE_VALUES.value in result.block.reason_codes
    assert result.block.montage_coordinates == (None,)


def test_unknown_units_reference_montage_and_channel_types_are_inconclusive():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["units"] = ["unknown"]
    payload["reference"] = "unspecified"
    payload["montage_name"] = "unknown"
    payload["montage_coordinates"] = None
    payload["channel_types"] = ["unknown"]
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert ReasonCode.MISSING_UNITS.value in result.block.reason_codes
    assert ReasonCode.MISSING_REFERENCE.value in result.block.reason_codes
    assert ReasonCode.MISSING_MONTAGE.value in result.block.reason_codes
    assert ReasonCode.AMBIGUOUS_METADATA.value in result.block.reason_codes


def test_boolean_sample_rate_is_not_coerced_to_one_hertz():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["sample_rate_hz"] = True
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert result.block.sample_rate_hz is None
    assert ReasonCode.AMBIGUOUS_METADATA.value in result.block.reason_codes


def test_numeric_text_sample_rate_is_not_coerced():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["sample_rate_hz"] = "100"
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert result.block.sample_rate_hz is None
    assert ReasonCode.AMBIGUOUS_METADATA.value in result.block.reason_codes


def test_non_finite_sample_rate_is_not_emitted_in_json():
    from adapters.mne_signal_blocks.reporting import serialize_json

    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["sample_rate_hz"] = float("inf")
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert result.block.sample_rate_hz is None
    assert "infinity" not in serialize_json(result.to_dict()).lower()


def test_missing_sample_rate_cannot_be_converted_or_revalidated_as_converted():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload.pop("sample_rate_hz")

    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert ReasonCode.AMBIGUOUS_METADATA.value in result.block.reason_codes

    validated = validate_block(result.block.metadata_dict(include_data=False))
    assert validated["status"] == BlockStatus.INCONCLUSIVE.value
    assert validated["scientific_pass"] is False


def test_malformed_signal_dtype_fails_closed_without_raising():
    payload = make_valid_block_payload(n_channels=2, n_samples=2)
    payload["data"] = [[0.0, "not-a-number"], [1.0, 2.0]]

    result = convert_in_memory_block(payload)

    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.MALFORMED_INPUT.value in result.block.reason_codes


def test_non_string_unit_is_not_coerced_into_a_unit_label():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["units"] = [1]
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert result.block.units == (None,)
    assert ReasonCode.MISSING_UNITS.value in result.block.reason_codes


def test_non_string_channel_name_is_not_coerced_into_a_name():
    payload = make_valid_block_payload(n_channels=1, n_samples=4)
    payload["channel_names"] = [None]
    result = convert_in_memory_block(payload)
    assert result.block.status == BlockStatus.INCONCLUSIVE
    assert result.block.channel_names == ("",)
    assert ReasonCode.AMBIGUOUS_METADATA.value in result.block.reason_codes


def test_never_infers_units_as_volts():
    """Anti-pattern check vs shared MneFifAdapter which hardcodes units='V'."""
    payload = make_missing_units_payload()
    result = convert_in_memory_block(payload)
    assert all(u is None for u in result.block.units)


def test_conversion_result_to_dict_is_json_safe():
    from adapters.mne_signal_blocks.reporting import serialize_json

    result = convert_in_memory_block(make_valid_block_payload())
    text = serialize_json(result.to_dict())
    assert SCHEMA_VERSION in text
    assert '"scientific_pass": false' in text


def test_mne_unavailable_path_without_import(monkeypatch):
    import builtins

    original_import = builtins.__import__

    def import_without_mne(name, *args, **kwargs):
        if name == "mne" or name.startswith("mne."):
            raise ImportError("MNE intentionally unavailable in this test")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_mne)
    result = convert_from_mne_object(object())
    assert result.block.status == BlockStatus.ERROR
    assert ReasonCode.MNE_UNAVAILABLE.value in result.block.reason_codes


@pytest.mark.requires_mne
def test_optional_mne_raw_bridge_preserves_channel_order():
    if not _HAS_MNE:
        pytest.skip("mne not installed")
    import mne
    import numpy as np

    sfreq = 100.0
    data = np.array([[1.0, 2.0, 3.0, 4.0], [10.0, 20.0, 30.0, 40.0]], dtype=float)
    info = mne.create_info(ch_names=["Fz", "Cz"], sfreq=sfreq, ch_types="eeg")
    raw = mne.io.RawArray(data.copy(), info)
    before = data.copy()
    result = convert_from_mne_object(raw, source_id="fixture-raw")
    assert np.array_equal(data, before)
    assert list(result.block.channel_names) == ["Fz", "Cz"]
    assert result.block.scientific_pass is False
    assert result.block.reference is None


@pytest.mark.requires_mne
def test_optional_mne_cropped_raw_preserves_first_sample_clock():
    if not _HAS_MNE:
        pytest.skip("mne not installed")
    import mne

    date = datetime(2020, 1, 1, tzinfo=timezone.utc)
    info = mne.create_info(["Cz"], sfreq=100.0, ch_types="eeg")
    raw = mne.io.RawArray(np.zeros((1, 200)), info, first_samp=1000)
    raw.set_meas_date(date)
    block = convert_from_mne_object(raw, start_sample=20, stop_sample=30).block
    assert block.source_first_samp == 1000
    assert block.measurement_date == date.isoformat()
    assert block.time_origin == (date + timedelta(seconds=10)).isoformat()
    assert block.clock_reference == "raw_relative"
    assert (block.block_start_sample, block.block_end_sample) == (20, 30)
    assert datetime.fromisoformat(block.time_origin) + timedelta(seconds=block.block_start_sample / 100) == date + timedelta(seconds=10.2)
    assert block.metadata_dict()["source_first_samp"] == 1000


def test_missing_first_sample_does_not_invent_absolute_origin(_fake_mne_module):
    raw = _FakeRawForSampleBounds()
    raw.info["meas_date"] = datetime(2020, 1, 1, tzinfo=timezone.utc)
    block = convert_from_mne_object(raw).block
    assert block.source_first_samp is None
    assert block.time_origin is None
    assert block.measurement_date is not None
    assert any("first_samp unavailable" in warning for warning in block.warnings)


@pytest.mark.requires_mne
def test_optional_mne_unavailable_reason_not_raised_when_present():
    if not _HAS_MNE:
        pytest.skip("mne not installed")
    import mne
    import numpy as np

    info = mne.create_info(ch_names=["Cz"], sfreq=50.0, ch_types="eeg")
    raw = mne.io.RawArray(np.zeros((1, 5)), info)
    result = convert_from_mne_object(raw)
    assert ReasonCode.MNE_UNAVAILABLE.value not in result.block.reason_codes


class _FakeRawForSampleBounds:
    """Small synthetic Raw-like object for strict bound-validation tests."""

    def __init__(self) -> None:
        self.info = {
            "ch_names": ["Cz"],
            "chs": [{"unit": "uV"}],
            "sfreq": 100.0,
            "bads": [],
            "custom_ref_applied": "average",
            "meas_date": None,
            "highpass": 0.0,
            "lowpass": 50.0,
        }
        self.data = np.arange(8, dtype=float).reshape(1, 8)
        self.n_times = 8
        self.preload = True
        self.slice_calls = 0

    def __getitem__(self, key: tuple[object, slice]):
        self.slice_calls += 1
        selected = self.data[:, key[1]]
        times = np.arange(selected.shape[1], dtype=float) / 100.0
        return selected, times

    def get_montage(self):
        return types.SimpleNamespace(kind="standard_1020")


@pytest.fixture
def _fake_mne_module(monkeypatch):
    """Install an inert MNE surface for synthetic bounds-only fixtures."""
    fake_mne = types.ModuleType("mne")
    fake_mne.__version__ = "synthetic-test-fixture"
    fake_mne.channel_type = lambda _info, _index: "eeg"
    monkeypatch.setitem(sys.modules, "mne", fake_mne)


def _convert_with_bounds(start: object, stop: object | None = None):
    raw = _FakeRawForSampleBounds()
    result = convert_from_mne_object(
        raw,
        source_id="synthetic-fixture",
        start_sample=start,
        stop_sample=stop,
    )
    return raw, result


def _assert_rejected_bounds(start: object, stop: object) -> None:
    raw, result = _convert_with_bounds(start, stop)
    assert result.block.status == BlockStatus.REJECTED
    assert ReasonCode.INVALID_SAMPLE_BOUNDS.value in result.block.reason_codes
    assert raw.slice_calls == 0, "invalid bounds must be rejected before slicing"
    rendered = " ".join(result.block.warnings) + " " + " ".join(result.block.reason_codes)
    assert str(start) not in rendered
    assert str(stop) not in rendered
    serialized = result.block.metadata_dict(include_data=True)
    assert ReasonCode.INVALID_SAMPLE_BOUNDS.value in serialized["reason_codes"]


@pytest.mark.parametrize(
    ("start", "stop"),
    [
        (1.25, 6),
        (1, 6.75),
        (False, 6),
        (1, True),
        ("1", 6),
        (1, "6"),
        (-1, 3),
        (1, -1),
        (6, 2),
        (1, 9),
        (8, 9),
    ],
    ids=[
        "fractional-start",
        "fractional-stop",
        "boolean-start",
        "boolean-stop",
        "text-start",
        "text-stop",
        "negative-start",
        "negative-stop",
        "reversed-interval",
        "stop-beyond-source",
        "start-at-source-end",
    ],
)
def test_invalid_sample_bounds_are_rejected_before_slicing(
    _fake_mne_module, start: object, stop: object
) -> None:
    _assert_rejected_bounds(start, stop)


@pytest.mark.parametrize(
    "position",
    ["start", "stop"],
    ids=["hostile-start", "hostile-stop"],
)
def test_untrusted_bound_text_is_not_serialized(_fake_mne_module, position: str) -> None:
    sentinel = "UNTRUSTED_BOUND_SENTINEL_8f2a"
    start, stop = (sentinel, 6) if position == "start" else (1, sentinel)
    _assert_rejected_bounds(start, stop)
    _, result = _convert_with_bounds(start, stop)
    assert sentinel not in str(result.block.metadata_dict(include_data=True))


@pytest.mark.parametrize(
    ("start", "stop"),
    [(1, 6), (np.int64(1), np.int64(6))],
    ids=["python-integers", "numpy-integers"],
)
def test_valid_integer_bounds_are_preserved(
    _fake_mne_module, start: object, stop: object
) -> None:
    raw, result = _convert_with_bounds(start, stop)
    assert result.block.status == BlockStatus.CONVERTED
    assert result.block.block_start_sample == 1
    assert result.block.block_end_sample == 6
    assert result.block.data_shape == (1, 5)
    assert raw.slice_calls == 1


def test_omitted_stop_defaults_to_source_length(_fake_mne_module) -> None:
    raw, result = _convert_with_bounds(start=2)
    assert result.block.status == BlockStatus.CONVERTED
    assert result.block.block_start_sample == 2
    assert result.block.block_end_sample == raw.n_times
    assert result.block.data_shape == (1, raw.n_times - 2)


def test_absent_signal_data_is_rejected_not_converted() -> None:
    """Regression: None/missing data must not be marked CONVERTED with empty shape.

    Producer CONVERTED + empty ``data_shape`` disagreed with ``validate_block``,
    which rejects omitted signal without a valid declared 2-D shape.
    """
    for mutate in ("none", "delete"):
        payload = make_valid_block_payload()
        if mutate == "none":
            payload["data"] = None
        else:
            del payload["data"]
        result = convert_in_memory_block(payload)
        assert result.block.status == BlockStatus.REJECTED, mutate
        assert ReasonCode.SHAPE_MISMATCH.value in result.block.reason_codes, mutate
        assert ReasonCode.OK.value not in result.block.reason_codes, mutate
        assert result.block.data_shape == ()
        assert result.block.n_samples == 0
        report = validate_block(result.block.metadata_dict())
        assert report["status"] == BlockStatus.REJECTED.value
        assert ReasonCode.OK.value not in report["reason_codes"]


def test_validate_block_strips_ok_after_escalation() -> None:
    """Regression: escalated rejected/error must not retain reason_codes OK."""
    meta = convert_in_memory_block(make_valid_block_payload()).block.metadata_dict(
        include_data=True
    )
    meta["n_channels"] = 99
    report = validate_block(meta)
    assert report["status"] == BlockStatus.REJECTED.value
    assert ReasonCode.SHAPE_MISMATCH.value in report["reason_codes"]
    assert ReasonCode.OK.value not in report["reason_codes"]

    meta2 = convert_in_memory_block(make_valid_block_payload()).block.metadata_dict(
        include_data=True
    )
    meta2["scientific_pass"] = True
    report2 = validate_block(meta2)
    assert report2["status"] == BlockStatus.ERROR.value
    assert ReasonCode.MALFORMED_INPUT.value in report2["reason_codes"]
    assert ReasonCode.OK.value not in report2["reason_codes"]
    assert report2["scientific_pass"] is False


def test_epochs_like_preload_true_uses_get_data_not_raw_slice(
    _fake_mne_module,
) -> None:
    """Epochs with preload=True require an explicit index, not Raw slicing.

    Prior gate ``get_data and not hasattr(preload)`` skipped real MNE Epochs
    (which set preload=True) and fell through to Raw ``__getitem__``.
    """

    class FakeEpochs:
        preload = True
        n_times = 8
        info = {
            "ch_names": ["Fz", "Cz"],
            "chs": [{"unit": "uV"}, {"unit": "uV"}],
            "sfreq": 100.0,
            "bads": [],
            "custom_ref_applied": "average",
        }
        annotations = None
        slice_calls = 0

        def get_data(self):
            return np.arange(3 * 2 * 8, dtype=float).reshape(3, 2, 8)

        def __getitem__(self, key):
            self.slice_calls += 1
            raise AssertionError("Epochs path must not use Raw-style __getitem__")

        def get_montage(self):
            return types.SimpleNamespace(kind="synthetic-epochs")

    epochs = FakeEpochs()
    result = convert_from_mne_object(
        epochs, source_id="synthetic-epochs", start_sample=1, stop_sample=5, epoch_index=2
    )
    assert epochs.slice_calls == 0
    assert result.block.status == BlockStatus.CONVERTED
    assert result.block.data_shape == (2, 4)
    assert result.block.selected_epoch_index == 2
    expected = np.arange(3 * 2 * 8, dtype=float).reshape(3, 2, 8)[2, :, 1:5]
    assert np.array_equal(np.asarray(result.block.data), expected)
    for index in (None, True, -1, 3, 1.5, "1"):
        rejected = convert_from_mne_object(epochs, epoch_index=index)
        assert rejected.block.status == BlockStatus.REJECTED
        assert rejected.block.reason_codes == (ReasonCode.INVALID_EPOCH_SELECTION.value,)
        assert rejected.block.data is None

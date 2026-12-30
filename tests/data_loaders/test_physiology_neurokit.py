"""Synthetic-only tests of the optional NeuroKit2 boundary."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from shared.data_loaders import physiology_neurokit as adapter
from shared.data_loaders.physiology_quality import guarded_hrv
from shared.data_loaders.physiology_types import ClockAlignmentInfo, PhysiologyChunk, ResamplingMetadata


def chunk(seconds=20, fs=100, modalities=("ECG", "PPG", "GSR_EDA", "RESPIRATION")):
    t = np.arange(int(seconds * fs)) / fs
    names = list(modalities)
    data = np.array([2 + np.sin(2 * np.pi * (0.25 if m == "RESPIRATION" else 1) * t + 0.1)
                     for m in names])
    resampling = {m: ResamplingMetadata(fs, fs, 1.0, "identity", False) for m in names}
    return PhysiologyChunk(0, 0, len(t), 0., seconds, t.tolist(), names, names,
                           {}, fs, data, True, {}, "synthetic-hash", "fixture",
                           True, {"condition": "operator label"}, ClockAlignmentInfo(fs, "CAUSAL", resampling=resampling))


UNITS = {"ECG": "mV", "PPG": "a.u.", "GSR_EDA": "mS", "RESPIRATION": "a.u."}


class FakeNeuroKit:
    __version__ = "synthetic-test-double"

    def __init__(self):
        self.inputs = {}

    def ecg_process(self, x, sampling_rate):
        self.inputs["ecg"] = x.copy()
        return {}, {"ECG_R_Peaks": np.arange(50, len(x), int(sampling_rate))}

    def ppg_process(self, x, sampling_rate):
        return {}, {"PPG_Peaks": np.arange(50, len(x), int(sampling_rate))}

    def rsp_process(self, x, sampling_rate):
        return {}, {"RSP_Peaks": np.arange(50, len(x), int(4 * sampling_rate))}

    def eda_process(self, x, sampling_rate):
        self.inputs["eda"] = x.copy()
        return {"EDA_Tonic": x}, {"SCR_Peaks": np.array([100], dtype=int)}


@pytest.fixture
def backend(monkeypatch):
    fake = FakeNeuroKit()
    monkeypatch.setattr(adapter, "_load_neurokit", lambda: fake)
    return fake


def test_multimodal_units_quality_and_labels(backend):
    c = chunk()
    report = adapter.analyze_neurokit_chunk(c, units=UNITS)
    assert report.status == "AVAILABLE" and not report.missing_modalities
    assert report.supplied_labels == {"condition": "operator label"} and report.is_synthetic
    by = {r.modality: r for r in report.channels}
    assert by["ECG"].features["heart_rate_bpm"] == 60
    assert by["ECG"].features["rmssd_ms"] is None
    assert "hrv_insufficient_duration" in by["ECG"].notes
    assert by["PPG"].features["pulse_rate_bpm"] == 60
    assert "rmssd_ms" not in by["PPG"].features
    assert by["RESPIRATION"].features["respiratory_rate_bpm"] == 15
    assert by["GSR_EDA"].features["scr_count"] == 1
    np.testing.assert_allclose(backend.inputs["ecg"], c.data[0] * 1e-3)
    np.testing.assert_allclose(backend.inputs["eda"], c.data[2] * 1000)
    assert json.loads(report.to_json())["status"] == "AVAILABLE"


def test_conflicting_unit_cannot_override_chunk_by_factor_1000(backend):
    c = chunk(modalities=("ECG", "GSR_EDA"))
    c.units = {"ECG": "V", "GSR_EDA": "uS"}
    report = adapter.analyze_neurokit_chunk(c, units={"ECG": "mV", "GSR_EDA": "mS"})
    assert report.status == "NO_USABLE_CHANNELS"
    assert not backend.inputs
    for result in report.channels:
        assert result.unit_resolution == "conflict"
        assert result.chunk_unit == c.units[result.name]
        assert result.notes == ["conflicting_or_unsupported_chunk_unit"]


def test_unit_provenance_distinguishes_matching_aliases_and_caller_only(backend):
    c = chunk(modalities=("ECG", "GSR_EDA", "PPG"))
    c.units = {"ECG": "µV", "GSR_EDA": "µS", "PPG": "arbitrary_optical"}
    report = adapter.analyze_neurokit_chunk(c, units={"ECG": "uV", "GSR_EDA": "uS", "PPG": "a.u."})
    assert all(r.unit_resolution == "matching_declarations" for r in report.channels)
    c.units = {}
    assert all(r.unit_resolution == "caller_only" for r in
               adapter.analyze_neurokit_chunk(c, units=UNITS).channels)
    c.units = {"PPG": "V"}
    report = adapter.analyze_neurokit_chunk(c, units=UNITS)
    assert next(r for r in report.channels if r.name == "PPG").unit_resolution == "conflict"


def test_missing_bad_flat_and_units_are_channel_local(backend):
    c = chunk()
    c.data[0, 100] = np.nan
    c.data[1] = 0
    c.bad_channel_flags["GSR_EDA"] = True
    report = adapter.analyze_neurokit_chunk(c, units={**UNITS, "RESPIRATION": "unknown"})
    assert report.status == "NO_USABLE_CHANNELS"
    assert [r.notes[0] for r in report.channels] == ["nonfinite_samples_no_interpolation", "flatline",
                                                    "marked_bad_channel", "missing_or_unsupported_explicit_unit"]
    assert report.channels[0].quality["valid_duration_s"] < 20


def test_missing_dependency_and_backend_failure(monkeypatch):
    def missing():
        raise ImportError("not installed")
    monkeypatch.setattr(adapter, "_load_neurokit", missing)
    report = adapter.analyze_neurokit_chunk(chunk(modalities=("ECG",)), units=UNITS)
    assert report.status == "MISSING_OPTIONAL_DEPENDENCY"
    assert report.channels[0].status == "MISSING_OPTIONAL_DEPENDENCY"
    assert "PPG" in report.missing_modalities
    monkeypatch.setattr(adapter, "_load_neurokit", lambda: SimpleNamespace(ecg_process=lambda *a, **k: ({}, {"ECG_R_Peaks": [4, 2]})))
    report = adapter.analyze_neurokit_chunk(chunk(modalities=("ECG",)), units=UNITS)
    assert report.channels[0].status == "PROCESSING_FAILED"


def test_hrv_requires_native_long_clean_coverage(backend):
    c = chunk(300, modalities=("ECG",))
    report = adapter.analyze_neurokit_chunk(c, units=UNITS)
    assert report.channels[0].features["rmssd_ms"] == 0
    c.clock_alignment.resampling["ECG"].interpolated = True
    report = adapter.analyze_neurokit_chunk(c, units=UNITS)
    assert report.channels[0].features["rmssd_ms"] is None
    assert "hrv_native_sampling_not_verified" in report.channels[0].notes
    c.clock_alignment.resampling["ECG"].interpolated = False
    c.clock_alignment.resampling["ECG"].target_sfreq_hz = 50
    assert adapter.analyze_neurokit_chunk(c, units=UNITS).channels[0].features["sdnn_ms"] is None
    c.clock_alignment.resampling["ECG"].target_sfreq_hz = 100
    c.clock_alignment.clock_drift_detected = True
    assert adapter.analyze_neurokit_chunk(c, units=UNITS).channels[0].features["rmssd_ms"] is None
    assert guarded_hrv([1000.] * 50, 300)[2] == "insufficient_interval_coverage"
    assert guarded_hrv([1000., 1500.] * 150, 300)[2] == "unstable_intervals"


@pytest.mark.parametrize(("field", "value"), [
    ("source_sfreq_hz", 100.000001), ("target_sfreq_hz", 99.999999),
    ("ratio", 1.000001), ("method", "causal_zero_order_hold"), ("interpolated", True),
])
def test_hrv_rejects_even_nearly_native_or_contradictory_provenance(backend, field, value):
    c = chunk(300, modalities=("ECG",))
    setattr(c.clock_alignment.resampling["ECG"], field, value)
    result = adapter.analyze_neurokit_chunk(c, units=UNITS).channels[0]
    assert result.features["rmssd_ms"] is None and result.features["sdnn_ms"] is None
    assert "hrv_native_sampling_not_verified" in result.notes


def test_rejects_fabricated_or_inconsistent_sample_clock_origin(backend):
    c = chunk(modalities=("ECG",))
    c.timestamps = [t + 42 for t in c.timestamps]
    with pytest.raises(ValueError, match="sample-clock origin"):
        adapter.analyze_neurokit_chunk(c, units=UNITS)
    c.start_time_s, c.end_time_s = 42., 42. + c.end_time_s
    with pytest.raises(ValueError, match="sample-clock origin"):
        adapter.analyze_neurokit_chunk(c, units=UNITS)
    c.start_sample, c.end_sample = 4200, 4200 + len(c.timestamps)
    assert adapter.analyze_neurokit_chunk(c, units=UNITS).channels[0].status == "AVAILABLE"


def test_clipping_and_negative_conductance_rejected(backend):
    c = chunk(modalities=("ECG", "GSR_EDA"))
    c.data[0, :500] = 100
    c.data[1] -= 4
    report = adapter.analyze_neurokit_chunk(c, units=UNITS)
    assert [r.notes[0] for r in report.channels] == ["possible_clipping_or_plateau", "negative_conductance"]


def test_invalid_grid_short_window_and_masked_data(backend):
    c = chunk(2, modalities=("ECG",))
    assert adapter.analyze_neurokit_chunk(c, units=UNITS).channels[0].notes == ["insufficient_sampling_rate_or_duration"]
    c.timestamps[2] += 0.1
    with pytest.raises(ValueError, match="regular"):
        adapter.analyze_neurokit_chunk(c, units=UNITS)
    c = chunk(modalities=("ECG",))
    c.data = np.ma.array(c.data, mask=np.zeros(c.data.shape, dtype=bool))
    c.data[0, 1] = np.ma.masked
    assert adapter.analyze_neurokit_chunk(c, units=UNITS).channels[0].notes == ["nonfinite_samples_no_interpolation"]


def test_optional_real_neurokit_synthetic_ecg():
    nk = pytest.importorskip("neurokit2")
    c = chunk(15, fs=250, modalities=("ECG",))
    c.data[0] = nk.ecg_simulate(duration=15, sampling_rate=250, heart_rate=70, random_state=42)
    report = adapter.analyze_neurokit_chunk(c, units={"ECG": "V"})
    assert report.channels[0].status == "AVAILABLE"
    assert 60 < report.channels[0].features["heart_rate_bpm"] < 80


@pytest.mark.parametrize(("modality", "simulator", "unit", "feature"), [
    ("PPG", "ppg_simulate", "a.u.", "pulse_rate_bpm"),
    ("GSR_EDA", "eda_simulate", "uS", "mean_tonic_us"),
    ("RESPIRATION", "rsp_simulate", "a.u.", "respiratory_rate_bpm"),
])
def test_optional_real_neurokit_synthetic_modalities(modality, simulator, unit, feature):
    nk = pytest.importorskip("neurokit2")
    c = chunk(30, fs=100, modalities=(modality,))
    c.data[0] = getattr(nk, simulator)(duration=30, sampling_rate=100, random_state=42)
    report = adapter.analyze_neurokit_chunk(c, units={modality: unit})
    assert report.channels[0].status == "AVAILABLE", report.channels[0].notes
    assert report.channels[0].features[feature] is not None
    json.loads(report.to_json())


def test_filtered_chunk_times_are_accepted_only_with_their_declared_delay(backend):
    c = chunk()
    c.timestamps = [t - 0.25 for t in c.timestamps]
    c.start_time_s, c.end_time_s = -0.25, c.end_time_s - 0.25
    with pytest.raises(ValueError, match="sample-clock origin"):
        adapter.analyze_neurokit_chunk(c, units=UNITS)
    c.group_delay_s = 0.25
    assert adapter.analyze_neurokit_chunk(c, units=UNITS).status == "AVAILABLE"

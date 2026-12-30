"""Synthetic-only parity with the optional MNE backend; no recordings read."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from adapters.mne_bids_feature_recipe import _prepare_mne_raw, _write_mapping_json, run_feature_recipe
from adapters.mne_bids_feature_recipe_schema import FeatureRecipeSpecV1
from adapters.mne_csd import apply_csd
from adapters.mne_csd.errors import CSDAdapterError
from adapters.mne_signal_blocks import BlockStatus, convert_from_mne_object
from adapters.mne_signal_blocks.schema import ReasonCode


@pytest.fixture
def synthetic_raw():
    mne = pytest.importorskip("mne", reason="optional MNE parity backend unavailable")
    names = ["Fp1", "Fp2", "C3", "C4", "O1", "O2"]
    positions = np.array([
        [-0.04, 0.08, 0.03], [0.04, 0.08, 0.03],
        [-0.075, 0.0, 0.055], [0.075, 0.0, 0.055],
        [-0.04, -0.08, 0.03], [0.04, -0.08, 0.03],
    ])
    positions *= 0.095 / np.linalg.norm(positions, axis=1, keepdims=True)
    montage = mne.channels.make_dig_montage(
        ch_pos=dict(zip(names, positions)), coord_frame="head"
    )
    data = np.random.default_rng(101).normal(size=(6, 1000)) * 1e-6
    raw = mne.io.RawArray(data, mne.create_info(names, 200.0, "eeg"), verbose=False)
    raw.set_montage(montage, verbose=False)
    return mne, raw, positions


def test_raw_bridge_preserves_si_coordinates_and_samples(synthetic_raw):
    _, raw, positions = synthetic_raw
    before = raw.get_data().copy()
    result = convert_from_mne_object(raw, start_sample=7, stop_sample=31, reference="declared acquisition reference")
    block = result.block
    assert block.status == BlockStatus.CONVERTED
    assert block.units == ("V",) * 6
    assert block.reference_source == "caller_declared"
    assert block.montage_coordinate_frame == "head"
    np.testing.assert_allclose(block.montage_coordinates, positions)
    np.testing.assert_array_equal(block.data, before[:, 7:31])
    np.testing.assert_array_equal(raw.get_data(), before)
    assert convert_from_mne_object(raw).block.reference is None
    assert convert_from_mne_object(raw, reference="other").input_fingerprint != result.input_fingerprint
    assert not block.scientific_pass


def test_epochs_require_selection_and_preserve_time_window(synthetic_raw):
    mne, raw, _ = synthetic_raw
    epochs = mne.EpochsArray(
        np.stack([raw.get_data()[:, :20], raw.get_data()[:, 20:40]]),
        raw.info.copy(), verbose=False,
    )
    for index in (None, False, -1, 2, "0", 0.5):
        block = convert_from_mne_object(epochs, epoch_index=index).block
        assert block.status == BlockStatus.REJECTED
        assert block.reason_codes == (ReasonCode.INVALID_EPOCH_SELECTION.value,)
    block = convert_from_mne_object(epochs, epoch_index=1, start_sample=3, stop_sample=9).block
    assert block.selected_epoch_index == 1
    np.testing.assert_array_equal(block.data, epochs.get_data()[1, :, 3:9])
    assert convert_from_mne_object(raw, epoch_index=0).block.status == BlockStatus.REJECTED


def test_csd_matches_direct_mne_and_records_reference_and_units(synthetic_raw):
    mne, raw, _ = synthetic_raw
    before = raw.get_data().copy()
    selected = ["O2", "Fp1", "C3", "Fp2", "C4"]
    params = dict(sphere=(0.0, 0.0, 0.0, 0.095), lambda2=1e-5, stiffness=4, n_legendre_terms=50)
    expected = mne.preprocessing.compute_current_source_density(
        raw.copy().pick(selected), **params, copy=True, verbose=False
    )
    actual = apply_csd(raw, selected, **params, verbose=False)
    np.testing.assert_allclose(actual.data, expected.get_data(), rtol=1e-10, atol=1e-14)
    np.testing.assert_array_equal(raw.get_data(), before)
    assert actual.provenance.channel_order == selected
    assert actual.provenance.input_units == "V"
    assert actual.provenance.output_units == "V/m^2"
    assert actual.provenance.output_reference_flag != actual.provenance.input_reference_flag
    assert actual.provenance.backend.endswith("compute_current_source_density")
    block = convert_from_mne_object(actual.instance, reference="CSD transform").block
    assert block.channel_types == ("csd",) * len(selected)
    assert block.units == ("V/m^2",) * len(selected)
    np.testing.assert_array_equal(block.data, actual.data)


def test_csd_common_reference_invariance_is_sensor_space_only(synthetic_raw):
    _, raw, _ = synthetic_raw
    rereferenced = raw.copy().set_eeg_reference("average", projection=False, verbose=False)
    params = dict(sphere=(0.0, 0.0, 0.0, 0.095), verbose=False)
    original = apply_csd(raw, raw.ch_names, **params)
    average = apply_csd(rereferenced, raw.ch_names, **params)
    np.testing.assert_allclose(original.data, average.data, rtol=1e-9, atol=1e-12)
    assert "not anatomical source localization" in original.provenance.not_source_localization


def test_auto_sphere_records_fit_and_matches_mne(synthetic_raw):
    mne, raw, _ = synthetic_raw
    raw.set_montage(mne.channels.make_standard_montage("standard_1020"), verbose=False)
    expected = mne.preprocessing.compute_current_source_density(raw, sphere="auto", verbose=False)
    result = apply_csd(raw, raw.ch_names, sphere="auto", verbose=False)
    assert result.provenance.sphere_model == "auto"
    assert len(result.provenance.resolved_sphere_m) == 4
    assert result.provenance.parameters["sphere"] == list(result.provenance.resolved_sphere_m)
    np.testing.assert_allclose(result.data, expected.get_data(), rtol=1e-10, atol=1e-12)


@pytest.mark.parametrize("bad_metadata", ["unit", "unit_mul"])
def test_real_csd_refuses_ambiguous_input_units(synthetic_raw, bad_metadata):
    mne, raw, _ = synthetic_raw
    from mne.io.constants import FIFF

    raw.info["chs"][0][bad_metadata] = FIFF.FIFF_UNIT_T if bad_metadata == "unit" else -6
    with pytest.raises(CSDAdapterError, match="volts"):
        apply_csd(raw, raw.ch_names, sphere=(0.0, 0.0, 0.0, 0.095), verbose=False)


def test_recipe_records_actual_order_and_does_not_invent_montage(synthetic_raw):
    _, raw, positions = synthetic_raw
    spec = SimpleNamespace(reference_policy="average", filter_policy={"l_freq": 1.0, "h_freq": 30.0},
                           channel_policy={"picks": ["O2", "Fp1"]})
    expected = raw.copy().set_eeg_reference("average", projection=False, verbose=False)
    expected.filter(l_freq=1.0, h_freq=30.0, verbose=False).pick(["O2", "Fp1"])
    ledger = _prepare_mne_raw(raw, spec)
    np.testing.assert_allclose(raw.get_data(), expected.get_data())
    assert [s["operation"] for s in ledger["steps_in_execution_order"]] == [
        "set_eeg_reference", "filter", "pick"
    ]
    assert ledger["output_channel_order"] == ["O2", "Fp1"]
    assert ledger["units"] == ["V", "V"]
    assert ledger["montage_coordinate_frame"] == "head"
    np.testing.assert_allclose(ledger["montage_coordinates_m"], positions[[5, 0]])
    raw.set_montage(None, verbose=False)
    untouched = _prepare_mne_raw(raw, SimpleNamespace(
        reference_policy="as_recorded", filter_policy={}, channel_policy={"picks": ["all"]}
    ))
    assert untouched["montage_coordinates_m"] is None
    assert untouched["montage_coordinate_frame"] is None
    assert all(step["applied"] is False for step in untouched["steps_in_execution_order"])


def test_bids_recipe_writes_per_run_ledger_and_respects_bounds(synthetic_raw, tmp_path, monkeypatch):
    mne, raw, _ = synthetic_raw
    for run in range(1, 4):
        stem = f"sub-01_task-test_run-{run:02d}"
        (tmp_path / f"{stem}_eeg.fif").touch()  # placeholder; never read
        (tmp_path / f"{stem}_events.tsv").write_text(
            "onset\ttrial_type\n0.2\trest\n1.2\ttask\n-0.1\trest\nnan\ttask\n",
            encoding="utf-8",
        )
    monkeypatch.setattr(mne.io, "read_raw", lambda *args, **kwargs: raw.copy())
    spec = FeatureRecipeSpecV1.make(
        dataset_id="synthetic", feature_set_id="synthetic_qc", source_state="rest",
        target_state="task", requested_features=["qc.valid_epoch_count"],
        max_subjects=1, max_runs=2, max_epochs_per_state=2, max_total_epochs=4,
        input_kind="bids_raw", bids_root=str(tmp_path), reference_policy="average",
        event_state_mapping={"rest": "rest", "task": "task"},
        feature_definitions={"qc.valid_epoch_count": "Number of selected epochs."},
        epoch_window={"length_seconds": 0.5}, provenance="synthetic test",
        limitations=["Synthetic fixture only."],
    )
    result = run_feature_recipe(spec)
    assert len(result.mne_provenance) == 2
    assert all(run["used_for_features"] for run in result.mne_provenance)
    assert result.qc_summary["epoch_counts_by_subject"]["sub-01"] == {"rest": 2, "task": 2}
    assert len(result.skipped_events) == 4
    assert any("max_runs" in run["reason"] for run in result.skipped_runs)
    mapping_path = tmp_path / "mapping.json"
    _write_mapping_json(spec, mapping_path, mne_provenance=result.mne_provenance)
    provenance = json.loads(mapping_path.read_text(encoding="utf-8"))["preprocessing_provenance"]
    assert provenance["mne_run_provenance_status"] == "observed_local_raw"
    assert provenance["mne_run_provenance"][0]["units"] == ["V"] * 6
    assert provenance["mne_run_provenance"][0]["mne_version"] == mne.__version__

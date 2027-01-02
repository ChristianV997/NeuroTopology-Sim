"""Focused offline synthetic tests for signal_pipeline_integration."""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tools.neurotech_benchmark.signal_pipeline_integration import (
    ASANKHATA_FIREWALL_INTACT,
    DIAGNOSTIC_FLOAT_ONLY,
    PINNED_UPSTREAM_DEPENDENCIES,
    REQUIRED_UPSTREAM_KEYS,
    SCIENTIFIC_PASS,
    STANDING,
    SYNTHETIC_ONLY,
    UPSTREAM_MODULE_SPECS,
    PrePromptWindowSpec,
    _stub_preprocess_window,
    _stub_spectral_physio_controls,
    classify_physiology_channel,
    permute_channels_and_mask_jointly,
    probe_upstream_modules,
    run_signal_pipeline_integration,
    verify_report_and_clock_lineage,
)


@pytest.fixture
def missing_draft_modules(monkeypatch):
    """Exercise missing-upstream behavior even when the drafts have landed."""
    original = importlib.import_module
    names = {UPSTREAM_MODULE_SPECS[key]["module"] for key in REQUIRED_UPSTREAM_KEYS}

    def import_except_drafts(name, *args, **kwargs):
        if name in names:
            raise ModuleNotFoundError(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", import_except_drafts)


def _make_synthetic_recording(
    *,
    sfreq: float = 128.0,
    n_channels: int = 4,
    win_len: int = 256,
    n_windows: int = 8,
    seed: int = 7,
    discriminating_hz: float = 18.0,
    discriminating_amp: float = 2.5,
) -> tuple[np.ndarray, list[PrePromptWindowSpec], tuple[str, ...]]:
    rng = np.random.default_rng(seed)
    gap = 64
    stride = win_len + gap
    total = stride * n_windows + 64
    rec = rng.normal(0.0, 0.3, size=(n_channels, total))
    t = np.arange(win_len) / sfreq
    specs: list[PrePromptWindowSpec] = []
    participants = ("p0", "p0", "p1", "p1", "p2", "p2", "p3", "p3")
    labels = (0, 1, 0, 1, 0, 1, 0, 1)
    for idx in range(n_windows):
        start = idx * stride
        stop = start + win_len
        prompt = stop + 16
        base = np.sin(2.0 * np.pi * 2.0 * t)
        sig = base if labels[idx] == 0 else base + discriminating_amp * np.sin(2.0 * np.pi * discriminating_hz * t)
        rec[:, start:stop] += sig[None, :]
        specs.append(
            PrePromptWindowSpec(
                window_id=f"w{idx:02d}",
                participant_id=participants[idx],
                start_sample=start,
                stop_sample=stop,
                prompt_sample=prompt,
                reported_prompt_s=prompt / sfreq,
                actual_event_s=prompt / sfreq,
                label=labels[idx],
                physio={"ECG": 1.0, "RESP": 0.0, "EMG": None},
            )
        )
    ch_ids = tuple(f"ch{i}" for i in range(n_channels))
    return rec, specs, ch_ids


def test_noncausal_fft_occurs_after_pre_prompt_slicing_and_future_perturbation_is_invariant(missing_draft_modules):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq, n_windows=8, seed=11)
    rng = np.random.default_rng(99)
    # Use a single pre-prompt cutoff for the final window and perturb ALL future samples.
    test_spec = specs[0]
    pert = rec.copy()
    pert[:, test_spec.prompt_sample :] += 1e6 * rng.normal(size=pert[:, test_spec.prompt_sample :].shape)

    pw_clean = _stub_preprocess_window(rec, test_spec, ch_ids, sfreq, l_freq=1.0, h_freq=40.0)
    pw_pert = _stub_preprocess_window(pert, test_spec, ch_ids, sfreq, l_freq=1.0, h_freq=40.0)
    assert pw_clean.data is not None and pw_pert.data is not None
    assert np.array_equal(pw_clean.data, pw_pert.data)

    # Full pipeline check on last window's future region (beyond all scored pre-prompt stops).
    last_prompt = specs[-1].prompt_sample
    pert_tail = rec.copy()
    pert_tail[:, last_prompt:] += 1e6 * rng.normal(size=pert_tail[:, last_prompt:].shape)
    report = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        perturbed_recording=pert_tail,
        allow_stubs=True,
    )
    assert report.status == "OK"
    assert report.verification_tier == "STUB_ONLY_NOT_CONTRACT_VERIFIED"
    assert report.stub_fallback_used is True
    assert report.signal_error_mse == 0.0
    assert report.prediction_flip_rate == 0.0


def test_pre_prompt_boundary_violation_fails_closed():
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    bad = PrePromptWindowSpec(
        window_id="w_bad",
        participant_id="p0",
        start_sample=0,
        stop_sample=260,
        prompt_sample=250,
        reported_prompt_s=250 / sfreq,
        actual_event_s=250 / sfreq,
        label=0,
    )
    report = run_signal_pipeline_integration(
        rec, [bad, *specs[1:]], ch_ids, sfreq, held_out_participants=("p3",), allow_stubs=True
    )
    assert report.status == "FAILED"
    assert report.failure_reason is not None and "pre-prompt boundary" in report.failure_reason


def test_rejected_channels_and_epochs_propagate_without_silent_zero_fill(missing_draft_modules):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq, n_channels=4)
    # ch1 flat at 5.0 (must NOT be zero-filled), ch2 has NaN (must NOT be zero-filled)
    rec[1, specs[0].start_sample : specs[0].stop_sample] = 5.0
    rec[2, specs[0].start_sample + 10] = np.nan

    pw = _stub_preprocess_window(rec, specs[0], ch_ids, sfreq)
    assert pw.epoch_valid is True
    assert pw.zero_fill_applied is False
    assert pw.data is not None
    assert pw.rejected_channels == ("ch1", "ch2")
    assert not pw.channel_valid_mask[1] and not pw.channel_valid_mask[2]
    assert np.all(pw.data[1] == 5.0)
    assert np.isnan(pw.data[2, 10])

    ctrl = _stub_spectral_physio_controls(pw, sfreq, specs[0].physio)
    assert ctrl.valid_channel_count == 2

    # Make window w01 completely flat -> epoch must be rejected and listed in rejected_window_ids.
    rec[:, specs[1].start_sample : specs[1].stop_sample] = 3.0
    # Add a valid label=1 window for p0 so train stays non-empty and balanced.
    report = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p3",), allow_stubs=True
    )
    assert report.status == "OK"
    assert "w01" in report.rejected_window_ids
    assert report.zero_fill_applied is False
    assert report.n_windows_valid == report.n_windows_total - 1


def test_plv_is_not_zero_lag_resistant_while_imag_coherence_suppresses_zero_lag():
    sfreq = 128.0
    n_times = 512
    t = np.arange(n_times) / sfreq
    common = np.sin(2.0 * np.pi * 10.0 * t) + 0.5 * np.sin(2.0 * np.pi * 15.0 * t)
    data = np.vstack([common, common, common])
    spec = PrePromptWindowSpec("w0", "p0", 0, n_times, n_times, n_times / sfreq, n_times / sfreq, 1)
    pw = _stub_preprocess_window(data, spec, ("c0", "c1", "c2"), sfreq, l_freq=1.0, h_freq=40.0)
    ctrl = _stub_spectral_physio_controls(pw, sfreq, {})

    assert ctrl.plv_zero_lag_resistant is False
    assert ctrl.imag_coherence_zero_lag_resistant is True
    assert ctrl.plv_mean is not None and ctrl.plv_mean > 0.9
    assert ctrl.imag_coherence_mean is not None and ctrl.imag_coherence_mean < 1e-6


def test_missing_physiology_is_distinct_from_zero_physiology():
    missing = classify_physiology_channel("ECG", None)
    zero = classify_physiology_channel("RESP", 0.0)
    present = classify_physiology_channel("EMG", 2.5)
    non_finite = classify_physiology_channel("ECG", float("nan"))

    assert missing == {
        "channel": "ECG",
        "status": "missing",
        "value": None,
        "is_missing": True,
        "is_zero": False,
    }
    assert zero == {
        "channel": "RESP",
        "status": "zero_value",
        "value": 0.0,
        "is_missing": False,
        "is_zero": True,
    }
    assert present["status"] == "present" and not present["is_missing"] and not present["is_zero"]
    assert non_finite["status"] == "non_finite" and non_finite["is_missing"] and not non_finite["is_zero"]


def test_joint_channel_id_and_mask_permutation_preserves_alignment():
    data = np.arange(12, dtype=float).reshape(4, 3)
    ch_ids = ("Fz", "Cz", "Pz", "Oz")
    mask = np.array([True, False, True, True], dtype=bool)
    perm = (2, 1, 3, 0)

    p_data, p_ids, p_mask = permute_channels_and_mask_jointly(data, ch_ids, mask, perm)
    assert p_ids == ("Pz", "Cz", "Oz", "Fz")
    assert np.array_equal(p_mask, np.array([True, False, True, True]))
    for new_i, old_i in enumerate(perm):
        assert p_ids[new_i] == ch_ids[old_i]
        assert p_mask[new_i] == mask[old_i]
        assert np.array_equal(p_data[new_i], data[old_i])

    with pytest.raises(ValueError, match="valid permutation"):
        permute_channels_and_mask_jointly(data, ch_ids, mask, (0, 0, 1, 2))


def test_clock_shift_and_duplicate_window_ids_fail_closed():
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)

    shifted = PrePromptWindowSpec(
        window_id=specs[0].window_id,
        participant_id=specs[0].participant_id,
        start_sample=specs[0].start_sample,
        stop_sample=specs[0].stop_sample,
        prompt_sample=specs[0].prompt_sample,
        reported_prompt_s=specs[0].reported_prompt_s + 0.25,
        actual_event_s=specs[0].actual_event_s,
        label=specs[0].label,
    )
    rep_clock = run_signal_pipeline_integration(
        rec,
        [shifted, *specs[1:]],
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        max_clock_skew_s=0.05,
        allow_stubs=True,
    )
    assert rep_clock.status == "FAILED"
    assert rep_clock.failure_reason is not None and "clock shift" in rep_clock.failure_reason

    dup = PrePromptWindowSpec(
        window_id=specs[0].window_id,
        participant_id=specs[1].participant_id,
        start_sample=specs[1].start_sample,
        stop_sample=specs[1].stop_sample,
        prompt_sample=specs[1].prompt_sample,
        reported_prompt_s=specs[1].reported_prompt_s,
        actual_event_s=specs[1].actual_event_s,
        label=specs[1].label,
    )
    rep_dup = run_signal_pipeline_integration(
        rec, [specs[0], dup, *specs[2:]], ch_ids, sfreq, held_out_participants=("p3",), allow_stubs=True
    )
    assert rep_dup.status == "FAILED"
    assert rep_dup.failure_reason is not None and "duplicate window_id" in rep_dup.failure_reason


def test_over_denoising_and_nuisance_only_shift_are_surfaced_without_scientific_pass():
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(
        sfreq=sfreq, discriminating_hz=18.0, discriminating_amp=2.5, seed=21
    )
    # Over-denoising: aggressive h_freq=6.0 strips the 18 Hz discriminating signal.
    rep_over = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        l_freq=1.0,
        h_freq=40.0,
        perturbed_h_freq=6.0,
        allow_stubs=True,
    )
    assert rep_over.status == "OK"
    assert rep_over.signal_error_mse is not None and rep_over.signal_error_mse > 0.0
    assert rep_over.clean_log_loss is not None and rep_over.perturbed_log_loss is not None
    assert rep_over.perturbed_log_loss > rep_over.clean_log_loss
    assert rep_over.scientific_pass is False

    # Nuisance-only shift: inject 50 Hz high-frequency EMG outside the 1-40 Hz passband.
    t_all = np.arange(rec.shape[1]) / sfreq
    emg_rec = rec + 3.0 * np.sin(2.0 * np.pi * 50.0 * t_all)[None, :]
    rep_nuis = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        l_freq=1.0,
        h_freq=40.0,
        perturbed_recording=emg_rec,
        allow_stubs=True,
    )
    assert rep_nuis.status == "OK"
    assert rep_nuis.signal_error_mse is not None and rep_nuis.signal_error_mse < 1e-10
    assert rep_nuis.prediction_flip_rate == 0.0
    assert rep_nuis.scientific_pass is False


def test_held_out_participant_separation_and_empty_split_fail_closed(missing_draft_modules):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    rep_ok = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p3",), allow_stubs=True
    )
    assert rep_ok.status == "OK"
    assert rep_ok.verification_tier == "STUB_ONLY_NOT_CONTRACT_VERIFIED"
    assert rep_ok.stub_fallback_used is True
    assert set(rep_ok.train_participants) == {"p0", "p1", "p2"}
    assert set(rep_ok.test_participants) == {"p3"}
    assert not (set(rep_ok.train_participants) & set(rep_ok.test_participants))

    rep_missing = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p_nonexistent",), allow_stubs=True
    )
    assert rep_missing.status == "FAILED"
    assert rep_missing.failure_reason is not None and "split" in rep_missing.failure_reason

    rep_all_held = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p0", "p1", "p2", "p3"), allow_stubs=True
    )
    assert rep_all_held.status == "FAILED"


def test_guardrails_and_pinned_dependencies():
    assert STANDING == "HOLD / CONDITIONAL"
    assert SCIENTIFIC_PASS is False
    assert ASANKHATA_FIREWALL_INTACT is True
    assert DIAGNOSTIC_FLOAT_ONLY is True
    assert SYNTHETIC_ONLY is True
    for key in (
        "main",
        "pr_558_preprocessing_adapter",
        "pr_559_spectral_physiology_controls",
        "pr_560_synthetic_challenge",
        "pr_566_codex_report_lineage",
    ):
        assert key in PINNED_UPSTREAM_DEPENDENCIES
        assert len(PINNED_UPSTREAM_DEPENDENCIES[key]["sha"]) == 40


def test_default_mode_abstains_when_upstream_prs_missing_never_silently_stubs(missing_draft_modules):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    report = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p3",)
    )
    assert report.status == "ABSTAIN"
    assert report.verification_tier == "ABSTAIN_MISSING_UPSTREAM"
    assert report.stub_fallback_used is False
    assert set(report.missing_upstream_modules) == {
        "pr_558_preprocessing_adapter",
        "pr_559_spectral_physiology_controls",
        "pr_560_synthetic_challenge",
    }
    assert report.failure_reason is not None and "ABSTAIN" in report.failure_reason


def test_probe_upstream_modules_reports_main_modules_and_missing_draft_prs(missing_draft_modules):
    status = probe_upstream_modules()
    for key in ("main_ds008836_manifest", "main_report_epochs"):
        entry = status[key]
        assert entry["available"] is True
        matches = entry["observed_file_sha256"] == entry["expected_file_sha256"]
        assert entry["provenance_verified"] is matches
        assert entry["source"] == ("imported_pinned_verified" if matches else "imported_unverified")
    for key in (
        "pr_558_preprocessing_adapter",
        "pr_559_spectral_physiology_controls",
        "pr_560_synthetic_challenge",
    ):
        assert status[key]["available"] is False
        assert status[key]["source"] == "missing"
        assert status[key]["provenance_verified"] is False


def _make_fake_upstream_overrides(*, file_attr: str | None = None):
    class _Cfg558:
        def __init__(self, sfreq, l_freq=None, h_freq=None, known_bad_channels=()):
            self.sfreq = sfreq
            self.l_freq = l_freq
            self.h_freq = h_freq
            self.known_bad_channels = known_bad_channels

    def _pre_558(data, channel_names, config):
        bad = np.array([ch in config.known_bad_channels for ch in channel_names], dtype=bool)
        return SimpleNamespace(status="OK", data=np.array(data, copy=True), bad_channel_mask=bad)

    class _Cfg559:
        pass

    def _spec_559(eeg, sfreq, channel_names=None, expected_physio_channels=None, config=None):
        return {
            "aperiodic": {"mean_slope": -float(np.mean(eeg))},
            "oscillatory": {"mean_peak_power_above_aperiodic_log10": float(np.std(eeg))},
            "connectivity": {
                "status": "available",
                "abstention_reason": None,
                "mean_abs_imag_coherence": 0.1,
                "mean_plv": 0.2,
                "zero_lag_resistant": False,
                "imag_coherence_zero_lag_resistant": True,
                "plv_zero_lag_resistant": False,
            },
        }

    class _Dec560:
        def __init__(self, feature_fn):
            self._feature_fn = feature_fn
            self._frozen = False

        def fit_and_freeze(self, X, y):
            self._frozen = True
            return self

    def _eval_560(decoder, X_clean, y, X_perturbed=None, fixture_name="custom"):
        assert decoder._frozen is True
        return SimpleNamespace(
            prediction_flip_rate=0.0,
            clean_task_log_loss=0.5,
            perturbed_task_log_loss=0.5,
        )

    extra = {"__file__": file_attr} if file_attr is not None else {}
    return {
        "pr_558_preprocessing_adapter": SimpleNamespace(
            PreprocessingConfig=_Cfg558,
            preprocess_diagnostic_array=_pre_558,
            **extra,
        ),
        "pr_559_spectral_physiology_controls": SimpleNamespace(
            SpectralPhysioConfig=_Cfg559,
            estimate_spectral_physiology_controls=_spec_559,
            **extra,
        ),
        "pr_560_synthetic_challenge": SimpleNamespace(
            FrozenLinearDecoder=_Dec560,
            evaluate_frozen_decoder=_eval_560,
            **extra,
        ),
    }


def test_injected_overrides_abstain_by_default_and_never_emit_real_upstream_verified(tmp_path):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    decoy = tmp_path / "decoy.py"
    decoy.write_text("# decoy\n", encoding="utf-8")
    overrides = _make_fake_upstream_overrides(file_attr=str(decoy))

    probe = probe_upstream_modules(module_overrides=overrides)
    for key in REQUIRED_UPSTREAM_KEYS:
        assert probe[key]["available"] is True
        assert probe[key]["source"] == "synthetic_injected_interface"
        assert probe[key]["provenance_verified"] is False
        assert probe[key]["verification_reason"] == "injected_override_not_pinned"

    rep = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        perturbed_recording=rec.copy(),
        module_overrides=overrides,
    )
    assert rep.status == "ABSTAIN"
    assert rep.verification_tier == "ABSTAIN_UNVERIFIED_PROVENANCE"
    assert rep.verification_tier != "REAL_UPSTREAM_VERIFIED"
    assert rep.stub_fallback_used is False
    assert rep.scientific_pass is False


def test_injected_overrides_opt_in_marks_synthetic_injected_interface():
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    overrides = _make_fake_upstream_overrides()

    rep = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        perturbed_recording=rec.copy(),
        module_overrides=overrides,
        allow_unverified_upstream=True,
    )
    assert rep.status == "OK"
    assert rep.verification_tier == "SYNTHETIC_INJECTED_INTERFACE"
    assert rep.verification_tier != "REAL_UPSTREAM_VERIFIED"
    assert rep.stub_fallback_used is False
    assert rep.missing_upstream_modules == ()
    assert rep.zero_fill_applied is False
    assert rep.signal_error_mse == 0.0
    assert rep.prediction_flip_rate == 0.0
    assert rep.scientific_pass is False


def test_partial_overrides_still_abstain_for_missing_upstream_modules(missing_draft_modules):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    full = _make_fake_upstream_overrides()
    partial = {"pr_558_preprocessing_adapter": full["pr_558_preprocessing_adapter"]}

    rep = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        module_overrides=partial,
        allow_unverified_upstream=True,
    )
    assert rep.status == "ABSTAIN"
    assert rep.verification_tier == "ABSTAIN_MISSING_UPSTREAM"
    assert set(rep.missing_upstream_modules) == {
        "pr_559_spectral_physiology_controls",
        "pr_560_synthetic_challenge",
    }


def _load_temp_module(mod_name: str, path):
    spec = importlib.util.spec_from_file_location(mod_name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pinned_imported_modules_verify_and_changed_bytes_abstain(tmp_path, monkeypatch):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)

    sources = {
        "pr_558_preprocessing_adapter": (
            "from types import SimpleNamespace\n"
            "import numpy as np\n"
            "class PreprocessingConfig:\n"
            "    def __init__(self, sfreq, l_freq=None, h_freq=None, known_bad_channels=()):\n"
            "        self.sfreq = sfreq\n"
            "        self.l_freq = l_freq\n"
            "        self.h_freq = h_freq\n"
            "        self.known_bad_channels = known_bad_channels\n"
            "def preprocess_diagnostic_array(data, channel_names, config):\n"
            "    bad = np.array([ch in config.known_bad_channels for ch in channel_names], dtype=bool)\n"
            "    return SimpleNamespace(status='OK', data=np.array(data, copy=True), bad_channel_mask=bad)\n"
        ),
        "pr_559_spectral_physiology_controls": (
            "import numpy as np\n"
            "class SpectralPhysioConfig:\n"
            "    pass\n"
            "def estimate_spectral_physiology_controls(eeg, sfreq, channel_names=None, expected_physio_channels=None, config=None):\n"
            "    return {\n"
            "        'aperiodic': {'mean_slope': -float(np.mean(eeg))},\n"
            "        'oscillatory': {'mean_peak_power_above_aperiodic_log10': float(np.std(eeg))},\n"
            "        'connectivity': {\n"
            "            'status': 'available',\n"
            "            'abstention_reason': None,\n"
            "            'mean_abs_imag_coherence': 0.1,\n"
            "            'mean_plv': 0.2,\n"
            "            'zero_lag_resistant': False,\n"
            "            'imag_coherence_zero_lag_resistant': True,\n"
            "            'plv_zero_lag_resistant': False,\n"
            "        },\n"
            "    }\n"
        ),
        "pr_560_synthetic_challenge": (
            "from types import SimpleNamespace\n"
            "class FrozenLinearDecoder:\n"
            "    def __init__(self, feature_fn):\n"
            "        self._feature_fn = feature_fn\n"
            "        self._frozen = False\n"
            "    def fit_and_freeze(self, X, y):\n"
            "        self._frozen = True\n"
            "        return self\n"
            "def evaluate_frozen_decoder(decoder, X_clean, y, X_perturbed=None, fixture_name='custom'):\n"
            "    return SimpleNamespace(prediction_flip_rate=0.0, clean_task_log_loss=0.4, perturbed_task_log_loss=0.4)\n"
        ),
    }

    paths = {}
    for key, code in sources.items():
        mod_name = UPSTREAM_MODULE_SPECS[key]["module"]
        file_path = tmp_path / f"{key}.py"
        file_path.write_bytes(code.encode("utf-8"))
        paths[key] = file_path
        digest = hashlib.sha256(file_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        monkeypatch.setitem(
            UPSTREAM_MODULE_SPECS[key], "expected_file_sha256", digest
        )
        monkeypatch.setitem(sys.modules, mod_name, _load_temp_module(mod_name, file_path))

    # Matching pinned bytes -> REAL_UPSTREAM_VERIFIED
    probe_ok = probe_upstream_modules()
    for key in REQUIRED_UPSTREAM_KEYS:
        assert probe_ok[key]["source"] == "imported_pinned_verified"
        assert probe_ok[key]["provenance_verified"] is True
        assert probe_ok[key]["observed_file_sha256"] == probe_ok[key]["expected_file_sha256"]

    rep_ok = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p3",), perturbed_recording=rec.copy()
    )
    assert rep_ok.status == "OK"
    assert rep_ok.verification_tier == "REAL_UPSTREAM_VERIFIED"
    assert rep_ok.scientific_pass is False

    # Mutate 1 byte in pr_558 -> imported_unverified & ABSTAIN by default
    paths["pr_558_preprocessing_adapter"].write_bytes(
        (sources["pr_558_preprocessing_adapter"] + "#x").encode("utf-8")
    )
    probe_mut = probe_upstream_modules()
    assert probe_mut["pr_558_preprocessing_adapter"]["source"] == "imported_unverified"
    assert probe_mut["pr_558_preprocessing_adapter"]["provenance_verified"] is False
    assert probe_mut["pr_558_preprocessing_adapter"]["verification_reason"] == "file_sha256_mismatch"

    rep_abstain = run_signal_pipeline_integration(
        rec, specs, ch_ids, sfreq, held_out_participants=("p3",), perturbed_recording=rec.copy()
    )
    assert rep_abstain.status == "ABSTAIN"
    assert rep_abstain.verification_tier == "ABSTAIN_UNVERIFIED_PROVENANCE"
    assert rep_abstain.failure_reason is not None and "file_sha256_mismatch" in rep_abstain.failure_reason

    rep_opt = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        perturbed_recording=rec.copy(),
        allow_unverified_upstream=True,
    )
    assert rep_opt.status == "OK"
    assert rep_opt.verification_tier == "IMPORTED_UNVERIFIED_UPSTREAM"
    assert rep_opt.verification_tier != "REAL_UPSTREAM_VERIFIED"


def test_imported_module_without_source_file_is_unverified(monkeypatch):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    overrides = _make_fake_upstream_overrides()
    for key, mod in overrides.items():
        monkeypatch.setitem(sys.modules, UPSTREAM_MODULE_SPECS[key]["module"], mod)

    probe = probe_upstream_modules()
    for key in REQUIRED_UPSTREAM_KEYS:
        assert probe[key]["source"] == "imported_unverified"
        assert probe[key]["provenance_verified"] is False
        assert probe[key]["verification_reason"] == "source_file_unavailable"

    rep = run_signal_pipeline_integration(rec, specs, ch_ids, sfreq, held_out_participants=("p3",))
    assert rep.status == "ABSTAIN"
    assert rep.verification_tier == "ABSTAIN_UNVERIFIED_PROVENANCE"


@pytest.mark.parametrize(
    "mutator,expected_substr",
    [
        (
            lambda ov: ov.__setitem__(
                "pr_558_preprocessing_adapter",
                SimpleNamespace(
                    PreprocessingConfig=ov["pr_558_preprocessing_adapter"].PreprocessingConfig,
                    preprocess_diagnostic_array=lambda d, ch, cfg: SimpleNamespace(
                        status="OK", data=d[:, :-1], bad_channel_mask=np.zeros(len(ch), dtype=bool)
                    ),
                ),
            ),
            "data shape",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_558_preprocessing_adapter",
                SimpleNamespace(
                    PreprocessingConfig=ov["pr_558_preprocessing_adapter"].PreprocessingConfig,
                    preprocess_diagnostic_array=lambda d, ch, cfg: SimpleNamespace(status="OK", data=d),
                ),
            ),
            "bad_channel_mask",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_559_spectral_physiology_controls",
                SimpleNamespace(
                    SpectralPhysioConfig=ov["pr_559_spectral_physiology_controls"].SpectralPhysioConfig,
                    estimate_spectral_physiology_controls=lambda *a, **k: [1.0, 2.0],
                ),
            ),
            "mapping",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_559_spectral_physiology_controls",
                SimpleNamespace(
                    SpectralPhysioConfig=ov["pr_559_spectral_physiology_controls"].SpectralPhysioConfig,
                    estimate_spectral_physiology_controls=lambda *a, **k: {
                        "aperiodic": {"mean_slope": float("nan")},
                        "oscillatory": {"mean_peak_power_above_aperiodic_log10": 1.0},
                        "connectivity": {
                            "status": "available",
                            "abstention_reason": None,
                            "mean_abs_imag_coherence": 0.1,
                            "mean_plv": 0.2,
                            "zero_lag_resistant": False,
                            "imag_coherence_zero_lag_resistant": True,
                            "plv_zero_lag_resistant": False,
                        },
                    },
                ),
            ),
            "non-finite",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_559_spectral_physiology_controls",
                SimpleNamespace(
                    SpectralPhysioConfig=ov["pr_559_spectral_physiology_controls"].SpectralPhysioConfig,
                    estimate_spectral_physiology_controls=lambda *a, **k: {
                        "aperiodic": {"mean_slope": -1.0},
                        "oscillatory": {"mean_peak_power_above_aperiodic_log10": 1.0},
                        "connectivity": {
                            "status": "abstained",
                            "abstention_reason": "single_segment_connectivity_degenerate",
                            "mean_abs_imag_coherence": None,
                            "mean_plv": None,
                            "zero_lag_resistant": False,
                            "imag_coherence_zero_lag_resistant": True,
                            "plv_zero_lag_resistant": False,
                        },
                    },
                ),
            ),
            "single_segment_connectivity_degenerate",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_559_spectral_physiology_controls",
                SimpleNamespace(
                    SpectralPhysioConfig=ov["pr_559_spectral_physiology_controls"].SpectralPhysioConfig,
                    estimate_spectral_physiology_controls=lambda *a, **k: {
                        "aperiodic": {"mean_slope": -1.0},
                        "oscillatory": {"mean_peak_power_above_aperiodic_log10": 1.0},
                        "connectivity": {
                            "status": "available",
                            "abstention_reason": None,
                            "mean_abs_imag_coherence": 0.1,
                            "mean_plv": 0.2,
                            "zero_lag_resistant": True,
                            "imag_coherence_zero_lag_resistant": True,
                            "plv_zero_lag_resistant": False,
                        },
                    },
                ),
            ),
            "zero_lag_resistant",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_560_synthetic_challenge",
                SimpleNamespace(
                    FrozenLinearDecoder=lambda feature_fn: SimpleNamespace(),
                    evaluate_frozen_decoder=ov["pr_560_synthetic_challenge"].evaluate_frozen_decoder,
                ),
            ),
            "fit_and_freeze()",
        ),
        (
            lambda ov: ov.__setitem__(
                "pr_560_synthetic_challenge",
                SimpleNamespace(
                    FrozenLinearDecoder=ov["pr_560_synthetic_challenge"].FrozenLinearDecoder,
                    evaluate_frozen_decoder=lambda *a, **k: SimpleNamespace(prediction_flip_rate=0.0),
                ),
            ),
            "clean_task_log_loss",
        ),
    ],
)
def test_incompatible_upstream_558_559_560_interfaces_fail_closed(mutator, expected_substr):
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    overrides = _make_fake_upstream_overrides()
    mutator(overrides)

    rep = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        module_overrides=overrides,
        allow_unverified_upstream=True,
    )
    assert rep.status == "FAILED"
    assert rep.failure_reason is not None and expected_substr in rep.failure_reason


def test_upstream_mode_preserves_masks_and_clock_boundaries():
    sfreq = 128.0
    rec, specs, ch_ids = _make_synthetic_recording(sfreq=sfreq)
    seen_channel_names: list[tuple[str, ...]] = []
    overrides = _make_fake_upstream_overrides()
    orig_spec = overrides["pr_559_spectral_physiology_controls"].estimate_spectral_physiology_controls

    def _spy_spec(eeg, sfreq, channel_names=None, expected_physio_channels=None, config=None):
        seen_channel_names.append(tuple(channel_names))
        return orig_spec(eeg, sfreq, channel_names=channel_names, expected_physio_channels=expected_physio_channels, config=config)

    overrides["pr_559_spectral_physiology_controls"] = SimpleNamespace(
        SpectralPhysioConfig=overrides["pr_559_spectral_physiology_controls"].SpectralPhysioConfig,
        estimate_spectral_physiology_controls=_spy_spec,
    )

    rep = run_signal_pipeline_integration(
        rec,
        specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        explicit_bad_channels=(ch_ids[0],),
        module_overrides=overrides,
        allow_unverified_upstream=True,
    )
    assert rep.status == "OK"
    assert rep.zero_fill_applied is False
    assert seen_channel_names and all(ch_ids[0] not in names for names in seen_channel_names)

    bad_specs = list(specs)
    bad_specs[0] = PrePromptWindowSpec(
        window_id=specs[0].window_id,
        participant_id=specs[0].participant_id,
        start_sample=specs[0].start_sample,
        stop_sample=specs[0].prompt_sample + 4,
        prompt_sample=specs[0].prompt_sample,
        reported_prompt_s=specs[0].reported_prompt_s,
        actual_event_s=specs[0].actual_event_s,
        label=specs[0].label,
        physio=specs[0].physio,
    )
    rep_boundary = run_signal_pipeline_integration(
        rec,
        bad_specs,
        ch_ids,
        sfreq,
        held_out_participants=("p3",),
        module_overrides=overrides,
        allow_unverified_upstream=True,
    )
    assert rep_boundary.status == "FAILED"
    assert rep_boundary.failure_reason is not None and "pre-prompt boundary" in rep_boundary.failure_reason


def test_upstream_report_and_clock_lineage_uses_pinned_fixture_manifest(monkeypatch):
    # Bind this test to the actual checked-out fixture, not a production pin.
    manifest = importlib.import_module(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"]["module"])
    from pathlib import Path
    digest = hashlib.sha256(Path(manifest.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    monkeypatch.setitem(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"], "expected_file_sha256", digest)
    events = [
        {"sample": "10000", "onset": "20", "trial_type": "prompt_window_begin", "block": "silent_probe"},
        {"sample": "14500", "onset": "29", "trial_type": "depth_rating", "block": "silent_probe", "depth": "4"},
        {"sample": "19500", "onset": "39", "trial_type": "confidence_rating", "block": "silent_probe", "confidence": "4"},
    ]
    res_ok = verify_report_and_clock_lineage(
        events,
        participant="sub-001",
        session="ses-1",
        dataset_version="1.0.3",
        sfreq=500,
        n_samples=50000,
        window_samples=100,
        guard_samples=10,
        clock_pairs_s=[(10000 / 500, 10000 / 500)],
        max_clock_skew_s=0.05,
    )
    assert res_ok.status == "OK", res_ok.failure_reason
    assert res_ok.source_module == "tools.neurotech_benchmark.ds008836_manifest"
    assert res_ok.n_windows == 1
    assert res_ok.all_stops_strictly_pre_prompt is True

    res_skew = verify_report_and_clock_lineage(
        events,
        participant="sub-001",
        session="ses-1",
        dataset_version="1.0.3",
        sfreq=500,
        n_samples=50000,
        window_samples=100,
        guard_samples=10,
        clock_pairs_s=[(21.0, 20.0)],
        max_clock_skew_s=0.05,
    )
    assert res_skew.status == "FAILED"
    assert res_skew.failure_reason is not None and "clock shift" in res_skew.failure_reason


def test_clock_lineage_abstains_on_unverified_manifest(monkeypatch):
    monkeypatch.setitem(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"], "expected_file_sha256", "0" * 64)
    result = verify_report_and_clock_lineage([], sfreq=500)
    assert result.status == "ABSTAIN"
    assert result.all_stops_strictly_pre_prompt is False
    assert result.n_windows == 0


def test_integrated_lineage_matches_declared_candidate_pin():
    status = probe_upstream_modules()
    for key in ("main_report_epochs", "main_ds008836_manifest"):
        assert status[key]["source"] == "imported_pinned_verified"
        assert status[key]["pinned_sha"] == PINNED_UPSTREAM_DEPENDENCIES["pr_569_lineage"]["sha"]
    result = verify_report_and_clock_lineage([
        {"sample": "10000", "onset": "20", "trial_type": "prompt_window_begin", "block": "silent_probe"},
        {"sample": "14500", "onset": "29", "trial_type": "depth_rating", "block": "silent_probe", "depth": "4"},
    ], participant="sub-001", session="ses-1", sfreq=500, n_samples=50000,
       window_samples=100, guard_samples=10, clock_pairs_s=[(20, 20)])
    assert result.status == "OK", result.failure_reason
    assert result.pinned_manifest_sha == PINNED_UPSTREAM_DEPENDENCIES["pr_569_lineage"]["sha"]


@pytest.mark.parametrize("pairs,tolerance", [
    ([], 0.05), ([(float("nan"), 20)], 0.05), ([(20, float("inf"))], 0.05),
    ([(20, 20)], float("nan")), ([(20, 20)], -1), ([(20,)], 0.05),
    ([(True, 1)], 0.05), ([("20", 20)], 0.05),
])
def test_clock_lineage_abstains_without_finite_clock_evidence(monkeypatch, pairs, tolerance):
    manifest = importlib.import_module(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"]["module"])
    from pathlib import Path
    digest = hashlib.sha256(Path(manifest.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    monkeypatch.setitem(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"], "expected_file_sha256", digest)
    result = verify_report_and_clock_lineage([], sfreq=500, clock_pairs_s=pairs, max_clock_skew_s=tolerance)
    assert result.status == "ABSTAIN"
    assert result.all_stops_strictly_pre_prompt is False


def test_clock_lineage_abstains_on_empty_eligible_windows(monkeypatch):
    manifest = importlib.import_module(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"]["module"])
    from pathlib import Path
    digest = hashlib.sha256(Path(manifest.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    monkeypatch.setitem(UPSTREAM_MODULE_SPECS["main_ds008836_manifest"], "expected_file_sha256", digest)
    result = verify_report_and_clock_lineage([], sfreq=500, clock_pairs_s=[(20, 20)])
    assert result.status == "ABSTAIN"
    assert result.all_stops_strictly_pre_prompt is False

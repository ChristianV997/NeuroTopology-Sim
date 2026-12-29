"""Synthetic signal-pipeline integration harness for NeuroTopology-Sim.

Verifies the end-to-end contract:
    pre-prompt slicing -> noncausal FFT filtering -> explicit mask propagation
    -> spectral/physiology controls -> participant-held-out frozen evaluation.

STANDING: HOLD / CONDITIONAL
scientific_pass = False
asankhata_firewall_intact = True
DIAGNOSTIC_FLOAT_ONLY = True
SYNTHETIC_ONLY = True

NOTE ON UPSTREAM PR DEPENDENCIES:
Draft PRs #558 (preprocessing adapter), #559 (spectral/physiology controls),
#560 (synthetic challenge fixtures), and #566 (Codex report lineage) are not
yet merged into ``main``. Their head SHAs are pinned below, and minimal,
clearly labeled synthetic contract stubs are used locally when those modules
are not importable on ``main``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any, Mapping, Optional, Sequence

import numpy as np

SCHEMA_VERSION = "NTS.SignalPipelineIntegration.v1"
STANDING = "HOLD / CONDITIONAL"
SCIENTIFIC_PASS = False
ASANKHATA_FIREWALL_INTACT = True
DIAGNOSTIC_FLOAT_ONLY = True
SYNTHETIC_ONLY = True

PINNED_UPSTREAM_DEPENDENCIES: dict[str, dict[str, str]] = {
    "main": {
        "ref": "origin/main",
        "sha": "2592c9d207e59a667c40f7c4ea1b24a5e06b4c09",
    },
    "pr_558_preprocessing_adapter": {
        "branch": "antigravity/preprocessing-adapter-20261229",
        "sha": "c8ad21d85c6808596398524d426b6b88b1be4775",
        "status": "draft_not_on_main_stubbed",
    },
    "pr_559_spectral_physiology_controls": {
        "branch": "antigravity/spectral-physiology-controls-20261229",
        "sha": "a52000fcc82f6fa15bdeeb1e400bfd2d947cf587",
        "status": "draft_not_on_main_stubbed",
    },
    "pr_560_synthetic_challenge": {
        "branch": "antigravity/synthetic-challenge-fixtures-20261229",
        "sha": "f213083b805f87045202022a8ded6daa4b3f9b19",
        "status": "draft_not_on_main_stubbed",
    },
    "pr_566_codex_report_lineage": {
        "branch": "codex/nts-development-20261229",
        "sha": "6dce389abf9a8ae4b31f6b02fe28b6e9bf60ec77",
        "status": "draft_not_on_main_reference",
    },
}


@dataclass(frozen=True)
class PrePromptWindowSpec:
    window_id: str
    participant_id: str
    start_sample: int
    stop_sample: int
    prompt_sample: int
    reported_prompt_s: float
    actual_event_s: float
    label: int
    physio: Mapping[str, Optional[float]] = field(default_factory=dict)


@dataclass(frozen=True)
class PreprocessedWindow:
    """Synthetic contract stub output aligned with PR #558."""

    window_id: str
    participant_id: str
    label: int
    data: Optional[np.ndarray]  # (n_channels, n_times); rejected channels NOT zero-filled
    channel_ids: tuple[str, ...]
    channel_valid_mask: np.ndarray  # bool (n_channels,)
    epoch_valid: bool
    rejected_channels: tuple[str, ...]
    rejection_reasons: tuple[str, ...]
    zero_fill_applied: bool = False
    stub_contract: str = "pr_558_synthetic_stub"


@dataclass(frozen=True)
class SpectralPhysioSummary:
    """Synthetic contract stub output aligned with PR #559."""

    aperiodic_slope: float
    oscillatory_peak_power: float
    imag_coherence_mean: Optional[float]
    plv_mean: Optional[float]
    imag_coherence_zero_lag_resistant: bool
    plv_zero_lag_resistant: bool  # Explicitly False: PLV is NOT zero-lag resistant
    physio_records: dict[str, dict[str, Any]]
    valid_channel_count: int
    stub_contract: str = "pr_559_synthetic_stub"


@dataclass(frozen=True)
class IntegrationReport:
    schema_version: str
    standing: str
    scientific_pass: bool
    asankhata_firewall_intact: bool
    diagnostic_float_only: bool
    synthetic_only: bool
    status: str
    failure_reason: Optional[str]
    pinned_dependencies: Mapping[str, Mapping[str, str]]
    n_windows_total: int
    n_windows_valid: int
    rejected_window_ids: tuple[str, ...]
    zero_fill_applied: bool
    train_participants: tuple[str, ...]
    test_participants: tuple[str, ...]
    signal_error_mse: Optional[float]
    prediction_flip_rate: Optional[float]
    clean_log_loss: Optional[float]
    perturbed_log_loss: Optional[float]
    provenance_sha256: str


def _stub_noncausal_fft_bandpass(
    window: np.ndarray,
    sfreq: float,
    l_freq: float,
    h_freq: float,
) -> np.ndarray:
    """Minimal zero-phase FFT bandpass applied strictly to one pre-sliced window."""
    n_times = window.shape[-1]
    freqs = np.fft.rfftfreq(n_times, d=1.0 / sfreq)
    spec = np.fft.rfft(window, axis=-1)
    mask = (freqs >= l_freq) & (freqs <= h_freq)
    spec = spec * mask[None, :]
    return np.fft.irfft(spec, n=n_times, axis=-1)


def _stub_preprocess_window(
    recording: np.ndarray,
    spec: PrePromptWindowSpec,
    channel_ids: Sequence[str],
    sfreq: float,
    *,
    l_freq: float = 1.0,
    h_freq: float = 40.0,
    guard_samples: int = 0,
    max_clock_skew_s: float = 0.05,
    flat_std_tol: float = 1e-8,
    explicit_bad_channels: Sequence[str] = (),
) -> PreprocessedWindow:
    """Synthetic contract stub (PR #558): slice pre-prompt BEFORE noncausal FFT,
    propagate rejected channels/epochs explicitly, and never silently zero-fill.
    """
    ch_tuple = tuple(channel_ids)
    n_ch, n_total = recording.shape
    if len(ch_tuple) != n_ch or len(set(ch_tuple)) != n_ch:
        raise ValueError("channel_ids must be unique and match recording channel count")
    if spec.start_sample < 0 or spec.stop_sample > n_total or spec.start_sample >= spec.stop_sample:
        raise ValueError(f"invalid window bounds for {spec.window_id}")
    if spec.stop_sample > spec.prompt_sample - guard_samples:
        raise ValueError(f"pre-prompt boundary violated for {spec.window_id}")
    if abs(spec.reported_prompt_s - spec.actual_event_s) > max_clock_skew_s:
        raise ValueError(f"clock shift exceeds tolerance for {spec.window_id}")

    # CRITICAL INVARIANT: Slice strictly BEFORE any noncausal FFT filtering.
    sliced = np.array(recording[:, spec.start_sample:spec.stop_sample], dtype=float, copy=True)

    bad_set = set(explicit_bad_channels)
    valid_mask = np.ones(n_ch, dtype=bool)
    reasons: list[str] = []
    for idx, ch_name in enumerate(ch_tuple):
        row = sliced[idx]
        if ch_name in bad_set:
            valid_mask[idx] = False
            reasons.append(f"{ch_name}:explicit_bad")
        elif not np.all(np.isfinite(row)):
            valid_mask[idx] = False
            reasons.append(f"{ch_name}:non_finite")
        elif float(np.std(row)) < flat_std_tol:
            valid_mask[idx] = False
            reasons.append(f"{ch_name}:flat")

    rejected_ch = tuple(ch_tuple[i] for i in range(n_ch) if not valid_mask[i])
    if not np.any(valid_mask):
        return PreprocessedWindow(
            window_id=spec.window_id,
            participant_id=spec.participant_id,
            label=int(spec.label),
            data=None,
            channel_ids=ch_tuple,
            channel_valid_mask=valid_mask,
            epoch_valid=False,
            rejected_channels=rejected_ch,
            rejection_reasons=tuple(reasons + ["all_channels_rejected"]),
            zero_fill_applied=False,
        )

    # Filter ONLY valid channels; leave rejected channel rows untouched (never zero-filled).
    filtered = sliced.copy()
    filtered[valid_mask] = _stub_noncausal_fft_bandpass(sliced[valid_mask], sfreq, l_freq, h_freq)
    return PreprocessedWindow(
        window_id=spec.window_id,
        participant_id=spec.participant_id,
        label=int(spec.label),
        data=filtered,
        channel_ids=ch_tuple,
        channel_valid_mask=valid_mask,
        epoch_valid=True,
        rejected_channels=rejected_ch,
        rejection_reasons=tuple(reasons),
        zero_fill_applied=False,
    )


def classify_physiology_channel(name: str, value: Optional[float]) -> dict[str, Any]:
    """Explicitly distinguish missing physiology (None) from zero physiology (0.0)."""
    if value is None:
        return {
            "channel": name,
            "status": "missing",
            "value": None,
            "is_missing": True,
            "is_zero": False,
        }
    fval = float(value)
    if not np.isfinite(fval):
        return {
            "channel": name,
            "status": "non_finite",
            "value": None,
            "is_missing": True,
            "is_zero": False,
        }
    return {
        "channel": name,
        "status": "zero_value" if fval == 0.0 else "present",
        "value": fval,
        "is_missing": False,
        "is_zero": fval == 0.0,
    }


def _stub_spectral_physio_controls(
    window: PreprocessedWindow,
    sfreq: float,
    physio: Mapping[str, Optional[float]],
    expected_physio: Sequence[str] = ("ECG", "RESP", "EMG"),
) -> SpectralPhysioSummary:
    """Synthetic contract stub (PR #559): compute spectral/connectivity controls
    strictly on valid channels, treating PLV as NOT inherently zero-lag resistant.
    """
    if not window.epoch_valid or window.data is None:
        raise ValueError(f"cannot extract controls from rejected epoch {window.window_id}")
    valid_data = window.data[window.channel_valid_mask]
    n_valid, n_times = valid_data.shape
    freqs = np.fft.rfftfreq(n_times, d=1.0 / sfreq)
    spec = np.fft.rfft(valid_data, axis=-1)
    psd = (np.abs(spec) ** 2) / max(1, n_times)
    mean_psd = np.mean(psd, axis=0)

    band = (freqs >= 2.0) & (freqs <= 35.0)
    log_f = np.log10(freqs[band])
    log_p = np.log10(np.maximum(mean_psd[band], 1e-18))
    slope, intercept = np.polyfit(log_f, log_p, 1)
    fitted = slope * log_f + intercept
    osc_peak = float(np.max(log_p - fitted))

    imag_coh_mean: Optional[float] = None
    plv_mean: Optional[float] = None
    if n_valid >= 2:
        # 2-segment cross-spectrum for synthetic imaginary coherence & PLV
        half = n_times // 2
        if half >= 8:
            s1 = np.fft.rfft(valid_data[:, :half], axis=-1)
            s2 = np.fft.rfft(valid_data[:, half : 2 * half], axis=-1)
            segs = np.stack([s1, s2], axis=0)  # (2, n_valid, n_freq)
            f_seg = np.fft.rfftfreq(half, d=1.0 / sfreq)
            f_mask = (f_seg >= 4.0) & (f_seg <= 30.0)
            segs = segs[:, :, f_mask]
            imag_vals = []
            plv_vals = []
            for i in range(n_valid):
                for j in range(i + 1, n_valid):
                    csd = np.mean(segs[:, i, :] * np.conj(segs[:, j, :]), axis=0)
                    px = np.mean(np.abs(segs[:, i, :]) ** 2, axis=0)
                    py = np.mean(np.abs(segs[:, j, :]) ** 2, axis=0)
                    denom = np.sqrt(np.maximum(px * py, 1e-18))
                    coh = csd / denom
                    imag_vals.append(float(np.mean(np.abs(np.imag(coh)))))
                    # PLV from phase differences across frequencies/segments (NOT zero-lag resistant)
                    phase_diff = np.angle(segs[:, i, :]) - np.angle(segs[:, j, :])
                    plv_vals.append(float(np.mean(np.abs(np.mean(np.exp(1j * phase_diff), axis=0)))))
            imag_coh_mean = float(np.mean(imag_vals))
            plv_mean = float(np.mean(plv_vals))

    physio_records = {
        key: classify_physiology_channel(key, physio.get(key))
        for key in expected_physio
    }
    return SpectralPhysioSummary(
        aperiodic_slope=float(slope),
        oscillatory_peak_power=osc_peak,
        imag_coherence_mean=imag_coh_mean,
        plv_mean=plv_mean,
        imag_coherence_zero_lag_resistant=True,
        plv_zero_lag_resistant=False,
        physio_records=physio_records,
        valid_channel_count=n_valid,
    )


def permute_channels_and_mask_jointly(
    data: np.ndarray,
    channel_ids: Sequence[str],
    channel_valid_mask: np.ndarray,
    perm: Sequence[int],
) -> tuple[np.ndarray, tuple[str, ...], np.ndarray]:
    """Jointly permute data rows, channel_ids, and channel_valid_mask."""
    idx = np.asarray(perm, dtype=int)
    if len(idx) != data.shape[0] or sorted(idx.tolist()) != list(range(data.shape[0])):
        raise ValueError("perm must be a valid permutation of channel indices")
    return data[idx].copy(), tuple(channel_ids[i] for i in idx), channel_valid_mask[idx].copy()


def _fit_frozen_linear_decoder(x_train: np.ndarray, y_train: np.ndarray, reg: float = 0.1) -> np.ndarray:
    """Minimal frozen logistic decoder (PR #560 stub)."""
    x_aug = np.column_stack([np.ones(len(x_train)), x_train])
    w = np.zeros(x_aug.shape[1], dtype=float)
    y = np.asarray(y_train, dtype=float)
    lr = 0.2 / max(1.0, float(np.linalg.norm(x_aug, ord=2) ** 2 / max(1, len(x_train))))
    for _ in range(300):
        p = 1.0 / (1.0 + np.exp(-np.clip(x_aug @ w, -25.0, 25.0)))
        grad = (x_aug.T @ (p - y)) / len(y)
        grad[1:] += reg * w[1:]
        w -= lr * grad
    return w


def _predict_frozen(w: np.ndarray, x: np.ndarray) -> np.ndarray:
    x_aug = np.column_stack([np.ones(len(x)), x])
    return 1.0 / (1.0 + np.exp(-np.clip(x_aug @ w, -25.0, 25.0)))


def _log_loss(y: np.ndarray, p: np.ndarray) -> float:
    p_c = np.clip(np.asarray(p, dtype=float), 1e-7, 1.0 - 1e-7)
    y_f = np.asarray(y, dtype=float)
    return float(-np.mean(y_f * np.log(p_c) + (1.0 - y_f) * np.log1p(-p_c)))


def run_signal_pipeline_integration(
    recording: np.ndarray,
    window_specs: Sequence[PrePromptWindowSpec],
    channel_ids: Sequence[str],
    sfreq: float,
    *,
    held_out_participants: Sequence[str],
    l_freq: float = 1.0,
    h_freq: float = 40.0,
    guard_samples: int = 0,
    max_clock_skew_s: float = 0.05,
    explicit_bad_channels: Sequence[str] = (),
    perturbed_recording: Optional[np.ndarray] = None,
    perturbed_h_freq: Optional[float] = None,
) -> IntegrationReport:
    """Run full synthetic integration: pre-prompt slice -> filter -> mask -> controls -> frozen eval."""
    # Fail closed on duplicate window IDs
    ids = [w.window_id for w in window_specs]
    if len(set(ids)) != len(ids):
        return _failed_report(len(window_specs), "duplicate window_id detected")

    held_set = set(held_out_participants)
    pre_windows: list[PreprocessedWindow] = []
    controls: list[SpectralPhysioSummary] = []
    rejected_ids: list[str] = []

    try:
        for spec in window_specs:
            pw = _stub_preprocess_window(
                recording, spec, channel_ids, sfreq,
                l_freq=l_freq, h_freq=h_freq, guard_samples=guard_samples,
                max_clock_skew_s=max_clock_skew_s, explicit_bad_channels=explicit_bad_channels,
            )
            if not pw.epoch_valid:
                rejected_ids.append(pw.window_id)
                continue
            ctrl = _stub_spectral_physio_controls(pw, sfreq, spec.physio)
            pre_windows.append(pw)
            controls.append(ctrl)
    except ValueError as exc:
        return _failed_report(len(window_specs), str(exc))

    def _to_feat(c: SpectralPhysioSummary) -> list[float]:
        return [
            c.aperiodic_slope,
            c.oscillatory_peak_power,
            0.0 if c.imag_coherence_mean is None else c.imag_coherence_mean,
            0.0 if c.plv_mean is None else c.plv_mean,
        ]

    train_idx = [i for i, pw in enumerate(pre_windows) if pw.participant_id not in held_set]
    test_idx = [i for i, pw in enumerate(pre_windows) if pw.participant_id in held_set]
    train_p = tuple(sorted({pre_windows[i].participant_id for i in train_idx}))
    test_p = tuple(sorted({pre_windows[i].participant_id for i in test_idx}))
    if not train_idx or not test_idx or (set(train_p) & set(test_p)):
        return _failed_report(len(window_specs), "invalid or overlapping held-out participant split")

    x_all = np.asarray([_to_feat(c) for c in controls], dtype=float)
    y_all = np.asarray([pw.label for pw in pre_windows], dtype=int)
    mu = x_all[train_idx].mean(axis=0)
    sd = np.where(x_all[train_idx].std(axis=0) < 1e-12, 1.0, x_all[train_idx].std(axis=0))
    x_norm = (x_all - mu) / sd

    w = _fit_frozen_linear_decoder(x_norm[train_idx], y_all[train_idx])
    p_clean = _predict_frozen(w, x_norm[test_idx])
    clean_loss = _log_loss(y_all[test_idx], p_clean)

    sig_mse: Optional[float] = None
    flip_rate: Optional[float] = None
    pert_loss: Optional[float] = None
    if perturbed_recording is not None or perturbed_h_freq is not None:
        src = recording if perturbed_recording is None else perturbed_recording
        hf = h_freq if perturbed_h_freq is None else perturbed_h_freq
        pert_feats = []
        mse_list = []
        for idx in test_idx:
            spec = next(s for s in window_specs if s.window_id == pre_windows[idx].window_id)
            pw_p = _stub_preprocess_window(
                src, spec, channel_ids, sfreq,
                l_freq=l_freq, h_freq=hf, guard_samples=guard_samples,
                max_clock_skew_s=max_clock_skew_s, explicit_bad_channels=explicit_bad_channels,
            )
            valid_mask = pre_windows[idx].channel_valid_mask & pw_p.channel_valid_mask
            assert pre_windows[idx].data is not None and pw_p.data is not None
            mse_list.append(float(np.mean((pre_windows[idx].data[valid_mask] - pw_p.data[valid_mask]) ** 2)))
            ctrl_p = _stub_spectral_physio_controls(pw_p, sfreq, spec.physio)
            pert_feats.append(_to_feat(ctrl_p))
        x_pert = (np.asarray(pert_feats, dtype=float) - mu) / sd
        p_pert = _predict_frozen(w, x_pert)
        sig_mse = float(np.mean(mse_list))
        flip_rate = float(np.mean((p_clean >= 0.5) != (p_pert >= 0.5)))
        pert_loss = _log_loss(y_all[test_idx], p_pert)

    prov_payload = json.dumps(
        {
            "schema_version": SCHEMA_VERSION,
            "train_participants": train_p,
            "test_participants": test_p,
            "n_valid": len(pre_windows),
            "rejected": rejected_ids,
        },
        sort_keys=True,
    )
    return IntegrationReport(
        schema_version=SCHEMA_VERSION,
        standing=STANDING,
        scientific_pass=SCIENTIFIC_PASS,
        asankhata_firewall_intact=ASANKHATA_FIREWALL_INTACT,
        diagnostic_float_only=DIAGNOSTIC_FLOAT_ONLY,
        synthetic_only=SYNTHETIC_ONLY,
        status="OK",
        failure_reason=None,
        pinned_dependencies=PINNED_UPSTREAM_DEPENDENCIES,
        n_windows_total=len(window_specs),
        n_windows_valid=len(pre_windows),
        rejected_window_ids=tuple(rejected_ids),
        zero_fill_applied=False,
        train_participants=train_p,
        test_participants=test_p,
        signal_error_mse=sig_mse,
        prediction_flip_rate=flip_rate,
        clean_log_loss=clean_loss,
        perturbed_log_loss=pert_loss,
        provenance_sha256=hashlib.sha256(prov_payload.encode("utf-8")).hexdigest(),
    )


def _failed_report(n_total: int, reason: str) -> IntegrationReport:
    return IntegrationReport(
        schema_version=SCHEMA_VERSION,
        standing=STANDING,
        scientific_pass=SCIENTIFIC_PASS,
        asankhata_firewall_intact=ASANKHATA_FIREWALL_INTACT,
        diagnostic_float_only=DIAGNOSTIC_FLOAT_ONLY,
        synthetic_only=SYNTHETIC_ONLY,
        status="FAILED",
        failure_reason=reason,
        pinned_dependencies=PINNED_UPSTREAM_DEPENDENCIES,
        n_windows_total=n_total,
        n_windows_valid=0,
        rejected_window_ids=(),
        zero_fill_applied=False,
        train_participants=(),
        test_participants=(),
        signal_error_mse=None,
        prediction_flip_rate=None,
        clean_log_loss=None,
        perturbed_log_loss=None,
        provenance_sha256=hashlib.sha256(reason.encode("utf-8")).hexdigest(),
    )

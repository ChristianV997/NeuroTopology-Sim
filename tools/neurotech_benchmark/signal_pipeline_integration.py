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
yet merged into ``main``. Their head SHAs and canonical LF-normalized file
SHA-256 digests are pinned below. Default execution abstains unless every
required upstream module is both importable AND byte-verified against its
pinned SHA-256; injected ``module_overrides`` are always marked
``synthetic_injected_interface`` and never yield ``REAL_UPSTREAM_VERIFIED``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import importlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np

SCHEMA_VERSION = "NTS.SignalPipelineIntegration.v2"
STANDING = "HOLD / CONDITIONAL"
SCIENTIFIC_PASS = False
ASANKHATA_FIREWALL_INTACT = True
DIAGNOSTIC_FLOAT_ONLY = True
SYNTHETIC_ONLY = True

REQUIRED_UPSTREAM_KEYS: tuple[str, ...] = (
    "pr_558_preprocessing_adapter",
    "pr_559_spectral_physiology_controls",
    "pr_560_synthetic_challenge",
)

UPSTREAM_MODULE_SPECS: dict[str, dict[str, Any]] = {
    "pr_558_preprocessing_adapter": {
        "module": "tools.neurotech_benchmark.preprocessing_adapter",
        "required_symbols": ("preprocess_diagnostic_array", "PreprocessingConfig"),
        "pinned_key": "pr_558_preprocessing_adapter",
        "expected_file_sha256": "2842a6ad63296266e8b1b1b8d74f56857bec097391846f00b50929a8de7b321b",
    },
    "pr_559_spectral_physiology_controls": {
        "module": "tools.neurotech_benchmark.spectral_physiology_controls",
        "required_symbols": ("estimate_spectral_physiology_controls", "SpectralPhysioConfig"),
        "pinned_key": "pr_559_spectral_physiology_controls",
        "expected_file_sha256": "1df6432a364aeb2d3763c59b1038b7769d94ec2f725f93da5b30ee7fdcd942f1",
    },
    "pr_560_synthetic_challenge": {
        "module": "tools.neurotech_benchmark.synthetic_challenge",
        "required_symbols": ("FrozenLinearDecoder", "evaluate_frozen_decoder"),
        "pinned_key": "pr_560_synthetic_challenge",
        "expected_file_sha256": "dbfa922d70444b796ef7d9ef00861b52d5cc7d3ba4d19d9dc12efd4a6ea6c9c1",
    },
    "main_report_epochs": {
        "module": "tools.neurotech_benchmark.report_epochs",
        "required_symbols": ("plan_ds008836", "load_report_epochs"),
        "pinned_key": "pr_569_lineage",
        "expected_file_sha256": "c5bf56f59276060b79bc7980e3888b1e0d1fcea964ae80e41ffd592eca92c674",
    },
    "main_ds008836_manifest": {
        "module": "tools.neurotech_benchmark.ds008836_manifest",
        "required_symbols": ("build_report_window_manifest",),
        "pinned_key": "pr_569_lineage",
        "expected_file_sha256": "f5de07e92541f7f147120838b43efc6bc411f91e4953e2a3efe639cb4c1899cf",
    },
}

PINNED_UPSTREAM_DEPENDENCIES: dict[str, dict[str, str]] = {
    "pr_569_lineage": {
        "ref": "PR #569 integrated lineage",
        "sha": "1ba23bb36616506f6ca72e741d8e7249d2021c51",
        "report_epochs_file_sha256": "99fd2d92d9686a3c96634e362546c01a634242f69c40d23b2a04dc8a87893d35",
        "ds008836_manifest_file_sha256": "1fbd75d0737abad7f4b0e7e581e9c27e8c1ad033a6e5166724adfb8704d2db8d",
        "status": "integrated_candidate_not_main",
    },
    "main": {
        "ref": "origin/main",
        "sha": "5938dc6f69eeeab7b7f748ef090138ebea9a4769",
        "report_epochs_file_sha256": "c5bf56f59276060b79bc7980e3888b1e0d1fcea964ae80e41ffd592eca92c674",
        "ds008836_manifest_file_sha256": "f5de07e92541f7f147120838b43efc6bc411f91e4953e2a3efe639cb4c1899cf",
    },
    "pr_558_preprocessing_adapter": {
        "branch": "antigravity/preprocessing-adapter-20261229",
        "sha": "ea8f10f40160bfdfbc9e378471d93825c422fbc9",
        "module": "tools.neurotech_benchmark.preprocessing_adapter",
        "file_sha256": "2842a6ad63296266e8b1b1b8d74f56857bec097391846f00b50929a8de7b321b",
        "status": "draft_not_on_main",
    },
    "pr_559_spectral_physiology_controls": {
        "branch": "antigravity/spectral-physiology-controls-20261229",
        "sha": "c1bdb3a9d617a0341735732f8ac8428f4bbe7fc6",
        "module": "tools.neurotech_benchmark.spectral_physiology_controls",
        "file_sha256": "1df6432a364aeb2d3763c59b1038b7769d94ec2f725f93da5b30ee7fdcd942f1",
        "status": "draft_not_on_main",
    },
    "pr_560_synthetic_challenge": {
        "branch": "antigravity/synthetic-challenge-fixtures-20261229",
        "sha": "b4a0ed477358881bd55b0ac6b3cdd6b4feb8dffe",
        "module": "tools.neurotech_benchmark.synthetic_challenge",
        "file_sha256": "dbfa922d70444b796ef7d9ef00861b52d5cc7d3ba4d19d9dc12efd4a6ea6c9c1",
        "status": "draft_not_on_main",
    },
    "pr_566_codex_report_lineage": {
        "branch": "codex/nts-development-20261229",
        "sha": "6dce389abf9a8ae4b31f6b02fe28b6e9bf60ec77",
        "module": "tools.neurotech_benchmark.report_epochs",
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
class ReportClockLineageResult:
    """Verification output from actual upstream ds008836_manifest lineage."""

    status: str
    failure_reason: Optional[str]
    source_module: str
    pinned_main_sha: str
    n_windows: int
    n_exclusions: int
    exclusion_reasons: tuple[str, ...]
    max_observed_clock_skew_s: float
    all_stops_strictly_pre_prompt: bool
    pinned_manifest_sha: str = PINNED_UPSTREAM_DEPENDENCIES["pr_569_lineage"]["sha"]


@dataclass(frozen=True)
class IntegrationReport:
    schema_version: str
    standing: str
    scientific_pass: bool
    asankhata_firewall_intact: bool
    diagnostic_float_only: bool
    synthetic_only: bool
    status: str
    verification_tier: str
    stub_fallback_used: bool
    missing_upstream_modules: tuple[str, ...]
    upstream_availability: Mapping[str, Mapping[str, Any]]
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


def _hash_module_source(mod: Any) -> tuple[Optional[str], Optional[str]]:
    """Return (resolved_path, canonical_lf_sha256) for an on-disk Python module."""
    raw_file = getattr(mod, "__file__", None)
    if not isinstance(raw_file, str) or not raw_file:
        return None, None
    path = Path(raw_file)
    if path.suffix != ".py" or not path.is_file():
        return None, None
    try:
        norm = path.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return None, None
    return str(path), hashlib.sha256(norm).hexdigest()


def _resolve_upstream_objects(
    module_overrides: Mapping[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Probe upstream importability and pin-verified source bytes without silent stubbing.

    Distinguishes four explicit source states:
      - ``missing``: unimportable or missing required symbols.
      - ``synthetic_injected_interface``: supplied via ``module_overrides`` (never
        eligible for ``REAL_UPSTREAM_VERIFIED`` even if it defines ``__file__``).
      - ``imported_pinned_verified``: imported via ``importlib.import_module`` and
        LF-normalized source file SHA-256 matches the pinned digest.
      - ``imported_unverified``: imported with required symbols, but source file is
        unavailable or its SHA-256 does not match the pinned digest.
    """
    overrides = dict(module_overrides or {})
    availability: dict[str, dict[str, Any]] = {}
    resolved: dict[str, Any] = {}

    for key, spec in UPSTREAM_MODULE_SPECS.items():
        mod_name = spec["module"]
        required = spec["required_symbols"]
        pinned_sha = PINNED_UPSTREAM_DEPENDENCIES[spec["pinned_key"]]["sha"]
        expected_file_sha256 = spec["expected_file_sha256"]
        is_override = key in overrides

        if is_override:
            mod = overrides[key]
        else:
            try:
                mod = importlib.import_module(mod_name)
            except Exception:
                availability[key] = {
                    "available": False,
                    "source": "missing",
                    "provenance_verified": False,
                    "verification_reason": "missing_module",
                    "module": mod_name,
                    "module_file": None,
                    "missing_symbols": tuple(required),
                    "pinned_sha": pinned_sha,
                    "expected_file_sha256": expected_file_sha256,
                    "observed_file_sha256": None,
                }
                continue

        missing = tuple(sym for sym in required if not hasattr(mod, sym))
        if missing:
            availability[key] = {
                "available": False,
                "source": "missing",
                "provenance_verified": False,
                "verification_reason": "missing_required_symbols",
                "module": mod_name,
                "module_file": None,
                "missing_symbols": missing,
                "pinned_sha": pinned_sha,
                "expected_file_sha256": expected_file_sha256,
                "observed_file_sha256": None,
            }
            continue

        if is_override:
            availability[key] = {
                "available": True,
                "source": "synthetic_injected_interface",
                "provenance_verified": False,
                "verification_reason": "injected_override_not_pinned",
                "module": mod_name,
                "module_file": None,
                "missing_symbols": (),
                "pinned_sha": pinned_sha,
                "expected_file_sha256": expected_file_sha256,
                "observed_file_sha256": None,
            }
            resolved[key] = mod
            continue

        mod_file, observed_sha256 = _hash_module_source(mod)
        if observed_sha256 is None:
            source = "imported_unverified"
            verified = False
            reason = "source_file_unavailable"
        elif observed_sha256 == expected_file_sha256:
            source = "imported_pinned_verified"
            verified = True
            reason = "pinned_file_sha256_match"
        else:
            source = "imported_unverified"
            verified = False
            reason = "file_sha256_mismatch"

        availability[key] = {
            "available": True,
            "source": source,
            "provenance_verified": verified,
            "verification_reason": reason,
            "module": mod_name,
            "module_file": mod_file,
            "missing_symbols": (),
            "pinned_sha": pinned_sha,
            "expected_file_sha256": expected_file_sha256,
            "observed_file_sha256": observed_sha256,
        }
        resolved[key] = mod

    return availability, resolved


def probe_upstream_modules(
    module_overrides: Mapping[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return importability and pinned SHA status for each upstream module."""
    availability, _ = _resolve_upstream_objects(module_overrides=module_overrides)
    return availability


def verify_report_and_clock_lineage(
    events: Sequence[Mapping[str, Any]],
    *,
    participant: str = "sub-01",
    session: str = "ses-01",
    dataset_version: str = "1.0.3",
    sfreq: int = 128,
    n_samples: int = 2048,
    window_samples: int = 256,
    guard_samples: int = 16,
    clock_pairs_s: Sequence[tuple[float, float]] = (),
    max_clock_skew_s: float = 0.05,
) -> ReportClockLineageResult:
    """Verify report-window boundaries and clock skew via real ds008836_manifest."""
    pinned_main_sha = PINNED_UPSTREAM_DEPENDENCIES["main"]["sha"]
    source_module = "tools.neurotech_benchmark.ds008836_manifest"
    availability, resolved = _resolve_upstream_objects()
    if not availability["main_ds008836_manifest"]["available"]:
        return ReportClockLineageResult(
            status="ABSTAIN",
            failure_reason=f"ABSTAIN: missing upstream module {source_module}",
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=0,
            n_exclusions=0,
            exclusion_reasons=(),
            max_observed_clock_skew_s=0.0,
            all_stops_strictly_pre_prompt=False,
        )

    if not availability["main_ds008836_manifest"]["provenance_verified"]:
        return ReportClockLineageResult(
            status="ABSTAIN",
            failure_reason="ABSTAIN: ds008836 manifest source does not match its pinned digest",
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=0,
            n_exclusions=0,
            exclusion_reasons=(),
            max_observed_clock_skew_s=0.0,
            all_stops_strictly_pre_prompt=False,
        )

    max_skew = 0.0
    try:
        tolerance = float(max_clock_skew_s)
        if not math.isfinite(tolerance) or tolerance < 0 or not clock_pairs_s:
            raise ValueError("finite nonnegative tolerance and clock pairs required")
        for reported_s, actual_s in clock_pairs_s:
            if type(reported_s) not in (int, float) or type(actual_s) not in (int, float):
                raise ValueError("clock timestamps must be numeric seconds, not strings or booleans")
            reported, actual = float(reported_s), float(actual_s)
            if not math.isfinite(reported) or not math.isfinite(actual):
                raise ValueError("nonfinite clock pair")
            skew = abs(reported - actual)
            if not math.isfinite(skew):
                raise ValueError("nonfinite clock difference")
            max_skew = max(max_skew, skew)
    except (TypeError, ValueError, OverflowError) as exc:
        return ReportClockLineageResult(
            status="ABSTAIN",
            failure_reason=f"ABSTAIN: invalid clock evidence: {exc}",
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=0,
            n_exclusions=0,
            exclusion_reasons=(),
            max_observed_clock_skew_s=0.0,
            all_stops_strictly_pre_prompt=False,
        )
    if max_skew > tolerance:
        return ReportClockLineageResult(
            status="FAILED",
            failure_reason=(
                f"clock shift {max_skew:.6f}s exceeds max_clock_skew_s={tolerance:.6f}s"
            ),
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=0,
            n_exclusions=0,
            exclusion_reasons=(),
            max_observed_clock_skew_s=max_skew,
            all_stops_strictly_pre_prompt=False,
        )

    manifest_mod = resolved["main_ds008836_manifest"]
    try:
        manifest = manifest_mod.build_report_window_manifest(
            events,
            participant=participant,
            session=session,
            dataset_version=dataset_version,
            sfreq=int(sfreq),
            n_samples=int(n_samples),
            window_samples=int(window_samples),
            guard_samples=int(guard_samples),
        )
    except Exception as exc:
        return ReportClockLineageResult(
            status="FAILED",
            failure_reason=f"upstream manifest error: {exc}",
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=0,
            n_exclusions=0,
            exclusion_reasons=(),
            max_observed_clock_skew_s=max_skew,
            all_stops_strictly_pre_prompt=False,
        )

    if not manifest.windows:
        return ReportClockLineageResult(
            status="ABSTAIN",
            failure_reason="ABSTAIN: no eligible report windows",
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=0,
            n_exclusions=len(manifest.exclusions),
            exclusion_reasons=tuple(item.reason for item in manifest.exclusions),
            max_observed_clock_skew_s=max_skew,
            all_stops_strictly_pre_prompt=False,
        )

    all_pre = all(
        w.stop <= w.onset_sample - guard_samples for w in manifest.windows
    )
    if not all_pre:
        return ReportClockLineageResult(
            status="FAILED",
            failure_reason="pre-prompt boundary violated in upstream WindowManifest",
            source_module=source_module,
            pinned_main_sha=pinned_main_sha,
            n_windows=len(manifest.windows),
            n_exclusions=len(manifest.exclusions),
            exclusion_reasons=tuple(item.reason for item in manifest.exclusions),
            max_observed_clock_skew_s=max_skew,
            all_stops_strictly_pre_prompt=False,
        )

    return ReportClockLineageResult(
        status="OK",
        failure_reason=None,
        source_module=source_module,
        pinned_main_sha=pinned_main_sha,
        n_windows=len(manifest.windows),
        n_exclusions=len(manifest.exclusions),
        exclusion_reasons=tuple(item.reason for item in manifest.exclusions),
        max_observed_clock_skew_s=max_skew,
        all_stops_strictly_pre_prompt=True,
    )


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


def _validate_pre_result_558(
    pre_res: Any,
    expected_shape: tuple[int, int],
    n_ch: int,
    window_id: str,
) -> tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
    """Validate PR #558 preprocessing result contract without silent zero-fill."""
    for attr in ("status", "data", "bad_channel_mask"):
        if not hasattr(pre_res, attr):
            raise TypeError(f"upstream pr_558 result missing required attribute {attr!r} for {window_id}")
    if pre_res.status != "OK" or pre_res.data is None:
        return False, None, None
    data = np.asarray(pre_res.data, dtype=float)
    if data.shape != expected_shape:
        raise ValueError(
            f"upstream pr_558 data shape {data.shape} != expected {expected_shape} for {window_id}"
        )
    bad_mask = np.asarray(pre_res.bad_channel_mask, dtype=bool)
    if bad_mask.shape != (n_ch,):
        raise ValueError(
            f"upstream pr_558 bad_channel_mask shape {bad_mask.shape} != ({n_ch},) for {window_id}"
        )
    valid_mask = ~bad_mask
    if not np.any(valid_mask):
        return False, None, None
    return True, data, valid_mask


def _require_finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"upstream {label} must be finite numeric")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"upstream {label} returned non-finite value")
    return fval


def _extract_upstream_control_features(ctrl: Mapping[str, Any]) -> list[float]:
    """Extract and validate finite numeric features from an upstream PR #559 mapping."""
    if not isinstance(ctrl, Mapping):
        raise TypeError("upstream spectral_physiology_controls must return a mapping")
    aperiodic_sec = ctrl.get("aperiodic")
    oscillatory_sec = ctrl.get("oscillatory")
    connectivity_sec = ctrl.get("connectivity")
    if not isinstance(aperiodic_sec, Mapping):
        raise ValueError("upstream pr_559 result missing mapping 'aperiodic'")
    if not isinstance(oscillatory_sec, Mapping):
        raise ValueError("upstream pr_559 result missing mapping 'oscillatory'")
    if not isinstance(connectivity_sec, Mapping):
        raise ValueError("upstream pr_559 result missing mapping 'connectivity'")

    aperiodic = _require_finite_number(
        aperiodic_sec.get("mean_slope"), "pr_559 aperiodic.mean_slope"
    )
    osc = _require_finite_number(
        oscillatory_sec.get("mean_peak_power_above_aperiodic_log10"),
        "pr_559 oscillatory.mean_peak_power_above_aperiodic_log10",
    )
    if connectivity_sec.get("plv_zero_lag_resistant") is True:
        raise ValueError("upstream pr_559 improperly marked PLV as zero-lag resistant")
    if connectivity_sec.get("zero_lag_resistant") is True:
        raise ValueError(
            "upstream pr_559 aggregate zero_lag_resistant must not be True when PLV is included"
        )
    conn_status = connectivity_sec.get("status")
    if conn_status == "abstained":
        reason = connectivity_sec.get("abstention_reason")
        raise ValueError(f"upstream pr_559 connectivity abstained: {reason}")
    if conn_status != "available":
        raise ValueError(
            f"upstream pr_559 connectivity status must be 'available' or 'abstained', got {conn_status!r}"
        )

    imag_val = _require_finite_number(
        connectivity_sec.get("mean_abs_imag_coherence"),
        "pr_559 connectivity.mean_abs_imag_coherence",
    )
    plv_val = _require_finite_number(
        connectivity_sec.get("mean_plv"),
        "pr_559 connectivity.mean_plv",
    )
    return [aperiodic, osc, imag_val, plv_val]


def _validate_eval_report_560(
    eval_report: Any,
    *,
    has_perturbed: bool,
) -> tuple[Optional[float], float, Optional[float]]:
    """Validate PR #560 FrozenDecoderReport contract."""
    for attr in ("prediction_flip_rate", "clean_task_log_loss", "perturbed_task_log_loss"):
        if not hasattr(eval_report, attr):
            raise TypeError(f"upstream pr_560 eval report missing required attribute {attr!r}")
    clean_ll = _require_finite_number(
        eval_report.clean_task_log_loss, "pr_560 clean_task_log_loss"
    )
    flip_raw = _require_finite_number(
        eval_report.prediction_flip_rate, "pr_560 prediction_flip_rate"
    )
    pert_raw = _require_finite_number(
        eval_report.perturbed_task_log_loss, "pr_560 perturbed_task_log_loss"
    )
    if not has_perturbed:
        return None, clean_ll, None
    return flip_raw, clean_ll, pert_raw


def _run_with_upstream_modules(
    recording: np.ndarray,
    window_specs: Sequence[PrePromptWindowSpec],
    channel_ids: Sequence[str],
    sfreq: float,
    *,
    resolved: Mapping[str, Any],
    availability: Mapping[str, Mapping[str, Any]],
    verification_tier: str,
    held_out_participants: Sequence[str],
    l_freq: float,
    h_freq: float,
    guard_samples: int,
    max_clock_skew_s: float,
    explicit_bad_channels: Sequence[str],
    perturbed_recording: Optional[np.ndarray],
    perturbed_h_freq: Optional[float],
) -> IntegrationReport:
    """Execute pipeline strictly through resolved PR #558/#559/#560 interfaces."""
    pre_mod = resolved["pr_558_preprocessing_adapter"]
    spec_mod = resolved["pr_559_spectral_physiology_controls"]
    chal_mod = resolved["pr_560_synthetic_challenge"]

    held_set = set(held_out_participants)
    ch_tuple = tuple(channel_ids)
    n_ch, n_total = recording.shape

    valid_specs: list[PrePromptWindowSpec] = []
    valid_data_list: list[np.ndarray] = []
    valid_masks: list[np.ndarray] = []
    feats_list: list[list[float]] = []
    rejected_ids: list[str] = []

    try:
        for spec in window_specs:
            if spec.start_sample < 0 or spec.stop_sample > n_total or spec.start_sample >= spec.stop_sample:
                raise ValueError(f"invalid window bounds for {spec.window_id}")
            if spec.stop_sample > spec.prompt_sample - guard_samples:
                raise ValueError(f"pre-prompt boundary violated for {spec.window_id}")
            if abs(spec.reported_prompt_s - spec.actual_event_s) > max_clock_skew_s:
                raise ValueError(f"clock shift exceeds tolerance for {spec.window_id}")

            sliced = np.array(recording[:, spec.start_sample:spec.stop_sample], dtype=float, copy=True)
            pre_cfg = pre_mod.PreprocessingConfig(
                sfreq=sfreq,
                l_freq=l_freq,
                h_freq=h_freq,
                known_bad_channels=tuple(explicit_bad_channels),
            )
            pre_res = pre_mod.preprocess_diagnostic_array(sliced, ch_tuple, pre_cfg)
            ok_pre, pre_data, valid_mask = _validate_pre_result_558(
                pre_res, sliced.shape, n_ch, spec.window_id
            )
            if not ok_pre or pre_data is None or valid_mask is None:
                rejected_ids.append(spec.window_id)
                continue
            valid_names = tuple(ch_tuple[i] for i in range(n_ch) if valid_mask[i])
            spec_cfg = spec_mod.SpectralPhysioConfig()
            ctrl = spec_mod.estimate_spectral_physiology_controls(
                pre_data[valid_mask],
                sfreq,
                channel_names=valid_names,
                expected_physio_channels=("ECG", "RESP", "EMG"),
                config=spec_cfg,
            )
            feats_list.append(_extract_upstream_control_features(ctrl))
            valid_specs.append(spec)
            valid_data_list.append(pre_data)
            valid_masks.append(valid_mask)
    except Exception as exc:
        return _failed_report(
            len(window_specs),
            str(exc),
            upstream_availability=availability,
        )

    train_idx = [i for i, s in enumerate(valid_specs) if s.participant_id not in held_set]
    test_idx = [i for i, s in enumerate(valid_specs) if s.participant_id in held_set]
    train_p = tuple(sorted({valid_specs[i].participant_id for i in train_idx}))
    test_p = tuple(sorted({valid_specs[i].participant_id for i in test_idx}))
    if not train_idx or not test_idx or (set(train_p) & set(test_p)):
        return _failed_report(
            len(window_specs),
            "invalid or overlapping held-out participant split",
            upstream_availability=availability,
        )

    x_all = np.asarray(feats_list, dtype=float)
    y_all = np.asarray([int(s.label) for s in valid_specs], dtype=int)
    try:
        decoder = chal_mod.FrozenLinearDecoder(feature_fn=lambda X: X)
        if not callable(getattr(decoder, "fit_and_freeze", None)):
            raise TypeError(
                "upstream pr_560 FrozenLinearDecoder missing callable fit_and_freeze()"
            )
        decoder.fit_and_freeze(x_all[train_idx], y_all[train_idx])
    except Exception as exc:
        return _failed_report(len(window_specs), str(exc), upstream_availability=availability)

    x_pert_test: Optional[np.ndarray] = None
    sig_mse: Optional[float] = None
    if perturbed_recording is not None or perturbed_h_freq is not None:
        src = recording if perturbed_recording is None else perturbed_recording
        hf = h_freq if perturbed_h_freq is None else perturbed_h_freq
        pert_feats: list[list[float]] = []
        mse_list: list[float] = []
        try:
            for idx in test_idx:
                spec = valid_specs[idx]
                sliced_p = np.array(src[:, spec.start_sample:spec.stop_sample], dtype=float, copy=True)
                pre_cfg_p = pre_mod.PreprocessingConfig(
                    sfreq=sfreq,
                    l_freq=l_freq,
                    h_freq=hf,
                    known_bad_channels=tuple(explicit_bad_channels),
                )
                pre_res_p = pre_mod.preprocess_diagnostic_array(sliced_p, ch_tuple, pre_cfg_p)
                ok_pre_p, pre_data_p, valid_mask_pre_p = _validate_pre_result_558(
                    pre_res_p, sliced_p.shape, n_ch, spec.window_id
                )
                if not ok_pre_p or pre_data_p is None or valid_mask_pre_p is None:
                    raise ValueError(f"perturbed window rejected for {spec.window_id}")
                valid_mask_p = valid_masks[idx] & valid_mask_pre_p
                if not np.any(valid_mask_p):
                    raise ValueError(f"no common valid channels for perturbed window {spec.window_id}")
                mse_list.append(
                    float(np.mean((valid_data_list[idx][valid_mask_p] - pre_data_p[valid_mask_p]) ** 2))
                )
                valid_names_p = tuple(ch_tuple[i] for i in range(n_ch) if valid_mask_p[i])
                ctrl_p = spec_mod.estimate_spectral_physiology_controls(
                    pre_data_p[valid_mask_p],
                    sfreq,
                    channel_names=valid_names_p,
                    expected_physio_channels=("ECG", "RESP", "EMG"),
                    config=spec_mod.SpectralPhysioConfig(),
                )
                pert_feats.append(_extract_upstream_control_features(ctrl_p))
        except Exception as exc:
            return _failed_report(len(window_specs), str(exc), upstream_availability=availability)
        x_pert_test = np.asarray(pert_feats, dtype=float)
        sig_mse = float(np.mean(mse_list))

    try:
        eval_report = chal_mod.evaluate_frozen_decoder(
            decoder,
            x_all[test_idx],
            y_all[test_idx],
            X_perturbed=x_pert_test,
            fixture_name="signal_pipeline_integration",
        )
        flip_rate, clean_ll, pert_ll = _validate_eval_report_560(
            eval_report, has_perturbed=(x_pert_test is not None)
        )
    except Exception as exc:
        return _failed_report(len(window_specs), str(exc), upstream_availability=availability)

    prov_payload = json.dumps(
        {
            "schema_version": SCHEMA_VERSION,
            "verification_tier": verification_tier,
            "upstream_sources": {
                k: {
                    "source": availability[k]["source"],
                    "provenance_verified": availability[k]["provenance_verified"],
                    "observed_file_sha256": availability[k]["observed_file_sha256"],
                }
                for k in REQUIRED_UPSTREAM_KEYS
            },
            "train_participants": train_p,
            "test_participants": test_p,
            "n_valid": len(valid_specs),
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
        verification_tier=verification_tier,
        stub_fallback_used=False,
        missing_upstream_modules=(),
        upstream_availability=availability,
        failure_reason=None,
        pinned_dependencies=PINNED_UPSTREAM_DEPENDENCIES,
        n_windows_total=len(window_specs),
        n_windows_valid=len(valid_specs),
        rejected_window_ids=tuple(rejected_ids),
        zero_fill_applied=False,
        train_participants=train_p,
        test_participants=test_p,
        signal_error_mse=sig_mse,
        prediction_flip_rate=flip_rate,
        clean_log_loss=clean_ll,
        perturbed_log_loss=pert_ll,
        provenance_sha256=hashlib.sha256(prov_payload.encode("utf-8")).hexdigest(),
    )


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
    allow_stubs: bool = False,
    allow_unverified_upstream: bool = False,
    module_overrides: Mapping[str, Any] | None = None,
) -> IntegrationReport:
    """Run synthetic integration: pre-prompt slice -> filter -> mask -> controls -> frozen eval.

    Never silently substitutes local stubs or mislabels unverified modules:
      - When any required upstream module (#558/#559/#560) is missing and
        ``allow_stubs=False`` (default), returns ``ABSTAIN`` with
        ``verification_tier="ABSTAIN_MISSING_UPSTREAM"``.
      - When all required upstream modules are present and every one matches its
        pinned canonical LF-normalized SHA-256 via real import, runs with
        ``verification_tier="REAL_UPSTREAM_VERIFIED"``.
      - Otherwise (any injected override, missing source file, or SHA-256 mismatch):
        * when ``allow_unverified_upstream=False`` (default), returns ``ABSTAIN``
          with ``verification_tier="ABSTAIN_UNVERIFIED_PROVENANCE"``.
        * when ``allow_unverified_upstream=True``, runs explicitly labeled as
          ``SYNTHETIC_INJECTED_INTERFACE`` (if any override was passed) or
          ``IMPORTED_UNVERIFIED_UPSTREAM`` (if all imported from disk/sys.modules).
    """
    availability, resolved = _resolve_upstream_objects(module_overrides=module_overrides)
    missing_keys = tuple(
        k for k in REQUIRED_UPSTREAM_KEYS if not availability[k]["available"]
    )

    # Fail closed on duplicate window IDs
    ids = [w.window_id for w in window_specs]
    if len(set(ids)) != len(ids):
        return _failed_report(
            len(window_specs),
            "duplicate window_id detected",
            upstream_availability=availability,
            missing_upstream_modules=missing_keys,
        )

    if not missing_keys:
        unverified_keys = tuple(
            k for k in REQUIRED_UPSTREAM_KEYS if not availability[k]["provenance_verified"]
        )
        if not unverified_keys:
            tier = "REAL_UPSTREAM_VERIFIED"
        elif not allow_unverified_upstream:
            details = ", ".join(
                f"{k}({availability[k]['source']}:{availability[k]['verification_reason']})"
                for k in unverified_keys
            )
            return _abstain_report(
                len(window_specs),
                missing_upstream_modules=(),
                upstream_availability=availability,
                verification_tier="ABSTAIN_UNVERIFIED_PROVENANCE",
                failure_reason=f"ABSTAIN: unverified upstream provenance: {details}",
            )
        elif any(
            availability[k]["source"] == "synthetic_injected_interface"
            for k in REQUIRED_UPSTREAM_KEYS
        ):
            tier = "SYNTHETIC_INJECTED_INTERFACE"
        else:
            tier = "IMPORTED_UNVERIFIED_UPSTREAM"

        return _run_with_upstream_modules(
            recording,
            window_specs,
            channel_ids,
            sfreq,
            resolved=resolved,
            availability=availability,
            verification_tier=tier,
            held_out_participants=held_out_participants,
            l_freq=l_freq,
            h_freq=h_freq,
            guard_samples=guard_samples,
            max_clock_skew_s=max_clock_skew_s,
            explicit_bad_channels=explicit_bad_channels,
            perturbed_recording=perturbed_recording,
            perturbed_h_freq=perturbed_h_freq,
        )

    if not allow_stubs:
        return _abstain_report(
            len(window_specs),
            missing_upstream_modules=missing_keys,
            upstream_availability=availability,
        )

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
        return _failed_report(
            len(window_specs),
            str(exc),
            upstream_availability=availability,
            missing_upstream_modules=missing_keys,
            stub_fallback_used=True,
        )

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
        return _failed_report(
            len(window_specs),
            "invalid or overlapping held-out participant split",
            upstream_availability=availability,
            missing_upstream_modules=missing_keys,
            stub_fallback_used=True,
        )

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
            "verification_tier": "STUB_ONLY_NOT_CONTRACT_VERIFIED",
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
        verification_tier="STUB_ONLY_NOT_CONTRACT_VERIFIED",
        stub_fallback_used=True,
        missing_upstream_modules=missing_keys,
        upstream_availability=availability,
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


def _abstain_report(
    n_total: int,
    *,
    missing_upstream_modules: tuple[str, ...],
    upstream_availability: Mapping[str, Mapping[str, Any]],
    verification_tier: str = "ABSTAIN_MISSING_UPSTREAM",
    failure_reason: Optional[str] = None,
) -> IntegrationReport:
    reason = failure_reason or (
        "ABSTAIN: missing required upstream modules: "
        + ", ".join(missing_upstream_modules)
    )
    return IntegrationReport(
        schema_version=SCHEMA_VERSION,
        standing=STANDING,
        scientific_pass=SCIENTIFIC_PASS,
        asankhata_firewall_intact=ASANKHATA_FIREWALL_INTACT,
        diagnostic_float_only=DIAGNOSTIC_FLOAT_ONLY,
        synthetic_only=SYNTHETIC_ONLY,
        status="ABSTAIN",
        verification_tier=verification_tier,
        stub_fallback_used=False,
        missing_upstream_modules=missing_upstream_modules,
        upstream_availability=upstream_availability,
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


def _failed_report(
    n_total: int,
    reason: str,
    *,
    upstream_availability: Mapping[str, Mapping[str, Any]] | None = None,
    missing_upstream_modules: tuple[str, ...] = (),
    stub_fallback_used: bool = False,
) -> IntegrationReport:
    return IntegrationReport(
        schema_version=SCHEMA_VERSION,
        standing=STANDING,
        scientific_pass=SCIENTIFIC_PASS,
        asankhata_firewall_intact=ASANKHATA_FIREWALL_INTACT,
        diagnostic_float_only=DIAGNOSTIC_FLOAT_ONLY,
        synthetic_only=SYNTHETIC_ONLY,
        status="FAILED",
        verification_tier="FAILED",
        stub_fallback_used=stub_fallback_used,
        missing_upstream_modules=missing_upstream_modules,
        upstream_availability=upstream_availability or {},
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

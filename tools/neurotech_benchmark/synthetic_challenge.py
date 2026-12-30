"""Independent synthetic challenge fixtures and frozen-decoder evaluation harness.

Provides 7 deterministic, synthetic-only planted-fault fixtures for stress-testing
neurotechnology topology-increment benchmarks without real data, live APIs, or
external ML dependencies (NumPy + stdlib only).

Guardrails:
- DIAGNOSTIC_FLOAT_ONLY = True
- scientific_pass = False
- asankhata_firewall_intact = True
- synthetic_only = True
- No clinical claims, no ontology promotion, no proof claims.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol, Sequence

import numpy as np

SCHEMA_VERSION = "NTS.SyntheticChallenge.v1"
DIAGNOSTIC_FLOAT_ONLY = True
SCIENTIFIC_PASS = False
ASANKHATA_FIREWALL_INTACT = True
SYNTHETIC_ONLY = True

CHALLENGE_FIXTURES: tuple[str, ...] = (
    "spectral_slope_only",
    "emg_respiration_confound",
    "subject_identity_block_order_leakage",
    "joint_channel_mask_permutation",
    "autocorrelated_common_source_mixing",
    "over_denoising_signal_destruction",
    "true_planted_incremental_signal",
)

BANDS_HZ: tuple[tuple[float, float], ...] = (
    (1.0, 4.0),
    (4.0, 8.0),
    (8.0, 13.0),
    (13.0, 30.0),
)


class FrozenDecoderProtocol(Protocol):
    """Minimal protocol for a frozen binary probabilistic decoder."""

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return class-1 probabilities of shape (n_epochs,) or (n_epochs, 2)."""
        ...


@dataclass(frozen=True)
class UncertaintyBound:
    """Predeclared finite-sample uncertainty bound for a scalar metric."""

    point_estimate: float
    se: float
    ci_low: float
    ci_high: float
    confidence_level: float = 0.95
    n_bootstrap: int = 500
    method: str = "percentile_bootstrap_with_se"
    finite_sample_note: str = (
        "Finite-sample lift is evaluated via bootstrap/SE uncertainty bounds; "
        "exact 0.000 lift is never demanded in finite samples."
    )

    @property
    def zero_inside_ci(self) -> bool:
        return bool(self.ci_low <= 0.0 <= self.ci_high)

    @property
    def significant_positive(self) -> bool:
        return bool(self.ci_low > 0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "point_estimate": float(self.point_estimate),
            "se": float(self.se),
            "ci_low": float(self.ci_low),
            "ci_high": float(self.ci_high),
            "confidence_level": float(self.confidence_level),
            "n_bootstrap": int(self.n_bootstrap),
            "method": self.method,
            "zero_inside_ci": self.zero_inside_ci,
            "significant_positive": self.significant_positive,
            "finite_sample_note": self.finite_sample_note,
        }


@dataclass(frozen=True)
class ChallengeFixture:
    """Self-contained synthetic challenge fixture compatible with benchmark harnesses."""

    name: str
    epochs: np.ndarray
    sfreq: float
    body: np.ndarray
    labels: np.ndarray
    participants: np.ndarray
    channel_ids: tuple[str, ...]
    channel_mask: np.ndarray
    block_order: np.ndarray
    expected_topology_increment: bool
    planted_fault: str
    seed: int
    perturbed_epochs: np.ndarray | None = None
    perturbed_channel_mask: np.ndarray | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    diagnostic_float_only: bool = DIAGNOSTIC_FLOAT_ONLY
    scientific_pass: bool = SCIENTIFIC_PASS
    asankhata_firewall_intact: bool = ASANKHATA_FIREWALL_INTACT
    synthetic_only: bool = SYNTHETIC_ONLY
    schema_version: str = SCHEMA_VERSION

    def to_benchmark_dict(self) -> dict[str, Any]:
        """Return a dict matching ``topology_increment.run`` / ``matched`` inputs."""
        return {
            "epochs": self.epochs,
            "sfreq": float(self.sfreq),
            "body": self.body,
            "labels": self.labels,
            "participants": self.participants,
            "channel_ids": self.channel_ids,
            "channel_mask": self.channel_mask,
            "block_order": self.block_order,
            "diagnostic_float_only": self.diagnostic_float_only,
            "scientific_pass": self.scientific_pass,
            "asankhata_firewall_intact": self.asankhata_firewall_intact,
            "synthetic_only": self.synthetic_only,
        }


@dataclass(frozen=True)
class FrozenDecoderReport:
    """Separated diagnostic report from the frozen-decoder evaluation harness."""

    fixture_name: str
    signal_error_mse: float
    signal_error_l2: float
    prediction_flip_rate: float
    clean_task_log_loss: float
    perturbed_task_log_loss: float
    baseline_task_log_loss: float | None
    augmented_task_log_loss: float | None
    incremental_lift: UncertaintyBound | None
    n_epochs: int
    diagnostic_float_only: bool = DIAGNOSTIC_FLOAT_ONLY
    scientific_pass: bool = SCIENTIFIC_PASS
    asankhata_firewall_intact: bool = ASANKHATA_FIREWALL_INTACT
    synthetic_only: bool = SYNTHETIC_ONLY
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "fixture_name": self.fixture_name,
            "n_epochs": int(self.n_epochs),
            "signal_error": {
                "mse": float(self.signal_error_mse),
                "l2": float(self.signal_error_l2),
            },
            "prediction_flip_rate": float(self.prediction_flip_rate),
            "task_log_loss": {
                "clean": float(self.clean_task_log_loss),
                "perturbed": float(self.perturbed_task_log_loss),
                "baseline": (
                    None
                    if self.baseline_task_log_loss is None
                    else float(self.baseline_task_log_loss)
                ),
                "augmented": (
                    None
                    if self.augmented_task_log_loss is None
                    else float(self.augmented_task_log_loss)
                ),
            },
            "incremental_lift": (
                None if self.incremental_lift is None else self.incremental_lift.to_dict()
            ),
            "diagnostic_float_only": self.diagnostic_float_only,
            "scientific_pass": self.scientific_pass,
            "asankhata_firewall_intact": self.asankhata_firewall_intact,
            "synthetic_only": self.synthetic_only,
        }


class FrozenLinearDecoder:
    """Pure-NumPy L2-regularized logistic regression decoder that freezes after fit."""

    def __init__(
        self,
        feature_fn: Callable[[np.ndarray], np.ndarray],
        *,
        l2_reg: float = 1.0,
        lr: float = 0.25,
        steps: int = 300,
    ) -> None:
        self._feature_fn = feature_fn
        self._l2_reg = float(l2_reg)
        self._lr = float(lr)
        self._steps = int(steps)
        self._mean: np.ndarray | None = None
        self._std: np.ndarray | None = None
        self._weights: np.ndarray | None = None
        self._bias: float = 0.0
        self._frozen: bool = False

    @property
    def is_frozen(self) -> bool:
        return self._frozen

    def fit_and_freeze(self, X: np.ndarray, y: np.ndarray) -> "FrozenLinearDecoder":
        if self._frozen:
            raise RuntimeError("FrozenLinearDecoder is already frozen and cannot be refit")
        feats = np.asarray(self._feature_fn(X), dtype=np.float64)
        labels = np.asarray(y, dtype=np.float64).reshape(-1)
        if feats.ndim != 2 or len(feats) != len(labels):
            raise ValueError("feature_fn must return a 2D array aligned with y")
        mean = feats.mean(axis=0)
        std = feats.std(axis=0)
        std = np.where(std > 1e-8, std, 1.0)
        Z = (feats - mean) / std

        w = np.zeros(Z.shape[1], dtype=np.float64)
        b = 0.0
        n = float(len(labels))
        for _ in range(self._steps):
            logits = np.clip(Z @ w + b, -30.0, 30.0)
            probs = 1.0 / (1.0 + np.exp(-logits))
            diff = probs - labels
            grad_w = (Z.T @ diff) / n + (self._l2_reg / n) * w
            grad_b = float(diff.mean())
            w -= self._lr * grad_w
            b -= self._lr * grad_b

        self._mean = mean
        self._std = std
        self._weights = w
        self._bias = b
        self._frozen = True
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if not self._frozen or self._weights is None or self._mean is None or self._std is None:
            raise RuntimeError("fit_and_freeze must be called before predict_proba")
        feats = np.asarray(self._feature_fn(X), dtype=np.float64)
        Z = (feats - self._mean) / self._std
        logits = np.clip(Z @ self._weights + self._bias, -30.0, 30.0)
        return 1.0 / (1.0 + np.exp(-logits))


def extract_spectral_features(X: np.ndarray, sfreq: float = 128.0) -> np.ndarray:
    """Pure-NumPy log band-power features per channel (matches benchmark bands)."""
    X = np.asarray(X, dtype=np.float64)
    freqs = np.fft.rfftfreq(X.shape[-1], 1.0 / sfreq)
    power = np.abs(np.fft.rfft(X - X.mean(axis=-1, keepdims=True), axis=-1)) ** 2 / (
        X.shape[-1] ** 2
    )
    masks = [(freqs >= lo) & (freqs < hi) for lo, hi in BANDS_HZ]
    if not all(mask.any() for mask in masks):
        raise ValueError("sampling rate and epoch length must resolve all spectral bands")
    bands = [
        np.log(np.maximum(power[..., mask].sum(axis=-1), np.finfo(float).tiny))
        for mask in masks
    ]
    return np.concatenate(bands, axis=-1)


def extract_topology_proxy_features(X: np.ndarray) -> np.ndarray:
    """Channel-order-invariant nonlinear/topological cycle & triangle-closure proxies.

    Computes summaries of the sorted correlation spectrum, cyclic triangle closure
    (trace of C^3 normalized), and higher-order nonlinear phase-coupling (mean
    squared cross-channel product excess) without depending on channel ordering.
    """
    X = np.asarray(X, dtype=np.float64)
    rows = []
    for epoch in X:
        centered = epoch - epoch.mean(axis=-1, keepdims=True)
        stds = np.maximum(centered.std(axis=-1, keepdims=True), 1e-12)
        z = centered / stds
        corr = (z @ z.T) / z.shape[-1]
        np.fill_diagonal(corr, 0.0)
        eigvals = np.linalg.eigvalsh(corr)
        # Triangle closure and 4-cycle closure are invariant to channel permutations.
        c2 = corr @ corr
        c3 = c2 @ corr
        tri_closure = float(np.trace(c3)) / max(1, corr.shape[0] ** 2)
        quad_closure = float(np.trace(c2 @ c2)) / max(1, corr.shape[0] ** 2)
        # Nonlinear third-order cross-channel coupling (order-invariant sum of |E[z_i z_j z_k]|).
        z_sq = z ** 2 - 1.0
        bicorr = (z_sq @ z.T) / z.shape[-1]
        np.fill_diagonal(bicorr, 0.0)
        nonlinear_coupling = float(np.mean(np.abs(bicorr)))
        nonlinear_max = float(np.max(np.abs(bicorr)))
        rows.append(
            [
                float(eigvals[-1]),
                float(eigvals[0]),
                float(eigvals.std()),
                tri_closure,
                quad_closure,
                nonlinear_coupling,
                nonlinear_max,
            ]
        )
    return np.asarray(rows, dtype=np.float64)


def _shape_power_law(
    rng: np.random.Generator, n_channels: int, n_times: int, sfreq: float, beta: float
) -> np.ndarray:
    """Generate independent channels with 1/f^beta power spectrum."""
    white = rng.normal(size=(n_channels, n_times))
    spec = np.fft.rfft(white, axis=-1)
    freqs = np.fft.rfftfreq(n_times, 1.0 / sfreq)
    scale = np.ones_like(freqs)
    nonzero = freqs > 0
    scale[nonzero] = freqs[nonzero] ** (-0.5 * beta)
    scale[0] = 0.0
    shaped = np.fft.irfft(spec * scale[None, :], n=n_times, axis=-1)
    stds = np.maximum(shaped.std(axis=-1, keepdims=True), 1e-12)
    return shaped / stds


def _ar1_process(
    rng: np.random.Generator, shape: tuple[int, ...], phi: float
) -> np.ndarray:
    """Generate stationary AR(1) Gaussian process along the last axis."""
    n_times = shape[-1]
    innov_scale = np.sqrt(max(1.0 - phi * phi, 1e-6))
    eps = rng.normal(scale=innov_scale, size=shape)
    out = np.empty(shape, dtype=np.float64)
    out[..., 0] = rng.normal(size=shape[:-1])
    for t in range(1, n_times):
        out[..., t] = phi * out[..., t - 1] + eps[..., t]
    return out


def _ring_sources(noise: np.ndarray, order: np.ndarray, two_rings: bool) -> np.ndarray:
    """Closed ring(s) with matched pairwise correlation count and channel power."""
    n_ch = noise.shape[0]
    if two_rings and n_ch >= 6 and n_ch % 2 == 0:
        half = n_ch // 2
        following = list(range(1, half)) + [0] + list(range(half + 1, n_ch)) + [half]
    else:
        following = list(range(1, n_ch)) + [0]
    signals = (noise + noise[following]) / np.sqrt(2.0)
    return signals[order]


def generate_challenge_fixture(
    name: str,
    *,
    participants: int = 12,
    epochs_per_participant: int = 20,
    n_channels: int = 8,
    sfreq: float = 128.0,
    seconds: float = 4.0,
    seed: int = 0,
) -> ChallengeFixture:
    """Generate one of the 7 independent planted-fault synthetic challenge fixtures."""
    if name not in CHALLENGE_FIXTURES:
        raise ValueError(f"Unknown fixture {name!r}; expected one of {CHALLENGE_FIXTURES}")
    if participants < 6:
        raise ValueError("participants must be >= 6")
    if epochs_per_participant < 4 or epochs_per_participant % 2 != 0:
        raise ValueError("epochs_per_participant must be an even integer >= 4")
    if n_channels < 4:
        raise ValueError("n_channels must be >= 4")
    if sfreq < 64.0 or seconds < 1.0:
        raise ValueError("sfreq >= 64.0 and seconds >= 1.0 required to resolve all bands")

    rng = np.random.default_rng(seed)
    n_times = int(round(sfreq * seconds))
    t = np.arange(n_times, dtype=np.float64) / sfreq
    channel_ids = tuple(f"ch{idx:02d}" for idx in range(n_channels))

    X_list: list[np.ndarray] = []
    body_list: list[tuple[float, float]] = []
    labels_list: list[int] = []
    people_list: list[str] = []
    mask_list: list[np.ndarray] = []
    block_list: list[int] = []
    perturbed_list: list[np.ndarray] = []
    perturbed_mask_list: list[np.ndarray] = []

    meta: dict[str, Any] = {
        "n_participants": participants,
        "epochs_per_participant": epochs_per_participant,
        "n_channels": n_channels,
        "n_times": n_times,
    }

    if name == "spectral_slope_only":
        for p in range(participants):
            states = rng.permutation(np.arange(epochs_per_participant) % 2)
            for idx, label in enumerate(states):
                beta = 2.2 if label == 1 else 0.8
                sig = _shape_power_law(rng, n_channels, n_times, sfreq, beta)
                X_list.append(sig)
                body_list.append((float(rng.normal(14.0, 1.0)), float(rng.normal(0.2, 0.05))))
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                mask_list.append(np.ones(n_channels, dtype=bool))
                block_list.append(idx // max(1, epochs_per_participant // 2))
        expected_inc = False
        meta["class_0_beta"] = 0.8
        meta["class_1_beta"] = 2.2

    elif name == "emg_respiration_confound":
        freqs = np.fft.rfftfreq(n_times, 1.0 / sfreq)
        emg_band = (freqs >= 30.0) & (freqs <= 55.0)
        for p in range(participants):
            states = rng.permutation(np.arange(epochs_per_participant) % 2)
            for idx, label in enumerate(states):
                base = rng.normal(0.0, 1.0, size=(n_channels, n_times))
                resp_amp = 1.6 if label == 1 else 0.2
                emg_amp = 1.8 if label == 1 else 0.15
                resp_wave = resp_amp * np.sin(2.0 * np.pi * 0.25 * t + rng.uniform(0, 2 * np.pi))
                emg_white = rng.normal(size=(1, n_times))
                emg_spec = np.fft.rfft(emg_white, axis=-1) * emg_band[None, :]
                emg_wave = np.fft.irfft(emg_spec, n=n_times, axis=-1)
                emg_wave = emg_amp * emg_wave / max(float(emg_wave.std()), 1e-12)
                sig = base + resp_wave[None, :] + emg_wave
                X_list.append(sig)
                body_list.append(
                    (
                        float(resp_amp + rng.normal(0.0, 0.1)),
                        float(emg_amp + rng.normal(0.0, 0.1)),
                    )
                )
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                mask_list.append(np.ones(n_channels, dtype=bool))
                block_list.append(idx // max(1, epochs_per_participant // 2))
        expected_inc = False
        meta["confound_channels"] = ["respiration_0.25hz", "emg_30_55hz"]

    elif name == "subject_identity_block_order_leakage":
        # Subject identity and block order strongly predict label in pooled splits,
        # while every participant has both labels (80/20 vs 20/80) so LOPO stays valid
        # and collapses to chance on unseen participants.
        for p in range(participants):
            subject_bias = 1.2 if (p % 2 == 1) else -1.2
            n_pos = int(round(epochs_per_participant * (0.8 if p % 2 == 1 else 0.2)))
            n_pos = max(1, min(epochs_per_participant - 1, n_pos))
            # Block order: 0s in early block, 1s in late block (correlated with block_order).
            states = np.array([0] * (epochs_per_participant - n_pos) + [1] * n_pos, dtype=np.int64)
            for idx, label in enumerate(states):
                block = 0 if idx < (epochs_per_participant // 2) else 1
                # Subject-specific amplitude + block drift, zero class-specific topology.
                sig = rng.normal(loc=0.0, scale=1.0 + 0.35 * (p % 2), size=(n_channels, n_times))
                sig = sig + subject_bias * 0.25 + 0.15 * block
                X_list.append(sig)
                body_list.append((float(subject_bias + rng.normal(0, 0.1)), float(block)))
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                mask_list.append(np.ones(n_channels, dtype=bool))
                block_list.append(int(block))
        expected_inc = False
        meta["leakage_mechanism"] = "subject_class_imbalance_and_block_order"

    elif name == "joint_channel_mask_permutation":
        for p in range(participants):
            states = rng.permutation(np.arange(epochs_per_participant) % 2)
            for idx, label in enumerate(states):
                sig = rng.normal(0.0, 1.0, size=(n_channels, n_times))
                # Plant a spatial pattern on fixed channels 0 and 1, with channel 7 masked.
                if label == 1:
                    shared = rng.normal(0.0, 1.0, size=(n_times,))
                    sig[0] = (sig[0] + shared) / np.sqrt(2.0)
                    sig[1] = (sig[1] + shared) / np.sqrt(2.0)
                mask = np.ones(n_channels, dtype=bool)
                mask[n_channels - 1] = False
                perm = rng.permutation(n_channels)
                X_list.append(sig)
                perturbed_list.append(sig[perm])
                mask_list.append(mask)
                perturbed_mask_list.append(mask[perm])
                body_list.append((float(rng.normal(14.0, 1.0)), float(rng.normal(65.0, 4.0))))
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                block_list.append(idx // max(1, epochs_per_participant // 2))
        expected_inc = False
        meta["permutation_preserves_marginals"] = True

    elif name == "autocorrelated_common_source_mixing":
        phi = 0.92
        mixing = rng.normal(0.0, 1.0, size=(n_channels, 2))
        mixing /= np.maximum(np.linalg.norm(mixing, axis=1, keepdims=True), 1e-12)
        for p in range(participants):
            states = rng.permutation(np.arange(epochs_per_participant) % 2)
            for idx, label in enumerate(states):
                common = _ar1_process(rng, (2, n_times), phi=phi)
                indep = _ar1_process(rng, (n_channels, n_times), phi=phi)
                sig = 0.85 * (mixing @ common) + 0.52 * indep
                X_list.append(sig)
                body_list.append((float(rng.normal(14.0, 1.0)), float(rng.normal(65.0, 4.0))))
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                mask_list.append(np.ones(n_channels, dtype=bool))
                block_list.append(idx // max(1, epochs_per_participant // 2))
        expected_inc = False
        meta["ar1_phi"] = phi
        meta["n_common_sources"] = 2

    elif name == "over_denoising_signal_destruction":
        # Low-amplitude discriminating 18 Hz signal embedded in dominant 2 Hz + noise.
        # Aggressive low-pass denoising (< 6 Hz) achieves small reconstruction error on
        # the dominant 2 Hz background while destroying the 18 Hz discriminating signal.
        freqs = np.fft.rfftfreq(n_times, 1.0 / sfreq)
        keep_low = freqs <= 6.0
        for p in range(participants):
            states = rng.permutation(np.arange(epochs_per_participant) % 2)
            for idx, label in enumerate(states):
                bg_phase = rng.uniform(0, 2 * np.pi, size=(n_channels, 1))
                background = 2.0 * np.sin(2.0 * np.pi * 2.0 * t[None, :] + bg_phase)
                noise = rng.normal(0.0, 0.35, size=(n_channels, n_times))
                disc_amp = 0.45 if label == 1 else 0.05
                disc_signal = disc_amp * np.sin(2.0 * np.pi * 18.0 * t[None, :])
                clean = background + noise + disc_signal
                spec = np.fft.rfft(clean, axis=-1)
                over_denoised = np.fft.irfft(spec * keep_low[None, :], n=n_times, axis=-1)
                X_list.append(clean)
                perturbed_list.append(over_denoised)
                body_list.append((float(rng.normal(14.0, 1.0)), float(rng.normal(65.0, 4.0))))
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                mask_list.append(np.ones(n_channels, dtype=bool))
                perturbed_mask_list.append(np.ones(n_channels, dtype=bool))
                block_list.append(idx // max(1, epochs_per_participant // 2))
        expected_inc = False
        meta["discriminating_freq_hz"] = 18.0
        meta["over_denoising_cutoff_hz"] = 6.0

    elif name == "true_planted_incremental_signal":
        # Positive control: each participant has a unique channel permutation so fixed
        # channel-pair correlations do not transfer. Class 1 has genuine nonlinear
        # cross-channel quadratic/phase coupling + two-ring topology, while marginal
        # channel variance and power spectrum are normalized/matched across classes.
        for p in range(participants):
            order = rng.permutation(n_channels)
            states = rng.permutation(np.arange(epochs_per_participant) % 2)
            for idx, label in enumerate(states):
                base = rng.normal(0.0, 1.0, size=(n_channels, n_times))
                ring = _ring_sources(base, order, two_rings=bool(label == 1))
                if label == 1:
                    # Add order-invariant nonlinear cross-channel coupling around the ring.
                    coupled = ring.copy()
                    for ch in range(n_channels):
                        nxt = (ch + 1) % n_channels
                        coupled[ch] = ring[ch] + 0.55 * (ring[nxt] ** 2 - 1.0)
                    ring = coupled
                # Normalize each channel to zero mean, unit variance so marginal stats match.
                ring = ring - ring.mean(axis=-1, keepdims=True)
                ring = ring / np.maximum(ring.std(axis=-1, keepdims=True), 1e-12)
                X_list.append(ring)
                body_list.append((float(rng.normal(14.0, 1.0)), float(rng.normal(65.0, 4.0))))
                labels_list.append(int(label))
                people_list.append(f"p{p:02d}")
                mask_list.append(np.ones(n_channels, dtype=bool))
                block_list.append(idx // max(1, epochs_per_participant // 2))
        expected_inc = True
        meta["positive_control"] = True
        meta["coupling_type"] = "ring_topology_plus_quadratic_phase_coupling"

    else:  # pragma: no cover
        raise ValueError(f"Unhandled fixture {name!r}")

    return ChallengeFixture(
        name=name,
        epochs=np.asarray(X_list, dtype=np.float64),
        sfreq=float(sfreq),
        body=np.asarray(body_list, dtype=np.float64),
        labels=np.asarray(labels_list, dtype=np.int64),
        participants=np.asarray(people_list),
        channel_ids=channel_ids,
        channel_mask=np.asarray(mask_list, dtype=bool),
        block_order=np.asarray(block_list, dtype=np.int64),
        expected_topology_increment=expected_inc,
        planted_fault=name,
        seed=int(seed),
        perturbed_epochs=(
            np.asarray(perturbed_list, dtype=np.float64) if perturbed_list else None
        ),
        perturbed_channel_mask=(
            np.asarray(perturbed_mask_list, dtype=bool) if perturbed_mask_list else None
        ),
        metadata=meta,
    )


def generate_all_challenge_fixtures(
    *,
    participants: int = 12,
    epochs_per_participant: int = 20,
    n_channels: int = 8,
    sfreq: float = 128.0,
    seconds: float = 4.0,
    seed: int = 0,
) -> dict[str, ChallengeFixture]:
    """Generate all 7 independent planted-fault challenge fixtures."""
    return {
        name: generate_challenge_fixture(
            name,
            participants=participants,
            epochs_per_participant=epochs_per_participant,
            n_channels=n_channels,
            sfreq=sfreq,
            seconds=seconds,
            seed=seed,
        )
        for name in CHALLENGE_FIXTURES
    }


def _extract_pos_proba(decoder: FrozenDecoderProtocol, X: np.ndarray) -> np.ndarray:
    probs = np.asarray(decoder.predict_proba(X), dtype=np.float64)
    if probs.ndim == 2 and probs.shape[1] == 2:
        probs = probs[:, 1]
    elif probs.ndim != 1:
        raise ValueError("predict_proba must return shape (n,) or (n, 2)")
    if len(probs) != len(X) or not np.isfinite(probs).all():
        raise ValueError("predict_proba must return finite probabilities aligned with X")
    return np.clip(probs, 1e-12, 1.0 - 1e-12)


def _per_epoch_log_loss(probs: np.ndarray, labels: np.ndarray) -> np.ndarray:
    y = np.asarray(labels, dtype=np.float64)
    return -(y * np.log(probs) + (1.0 - y) * np.log(1.0 - probs))


def bootstrap_uncertainty_bound(
    deltas: np.ndarray,
    *,
    confidence_level: float = 0.95,
    n_bootstrap: int = 500,
    seed: int = 0,
) -> UncertaintyBound:
    """Compute predeclared finite-sample bootstrap + SE uncertainty bounds."""
    vals = np.asarray(deltas, dtype=np.float64).reshape(-1)
    if len(vals) < 2 or not np.isfinite(vals).all():
        raise ValueError("at least 2 finite delta observations are required")
    if not (0.5 <= confidence_level < 1.0):
        raise ValueError("confidence_level must be in [0.5, 1.0)")
    if n_bootstrap < 50:
        raise ValueError("n_bootstrap must be >= 50")

    point = float(vals.mean())
    se = float(vals.std(ddof=1) / np.sqrt(len(vals)))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(vals), size=(n_bootstrap, len(vals)))
    boot_means = vals[idx].mean(axis=1)
    alpha = 1.0 - confidence_level
    ci_low = float(np.quantile(boot_means, alpha / 2.0))
    ci_high = float(np.quantile(boot_means, 1.0 - alpha / 2.0))
    return UncertaintyBound(
        point_estimate=point,
        se=se,
        ci_low=ci_low,
        ci_high=ci_high,
        confidence_level=float(confidence_level),
        n_bootstrap=int(n_bootstrap),
    )


def evaluate_frozen_decoder(
    decoder: FrozenDecoderProtocol,
    X_clean: np.ndarray,
    y: np.ndarray,
    *,
    X_perturbed: np.ndarray | None = None,
    baseline_decoder: FrozenDecoderProtocol | None = None,
    fixture_name: str = "custom",
    confidence_level: float = 0.95,
    n_bootstrap: int = 500,
    seed: int = 0,
) -> FrozenDecoderReport:
    """Evaluate a frozen decoder, separating signal error, flip rate, and task log-loss.

    If ``baseline_decoder`` is supplied, also computes ``incremental_lift``
    (``baseline_log_loss - augmented_log_loss``) with predeclared finite-sample
    bootstrap/SE uncertainty bounds.
    """
    X_clean = np.asarray(X_clean, dtype=np.float64)
    y = np.asarray(y, dtype=np.int64)
    if len(X_clean) != len(y) or len(y) < 2:
        raise ValueError("X_clean and y must be aligned with at least 2 epochs")

    X_eval = X_clean if X_perturbed is None else np.asarray(X_perturbed, dtype=np.float64)
    if X_eval.shape != X_clean.shape:
        raise ValueError("X_perturbed must have the same shape as X_clean")

    diff = X_eval - X_clean
    signal_mse = float(np.mean(diff ** 2))
    per_epoch_l2 = np.linalg.norm(diff.reshape(len(diff), -1), axis=1)
    signal_l2 = float(np.mean(per_epoch_l2))

    clean_probs = _extract_pos_proba(decoder, X_clean)
    pert_probs = _extract_pos_proba(decoder, X_eval)

    clean_preds = (clean_probs >= 0.5).astype(np.int64)
    pert_preds = (pert_probs >= 0.5).astype(np.int64)
    flip_rate = float(np.mean(clean_preds != pert_preds))

    clean_losses = _per_epoch_log_loss(clean_probs, y)
    pert_losses = _per_epoch_log_loss(pert_probs, y)

    baseline_loss_mean: float | None = None
    augmented_loss_mean: float | None = None
    lift_bound: UncertaintyBound | None = None

    if baseline_decoder is not None:
        base_probs = _extract_pos_proba(baseline_decoder, X_clean)
        base_losses = _per_epoch_log_loss(base_probs, y)
        baseline_loss_mean = float(base_losses.mean())
        augmented_loss_mean = float(clean_losses.mean())
        # Positive lift means augmented frozen decoder reduces log loss vs baseline.
        lift_deltas = base_losses - clean_losses
        lift_bound = bootstrap_uncertainty_bound(
            lift_deltas,
            confidence_level=confidence_level,
            n_bootstrap=n_bootstrap,
            seed=seed,
        )

    return FrozenDecoderReport(
        fixture_name=fixture_name,
        signal_error_mse=signal_mse,
        signal_error_l2=signal_l2,
        prediction_flip_rate=flip_rate,
        clean_task_log_loss=float(clean_losses.mean()),
        perturbed_task_log_loss=float(pert_losses.mean()),
        baseline_task_log_loss=baseline_loss_mean,
        augmented_task_log_loss=augmented_loss_mean,
        incremental_lift=lift_bound,
        n_epochs=len(y),
    )


def list_fixture_specs() -> list[dict[str, Any]]:
    """Return a JSON-serializable summary of all 7 synthetic challenge fixtures."""
    specs = [
        {
            "name": "spectral_slope_only",
            "expected_topology_increment": False,
            "summary": "1/f^beta spectral slope differs by class; zero true topology increment.",
        },
        {
            "name": "emg_respiration_confound",
            "expected_topology_increment": False,
            "summary": "EMG burst (30-55 Hz) and respiration drift (0.25 Hz) drive label; zero true topology increment.",
        },
        {
            "name": "subject_identity_block_order_leakage",
            "expected_topology_increment": False,
            "summary": "Subject ID and block order predict label in pooled splits; group-disjoint split eliminates lift.",
        },
        {
            "name": "joint_channel_mask_permutation",
            "expected_topology_increment": False,
            "summary": "Jointly permuting channels and masks breaks spatial topology while preserving marginal stats.",
        },
        {
            "name": "autocorrelated_common_source_mixing",
            "expected_topology_increment": False,
            "summary": "Linear common-source mixing + AR(1) autocorrelation creates spurious zero-lag connectivity.",
        },
        {
            "name": "over_denoising_signal_destruction",
            "expected_topology_increment": False,
            "summary": "Aggressive low-pass denoising destroys low-amplitude discriminating signal.",
        },
        {
            "name": "true_planted_incremental_signal",
            "expected_topology_increment": True,
            "summary": "Positive control: genuine cross-channel nonlinear/topological coupling beyond spectral/covariance baselines.",
        },
    ]
    return specs

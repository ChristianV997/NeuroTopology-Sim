"""Offline ZUNA-style token mask accounting; no model or signal inference.

Masks are channel x sample on an already aligned 256 Hz grid. This is an
independent planning contract, not a replacement for upstream preprocessing.
"""
from dataclasses import dataclass
from hashlib import sha256

import numpy as np

TOKEN_SAMPLES = 32
SFREQ_HZ = 256
MAX_CELLS = 10_000_000


@dataclass(frozen=True)
class MaskPlan:
    token_mask: np.ndarray
    expanded_mask: np.ndarray
    reference_requested: np.ndarray
    reference_collateral: np.ndarray
    unmeasured_targets: np.ndarray
    sha256: str
    scientific_pass: bool = False


def plan_zuna_mask(observed, requested, *, sfreq_hz: int) -> MaskPlan:
    """Expand any bad sample to its complete channel-time token.

    observed declares genuinely measured samples, not generated values.
    requested marks samples to reconstruct, including deliberate holdouts.
    Reference masks identify only measured targets; score requested and
    collateral targets separately. No mask establishes provenance by itself.
    """
    if type(sfreq_hz) is not int or sfreq_hz != SFREQ_HZ:
        raise ValueError("aligned 256 Hz grid required; resampling is external")
    observed, requested = np.asarray(observed), np.asarray(requested)
    if (observed.dtype != np.bool_ or requested.dtype != np.bool_
            or observed.ndim != 2 or observed.shape != requested.shape
            or min(observed.shape) < 1 or observed.size > MAX_CELLS):
        raise ValueError("matching bounded boolean (channel, sample) masks required")
    bad = requested | ~observed
    channels, samples = bad.shape
    pad = (-samples) % TOKEN_SAMPLES
    padded = np.pad(bad, ((0, 0), (0, pad)), constant_values=False)
    tokens = padded.reshape(channels, -1, TOKEN_SAMPLES).any(axis=2)
    expanded = np.repeat(tokens, TOKEN_SAMPLES, axis=1)[:, :samples].copy()
    masks = (tokens, expanded, observed & requested,
             observed & expanded & ~requested, ~observed & expanded)
    digest = sha256(f"ZUNA_MASK_V1:{SFREQ_HZ}:{TOKEN_SAMPLES}:{channels}:{samples}:".encode())
    for mask in (observed, requested, tokens):
        digest.update(np.packbits(mask, bitorder="little").tobytes())
    for mask in masks:
        mask.setflags(write=False)
    return MaskPlan(*masks, digest.hexdigest())

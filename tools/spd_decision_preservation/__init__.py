"""Frozen SPD decision probes for paired covariance reconstructions."""

from .audit import FrozenSPDDecoder, fit_decoder, audit

__all__ = ["FrozenSPDDecoder", "fit_decoder", "audit"]

"""Paired reconstruction and frozen-decision diagnostics; no scientific pass."""

from .audit import FrozenCentroid, audit_decisions, fit_bound_centroid, fit_centroid

__all__ = ["FrozenCentroid", "audit_decisions", "fit_bound_centroid", "fit_centroid"]

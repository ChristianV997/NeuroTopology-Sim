"""Offline, caller-supplied epoch bridge for the matched SPD benchmark."""

from .bridge import compare_epoch_loso, epoch_covariances

__all__ = ["compare_epoch_loso", "epoch_covariances"]

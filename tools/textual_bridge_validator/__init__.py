"""Textual bridge checks. A passing record is not a scientific or attainment result."""
from tools.textual_bridge_validator.validator import (
    AccessDepth,
    Assessment,
    BridgeRecord,
    TextualLayer,
    assess,
    load_records,
    validate,
)

__all__ = [
    "AccessDepth",
    "Assessment",
    "BridgeRecord",
    "TextualLayer",
    "assess",
    "load_records",
    "validate",
]
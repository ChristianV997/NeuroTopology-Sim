"""Research-only scope declarations; validation is not approval."""
from .contract import Register, ScopeDraft, ProtocolDraft, SafetyDraft, validate

__all__ = ["Register", "ScopeDraft", "ProtocolDraft", "SafetyDraft", "validate"]

"""Offline validation of declared draft scope, not clinical or ethical approval."""
from dataclasses import dataclass
from enum import Enum


class Register(str, Enum):
    RESEARCH = "research"
    WELLNESS = "wellness_non_diagnostic"
    CLINICIAN = "clinician_support_candidate"
    DEVICE = "medical_device_candidate"


@dataclass(frozen=True)
class SafetyDraft:
    consent_plan: str
    stop_rules: str
    escalation_owner: str
    adverse_event_plan: str
    privacy_plan: str
    withdrawal_without_penalty: bool
    usual_support_retained: bool
    human_review_required: bool


@dataclass(frozen=True)
class ProtocolDraft:
    question: str
    population: str
    comparator: str
    outcome: str
    followup: str
    missingness_plan: str
    limitations: str


@dataclass(frozen=True)
class ScopeDraft:
    register: Register
    protocol: ProtocolDraft
    safety: SafetyDraft
    scientific_pass: bool = False
    asankhata_firewall_intact: bool = True
    numeric_status: str = "DIAGNOSTIC_FLOAT_ONLY"
    approval: str = "DRAFT"


def validate(draft: ScopeDraft) -> tuple[str, ...]:
    """Return structural errors only. An empty tuple never authorizes use."""
    if type(draft) is not ScopeDraft:
        return ("scope draft required",)
    errors = []
    if type(draft.register) is not Register:
        errors.append("explicit register required")
    if draft.scientific_pass is not False:
        errors.append("scientific_pass must remain false")
    if draft.asankhata_firewall_intact is not True:
        errors.append("firewall must remain intact")
    if draft.numeric_status != "DIAGNOSTIC_FLOAT_ONLY":
        errors.append("numeric status must remain diagnostic float only")
    if draft.approval != "DRAFT":
        errors.append("only draft status is supported")
    for name, value, cls in (("protocol", draft.protocol, ProtocolDraft),
                             ("safety", draft.safety, SafetyDraft)):
        if type(value) is not cls:
            errors.append(f"{name}: structured draft required")
            continue
        if cls is SafetyDraft:
            for flag in ("withdrawal_without_penalty", "usual_support_retained", "human_review_required"):
                if getattr(value, flag) is not True:
                    errors.append(f"safety.{flag}: explicit true required")
        for field in cls.__dataclass_fields__:
            if cls is SafetyDraft and field in ("withdrawal_without_penalty", "usual_support_retained", "human_review_required"):
                continue
            item = getattr(value, field)
            if type(item) is not str or not item.strip():
                errors.append(f"{name}.{field}: nonempty text required")
    return tuple(errors)

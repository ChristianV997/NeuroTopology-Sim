"""Explicit comparison boundaries for existing NTS estimands.

Cards describe definitions, not verified provenance or empirical validity.
"""
from dataclasses import asdict, dataclass
import math
from numbers import Real


@dataclass(frozen=True)
class EstimandCard:
    estimand_id: str
    implementation: str
    quantity: str
    unit: str
    aggregation: str
    support_id: str
    assumptions: tuple[str, ...]
    invariances: tuple[str, ...]
    counterexample: str
    abstain_when: tuple[str, ...]
    evidence_level: str = "DIAGNOSTIC_FLOAT_ONLY"

    def __post_init__(self):
        for name in ("estimand_id", "implementation", "quantity", "unit", "aggregation", "support_id", "counterexample", "evidence_level"):
            value = getattr(self, name)
            if type(value) is not str or not value.strip() or value != value.strip():
                raise ValueError(f"{name}: canonical nonempty string required")
        for name in ("assumptions", "invariances", "abstain_when"):
            value = getattr(self, name)
            if type(value) is not tuple or not value or any(type(v) is not str or not v.strip() for v in value):
                raise ValueError(f"{name}: nonempty tuple of strings required")
        if self.evidence_level != "DIAGNOSTIC_FLOAT_ONLY":
            raise ValueError("cards cannot promote evidence")

    def to_dict(self):
        return asdict(self)


def compare_cards(left: EstimandCard, right: EstimandCard) -> dict:
    """Check declared comparison compatibility, not actual input identity.

    Implementation changes are allowed only as review-required, never as parity.
    Support IDs must refer to independently checked window/mask lineage.
    """
    if not isinstance(left, EstimandCard) or not isinstance(right, EstimandCard):
        raise TypeError("two EstimandCards required")
    fields = ("estimand_id", "quantity", "unit", "aggregation", "support_id", "assumptions", "invariances", "abstain_when")
    mismatches = [field for field in fields if getattr(left, field) != getattr(right, field)]
    if mismatches:
        status = "NOT_COMPARABLE"
    elif left.implementation != right.implementation:
        status = "REVIEW_REQUIRED"
    else:
        status = "DECLARED_COMPATIBLE"
    return {"status": status, "mismatches": mismatches, "provenance_verified": False,
            "scientific_pass": False, "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY"}


def estimator_cards(*, support_id: str, charge_unit: str = "charge_unit",
                    epsilon: float = 1e-9, q0: float = 1.0) -> dict[str, EstimandCard]:
    """Bind formula parameters exactly as binary64 hex, not rounded display text."""
    def binary64_parameter(name, value):
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"{name} must be positive and finite in binary64")
        try:
            value = float(value)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"{name} must be positive and finite in binary64") from exc
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be positive and finite in binary64")
        return value

    epsilon = binary64_parameter("epsilon", epsilon)
    q0 = binary64_parameter("q0", q0)
    common = dict(support_id=support_id, assumptions=("finite aligned Qabs and Qz", "declared units and support"),
                  invariances=("joint permutation of paired slices",),
                  abstain_when=("missing support or nonfinite charges", "invalid denominator parameters"))
    return {
        "legacy": EstimandCard(f"ratio_eps_v1:eps={float(epsilon).hex()}:{charge_unit}", "core.topology.compute_f_dress", "ratio", "dimensionless",
                               "mean(Qabs)-abs(mean(Qz)) over abs(mean(Qz))+eps",
                              counterexample="Opposite signed slices cancel before absolute value.", **common),
        "floored": EstimandCard(f"relative_floor_unit_v2:q0={float(q0).hex()}:{charge_unit}", "floored-ratio-definition", "ratio", "dimensionless",
                               "mean(Qabs)-abs(mean(Qz)) over max(abs(mean(Qz)),q0); q0 must be bound",
                               counterexample="Below the floor this differs from the epsilon ratio.", **common),
        "excess": EstimandCard("level_t_excess", "level-t-definition", "excess", charge_unit,
                              "per-row max(Qabs-abs(Qnet),0); upstream rounding may apply",
                              counterexample="Rescaling charge changes excess but not a consistently scaled ratio.", **common),
    }


def diagnostic_cards(*, support_id: str) -> dict[str, EstimandCard]:
    """Describe distinct diagnostic quantities; no equivalence is asserted."""
    return {
        "pcist": EstimandCard(
            "pcist_state_transition", "validation.pci_validation.pcist", "state_transition_index",
            "algorithm_defined", "per evoked recording", support_id,
            ("genuine time-locked perturbation and pre-stimulus baseline", "specified thresholds and windows"),
            ("channel permutation in exact arithmetic; numerical degeneracy requires review",),
            "Legacy zero may mean invalid input or no retained component.",
            ("invalid clock or ambiguous backend zero",)),
        "sheaf": EstimandCard(
            "graph_sheaf_scalar_readout", "tools.sheaf_scalar_readout", "scalar_cochain",
            "readout_defined", "per oriented edge", support_id,
            ("declared restrictions and endpoint maps", "compatible readouts required for general exactness"),
            ("orientation reversal with consistent sign",),
            "Incompatible scalar readouts can turn an exact sheaf cochain into a nonzero cycle sum.",
            ("missing restriction maps or incompatible readout for exactness claim",)),
    }

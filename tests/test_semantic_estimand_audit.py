from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest

from tools.semantic_estimand_audit import audit_edge_reorientation, audit_pcist, compare_cards, diagnostic_cards, estimator_cards
from tools.semantic_estimand_audit import Obligation, review_obligations


def test_obligations_do_not_promote_declared_evidence():
    records = [Obligation(layer, "bounded claim", "DECLARED", "local:reference")
               for layer in ("syntax", "semantics", "empirical")]
    result = review_obligations(records)
    assert result["status"] == "REVIEW_REQUIRED"
    assert not result["independently_verified"] and not result["scientific_pass"]
    records[2] = Obligation("empirical", "bounded claim", "FAILED")
    assert review_obligations(records)["status"] == "REJECTED"
    with pytest.raises(ValueError):
        review_obligations(records[:2] + [records[0]])
    with pytest.raises(ValueError):
        Obligation("syntax", "claim", "DECLARED")


def test_cards_distinguish_quantity_support_and_parameters():
    cards = estimator_cards(support_id="paired:1", charge_unit="turn")
    assert compare_cards(cards["legacy"], cards["floored"])["status"] == "NOT_COMPARABLE"
    assert compare_cards(cards["floored"], cards["excess"])["status"] == "NOT_COMPARABLE"
    other = estimator_cards(support_id="paired:1", charge_unit="turn", q0=2)
    assert compare_cards(cards["floored"], other["floored"])["status"] == "NOT_COMPARABLE"
    other = estimator_cards(support_id="paired:2", charge_unit="turn")
    assert "support_id" in compare_cards(cards["legacy"], other["legacy"])["mismatches"]
    result = compare_cards(cards["legacy"], cards["legacy"])
    assert result["status"] == "DECLARED_COMPATIBLE"
    assert not result["provenance_verified"] and not result["scientific_pass"]


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), True])
def test_bad_parameters_are_not_cards(bad):
    with pytest.raises(ValueError):
        estimator_cards(support_id="s", q0=bad)
    with pytest.raises(ValueError):
        estimator_cards(support_id="s", epsilon=bad)


def test_different_abstention_domains_are_not_comparable():
    card = estimator_cards(support_id="s")["legacy"]
    restricted = replace(card, abstain_when=card.abstain_when + ("low SNR",))
    for left, right in ((card, restricted), (restricted, card)):
        result = compare_cards(left, right)
        assert result["status"] == "NOT_COMPARABLE"
        assert result["mismatches"] == ["abstain_when"]
        assert not result["scientific_pass"] and not result["provenance_verified"]


@pytest.mark.parametrize("parameter", ["epsilon", "q0"])
@pytest.mark.parametrize("value", [Fraction(1, 10**400), Fraction(2, 10**400), 10**400])
def test_parameters_must_remain_positive_finite_in_binary64(parameter, value):
    with pytest.raises(ValueError, match=parameter):
        estimator_cards(support_id="s", **{parameter: value})


def test_smallest_positive_binary64_parameter_is_bound():
    smallest = float.fromhex("0x0.0000000000001p-1022")
    cards = estimator_cards(support_id="s", epsilon=smallest, q0=smallest)
    assert smallest.hex() in cards["legacy"].estimand_id
    assert smallest.hex() in cards["floored"].estimand_id


def signal():
    return np.ones((2, 701)), np.arange(-400., 301.)


def test_legacy_zero_is_not_a_measured_zero():
    x, t = signal()
    result = audit_pcist(x, t, backend=lambda *a, **k: 0.)
    assert result["status"] == "ABSTAIN" and result["value"] is None
    assert not result["scientific_pass"]
    positive = audit_pcist(x, t, backend=lambda *a, **k: 2.)
    assert positive["status"] == "DIAGNOSTIC" and positive["value"] == 2.
    assert not positive["scientific_pass"]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1.])
def test_bad_backend_output_abstains(value):
    x, t = signal()
    assert audit_pcist(x, t, backend=lambda *a, **k: value)["status"] == "ABSTAIN"


def test_invalid_clock_and_mask_do_not_reach_backend():
    x, t = signal()
    def forbidden(*a, **k):
        pytest.fail("backend must not run")
    t[200] = t[199]
    assert audit_pcist(x, t, backend=forbidden)["status"] == "ABSTAIN"
    _, t = signal()
    x = np.ma.array(x, mask=False)
    x[0, 1] = np.ma.masked
    assert audit_pcist(x, t, backend=forbidden)["status"] == "ABSTAIN"
    assert audit_pcist(np.ones((2, 701)), t, n_steps=0, backend=forbidden)["status"] == "ABSTAIN"


def test_distinct_diagnostic_quantities_and_backend_failure():
    cards = diagnostic_cards(support_id="recording:1")
    assert compare_cards(cards["pcist"], cards["sheaf"])["status"] == "NOT_COMPARABLE"
    x, t = signal()
    def broken(*a, **k):
        raise RuntimeError("backend failed")
    result = audit_pcist(x, t, backend=broken)
    assert result["status"] == "ABSTAIN" and result["value"] is None


def test_orientation_covariance_requires_both_operators():
    d0 = np.array([[-1, 1, 0], [0, -1, 1], [1, 0, -1]])
    d1 = np.array([[1, 1, 1]])
    order, signs = [2, 0, 1], [-1, 1, -1]
    a = d0[order] * np.array(signs)[:, None]
    b = d1[:, order] * np.array(signs)[None, :]
    assert audit_edge_reorientation(d0, d1, a, b, order=order, signs=signs)["status"] == "MATCH"
    wrong = audit_edge_reorientation(d0, d1, a, d1[:, order], order=order, signs=signs)
    assert wrong["status"] == "MISMATCH" and not wrong["checks"]["new_chain"]
    invalid = audit_edge_reorientation(d0, d1, a, b, order=[0, 0, 1], signs=signs)
    assert invalid["status"] == "ABSTAIN"


def test_euler_identity_cannot_certify_wrong_incidence():
    d0 = np.array([[-1, 1, 0], [0, -1, 1], [1, 0, -1]])
    d1 = np.array([[1, 1, 1]])
    # Both maps still satisfy rank-nullity even when the declared edge sign is wrong.
    wrong = d0.copy()
    wrong[0] *= -1
    for op in (d0, wrong):
        r = np.linalg.matrix_rank(op)
        assert (op.shape[1] - r) - (op.shape[0] - r) == 0
    assert audit_edge_reorientation(d0, d1, wrong, d1, order=[0, 1, 2], signs=[1, 1, 1])["status"] == "MISMATCH"

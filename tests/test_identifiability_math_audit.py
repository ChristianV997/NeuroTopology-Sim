from fractions import Fraction as F

import pytest

from tools.identifiability_math_audit import (
    System, add, compare_passive, delayed_system, expose_hidden, eye, hankel,
    hidden_twins, inverse, markov, matrix, mul, rank, schur_audit,
    schur_transfer, similarity,
)


def test_exact_similarity_and_hankel_invariance():
    a, _ = hidden_twins()
    t = matrix(((1, 1), (0, 1)))
    b = similarity(a, t)
    assert a.A != b.A and a.B != b.B and a.C != b.C
    assert mul(t, inverse(t)) == eye(2)
    assert markov(a, 12) == markov(b, 12)
    assert hankel(a, 3, 4) == hankel(b, 3, 4)
    assert compare_passive(a, b, 4)["decision"] == "EQUAL_ALL_PASSIVE_HORIZONS"


def test_hidden_dynamics_not_identified_but_fixed_intervention_separates():
    a, b = hidden_twins()
    assert a.A != b.A
    assert compare_passive(a, b, 4)["decision"] == "EQUAL_ALL_PASSIVE_HORIZONS"
    assert rank(hankel(a, 4, 4)) == rank(hankel(b, 4, 4)) == 1
    ai, bi = expose_hidden(a), expose_hidden(b)
    assert markov(ai, 2) == markov(bi, 2)
    result = compare_passive(ai, bi, 4)
    assert result["decision"] == "DISTINGUISHED"
    assert result["first_mismatch"] == 2
    assert markov(ai, 3)[2] != markov(bi, 3)[2]


def test_intervention_must_transform_with_coordinates():
    a, _ = hidden_twins()
    t = matrix(((1, 1), (0, 1)))
    left = similarity(expose_hidden(a), t)
    right = similarity(a, t)
    delta = mul(mul(t, matrix(((0, F(1, 2)), (0, 0)))), inverse(t))
    right = System(add(right.A, delta), right.B, right.C, right.D)
    assert compare_passive(left, right, 4)["decision"] == "EQUAL_ALL_PASSIVE_HORIZONS"


def test_finite_horizon_is_not_global_equivalence():
    delay = delayed_system(4)
    zero = System(((0,),), ((0,),), ((0,),), ((0,),))
    assert compare_passive(delay, zero, 4)["decision"] == "ABSTAIN_BEYOND_HORIZON"
    assert compare_passive(delay, zero, 5)["first_mismatch"] == 4
    assert rank(hankel(delay, 2, 2)) == 0
    assert rank(hankel(delay, 3, 3)) == 1
    assert rank(hankel(delay, 5, 5)) == 5


def test_schur_full_multi_input_output_with_all_couplings():
    s = System(((F(1, 2), 1, 0), (0, F(1, 3), 1), (1, 0, F(1, 4))),
               ((1, 0), (2, 1), (1, 3)), ((1, 2, 0), (0, 1, 1)),
               ((1, 0), (0, 2)))
    for visible in (1, 2):
        for z in (2, F(7, 3)):
            result = schur_audit(s, z, visible)
            full = add(s.D, mul(mul(s.C, inverse(add(
                tuple(tuple(z * v for v in row) for row in eye(3)), s.A, -1))), s.B))
            assert result == {"decision": "EXACT_MATCH", "transfer": full}
            assert schur_transfer(s, z, visible) == full


def test_singular_hidden_block_abstains_even_when_full_resolvent_exists():
    s = System(((0, 1), (1, 0)), ((1,), (0,)), ((1, 0),), ((0,),))
    assert inverse(s.A) == s.A
    assert schur_audit(s, 0, 1)["decision"] == "ABSTAIN_SINGULAR_RESOLVENT"
    with pytest.raises(ValueError, match="singular"):
        schur_transfer(s, 0, 1)


def test_direct_feedthrough_and_rectangular_hankel():
    s = System(((F(1, 2),),), ((1, 2),), ((3,), (4,)), ((0, 1), (2, 3)))
    assert len(hankel(s, 2, 3)) == 4
    assert len(hankel(s, 2, 3)[0]) == 6
    assert rank(hankel(s, 2, 3)) == 1
    changed = System(s.A, s.B, s.C, ((1, 1), (2, 3)))
    assert compare_passive(s, changed, 1)["first_mismatch"] == -1


@pytest.mark.parametrize("bad", [(), ((1,), (1, 2)), ((True,),), ((0.5,),)])
def test_reject_nonrational_or_malformed_matrices(bad):
    with pytest.raises(ValueError):
        matrix(bad)


def test_invalid_dimensions_and_horizons_rejected():
    a, b = hidden_twins()
    with pytest.raises(ValueError):
        System(((1,),), ((1,), (2,)), ((1,),), ((0,),))
    with pytest.raises(ValueError):
        similarity(a, ((1, 0), (0, 0)))
    with pytest.raises(ValueError):
        compare_passive(a, b, 0)
    with pytest.raises(ValueError):
        hankel(a, 1, -1)
    with pytest.raises(ValueError):
        schur_audit(a, 1, 2)

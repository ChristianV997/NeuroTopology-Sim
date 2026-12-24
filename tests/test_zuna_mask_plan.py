import numpy as np
import pytest

from tools.neurotech_benchmark.zuna_mask_plan import plan_zuna_mask


def test_token_expansion_preserves_measured_and_unmeasured_roles():
    observed = np.ones((2, 35), dtype=bool)
    observed[1, 34] = False
    requested = np.zeros_like(observed)
    requested[0, 1] = True
    requested[1, 34] = True
    plan = plan_zuna_mask(observed, requested, sfreq_hz=256)
    np.testing.assert_array_equal(plan.token_mask, [[True, False], [False, True]])
    assert plan.expanded_mask.sum() == 35
    assert plan.reference_requested.sum() == 1
    assert plan.reference_collateral.sum() == 33
    assert plan.unmeasured_targets.sum() == 1
    assert not plan.scientific_pass
    assert plan.sha256 == plan_zuna_mask(observed, requested, sfreq_hz=256).sha256
    assert not plan.expanded_mask.flags.writeable
    requested[0, 2] = True
    assert plan.sha256 != plan_zuna_mask(observed, requested, sfreq_hz=256).sha256


def test_unobserved_samples_are_always_infilled_without_reference():
    observed = np.ones((1, 32), dtype=bool)
    observed[0, 3] = False
    plan = plan_zuna_mask(observed, np.zeros_like(observed), sfreq_hz=256)
    assert plan.reference_requested.sum() == 0
    assert plan.reference_collateral.sum() == 31
    assert plan.unmeasured_targets.sum() == 1


@pytest.mark.parametrize("observed,requested,sfreq", [
    ([[1]], [[1]], 256),
    ([[True]], [[False, True]], 256),
    ([True], [False], 256),
    ([[]], [[]], 256),
    ([[True]], [[False]], 250),
    ([[True]], [[False]], True),
])
def test_rejects_unaligned_or_ambiguous_masks(observed, requested, sfreq):
    with pytest.raises(ValueError):
        plan_zuna_mask(observed, requested, sfreq_hz=sfreq)

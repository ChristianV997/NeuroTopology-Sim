"""Conservative fixed-population paired HT diagnostics, offline only."""
from math import inf, isfinite, log, sqrt
from statistics import NormalDist

from .guarded_transfer import no_pretest_contract


def paired_no_pretest_bounds(records, protocol, p_pretest, *, assignment_design,
                             role_design, opportunities_defined_under_all_roles,
                             assignment_roster=None, alpha=.05):
    """Simultaneous Hoeffding bounds for eight no-pretest marginal rates.

    Independent pairs, Bernoulli pretest coins and independent fair role
    coins are required. Roles may interfere within pairs under the fixed
    yoking regime. Missing responses are bounded without a missing-at-random
    assumption. Caller assertions do not establish these design conditions.
    """
    if type(alpha) not in (float, int) or not 0 < alpha < 1 or not isfinite(alpha):
        raise ValueError("alpha must be finite and strictly between zero and one")
    result = no_pretest_contract(
        records, protocol, p_pretest, assignment_design=assignment_design,
        role_design=role_design,
        assignment_roster=assignment_roster,
        opportunities_defined_under_all_roles=opportunities_defined_under_all_roles)
    # Each pair's HT score lies in [0,1/p0], even when its realized
    # pretest coin is one. Union bound over 8 coordinates and 2 tails.
    pad = sqrt((log(16) - log(alpha)) / (2 * result["n_pairs"])) / (1 - p_pretest)
    # The existing contract returns contrasts for action. Use its interval
    # radius on each contrast directly (4 signed coordinates or 2 valued).
    def contrast_bounds(interval, coordinates, limits):
        if interval is None:
            return None
        lo = max(limits[0], interval[0] - coordinates * pad)
        hi = min(limits[1], interval[1] + coordinates * pad)
        return (lo, hi) if lo <= hi else None

    rates = result["rate_ht_completion_ranges"]
    box = None if rates is None else tuple((max(0., lo-pad), min(1., hi+pad)) for lo, hi in rates)
    if box is not None and any(lo > hi for lo, hi in box):
        box = None
    d_lower = -inf
    if box is not None and all(0 < lo <= hi < 1 for lo, hi in box):
        z = NormalDist().inv_cdf
        d_lower = z(box[0][0]) - z(box[1][1]) - z(box[2][1]) + z(box[3][0])
    interaction = contrast_bounds(result["action_ht_interaction_range"], 4, (-2., 2.))
    valued = contrast_bounds(result["valued_ht_contrast_range"], 2, (-1., 1.))
    action_status = result["action_status"]
    if action_status == "DIAGNOSTIC_FLOAT_ONLY" and (interaction is None or valued is None):
        action_status = "ABSTAIN_EMPTY_INTERSECTION"
    return {"status": "DIAGNOSTIC_FLOAT_ONLY", "target": "all_pairs_no_pretest",
            "n_pairs": result["n_pairs"], "n_no_pretest": result["n_no_pretest"],
            "alpha": alpha, "rate_pad": pad, "sensitivity_rate_box": box,
            "dprime_lower": d_lower,
            "sensitivity_status": ("ABSTAIN_OPPORTUNITY" if result["sensitivity_status"] == "ABSTAIN_OPPORTUNITY"
                                   else "ABSTAIN_BOUNDARY" if d_lower == -inf else "DIAGNOSTIC_FLOAT_ONLY"),
            "action_interaction_bounds": interaction,
            "valued_contrast_bounds": valued,
            "action_status": action_status}

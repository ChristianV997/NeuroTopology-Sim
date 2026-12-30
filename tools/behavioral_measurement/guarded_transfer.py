"""Offline diagnostics for a pair-yoked, Bernoulli-pretest design.

No sampling intervals or scientific promotion. The target is the full fixed
pair population under no pretest, averaging over within-pair role assignment.
The caller must verify randomization, safe opportunities and no cross-pair
interference. Counts describe assigned opportunities, including omissions.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Counts:
    yes: int
    no: int
    missing: int = 0
    unavailable: int = 0

    def interval(self, expected: int) -> tuple[float, float] | None:
        """Missing is an unobserved response at a defined opportunity.

        Unavailable includes unsafe, inaccessible or unknown opportunity status.
        Such opportunities cannot be bounded as missing binary responses.
        """
        counts = (self.yes, self.no, self.missing, self.unavailable)
        if (type(expected) is not int or expected <= 0
                or any(type(x) is not int or x < 0 for x in counts)
                or sum(counts) != expected):
            raise ValueError("counts must reconcile to the fixed assigned denominator")
        if self.unavailable:
            return None
        return self.yes / expected, (self.yes + self.missing) / expected


@dataclass(frozen=True)
class Protocol:
    signal: int
    noise: int
    valued: int
    devalued: int


@dataclass(frozen=True)
class RoleCounts:
    hits: Counts
    false_alarms: Counts
    valued: Counts
    devalued: Counts


@dataclass(frozen=True)
class PairRecord:
    pair_id: str
    pretested: bool
    controller: RoleCounts | None = None
    replay: RoleCounts | None = None


@dataclass(frozen=True)
class PairAssignment:
    pair_id: str
    pretested: bool


def _role_intervals(role: RoleCounts, protocol: Protocol):
    if not isinstance(role, RoleCounts):
        raise ValueError("role counts required for every no-pretest pair")
    counts = (role.hits, role.false_alarms, role.valued, role.devalued)
    if not all(isinstance(c, Counts) for c in counts):
        raise ValueError("invalid counts")
    return tuple(c.interval(n) for c, n in zip(
        counts, (protocol.signal, protocol.noise, protocol.valued, protocol.devalued)))


def no_pretest_contract(records, protocol: Protocol, p_pretest: float, *,
                        assignment_design: str, role_design: str,
                        opportunities_defined_under_all_roles: bool, assignment_roster=None):
    """Return realized HT completion ranges, NOT confidence intervals.

    The all-pair target averages potential no-pretest rates across the fixed
    pair population and the role coin. The ranges cover missing completions
    of the realized HT statistic only. They do not cover randomization error.
    Pretested pairs contribute zero and remain in the denominator. No d-prime
    is computed from potentially out-of-range HT rates.
    """
    if assignment_design != "independent_bernoulli_pairs":
        raise ValueError("requires independent Bernoulli pair pretest assignment")
    if role_design != "independent_fair_pair_coins":
        raise ValueError("requires independent fair within-pair role assignment")
    if opportunities_defined_under_all_roles is not True:
        raise ValueError("all-pair target requires defined opportunities under both roles")
    if (type(p_pretest) not in (int, float) or not 0 < p_pretest < 1
            or not isfinite(p_pretest)):
        raise ValueError("invalid pretest probability")
    if not isinstance(protocol, Protocol) or any(
            type(n) is not int or n <= 0 for n in
            (protocol.signal, protocol.noise, protocol.valued, protocol.devalued)):
        raise ValueError("positive fixed protocol denominators required")
    rows = tuple(records)
    if not rows:
        raise ValueError("full assignment roster required")
    if assignment_roster is None:
        raise ValueError("independent assignment roster required")
    roster = {}
    for assignment in assignment_roster:
        if (not isinstance(assignment, PairAssignment) or type(assignment.pair_id) is not str
                or not assignment.pair_id or assignment.pair_id != assignment.pair_id.strip()
                or type(assignment.pretested) is not bool or assignment.pair_id in roster):
            raise ValueError("unique canonical pair assignments required")
        roster[assignment.pair_id] = assignment.pretested
    seen = set()
    columns = [[] for _ in range(8)]
    for row in rows:
        if (not isinstance(row, PairRecord) or type(row.pair_id) is not str
                or not row.pair_id or row.pair_id != row.pair_id.strip()
                or row.pair_id in seen or type(row.pretested) is not bool):
            raise ValueError("unique canonical pair IDs and boolean assignments required")
        seen.add(row.pair_id)
        if row.pair_id not in roster or roster[row.pair_id] != row.pretested:
            raise ValueError("pair record contradicts assignment roster")
        if row.pretested:
            if row.controller is not None or row.replay is not None:
                raise ValueError("omit pretested outcomes from this contract")
            continue
        for col, interval in enumerate(_role_intervals(row.controller, protocol)
                                       + _role_intervals(row.replay, protocol)):
            columns[col].append(interval)
    if seen != roster.keys():
        raise ValueError("records must cover every assigned pair")
    n = len(rows)
    scale = 1 / (n * (1 - p_pretest))

    def ranges(indices):
        if any(v is None for i in indices for v in columns[i]):
            return None
        return tuple((sum(v[0] for v in columns[i]) * scale,
                      sum(v[1] for v in columns[i]) * scale) for i in indices)

    any_observed = bool(columns[0])
    rate_ranges = ranges((0, 1, 4, 5)) if any_observed else None
    action = ranges((2, 3, 6, 7)) if any_observed else None
    interaction = None
    valued = None
    if action is not None:
        signs = (1, -1, -1, 1)
        interaction = tuple(sum(s * v[side if s > 0 else 1-side]
                                for s, v in zip(signs, action)) for side in (0, 1))
        valued = (action[0][0] - action[2][1], action[0][1] - action[2][0])
    return {"status": "DIAGNOSTIC_FLOAT_ONLY", "target": "all_pairs_no_pretest",
            "n_pairs": n, "n_no_pretest": len(columns[0]),
            "rate_ht_completion_ranges": rate_ranges,
            "action_ht_interaction_range": interaction,
            "valued_ht_contrast_range": valued,
            "action_status": ("ABSTAIN_NO_OBSERVED_REGIME" if not any_observed else
                              "ABSTAIN_OPPORTUNITY" if action is None else "DIAGNOSTIC_FLOAT_ONLY"),
            "sensitivity_status": ("ABSTAIN_NO_OBSERVED_REGIME" if not any_observed else
                                   "ABSTAIN_OPPORTUNITY" if rate_ranges is None else "NEEDS_RATE_INFERENCE")}

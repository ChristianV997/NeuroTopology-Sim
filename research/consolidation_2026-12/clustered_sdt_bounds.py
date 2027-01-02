"""Conservative marginal d-prime bounds with informative trial omissions.

Each participant supplies (yes, no, missing) counts in each stimulus class.
The target is d-prime of participant-weighted marginal response probabilities,
NOT mean individual d-prime. Float quantiles are diagnostic, not certificates.
"""
from math import inf, log, sqrt
from statistics import NormalDist


def reconcile_roster(roster, rows):
    """Require one row per randomized ID; no silent complete-case analysis.

    Missing participants need explicit assigned trial counts and missing
    responses. This cannot establish that an opportunity actually existed.
    """
    roster, rows = tuple(roster), tuple(rows)
    if not roster or len(set(roster)) != len(roster):
        raise ValueError('unique nonempty randomized roster required')
    ids = [pid for pid, _ in rows]
    if len(set(ids)) != len(ids) or set(ids) != set(roster):
        raise ValueError('participant rows must match randomized roster')
    ordered = dict(rows)
    return tuple(ordered[pid] for pid in roster)


def response_envelope(counts):
    if len(counts) != 3 or any(type(v) is not int or v < 0 for v in counts):
        raise ValueError('nonnegative integer (yes, no, missing) counts required')
    yes, no, missing = counts
    total = yes + no + missing
    if not total:
        raise ValueError('positive assigned trial count required')
    return yes / total, (yes + missing) / total


def group_envelope(participants):
    """Rows are (signal counts, noise counts); equal participant weights."""
    if not participants or any(len(row) != 2 for row in participants):
        raise ValueError('nonempty signal/noise participant rows required')
    pairs = [(response_envelope(s), response_envelope(n)) for s, n in participants]
    return tuple(tuple(sum(p[c][b] for p in pairs) / len(pairs)
                       for b in (0, 1)) for c in (0, 1))


def simultaneous_envelope(participants, alpha=0.05, groups=2):
    """Hoeffding + union bound for four endpoints per independent group.

    Assumes independent sampled participant clusters, fixed group sizes,
    defined hypothetical responses and no interference. Dependence within a
    participant is unrestricted. Use the same `groups` across all groups.
    """
    if not 0 < alpha < 1 or type(groups) is not int or groups < 1:
        raise ValueError('valid alpha and number of groups required')
    envelope = group_envelope(participants)
    eps = sqrt(log(4 * groups / alpha) / (2 * len(participants)))
    return tuple((max(0., lo-eps), min(1., hi+eps)) for lo, hi in envelope)


def dprime_lower(envelope):
    """Conservative lower bound; return -inf on boundary ambiguity."""
    (hl, _), (_, fu) = envelope
    if not (0 < hl < 1 and 0 < fu < 1):
        return -inf
    normal = NormalDist()
    return normal.inv_cdf(hl) - normal.inv_cdf(fu)


def dprime_upper(envelope):
    (__, hu), (fl, _) = envelope
    if not (0 < hu < 1 and 0 < fl < 1):
        return inf
    normal = NormalDist()
    return normal.inv_cdf(hu) - normal.inv_cdf(fl)


def noninferiority_lower(treatment, control, alpha=0.05):
    t = simultaneous_envelope(treatment, alpha, groups=2)
    c = simultaneous_envelope(control, alpha, groups=2)
    lo, hi = dprime_lower(t), dprime_upper(c)
    return lo-hi

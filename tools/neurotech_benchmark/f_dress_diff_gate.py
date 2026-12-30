"""Read-only, paired f_dress migration audit on retained charge inputs.

The v2 floor is one canonical unit of the declared quantity kind. These are diagnostic ratios,
not interchangeable with Level T excess or bounded-ratio aliases. No unit
conversion, aggregation, score-only migration, or promotion is inferred.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from numbers import Integral, Real
from typing import Iterable
import warnings

LEGACY = 'ratio_eps_v1'
FLOORED = 'relative_floor_unit_v2'
_SCORE_REL_TOL = 1e-12
_SCORE_ABS_TOL = 1e-12
_ROUNDING_ULPS = 4
_ROUNDING_MAX_ABS = 1e-12  # in the declared canonical charge unit


class ChargeRoundingWarning(RuntimeWarning):
    """A tiny unsigned-charge deficit was corrected to zero excess."""

# #543 applies the same numerical formula to different quantities. A matching
# formula is not a matching observable. Phase sums here are divided by 2*pi;
# radians and turns must not be silently interchanged before applying the floor.
_CANONICAL_UNITS = {
    'plaquette_winding': 'winding',
    'phase_grid_winding': 'winding',
    'montage_triangle_winding': 'winding',
    'channel_phase_gradient_proxy': 'turns',
    'temporal_phase_proxy': 'turns',
}


def _finite(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f'{name} must be a finite real number')
    try:
        converted = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f'{name} must be finite') from exc
    if not math.isfinite(converted):
        raise ValueError(f'{name} must be finite')
    # Do not let float conversion erase a charge difference or create rank
    # ties (notably for integers beyond the exact binary64 range).
    if ((isinstance(value, Integral) and int(value) != int(converted))
            or (not isinstance(value, Integral) and value != converted)):
        raise ValueError(f'{name} must be exactly representable as a float')
    return converted


def _label(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty, trimmed string')
    return value


@dataclass(frozen=True)
class Estimand:
    """Declare the observable and support, not just the ratio formula.

    support_id must identify the upstream preprocessing, window/axis and
    weighting rule. Equality checks declarations; it cannot verify provenance.
    Level T excess and Qabs-normalized ratios are deliberately not versions.
    """
    version: str
    charge_unit: str
    aggregation: str
    quantity_kind: str
    support_id: str
    epsilon: float | None = None

    def __post_init__(self) -> None:
        if self.version not in (LEGACY, FLOORED):
            raise ValueError('unknown ratio version')
        _label(self.charge_unit, 'charge_unit')
        _label(self.quantity_kind, 'quantity_kind')
        _label(self.support_id, 'support_id')
        if _CANONICAL_UNITS.get(self.quantity_kind) != self.charge_unit:
            raise ValueError('unsupported quantity kind or noncanonical charge unit')
        if self.aggregation not in ('scalar_charges', 'mean_charges'):
            raise ValueError('declare scalar_charges or mean_charges')
        if self.version == LEGACY:
            epsilon = _finite(self.epsilon, 'epsilon')
            if epsilon <= 0:
                raise ValueError('legacy epsilon must be positive')
            object.__setattr__(self, 'epsilon', epsilon)
        elif self.epsilon is not None:
            raise ValueError('v2 has a fixed unit floor, not an epsilon')


def require_comparable(estimands: Iterable[Estimand]) -> Estimand:
    """Require identical definitions before pooling or comparing scores."""
    specs = list(estimands)
    if not specs or any(not isinstance(s, Estimand) for s in specs):
        raise ValueError('nonempty explicit estimands required')
    first = specs[0]
    if any(s != first for s in specs[1:]):
        raise ValueError('mixed version, charge unit, epsilon, quantity kind or support')
    return first


def _evaluate(qabs: float, net: float, spec: Estimand) -> tuple[float, dict | None, float]:
    if not isinstance(spec, Estimand):
        raise ValueError('explicit estimand required')
    qabs, net = _finite(qabs, 'qabs'), _finite(net, 'net')
    if qabs < 0:
        raise ValueError('unsigned charge must be nonnegative')
    rounding = None
    effective_qabs = qabs
    if qabs < abs(net):
        scale = abs(net)
        deficit = scale - qabs
        # Bound by both ULPs and relative error (important for subnormals),
        # and by an absolute ceiling. This is not a general clipping rule.
        tolerance = min(_ROUNDING_ULPS * math.ulp(scale),
                        _ROUNDING_ULPS * math.ulp(1.0) * scale, _ROUNDING_MAX_ABS)
        if deficit > tolerance:
            raise ValueError('unsigned charge materially below absolute net charge')
        effective_qabs = scale
        rounding = {'policy': 'ulp_bounded_zero_excess', 'original_qabs': qabs,
                    'effective_qabs': effective_qabs, 'deficit': deficit,
                    'tolerance': tolerance}
    denominator = abs(net) + spec.epsilon if spec.version == LEGACY else max(abs(net), 1.0)
    if not math.isfinite(denominator):
        raise ValueError('nonfinite denominator')
    raw_score = _finite((qabs - abs(net)) / denominator, 'raw score')
    score = _finite((effective_qabs - abs(net)) / denominator, 'score')
    return score, rounding, raw_score


def evaluate(qabs: float, net: float, spec: Estimand) -> float:
    """Evaluate with an explicit warning for ULP-bounded charge correction.

    Material deficits and negative unsigned charges are always rejected.
    Migration audits instead include the correction in each affected row.
    """
    score, rounding, _ = _evaluate(qabs, net, spec)
    if rounding is not None:
        warnings.warn('ULP-bounded Qabs deficit corrected to zero excess',
                      ChargeRoundingWarning, stacklevel=2)
    return score


@dataclass(frozen=True)
class ScoreRecord:
    key: str
    qabs: float
    net: float
    estimand: Estimand
    score: float


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        for k in order[i:j]:
            ranks[k] = (i + 1 + j) / 2.0  # average ranks for ties
        i = j
    return ranks


def spearman(left: Iterable[float], right: Iterable[float]) -> float:
    """Pearson correlation of average ranks; undefined cases raise."""
    a = [_finite(x, 'rank input') for x in left]
    b = [_finite(x, 'rank input') for x in right]
    if len(a) != len(b) or len(a) < 2:
        raise ValueError('rank correlation requires at least two paired values')
    a, b = _ranks(a), _ranks(b)
    center = (len(a) + 1) / 2.0
    a = [x - center for x in a]
    b = [x - center for x in b]
    aa, bb = math.fsum(x*x for x in a), math.fsum(x*x for x in b)
    if aa == 0 or bb == 0:
        raise ValueError('rank correlation undefined for constant ranks')
    return math.fsum(x*y for x, y in zip(a, b)) / math.sqrt(aa * bb)


def _index(records: list[ScoreRecord]) -> tuple[Estimand, dict[str, ScoreRecord]]:
    if any(not isinstance(r, ScoreRecord) for r in records):
        raise ValueError('explicit score records with retained charges required')
    spec = require_comparable(r.estimand for r in records)
    indexed = {}
    for r in records:
        key = _label(r.key, 'record key')
        if key in indexed:
            raise ValueError(f'duplicate key: {key}')
        expected, rounding, raw_score = _evaluate(r.qabs, r.net, spec)
        recorded = _finite(r.score, 'recorded score')
        if rounding is not None:
            # Accept the corrected zero or the actual uncorrected producer
            # result, not an arbitrary negative score inside a loose tolerance.
            if recorded != 0 and not math.isclose(recorded, raw_score,
                                                   rel_tol=_SCORE_REL_TOL, abs_tol=0):
                raise ValueError(f'score does not match rounded inputs: {key}')
        elif recorded < 0:
            raise ValueError(f'negative recorded score: {key}')
        elif expected == 0 and recorded != 0:
            raise ValueError(f'score does not match declared inputs: {key}')
        elif not math.isclose(recorded, expected,
                              rel_tol=_SCORE_REL_TOL, abs_tol=_SCORE_ABS_TOL):
            raise ValueError(f'score does not match declared inputs: {key}')
        indexed[key] = r
    return spec, indexed


def audit_migration(source: Iterable[ScoreRecord], target: Iterable[ScoreRecord]) -> dict:
    """Audit an explicit v1 -> v2 rebaseline, aligned by key and supplied charges.

    Cross-version rank correlation is descriptive, not permission to pool.
    Missing pairs, changed inputs and undefined rank correlations abort the
    audit rather than producing a passing or zero-correlation result. For
    mean_charges, equality is of the supplied means, not of their underlying
    observations. Support provenance remains a caller declaration. Scores in
    source_score/target_score are recomputed; recorded values are also returned.
    """
    old, src = _index(list(source))
    new, dst = _index(list(target))
    if (old.version, new.version) != (LEGACY, FLOORED):
        raise ValueError('expected an explicit legacy-to-floored migration')
    if (old.charge_unit, old.aggregation, old.quantity_kind, old.support_id) != (
            new.charge_unit, new.aggregation, new.quantity_kind, new.support_id):
        raise ValueError('migration requires identical units, quantity kind and support')
    if src.keys() != dst.keys():
        raise ValueError('migration requires identical record keys')
    rows = []
    for key in sorted(src):
        a, b = src[key], dst[key]
        if (a.qabs, a.net) != (b.qabs, b.net):
            raise ValueError(f'charge inputs changed: {key}')
        x, rounding, _ = _evaluate(a.qabs, a.net, old)
        y, _, _ = _evaluate(b.qabs, b.net, new)
        rows.append({'key': key, 'qabs': _finite(a.qabs, 'qabs'), 'net': _finite(a.net, 'net'),
                     'charge_rounding': rounding,
                     'recorded_source_score': _finite(a.score, 'recorded score'),
                     'recorded_target_score': _finite(b.score, 'recorded score'),
                     'source_score': x, 'target_score': y,
                     'delta': _finite(y - x, 'score delta')})
    rho = spearman((r['source_score'] for r in rows), (r['target_score'] for r in rows))
    return {'source_estimand': asdict(old), 'target_estimand': asdict(new),
            'n_pairs': len(rows), 'spearman': rho, 'pairs': rows,
            'n_charge_rounding_adjustments': sum(r['charge_rounding'] is not None for r in rows),
            'score_match_tolerance': {'relative': _SCORE_REL_TOL, 'absolute': _SCORE_ABS_TOL},
            'support_provenance': 'declared_not_verified',
            'promotion': 'not_assessed'}

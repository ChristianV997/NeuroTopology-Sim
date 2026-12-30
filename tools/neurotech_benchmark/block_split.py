"""Validate declared half-open evaluation windows; never infer independence."""
from fractions import Fraction
import math


def _seconds(value):
    """Exact decimal interpretation of finite Python int/float seconds.

    Float inputs use their shortest round-trip decimal representation. This
    avoids both cancellation at large origins and binary rounding at equality.
    """
    try:
        finite = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError('finite numeric seconds required')
    return Fraction(value) if type(value) is int else Fraction(str(value))


def validate_guarded_split(train, test, *, guard_s, regime='new_person'):
    """Check declarations, not signal provenance.

    New-person splits forbid shared participants and globally identified
    recordings, so no temporal comparison applies. Within-person splits
    require each test recording in training and compare intervals on that
    recording's clock. Intervals are half-open; equality at the guard passes.
    Window IDs are optional for standalone callers, but if supplied must be
    canonical and unique across the entire split.
    """
    guard = _seconds(guard_s)
    if guard < 0 or regime not in ('new_person', 'within_person'):
        raise ValueError('nonnegative guard and known regime required')

    ids = set()
    id_presence = set()

    def parse(rows):
        out, seen = [], set()
        for r in rows:
            if not isinstance(r, dict):
                raise ValueError('window object required')
            id_presence.add('window_id' in r)
            if 'window_id' in r:
                wid = r['window_id']
                if type(wid) is not str or not wid or wid != wid.strip():
                    raise ValueError('canonical window ID required')
                if wid in ids:
                    raise ValueError('duplicate window identity')
                ids.add(wid)
            p, rec = r.get('participant'), r.get('recording')
            if any(type(x) is not str or not x or x != x.strip() for x in (p, rec)):
                raise ValueError('explicit participant and recording required')
            a, b = _seconds(r.get('start_s')), _seconds(r.get('end_s'))
            if a < 0 or b <= a:
                raise ValueError('invalid half-open window')
            item = p, rec, a, b
            if item in seen:
                raise ValueError('duplicate window')
            seen.add(item)
            out.append(item)
        return out

    a, b = parse(train), parse(test)
    if not a or not b:
        raise ValueError('nonempty train/test required')
    if len(id_presence) != 1:
        raise ValueError('window IDs must be supplied for all or no windows')
    owners = {}
    for p, rec, _, _ in a + b:
        if rec in owners and owners[rec] != p:
            raise ValueError('recording assigned to multiple participants')
        owners[rec] = p
    if regime == 'new_person' and {x[0] for x in a} & {x[0] for x in b}:
        raise ValueError('participant leakage in new-person split')
    if regime == 'within_person' and not {x[1] for x in b} <= {x[1] for x in a}:
        raise ValueError('within-person temporal guard requires a shared recording clock')
    by_recording = {}
    for _, rec, lo, hi in b:
        by_recording.setdefault(rec, []).append((lo, hi))
    checked = 0
    for _, rec, start, end in a:
        for lo, hi in by_recording.get(rec, ()):
            checked += 1
            if not (end + guard <= lo or hi + guard <= start):
                raise ValueError('overlap or insufficient temporal guard')
    return {'status': 'SPLIT_CONTRACT_ONLY', 'regime': regime, 'train_windows': len(a),
            'test_windows': len(b), 'guard_s': guard_s,
            'temporal_guard_scope': 'same_recording_only',
            'temporal_guard_status': 'checked_same_recording' if checked else 'no_shared_recording',
            'scientific_pass': False}

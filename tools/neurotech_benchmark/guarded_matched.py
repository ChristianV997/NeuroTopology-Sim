"""Guarded participant-fold entry point for caller-supplied window metadata.

Checks declared identities and half-open intervals before any model fitting.
Does not authenticate recordings or replace external holdout authorization.
"""
from __future__ import annotations

from hashlib import sha256
import json

from .block_split import _seconds, validate_guarded_split
from .matched import compare_participant_folds


def _canonical_id(value):
    return type(value) is str and bool(value) and value == value.strip()


def _rational_seconds(value):
    seconds = _seconds(value)
    return [seconds.numerator, seconds.denominator]


def compare_guarded(X, y, participant_ids, *, windows, guard_s, held_out, **kwargs):
    """Run matched new-person evaluation only after checking every fold.

    ``windows`` is ordered like X and contains window_id, participant,
    recording, start_s and end_s. Recording IDs must be globally unique.
    This mode separates people, not time: there is no shared recording clock
    on which to apply a temporal guard. Within-person temporal evaluation
    needs a different evaluator and is not supported here.
    """
    if getattr(X, 'mask', None) is not None or getattr(y, 'mask', None) is not None:
        raise ValueError('masked arrays are not supported')
    if getattr(participant_ids, 'mask', None) is not None:
        raise ValueError('masked participant IDs are not supported')
    people = tuple(participant_ids)
    if any(not _canonical_id(p) for p in people):
        raise ValueError('canonical participant IDs required')
    rows = tuple(windows)
    if not rows or len(rows) != len(X) or len(people) != len(rows):
        raise ValueError('one ordered window per epoch and participant required')
    ids, snapshot = [], []
    for row, person in zip(rows, people):
        if not isinstance(row, dict) or row.get('participant') != person:
            raise ValueError('window participant does not match epoch order')
        wid = row.get('window_id')
        if type(wid) is not str or not wid or wid != wid.strip():
            raise ValueError('canonical window ID required')
        ids.append(wid)
        snapshot.append({key: row.get(key) for key in
                         ('window_id', 'participant', 'recording', 'start_s', 'end_s')})
    rows = tuple(snapshot)
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate window identity')
    if not isinstance(held_out, dict) or len(held_out) < 2:
        raise ValueError('at least two participant folds required')
    folds = {}
    for fold, group in held_out.items():
        if not _canonical_id(fold):
            raise ValueError('canonical fold IDs required')
        if isinstance(group, (str, bytes)) or getattr(group, 'mask', None) is not None:
            raise ValueError('explicit participant groups required')
        try:
            group = tuple(group)
        except TypeError as exc:
            raise ValueError('explicit participant groups required') from exc
        if any(not _canonical_id(p) for p in group):
            raise ValueError('canonical participant IDs required')
        folds[fold] = group
    groups = tuple(folds.values())
    assigned = [p for group in groups for p in group]
    if (any(not group for group in groups) or len(set(assigned)) != len(assigned)
            or set(assigned) != set(people)):
        raise ValueError('folds must partition all participants')
    checks = []
    for fold, group in folds.items():
        test = [r for r in rows if r['participant'] in group]
        train = [r for r in rows if r['participant'] not in group]
        checks.append({'fold_id': fold, **validate_guarded_split(
            train, test, guard_s=guard_s, regime='new_person')})
    # Canonical rational seconds equate e.g. 1 and 1.0 without losing precision.
    # Window order binds declarations to epoch positions; this is not a signal hash.
    declaration = {
        'schema': 'NTS.GuardedDeclaration.v1', 'regime': 'new_person',
        'guard_s': _rational_seconds(guard_s),
        'windows': [{**row, 'start_s': _rational_seconds(row['start_s']),
                     'end_s': _rational_seconds(row['end_s'])} for row in rows],
        'folds': {fold: sorted(group) for fold, group in folds.items()},
    }
    digest = sha256(json.dumps(declaration, sort_keys=True, separators=(',', ':'),
                               allow_nan=False).encode()).hexdigest()
    result = compare_participant_folds(X, y, people, held_out=folds, **kwargs)
    return result, {'schema': 'NTS.GuardedMatched.v1', 'status': 'DECLARED_SPLITS_CHECKED',
                    'window_ids': ids, 'declaration_sha256': digest, 'fold_checks': checks,
                    'temporal_guard_status': 'no_shared_recording', 'provenance_verified': False,
                    'scientific_pass': False}

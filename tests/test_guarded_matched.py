import numpy as np
import pytest

from tools.neurotech_benchmark import guarded_matched


def fixture():
    people = ['a', 'a', 'b', 'b']
    rows = [dict(window_id=f'w{i}', participant=p, recording=f'rec-{p}', start_s=i, end_s=i + 1)
            for i, p in enumerate(people)]
    return np.zeros((4, 3, 8)), np.array([0, 1, 0, 1]), people, dict(
        windows=rows, guard_s=1., held_out={'one': ['a'], 'two': ['b']})


def test_guard_runs_before_fitting(monkeypatch):
    calls = []
    monkeypatch.setattr(guarded_matched, 'compare_participant_folds', lambda *a, **kw: calls.append(kw) or 'result')
    x, y, p, kw = fixture()
    result, receipt = guarded_matched.compare_guarded(x, y, p, **kw)
    assert result == 'result' and len(calls) == 1
    assert receipt['status'] == 'DECLARED_SPLITS_CHECKED' and not receipt['scientific_pass']
    kw['windows'][2]['recording'] = 'rec-a'
    with pytest.raises(ValueError, match='multiple participants'):
        guarded_matched.compare_guarded(x, y, p, **kw)
    assert len(calls) == 1


@pytest.mark.parametrize('mutation', ['duplicate', 'wrong_person', 'missing_clock', 'masked'])
def test_invalid_metadata_never_fits(monkeypatch, mutation):
    monkeypatch.setattr(guarded_matched, 'compare_participant_folds', lambda *a, **kw: pytest.fail('unexpected fit'))
    x, y, p, kw = fixture()
    if mutation == 'duplicate':
        kw['windows'][1]['window_id'] = 'w0'
    elif mutation == 'wrong_person':
        kw['windows'][1]['participant'] = 'b'
    elif mutation == 'missing_clock':
        del kw['windows'][1]['start_s']
    else:
        x = np.ma.array(x, mask=False)
    with pytest.raises(ValueError):
        guarded_matched.compare_guarded(x, y, p, **kw)


def test_within_person_guard_is_not_new_person_generalization():
    a = [dict(participant='a', recording='r', start_s=0, end_s=2)]
    b = [dict(participant='a', recording='r', start_s=3, end_s=4)]
    assert guarded_matched.validate_guarded_split(a, b, guard_s=1, regime='within_person')['regime'] == 'within_person'
    with pytest.raises(ValueError, match='guard'):
        guarded_matched.validate_guarded_split(a, b, guard_s=1.01, regime='within_person')
    with pytest.raises(ValueError, match='participant leakage'):
        guarded_matched.validate_guarded_split(a, b, guard_s=0)


def window(person='a', recording='r', start=0, end=1, **extra):
    return dict(participant=person, recording=recording, start_s=start, end_s=end, **extra)


def test_standalone_rejects_colliding_or_partial_ids():
    validate = guarded_matched.validate_guarded_split
    a = window(window_id='same')
    b = window('b', 'other', window_id='same')
    with pytest.raises(ValueError, match='duplicate window identity'):
        validate([a], [b], guard_s=0)
    with pytest.raises(ValueError, match='all or no'):
        validate([a], [window('b', 'other')], guard_s=0)
    with pytest.raises(ValueError, match='canonical window ID'):
        validate([window(window_id=' ')], [b], guard_s=0)


@pytest.mark.parametrize('empty_side', ['train', 'test'])
def test_empty_iterators_are_rejected(empty_side):
    a, b = iter([window()]), iter([window('b', 'other')])
    if empty_side == 'train':
        a = iter(())
    else:
        b = iter(())
    with pytest.raises(ValueError, match='nonempty'):
        guarded_matched.validate_guarded_split(a, b, guard_s=0)


def test_exact_decimal_guard_boundaries_and_large_origins():
    validate = guarded_matched.validate_guarded_split
    a, b = window(end=0.1), window(start=0.3, end=0.4)
    receipt = validate([a], [b], guard_s=0.2, regime='within_person')
    assert receipt['temporal_guard_status'] == 'checked_same_recording'
    with pytest.raises(ValueError, match='guard'):
        validate([a], [b], guard_s=0.20000000000000004, regime='within_person')
    a, b = window(start=10**16 - 2, end=10**16), window(start=10**16, end=10**16 + 2)
    validate([a], [b], guard_s=0, regime='within_person')
    with pytest.raises(ValueError, match='guard'):
        validate([a], [b], guard_s=1, regime='within_person')
    with pytest.raises(ValueError, match='shared recording clock'):
        validate([window()], [window(recording='other')], guard_s=0, regime='within_person')


def test_declaration_digest_binds_intervals_recordings_guard_and_folds(monkeypatch):
    monkeypatch.setattr(guarded_matched, 'compare_participant_folds', lambda *a, **kw: 'result')
    x, y, people, kw = fixture()

    def receipt():
        return guarded_matched.compare_guarded(x, y, people, **kw)[1]

    original = receipt()
    assert original['temporal_guard_status'] == 'no_shared_recording'
    assert all(c['temporal_guard_status'] == 'no_shared_recording' for c in original['fold_checks'])
    digest = original['declaration_sha256']
    kw['windows'][0]['start_s'] = 0.0
    assert receipt()['declaration_sha256'] == digest
    kw['windows'][0]['end_s'] = 1.5
    assert receipt()['declaration_sha256'] != digest
    kw['windows'][0]['end_s'] = 1
    kw['windows'][0]['recording'] = 'different'
    assert receipt()['declaration_sha256'] != digest
    kw['windows'][0]['recording'] = 'rec-a'
    kw['guard_s'] = 2
    assert receipt()['declaration_sha256'] != digest
    kw['guard_s'] = 1
    kw['held_out'] = {'renamed': ['a'], 'two': ['b']}
    assert receipt()['declaration_sha256'] != digest


def test_fold_iterators_are_materialized_once(monkeypatch):
    calls = []
    monkeypatch.setattr(guarded_matched, 'compare_participant_folds',
                        lambda *a, **kw: calls.append(kw['held_out']) or 'result')
    x, y, people, kw = fixture()
    kw['held_out'] = {'one': iter(['a']), 'two': iter(['b'])}
    result, _ = guarded_matched.compare_guarded(x, y, people, **kw)
    assert result == 'result' and calls == [{'one': ('a',), 'two': ('b',)}]

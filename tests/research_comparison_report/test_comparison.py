import pytest

from tools.research_comparison_report import compare_participants, compare_spd_audit, report_matched


def test_paired_and_missing():
    r = compare_participants({'a': 1., 'b': 2.}, {'a': 3.}, expected_participants=('a', 'b'))
    assert r['candidate_minus_baseline'] == {'a': 2.}
    assert r['missing_candidate'] == ['b']
    assert r['status'] == 'ABSTAIN_INCOMPLETE'
    assert r['p_value'] is None and r['scientific_pass'] is False


@pytest.mark.parametrize('baseline,candidate,roster', [
    ({'x': 1}, {}, ('a',)), ({'a': float('nan')}, {}, ('a',)),
    ({}, {}, ('a', 'a')), ({'a': 1}, {'a': float('inf')}, ('a',)),
])
def test_invalid(baseline, candidate, roster):
    with pytest.raises(ValueError):
        compare_participants(baseline, candidate, expected_participants=roster)


def test_spd_contract():
    r = dict(schema='NTS.SPDDecisionPreservation.v1', decoder_id='d',
             decoder_estimand_version='v', covariance_units='u', kind='airm',
             by_participant={'a': {'flip_rate': .25}})
    out = compare_spd_audit(r, r, expected_participants=['a'], metric='flip_rate')
    assert out['paired_mean'] == 0 and out['status'] == 'DESCRIPTIVE_ONLY'
    with pytest.raises(ValueError):
        compare_spd_audit(r, dict(r, decoder_id='other'), expected_participants=['a'], metric='flip_rate')


def test_matched_result_shape_and_undefined_balanced():
    from dataclasses import dataclass

    @dataclass
    class Result:
        participant_accuracy: dict
        participant_balanced_accuracy: dict

    result = Result({'spectral': {'a': .5, 'b': .6}, 'rival': {'a': .7, 'b': .6}},
                    {'spectral': {'a': .5, 'b': None}, 'rival': {'a': .7, 'b': .6}})
    out = report_matched(result, candidate='rival', expected_participants=['a', 'b'])
    assert out['paired_mean'] == pytest.approx(.1)
    out = report_matched(result.__dict__, candidate='rival', expected_participants=['a', 'b'],
                         metric='balanced_accuracy')
    assert out['status'] == 'ABSTAIN_INCOMPLETE'
    assert out['missing_baseline'] == ['b']
    with pytest.raises(ValueError):
        report_matched(result, candidate='rival', expected_participants=['a'])


@pytest.mark.parametrize('roster', ['ab', None, [' a'], ['a', 'a']])
def test_invalid_roster(roster):
    with pytest.raises(ValueError):
        report_matched({'participant_accuracy': {'spectral': {}, 'rival': {}}},
                       candidate='rival', expected_participants=roster)


@pytest.mark.parametrize('value', [None, float('nan'), -0.1, 1.1, True])
def test_accuracy_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        report_matched({'participant_accuracy': {'spectral': {'a': .5},
                                                  'rival': {'a': value}}},
                       candidate='rival', expected_participants=['a'])


def test_spd_malformed_rows():
    r = dict(schema='NTS.SPDDecisionPreservation.v1', decoder_id='d',
             decoder_estimand_version='v', covariance_units='u', kind='airm',
             by_participant={'a': {}})
    with pytest.raises(ValueError):
        compare_spd_audit(r, r, expected_participants=['a'], metric='flip_rate')

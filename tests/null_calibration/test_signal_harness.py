"""The signal-measurement harness: engine behaviour and registry integrity."""

from __future__ import annotations

import numpy as np
import pytest

from analysis.null_calibration import signal_cases, signal_harness as sh


def _noise(rng):
    return rng.standard_normal(64)


def _shifted(shift):
    return lambda rng: rng.standard_normal(64) + shift


def _mean(fn, x):
    return float(np.mean(x))


def _detection(**kw):
    base = dict(
        name="toy",
        target="numpy:mean",
        score=_mean,
        nulls={"white": _noise},
        effects={"weak": _shifted(0.05), "strong": _shifted(1.0)},
    )
    base.update(kw)
    return sh.Case(**base)


def _run(case, **kw):
    return sh.run_case(case, seed=3, n_calibration=199, n_trials=200, **kw)


def test_a_good_detector_is_ok_and_finds_the_strong_effect():
    result = _run(_detection())
    assert result["verdict"] == "OK"
    assert result["sensitivity"]["strong"]["rate"] == 1.0
    assert result["sensitivity"]["weak"]["rate"] < 0.5
    assert result["false_positive"]["white"]["rate"] <= 0.1


def test_a_detector_that_fires_on_noise_is_flagged():
    result = _run(_detection(rule=-100.0))
    assert result["verdict"] == "FIRES_ON_NULL"
    assert result["false_positive"]["white"]["rate"] == 1.0


def test_a_white_noise_threshold_that_does_not_transfer_is_flagged():
    case = _detection(nulls={"white": _noise, "offset": _shifted(1.0)})
    result = _run(case)
    assert result["verdict"] == "THRESHOLD_NOT_TRANSFERABLE"
    assert result["false_positive"]["white"]["rate"] <= 0.1
    assert result["false_positive"]["offset"]["rate"] == 1.0


def test_an_own_rule_that_fires_on_any_null_is_not_excused():
    case = _detection(nulls={"white": _noise, "offset": _shifted(1.0)}, rule=0.5)
    assert _run(case)["verdict"] == "FIRES_ON_NULL"


def test_a_threshold_that_does_not_transfer_still_reports_a_missed_effect():
    case = _detection(nulls={"white": _noise, "offset": _shifted(1.0)},
                      effects={"tiny": _shifted(0.01)})
    assert _run(case)["verdict"] == "MISSES_EFFECT"


def test_a_blind_detector_is_flagged():
    result = _run(_detection(score=lambda fn, x: float(np.std(x))))
    assert result["verdict"] == "MISSES_EFFECT"


def test_a_confound_is_reported_without_changing_the_verdict():
    result = _run(_detection(confounds={"mimic": _shifted(1.0)}))
    assert result["verdict"] == "OK"
    assert result["confounds"]["mimic"]["rate"] == 1.0
    assert result["confounded_by"] == ["mimic"]


def test_recovery_compares_with_the_known_value():
    conditions = {"zero": (_noise, 0.0), "one": (_shifted(1.0), 1.0)}
    good = sh.Case(name="r", target="numpy:mean", score=_mean, recovery=conditions, tolerance=0.6)
    assert _run(good)["verdict"] == "OK"
    wrong = sh.Case(name="r", target="numpy:mean", score=lambda fn, x: float(np.mean(x)) + 5,
                    recovery=conditions, tolerance=0.6)
    assert _run(wrong)["verdict"] == "INACCURATE"


@pytest.mark.parametrize("score", [lambda fn, x: float("nan"), lambda fn, x: 1 / 0])
def test_a_measurement_that_fails_to_return_a_number_is_an_error(score):
    result = _run(_detection(score=score))
    assert result["verdict"] == "ERROR"
    assert result["n_errors"] > 0


def test_results_depend_only_on_the_seed():
    case = _detection()
    first = sh.run_case(case, seed=1, n_calibration=50, n_trials=40)
    assert first == sh.run_case(case, seed=1, n_calibration=50, n_trials=40)
    assert first["threshold"] != sh.run_case(case, seed=2, n_calibration=50, n_trials=40)["threshold"]


def test_too_few_calibration_draws_for_alpha_is_refused():
    with pytest.raises(ValueError, match="calibration"):
        sh.run_case(_detection(), seed=0, n_calibration=10, n_trials=10, alpha=0.05)


def test_wilson_interval_brackets_the_rate():
    low, high = sh.wilson_interval(0, 100)
    assert low == 0.0 and 0.0 < high < 0.05
    low, high = sh.wilson_interval(50, 100)
    assert low < 0.5 < high


def test_every_registered_target_exists_and_names_are_unique():
    cases = signal_cases.all_cases()
    names = [case.name for case in cases]
    assert len(names) == len(set(names)) and len(names) >= 30
    for case in cases:
        assert callable(sh.resolve(case.target)), case.target
    assert all(reason.strip() for reason in signal_cases.NOT_COVERED.values())


def test_the_report_never_claims_a_scientific_pass():
    cases = [c for c in signal_cases.all_cases() if c.name in {"plv", "plaquette_Q_slice"}]
    report = sh.run_all(cases, seed=0, n_calibration=30, n_trials=10)
    assert report["scientific_pass"] is False
    assert report["synthetic_only"] is True
    assert report["n_cases"] == 2
    assert "plv" in sh.to_markdown(report)


@pytest.mark.parametrize("case", signal_cases.all_cases(), ids=lambda c: c.name)
def test_every_case_runs_and_returns_numbers(case):
    result = sh.run_case(case, seed=0, n_calibration=19, n_trials=3)
    assert result["n_errors"] == 0, result["first_error"]


@pytest.mark.parametrize("name", ["plv", "fast_plv_matrix", "pli", "wpli"])
def test_connectivity_thresholds_are_calibrated_on_coloured_noise(name):
    case = next(c for c in signal_cases.all_cases() if c.name == name)
    assert next(iter(case.nulls)) == "ar1_0.95"
    assert {"white", "pink", "ar1_0.99", "independent_rhythms"} <= set(case.nulls)
    result = sh.run_case(case, seed=0, n_calibration=199, n_trials=100)
    fired = result["false_positive"]
    assert all(fired[k]["rate"] <= 0.1 for k in ("ar1_0.95", "white", "pink"))
    assert result["sensitivity"]["snr_1.0"]["rate"] >= 0.7

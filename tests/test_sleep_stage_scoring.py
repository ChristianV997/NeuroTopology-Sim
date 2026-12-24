import numpy as np
import pytest
from pathlib import Path
import runpy

from tools.neurotech_benchmark.sleep_scoring import SleepEpoch, score_sleep_stages


def score(truth, pred, ids=None, pred_ids=None):
    ids = ids if ids is not None else [SleepEpoch("recording-1", i * 3000, 100) for i in range(len(truth))]
    return score_sleep_stages(truth, pred, reference_epoch_ids=ids,
                              prediction_epoch_ids=ids if pred_ids is None else pred_ids,
                              reference_source_id="expert", prediction_source_id="yasa")


def test_confusion_recall_and_kappa():
    result = score(["WAKE", "N1", "N1", "REM"], ["WAKE", "N1", "REM", "REM"])
    assert result.support == (1, 2, 0, 0, 1)
    assert result.recall == (1., .5, None, None, 1.)
    assert result.accuracy == .75
    assert result.balanced_accuracy_present == pytest.approx(5 / 6)
    assert result.cohen_kappa == pytest.approx(7 / 11)
    assert not result.scientific_pass


def test_degenerate_and_wrong_constant_predictions():
    assert score(["WAKE"], ["WAKE"]).cohen_kappa is None
    assert score(["WAKE"], ["N1"]).cohen_kappa == 0


@pytest.mark.parametrize("truth,pred,ids,pred_ids", [
    ([], [], [], []),
    (["W"], ["WAKE"], ["x"], ["x"]),
    (["WAKE"], ["UNKNOWN"], ["x"], ["x"]),
    (["WAKE"], ["WAKE"], ["x"], ["y"]),
    (["WAKE", "N1"], ["WAKE", "N1"], ["x", "x"], ["x", "x"]),
    (["WAKE", "N1"], ["WAKE"], ["x", "y"], ["x", "y"]),
    (np.ma.array(["WAKE"], mask=[True]), ["WAKE"], ["x"], ["x"]),
])
def test_rejects_ambiguous_or_invalid_inputs(truth, pred, ids, pred_ids):
    with pytest.raises(ValueError):
        score_sleep_stages(truth, pred, reference_epoch_ids=ids, prediction_epoch_ids=pred_ids,
                           reference_source_id="expert", prediction_source_id="yasa")


def test_structured_clocks_and_distinct_sources():
    ids = [SleepEpoch("rec", 0, 100), SleepEpoch("rec", 3000, 100)]
    assert score(np.array(["WAKE", "N1"]), np.array(["WAKE", "N1"]), ids).accuracy == 1
    with pytest.raises(ValueError, match="distinct"):
        score_sleep_stages(["WAKE"], ["WAKE"], reference_epoch_ids=ids[:1], prediction_epoch_ids=ids[:1],
                           reference_source_id="same", prediction_source_id="same")
    for other in (SleepEpoch("rec", 2999, 100), SleepEpoch("rec", 3000, 200)):
        with pytest.raises(ValueError, match="clock|overlapping"):
            score(["WAKE", "N1"], ["N1", "WAKE"], [ids[0], other])
    with pytest.raises(ValueError, match="aligned"):
        score(["WAKE"], ["N1"], ids[:1], [SleepEpoch("rec", 1, 100)])


def test_candidate_ci_registration():
    root = Path(__file__).resolve().parents[1]
    component = runpy.run_path(str(root / ".github/workflows/round6_experimental_tests.py"))[
        "COMPONENTS"
    ]["neurotech_foundation_audit"]
    assert {"implementation": "tools/neurotech_benchmark/sleep_scoring.py",
            "test": "tests/test_sleep_stage_scoring.py"} in component["candidate_pairs"]
    assert "tests/test_sleep_stage_scoring.py" in (root / ".github/workflows/required-checks.yml").read_text()

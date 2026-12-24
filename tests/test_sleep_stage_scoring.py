import numpy as np
import pytest

from tools.neurotech_benchmark.sleep_scoring import score_sleep_stages


def score(truth, pred, ids=None, pred_ids=None):
    ids = ids if ids is not None else [f"recording-1:{i * 3000}" for i in range(len(truth))]
    return score_sleep_stages(truth, pred, reference_epoch_ids=ids,
                              prediction_epoch_ids=ids if pred_ids is None else pred_ids)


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
        score_sleep_stages(truth, pred, reference_epoch_ids=ids, prediction_epoch_ids=pred_ids)

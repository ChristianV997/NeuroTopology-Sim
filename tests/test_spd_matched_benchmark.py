import json

import numpy as np
import pytest

from tools.spd_matched_benchmark import compare_fold, compare_loso, synthetic_benchmark


def fixture():
    cov = np.array([np.diag(x) for x in ([3., 1., 2., 1.], [1., 4., 1., 2.],
                                         [2.8, 1., 2., 1.], [1., 3.8, 1., 2.])])
    return cov, ["a", "b", "a", "b"], ["p1", "p1", "p2", "p2"]


def test_matched_report_and_flip_accounting():
    report = synthetic_benchmark()
    assert report == synthetic_benchmark()
    json.dumps(report, allow_nan=False)
    assert report["scientific_pass"] is False
    assert len(report["models"]) == 5
    assert not set(report["train_participants"]) & set(report["test_participants"])
    for model in report["models"].values():
        assert 0 <= model["mean_participant_accuracy"] <= 1
        flips = model["versus_log_euclidean"]
        assert flips["corrected_errors"] + flips["introduced_errors"] <= flips["flips"]


def test_reject_overlap_unknown_classes_and_masked_input():
    cov, labels, people = fixture()
    args = (cov[:2], labels[:2], people[:2], cov[2:], labels[2:], people[2:])
    edges = (((0, 1, 2), (1, 2, 3)),)
    assert compare_fold(*args, edges=edges)["status"] == "DESCRIPTIVE_ONLY"
    with pytest.raises(ValueError, match="overlap"):
        compare_fold(*args[:-1], ["p1", "p1"], edges=edges)
    with pytest.raises(ValueError, match="known test"):
        compare_fold(*args[:4], ["unknown", "a"], args[-1], edges=edges)
    with pytest.raises(ValueError, match="masked"):
        compare_fold(np.ma.array(cov[:2]), *args[1:], edges=edges)


def test_test_labels_do_not_affect_training_or_predictions():
    cov, labels, people = fixture()
    edges = (((0, 1, 2), (1, 2, 3)),)
    a = compare_fold(cov[:2], labels[:2], people[:2], cov[2:], labels[2:], people[2:], edges=edges)
    b = compare_fold(cov[:2], labels[:2], people[:2], cov[2:], ["b", "a"], people[2:], edges=edges)
    for key in a["models"]:
        assert a["models"][key]["feature_dimension"] == b["models"][key]["feature_dimension"]
        assert a["models"][key]["mean_participant_accuracy"] == 1.
        assert b["models"][key]["mean_participant_accuracy"] == 0.


def test_loso_keeps_failed_folds_visible_and_never_uses_independent_fold_pvalues():
    cov, labels, people = fixture()
    cov = np.concatenate([cov, cov[:2]])
    labels += ["a", "b"]
    people += ["p3", "p3"]
    edges = (((0, 1, 2), (1, 2, 3)),)
    report = compare_loso(cov, labels, people, edges=edges)
    assert report["status"] == "DESCRIPTIVE_ONLY" and len(report["folds"]) == 3
    assert report["inference"] == "NOT_AVAILABLE_DEPENDENT_FOLDS"
    labels[-1] = "unique"
    report = compare_loso(cov, labels, people, edges=edges)
    assert report["status"] == "ABSTAIN" and report["aggregate"] is None
    assert report["folds"]["p3"]["status"] == "ABSTAIN"

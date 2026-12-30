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

def test_centroid_scores_are_invariant_to_covariance_units():
    cov = np.array([np.diag([4., 1.]), np.diag([1., 4.])])
    edges = (((0,), (0, 1)),)
    reports = [
        compare_fold(cov * scale, ["a", "b"], ["tr1", "tr2"],
                     cov * scale, ["a", "b"], ["te1", "te2"], edges=edges)
        for scale in (1., 1e-12, 1e12)
    ]
    for report in reports[1:]:
        for kind, baseline in reports[0]["models"].items():
            actual = report["models"][kind]
            assert actual["degenerate_training_scale"] == baseline["degenerate_training_scale"]
            for person in ("te1", "te2"):
                assert actual["participants"][person]["accuracy"] == baseline["participants"][person]["accuracy"]
                np.testing.assert_allclose(actual["participants"][person]["brier_sum"],
                                           baseline["participants"][person]["brier_sum"],
                                           rtol=1e-9, atol=1e-12)
        assert not report["models"]["euclidean"]["degenerate_training_scale"]
        assert report["models"]["euclidean"]["mean_participant_accuracy"] == 1.


def test_spectral_uses_the_same_symmetrized_spd_as_other_maps():
    from tools.spd_matched_benchmark.benchmark import _spectral_map

    # The accepted symmetric part is SPD; the raw lower triangle is not.
    cov = np.array([[[1., 1. - 2e-11], [1. + 2e-11, 1. + 1e-11]]])
    expected = np.log(np.linalg.eigvalsh((cov + cov.swapaxes(-1, -2)) / 2))
    np.testing.assert_allclose(_spectral_map(cov), expected, rtol=1e-12)
    with pytest.raises(ValueError):
        _spectral_map(np.array([[[1., 2.], [2., 1.]]]))


def test_constant_training_features_are_explicit_ties():
    cov = np.array([np.eye(2), np.eye(2)])
    test = np.array([np.diag([2., 1.])])
    report = compare_fold(cov, ["a", "b"], ["tr1", "tr2"],
                          test, ["a"], ["te1"], edges=(((0,), (0, 1)),))
    for model in report["models"].values():
        assert model["degenerate_training_scale"]
        assert model["mean_participant_accuracy"] == 1.
        assert model["mean_participant_brier_sum"] == 0.5

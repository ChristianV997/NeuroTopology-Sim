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


@pytest.mark.parametrize("scale", [1e-300, 1e-200, 1e-150, 1e150, 1e200, 1e300])
def test_extreme_common_covariance_units_preserve_scores(scale):
    cov = np.array([np.diag([4., 1.]), np.diag([1., 4.])])
    edges = (((0,), (0, 1)),)

    def evaluate(multiplier):
        return compare_fold(cov * multiplier, ["a", "b"], ["tr1", "tr2"],
                            cov * multiplier, ["a", "b"], ["te1", "te2"], edges=edges)

    baseline, actual = evaluate(1.), evaluate(scale)
    for kind, model in actual["models"].items():
        expected = baseline["models"][kind]
        assert model["degenerate_training_scale"] == expected["degenerate_training_scale"]
        for person in ("te1", "te2"):
            assert model["participants"][person]["accuracy"] == expected["participants"][person]["accuracy"]
            np.testing.assert_allclose(model["participants"][person]["brier_sum"],
                                       expected["participants"][person]["brier_sum"], rtol=1e-9, atol=1e-12)


def test_distant_test_point_does_not_lose_centroid_contrast():
    train = np.array([np.diag([1., 1.]), np.diag([2., 1.])])
    test = np.array([np.diag([1e200, 1.])])
    model = compare_fold(train, ["a", "b"], ["tr1", "tr2"], test, ["b"], ["te"],
                         edges=(((0,), (0, 1)),))["models"]["euclidean"]
    assert model["mean_participant_accuracy"] == 1.
    assert model["mean_participant_brier_sum"] == 0.


def test_relative_scores_match_squared_distances_and_handle_finite_extremes():
    from tools.spd_matched_benchmark.benchmark import _centroid_distances

    train = np.array([[1., 4.], [2., 1.], [4., 2.], [3., 5.]])
    test = np.array([[1., 2.], [4., 6.]])
    labels = np.array(["a", "b", "c", "a"])
    classes = ("a", "b", "c")
    distances, degenerate = _centroid_distances(train, test, labels, classes)
    centers = np.stack([train[labels == c].mean(axis=0) for c in classes])
    scale = np.mean(np.sum((train - train.mean(axis=0)) ** 2, axis=1))
    direct = np.sum((test[:, None, :] - centers[None, :, :]) ** 2, axis=2) / scale
    assert not degenerate
    np.testing.assert_allclose(distances, direct - direct[:, :1], atol=1e-14)
    extreme, degenerate = _centroid_distances(np.array([[-1e308], [1e308]]),
                                               np.array([[1e308]]), np.array(["a", "b"]), ("a", "b"))
    assert not degenerate
    np.testing.assert_allclose(extreme, [[0., -4.]])


def test_unrepresentable_training_test_ratio_fails_closed():
    from tools.spd_matched_benchmark.benchmark import _centroid_distances

    with pytest.raises(ValueError, match="numerical range"):
        _centroid_distances(np.array([[1e-300], [2e-300]]), np.array([[1e300]]),
                            np.array(["a", "b"]), ("a", "b"))


def test_numerical_failure_abstains_without_loso_aggregate():
    cov = np.array([np.diag(pair) * scale for scale in (1e-200, 2e-200, 1e200)
                    for pair in ((1., 2.), (2., 1.))])
    report = compare_loso(cov, ["a", "b"] * 3, ["p1", "p1", "p2", "p2", "p3", "p3"],
                          edges=(((0,), (0, 1)),))
    assert report["status"] == "ABSTAIN" and report["aggregate"] is None
    assert report["folds"]["p3"]["status"] == "ABSTAIN"
    assert "numerical range" in report["folds"]["p3"]["reason"]


def test_spectral_common_scale_preserves_contrasts():
    from tools.spd_matched_benchmark.benchmark import _spectral_map
    x = np.array([np.diag([1., 2.]), np.diag([1., 4.])])
    def features(a):
        return _spectral_map(a, int(np.frexp(np.max(np.abs(a)))[1]))
    base, scaled = features(x), features(x * 1e200)
    # Power-of-two normalization leaves a common log offset for non-dyadic
    # rescaling. The classifier uses differences, which must be invariant.
    np.testing.assert_allclose(scaled - scaled[0], base - base[0], atol=1e-14)

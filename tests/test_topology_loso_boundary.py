import numpy as np
import pytest

from tools.neurotech_benchmark import topology_increment as harness
from tools.neurotech_benchmark.block_null import permute_blocks


@pytest.mark.parametrize('field', ['ordinary', 'body', 'topology', 'labels', 'participants'])
def test_masked_entries_rejected_at_evaluate(field):
    args = dict(ordinary=np.ones((12, 2)), body=np.ones((12, 1)), topology=np.ones((12, 1)),
                labels=np.arange(12) % 2, participants=np.repeat(list('abcdef'), 2))
    args[field] = np.ma.array(args[field], mask=False)
    args[field][0] = np.ma.masked
    with pytest.raises(ValueError, match='masked'):
        harness.evaluate(**args)


def test_masked_epoch_and_block_ids_rejected():
    x = np.ma.array(np.ones((2, 3, 4)), mask=False)
    x[0, 0, 0] = np.ma.masked
    with pytest.raises(ValueError, match='masked'):
        harness._epochs(x)
    ids = np.ma.array([0, 1], mask=[False, True])
    with pytest.raises(ValueError, match='masked'):
        permute_blocks(np.arange(2), ['a', 'a'], [0, 0], ids, seed=0)


def test_loso_never_reports_independent_fold_pvalues(monkeypatch):
    def losses(features, labels, participants):
        return np.full(6, 0.5 if features.shape[1] == 2 else 0.1)

    monkeypatch.setattr(harness, '_held_out_losses', losses)
    x = np.ones((12, 1))
    result = harness.evaluate(x, x, x, np.arange(12) % 2, np.repeat(list('abcdef'), 2),
                              strata=np.zeros(12, dtype=int), blocks=np.tile([0, 1], 6))
    assert result['gain'] > 0
    assert result['verdict'] == 'ABSTAIN'
    assert result['p_value'] is None and result['shuffled_topology_p_value'] is None
    assert result['inference_status'] == 'overlapping_loso_folds'


@pytest.mark.parametrize('invalid', ['', ' ', ' a', 'a ', float('nan'), float('inf')])
def test_invalid_participant_ids_cannot_become_empty_folds(invalid):
    x = np.ones((12, 1))
    if isinstance(invalid, str):
        people = np.array([invalid, *list('aabbccddee') , 'f'])
    else:
        people = np.array([invalid, *range(11)], dtype=float)
    with pytest.raises(ValueError, match='participant IDs'):
        harness.evaluate(x, x, x, np.arange(12) % 2, people)


@pytest.mark.parametrize("extra", [
    {"body_rows_shared": np.asarray(True)},
    {"body_rows_shared": np.asarray("false")},
    {"body_rows_shared": np.asarray([False])},
    {"epochs_per_body_row": np.full(12, 2)},
    {"epochs_per_body_row": np.ones(12, dtype=float)},
    {"epochs_per_body_row": np.ones(11, dtype=int)},
])
def test_body_row_reuse_fails_before_feature_extraction(monkeypatch, extra):
    def forbidden(*args, **kwargs):
        pytest.fail("feature extraction should not run for invalid body-row provenance")
    monkeypatch.setattr(harness, "ordinary_features", forbidden)
    data = {"labels": np.arange(12) % 2, **extra}
    with pytest.raises(ValueError, match="body row"):
        harness.run(data)


def test_derived_representation_not_independent_information(monkeypatch):
    monkeypatch.setattr(harness, "ordinary_features", lambda *a: np.ones((12, 1)))
    monkeypatch.setattr(harness, "topology_features", lambda *a: np.ones((12, 1)))
    monkeypatch.setattr(harness, "_held_out_losses", lambda *a: np.ones(6))
    data = {"epochs": np.ones((12, 3, 4)), "sfreq": 8., "body": np.ones((12, 1)),
            "labels": np.arange(12) % 2, "participants": np.repeat(list("abcdef"), 2),
            "body_rows_shared": np.asarray(False), "epochs_per_body_row": np.ones(12, dtype=int)}
    result = harness.run(data)
    assert result["topology_information_status"] == "representation_derived_from_baseline_correlations"
    assert result["verdict"] == harness.ABSTAIN and result["scientific_pass"] is False

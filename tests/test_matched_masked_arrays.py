"""Synthetic-only checks for masks at matched benchmark boundaries."""
import numpy as np
import pytest

from tools.neurotech_benchmark import matched


def fixture():
    x = np.random.default_rng(7).normal(size=(8, 3, 128))
    y = np.tile([0, 1], 4)
    ids = np.repeat(['a', 'b', 'c', 'd'], 2).tolist()
    options = dict(channel_ids=['C1', 'C2', 'C3'], reference='average', units='V',
                   sfreq=128, held_out={'one': ['a', 'b'], 'two': ['c', 'd']})
    return x, y, ids, options


@pytest.mark.parametrize('field', ['epochs', 'labels', 'nuisance', 'participants', 'channels'])
def test_masked_inputs_rejected_before_fit(field):
    x, y, ids, opts = fixture()
    if field == 'epochs':
        x = np.ma.array(x, mask=False)
        x[0, 0, 0] = np.ma.masked
    elif field == 'labels':
        y = np.ma.array(y, mask=False)
        y[0] = np.ma.masked
    elif field == 'nuisance':
        opts.update(nuisance=np.ma.array(np.ones((8, 1)), mask=[[True]] + [[False]] * 7),
                    nuisance_names=['resp'])
    elif field == 'participants':
        ids = np.ma.array(ids, mask=[True] + [False] * 7)
    else:
        opts['channel_ids'] = np.ma.array(opts['channel_ids'], mask=[True, False, False])
    with pytest.raises(ValueError, match='masked'):
        matched.compare_participant_folds(x, y, ids, **opts)


def test_unmasked_arrays_and_direct_feature_boundaries():
    x, _, _, _ = fixture()
    spectral = matched.SpectralBaseline(128)
    for features in (spectral._features, matched.NTSProxyBaseline._features):
        np.testing.assert_allclose(features(np.ma.array(x, mask=False)), features(x))
        bad = np.ma.array(x, mask=False)
        bad[0, 0, 0] = np.ma.masked
        with pytest.raises(ValueError, match='masked'):
            features(bad)
    with pytest.raises(ValueError, match='masked'):
        matched._array_no_mask([np.ma.masked], 'values')


@pytest.mark.parametrize('model', [lambda: matched.SpectralBaseline(128), matched.NTSProxyBaseline,
                                   lambda: matched.EEGNetBaseline(128)])
def test_direct_fit_rejects_masked_labels(model):
    x, y, ids, opts = fixture()
    y = np.ma.array(y, mask=[True] + [False] * 7)
    with pytest.raises(ValueError, match='masked'):
        model().fit(x, y, ids, channel_ids=opts['channel_ids'])


def test_masked_rival_predictions_rejected_before_scoring(monkeypatch):
    from tools.pyriemann_covariance import PyRiemannTangentBaseline

    class Dummy:
        def __init__(self, *args):
            pass

        def manifest_config(self):
            return {'model_id': 'dummy_v1', 'parameters': {}}

        def fit(self, *args, **kwargs):
            return self

        def predict(self, x, *args, **kwargs):
            return np.zeros(len(x), dtype=int)

    class Masked(Dummy):
        def manifest_config(self):
            return {'model_id': 'masked_v1', 'parameters': {'input_metadata': {
                'sfreq': 128, 'reference': 'average', 'units': 'V',
                'channel_ids': ['C1', 'C2', 'C3']}}}

        def predict(self, x, *args, **kwargs):
            return np.ma.array(np.zeros(len(x), dtype=int), mask=[True] + [False] * (len(x) - 1))

    monkeypatch.setattr(matched, 'SpectralBaseline', Dummy)
    monkeypatch.setattr(matched, 'NTSProxyBaseline', Dummy)
    monkeypatch.setattr(PyRiemannTangentBaseline, 'fit', Dummy.fit)
    monkeypatch.setattr(PyRiemannTangentBaseline, 'predict', Dummy.predict)
    x, y, ids, opts = fixture()
    with pytest.raises(ValueError, match='predictions from masked.*masked'):
        matched.compare_participant_folds(x, y, ids, **opts, rivals={'masked': Masked})

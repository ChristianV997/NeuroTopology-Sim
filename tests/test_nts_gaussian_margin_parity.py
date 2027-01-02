"""Synthetic-only frozen NTS decoder parity for conditional margin risk.

Noise is stipulated in normalized tangent coordinates, not raw EEG. This
checks the decision algebra, not the plausibility of a Gaussian noise model.
"""
import unittest

import numpy as np

from tests.gaussian_margin_risk import gaussian_flip_bounds


def run():
    from tools.spd_decision_preservation.audit import fit_decoder
    rng = np.random.default_rng(93)
    train = np.array([np.diag([np.exp(v), 1.]) for v in (-1., -1., 1., 1.)])
    model = fit_decoder(train, ['a', 'a', 'b', 'b'], ['p0', 'p1', 'p2', 'p3'],
                        decoder_id='margin-risk-parity', channel_ids=['a', 'b'],
                        reference='synthetic', covariance_units='synthetic-unit', kind='airm')
    raw = np.array([np.diag([np.exp(v), 1.]) for v in (.01, .1, .5, 1.)])
    coordinates = model._map.transform(raw)
    if model._halved:
        coordinates *= .5
    coordinates = (coordinates-model._origin)/model._span
    covariance = np.eye(coordinates.shape[1])*.01
    noise = rng.multivariate_normal(np.zeros(coordinates.shape[1]), covariance, size=100000)
    rows = []
    for point, cov in zip(coordinates, raw):
        r = gaussian_flip_bounds(point, model._centers, np.zeros(len(point)), covariance,
                                 scale=model._scale)
        actual = model.distances(cov[None])[0]
        assert r['winner'] == int(np.argmin(actual))
        wins = np.argmin(np.sum((point+noise[:, None, :]-model._centers[None, :, :])**2, axis=2), axis=1)
        observed = float(np.mean(wins != r['winner']))
        assert r['flip_lower']-.006 <= observed <= r['flip_upper']+.006
        rows.append({'flip_lower': r['flip_lower'], 'flip_upper': r['flip_upper'],
                     'simulated_flip_rate': observed})
    return {'rows': rows, 'draws_per_row': len(noise), 'scientific_pass': False,
            'mode': 'SYNTHETIC_NORMALIZED_TANGENT_NOISE_ONLY'}



class GaussianMarginParityTest(unittest.TestCase):
    def test_synthetic_noise_risk(self):
        result = run()
        self.assertEqual(len(result["rows"]), 4)
        self.assertFalse(result["scientific_pass"])

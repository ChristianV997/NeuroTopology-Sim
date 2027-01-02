"""Synthetic-only parity against a caller-selected local NTS checkout.

Run with NumPy available. No repository changes or recordings are required.
"""
import unittest

import numpy as np

from tests.spd_tangent_lipschitz import tangent_bound
from tests.centroid_margin_transfer import margin_audit


def run():
    from tools.spd_decision_preservation.audit import fit_decoder
    rng = np.random.default_rng(1729)

    def make(n):
        a = rng.normal(size=(n, 4, 4))
        x = a @ a.swapaxes(-1, -2) + .5*np.eye(4)
        return (x+x.swapaxes(-1, -2))/2

    train, test = make(12), make(20)
    perturbed = test + .02*np.eye(4)
    model = fit_decoder(train, ['a', 'b']*6, [f'train-{i}' for i in range(12)],
                        decoder_id='synthetic-parity', channel_ids=['a', 'b', 'c', 'd'],
                        reference='synthetic-reference', covariance_units='synthetic-unit', kind='airm')
    # Match the decoder's actual internal normalized coordinates and class scale.
    x, y = model._map.transform(test), model._map.transform(perturbed)
    if model._halved:
        x, y = x*.5, y*.5
    x, y = (x-model._origin)/model._span, (y-model._origin)/model._span
    max_error = 0.
    sufficient = flips = 0
    for i in range(len(x)):
        r = margin_audit(x[i], y[i], model._centers, model._scale)
        d0, d1 = model.distances(test[i:i+1])[0], model.distances(perturbed[i:i+1])[0]
        k = r['winner']
        assert k == int(np.argmin(d0)) and r['reconstructed_winner'] == int(np.argmin(d1))
        for row in r['rivals']:
            j = row['rival']
            max_error = max(max_error, abs(row['margin']-(d0[j]-d0[k])),
                            abs(row['remaining_margin']-(d1[j]-d1[k])))
        sufficient += r['status'] == 'SUFFICIENT_MARGIN'
        flips += r['observed_flip']
    ref = model._map.reference
    bounds = [tangent_bound(a, b, ref) for a, b in zip(test, perturbed)]
    assert max_error < 1e-9
    assert all(v['tangent_delta'] <= v['whitened_bound'] + 1e-9 for v in bounds)
    # A controlled boundary crossing is essential: random fixtures with no
    # flips cannot test the failure side of the decision contract.
    train2 = np.array([np.diag([np.exp(v), 1.]) for v in (-1., -1., 1., 1.)])
    model2 = fit_decoder(train2, ['a', 'a', 'b', 'b'], ['p0', 'p1', 'p2', 'p3'],
                         decoder_id='boundary-parity', channel_ids=['a', 'b'],
                         reference='synthetic-reference', covariance_units='synthetic-unit', kind='airm')
    pair = np.array([np.diag([np.exp(v), 1.]) for v in (.01, -.01)])
    coords = model2._map.transform(pair)
    if model2._halved:
        coords *= .5
    coords = (coords-model2._origin)/model2._span
    boundary = margin_audit(coords[0], coords[1], model2._centers, model2._scale)
    assert boundary['observed_flip'] and boundary['status'] == 'INCONCLUSIVE'
    assert model2.predict(pair)[0] != model2.predict(pair)[1]
    return dict(rows=len(test), max_margin_identity_error=max_error,
                sufficient_margin_rows=sufficient, observed_flips=flips,
                controlled_boundary_flip=boundary['observed_flip'],
                max_tangent_bound_excess=max(v['tangent_delta']-v['whitened_bound'] for v in bounds),
                scientific_pass=False, mode='SYNTHETIC_DIAGNOSTIC_FLOAT_ONLY')



class SPDDecoderParityTest(unittest.TestCase):
    def test_frozen_decoder_equation_parity(self):
        result = run()
        self.assertEqual(result["rows"], 20)
        self.assertTrue(result["controlled_boundary_flip"])
        self.assertFalse(result["scientific_pass"])

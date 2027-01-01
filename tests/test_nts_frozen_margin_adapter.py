import importlib.util
from pathlib import Path
import sys
import unittest
import numpy as np

# The optional local checkout is not fetched by tests.
from tests.nts_frozen_margin_adapter import frozen_margin_risk


class FrozenMarginAdapterTests(unittest.TestCase):
    def test_actual_decoder_and_laws(self):
        from tools.spd_decision_preservation.audit import fit_decoder
        train = np.array([np.diag([np.exp(v), 1.]) for v in (-1., -1., 1., 1.)])
        decoder = fit_decoder(train, ['a', 'a', 'b', 'b'], ['p0', 'p1', 'p2', 'p3'],
                              decoder_id='test', channel_ids=['a', 'b'], reference='synthetic',
                              covariance_units='unit', kind='airm')
        x = np.array([np.diag([np.exp(v), 1.]) for v in (.01, -.01, 1.)])
        dim = decoder._centers.shape[1]
        results = [frozen_margin_risk(decoder, x, np.zeros(dim), .01*np.eye(dim), law=law)
                   for law in ('gaussian', 'moments_only')]
        for result in results:
            self.assertFalse(result['scientific_pass'])
            self.assertEqual([r['winner'] for r in result['rows']], list(np.argmin(decoder.distances(x), axis=1)))
        for g, m in zip(results[0]['rows'], results[1]['rows']):
            self.assertLessEqual(m['flip_lower'], g['flip_upper']+1e-12)
            self.assertGreaterEqual(m['flip_upper']+1e-12, g['flip_lower'])

    def test_law_required(self):
        with self.assertRaises(ValueError):
            frozen_margin_risk(None, None, None, None, law='infer')

if __name__ == '__main__':
    unittest.main()

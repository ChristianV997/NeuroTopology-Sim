from pathlib import Path
import sys
import unittest
import numpy as np
from tests.nts_airm_margin_adapter import airm_margin_bounds



class AirmAdapterTests(unittest.TestCase):
    def test_actual_decoder(self):
        from tools.spd_decision_preservation.audit import fit_decoder
        x = np.array([np.diag([np.exp(v), 1.]) for v in (-1., -1., 1., 1.)])
        dec = fit_decoder(x, ['a', 'a', 'b', 'b'], ['p0', 'p1', 'p2', 'p3'],
                          decoder_id='test', channel_ids=['a', 'b'], reference='synthetic',
                          covariance_units='unit', kind='airm')
        kw = dict(channel_ids=['a', 'b'], reference='synthetic', covariance_units='unit',
                  measured_row_ids=['r0', 'r1'], reconstructed_row_ids=['r0', 'r1'])
        s = np.array([np.diag([np.exp(v), 1.]) for v in (.5, .01)])
        t = np.array([np.diag([np.exp(v), 1.]) for v in (.49, -.01)])
        result = airm_margin_bounds(dec, s, t, **kw)['rows']
        self.assertEqual(result[0]['status'], 'SUFFICIENT_MARGIN_FLOAT')
        self.assertFalse(result[0]['observed_flip'])
        self.assertEqual(result[1]['status'], 'INCONCLUSIVE')
        self.assertTrue(result[1]['observed_flip'])
        with self.assertRaises(ValueError):
            airm_margin_bounds(dec, s, t, **dict(kw, channel_ids=['b', 'a']))
        with self.assertRaises(ValueError):
            airm_margin_bounds(dec, s, t, **dict(kw, reconstructed_row_ids=['r1', 'r0']))

if __name__ == '__main__':
    unittest.main()

"""Synthetic parity with the existing NTS Gaussian CMI port (no real data)."""
import unittest

import numpy as np
from tests.conditional_gaussian_spectrum import conditional_spectrum


def run():
    from sciencer_d.diagnostics.observability_ports import present_state_predictive_dependence
    rng = np.random.default_rng(59)
    errors = []
    for _ in range(20):
        x = rng.normal(size=(4, 300))
        x[1, 1:] += .5*x[0, :-1] + .4*x[2, :-1]
        out = present_state_predictive_dependence(x, .01, [0, 1], (1,))
        joint = np.vstack((x[:2, 1:], x[2:, :-1], x[:2, :-1]))
        spectrum = conditional_spectrum(np.cov(joint, bias=True), 2, 2)
        errors.append(abs(out['lags'][0]['gaussian_plugin_cmi_nats']
                          - spectrum['gaussian_cmi_nats']))
    if max(errors) > 1e-10:
        raise AssertionError('CMI parity failed')
    return {'synthetic_windows': len(errors), 'max_cmi_difference_nats': max(errors),
            'scientific_pass': False, 'mode': 'SYNTHETIC_DIAGNOSTIC_FLOAT_ONLY'}



class ConditionalInformationParityTest(unittest.TestCase):
    def test_gaussian_cmi_matches_conditional_spectrum(self):
        result = run()
        self.assertEqual(result["synthetic_windows"], 20)
        self.assertFalse(result["scientific_pass"])

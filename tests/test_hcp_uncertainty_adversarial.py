import unittest

import numpy as np

from tools.hcp_connectomics.uncertainty import paired_family_interval, summarize_score


class AdversarialFamilyIntervalTests(unittest.TestCase):
    def test_invalid_identity_is_contract_error(self):
        for people in ([[]], [{}], [None], [''], ['unknown'], [' p']):
            with self.subTest(people=people), self.assertRaises(ValueError):
                paired_family_interval(people, ['f'], [1.], [0.])
        with self.assertRaises(ValueError):
            paired_family_interval(None, ['f'], [1.], [0.])

    def test_invalid_losses_and_configuration(self):
        for a, b in (([float('inf')], [0]), ([0], [-1]),
                     (np.ma.array([1.], mask=[True]), [0]),
                     (np.array([2**53 + 1], dtype=np.int64), [0])):
            with self.subTest(a=a), self.assertRaises(ValueError):
                paired_family_interval(['p'], ['f'], a, b)
        for kwargs in ({'draws': True}, {'seed': -1}, {'confidence': float('nan')},
                       {'min_families': 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                paired_family_interval(['p'], ['f'], [1], [0], **kwargs)

    def test_paired_family_resampling_and_abstention(self):
        args = (['p0', 'p1', 'p2'], ['f0', 'f0', 'f1'], [3., 3., 0.], [1., 1., 1.])
        result = paired_family_interval(*args, draws=200, min_families=2)
        self.assertAlmostEqual(result['mean_difference'], 1.)
        self.assertEqual(result['interval'], [-1., 2.])
        self.assertFalse(result['scientific_pass'])
        self.assertFalse(result['identity_verified'])
        self.assertIsNone(paired_family_interval(*args)['interval'])

    def test_summary_keeps_paired_rows(self):
        score = {'participants': [dict(participant='p', family='f', mse={'ordinary_ridge': 1., 'other': 0.}),
                                  dict(participant='p', family='g', mse={'ordinary_ridge': 1., 'other': 0.})]}
        with self.assertRaises(ValueError):
            summarize_score(score)

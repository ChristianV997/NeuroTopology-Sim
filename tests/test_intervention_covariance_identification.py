import unittest
from tools.intervention_covariance_identification import example


class CovarianceIdentificationTests(unittest.TestCase):
    def test_distinct_and_shared_variance_ratios(self):
        e = example()
        self.assertTrue(e["eigensystem_matches"])
        self.assertTrue(e["drift_matches_latent_shift"])
        self.assertEqual(e["isotropic_shift"], e["rotated_isotropic_shift"])
        self.assertNotEqual(e["shifted"], e["rotated_distinct_shift"])

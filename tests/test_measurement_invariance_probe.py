import unittest
from fractions import Fraction as F
from tools.measurement_invariance_probe import observed_rate, recover_rate, sign_reversal


class MeasurementInvarianceTests(unittest.TestCase):
    def test_sign_reversal(self):
        out = sign_reversal()
        self.assertEqual(out["latent_difference"], F(-1,10))
        self.assertEqual(out["reported_difference"], F(13,100))

    def test_calibrated_roundtrip(self):
        for p in (F(0), F(1,5), F(1)):
            for s, f in ((F(9,10), F(1,10)), (F(1,5), F(4,5))):
                self.assertEqual(recover_rate(observed_rate(p,s,f),s,f), p)

    def test_no_information_and_incompatibility(self):
        with self.assertRaises(ValueError):
            recover_rate(.5, .5, .5)
        with self.assertRaises(ValueError):
            recover_rate(.9, .7, .1)
        with self.assertRaises(ValueError):
            observed_rate(2, .8, .2)

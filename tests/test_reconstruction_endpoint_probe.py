import unittest
from tools.reconstruction_endpoint_probe import experiment


class ReconstructionEndpointTests(unittest.TestCase):
    def test_mse_ranking_can_reverse_task_ranking(self):
        r = experiment()
        a, b = r["nuisance_first"], r["signal_first"]
        self.assertLess(a["missing_channel_mse"], b["missing_channel_mse"])
        self.assertLess(a["accuracy"], b["accuracy"])
        self.assertEqual(a["prediction_change_rate"], 0.5)
        self.assertEqual(b["prediction_change_rate"], 0)


if __name__ == "__main__":
    unittest.main()

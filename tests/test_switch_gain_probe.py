import unittest
from tools.switch_gain_probe import trajectory, squared_error, example


class SwitchGainTests(unittest.TestCase):
    def test_switch_separates_restricted_not_dynamic_gain(self):
        result = example()
        self.assertGreater(result["restricted_immediate_error"], 0)
        self.assertEqual(result["dynamic_gain_error"], 0)

    def test_static_and_rate_one_coincide(self):
        self.assertEqual(trajectory([1, 2, 1], 0, 1), trajectory([1, 2, 1], 0))

    def test_invalid_inputs(self):
        for targets, rate in (([], .5), ([float("nan")], .5), ([1], 0), ([1], 2)):
            with self.assertRaises(ValueError):
                trajectory(targets, 0, rate)
        with self.assertRaises(ValueError):
            squared_error([1], [])

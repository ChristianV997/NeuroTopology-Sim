import unittest
from fractions import Fraction as F
from controlled_equivalence_probe import compare, delayed_example, probability


class ControlledEquivalenceTests(unittest.TestCase):
    def test_passive_equivalence_but_delayed_intervention_differs(self):
        k, s, t = delayed_example()
        passive = {"wait": k["wait"]}
        self.assertTrue(compare(passive, s, passive, t)["equivalent"])
        result = compare(k, s, k, t)
        self.assertFalse(result["equivalent"])
        self.assertNotEqual(result["probability_a"], result["probability_b"])
        self.assertEqual(len(result["word"]), 2)

    def test_equivalent_different_state_dimensions(self):
        a = {"a": {0: [[1]], 1: [[0]]}}
        b = {"a": {0: [[F(1, 2), F(1, 2)], [0, 1]], 1: [[0, 0], [0, 0]]}}
        self.assertTrue(compare(a, [1], b, [1, 0])["equivalent"])

    def test_probability_and_invalid_normalization(self):
        k, s, _ = delayed_example()
        self.assertEqual(probability(k, s, (("wait", 0), ("probe", 1))), 1)
        with self.assertRaises(ValueError):
            compare({"a": {0: [[F(1, 2)]]}}, [1], {"a": {0: [[1]]}}, [1])

    def test_mismatched_alphabet_rejected(self):
        with self.assertRaises(ValueError):
            compare({"a": {0: [[1]]}}, [1], {"b": {0: [[1]]}}, [1])

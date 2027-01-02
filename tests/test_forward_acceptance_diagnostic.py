import importlib.util
from fractions import Fraction as F
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "research/consolidation_2026-12/forward_acceptance_diagnostic.py"
spec = importlib.util.spec_from_file_location("forward_acceptance_diagnostic", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
acceptance = module.acceptance_probabilities


class ForwardAcceptanceTests(unittest.TestCase):
    def test_branching_and_missing_mass(self):
        rows = [{1: F(1, 2), 2: F(1, 4)}, {3: F(1, 2)}, {}, {}]
        self.assertEqual(acceptance(rows, [0, 0, 0, 1]),
                         (F(1, 4), F(1, 2), 0, 1))

    def test_invalid_contract(self):
        for rows, rewards in [([{0: 1}], [0]), ([{1: 2}, {}], [0, 1]),
                              ([{1: 1}, {}], [1, 1]), ([{}], [0.0]),
                              ([{1: -1}, {}], [0, 1])]:
            with self.assertRaises(ValueError):
                acceptance(rows, rewards)

    def test_exact_reward_identity(self):
        rows = [{1: F(1, 3), 2: F(2, 3)}, {2: F(3, 5)}, {}]
        p = acceptance(rows, [0, 0, 1])
        for i, row in enumerate(rows):
            self.assertEqual(p[i], int(i == 2) + sum(w*p[j] for j, w in row.items()))

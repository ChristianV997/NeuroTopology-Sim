import unittest
from tools.noncommuting_word_fixture import commutator


class WordTests(unittest.TestCase):
    def test_matrix_units(self):
        a, b = ((0, 1), (0, 0)), ((0, 0), (1, 0))
        self.assertEqual(commutator(a, b), ((1, 0), (0, -1)))
        self.assertEqual(commutator(a, b, 2), ((1, 0), (0, 1)))
        self.assertEqual(commutator(a, a), ((0, 0), (0, 0)))

    def test_composite_rejected(self):
        with self.assertRaises(ValueError):
            commutator(((1, 0), (0, 1)), ((1, 0), (0, 1)), 4)

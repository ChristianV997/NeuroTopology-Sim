import unittest
from koopman_gram_diagnostic import centered_lag_gram


class GramTests(unittest.TestCase):
    def test_common_window(self):
        gram = centered_lag_gram((1., -1., 1., -1., 1.), (0, 1))
        self.assertEqual(gram, ((1., -1.), (-1., 1.)))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            centered_lag_gram((1., 2.), (0, 2))
        with self.assertRaises(ValueError):
            centered_lag_gram((1., float('nan'), 2.), (0,))

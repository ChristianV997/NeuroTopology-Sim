import unittest
from crossed_sdt_bounds import crossed_envelope


class CrossedBoundsTests(unittest.TestCase):
    def test_stimulus_floor(self):
        cell = (80, 20, 0)
        small = crossed_envelope([[cell] for _ in range(10)])
        many_people = crossed_envelope([[cell] for _ in range(1000)])
        self.assertEqual(small, (0., 1.))
        self.assertEqual(many_people, (0., 1.))
        many_stimuli = crossed_envelope([[cell]*1000 for _ in range(100)])
        self.assertGreater(many_stimuli[0], 0.5)
        self.assertLess(many_stimuli[1], 1.)

    def test_missing_and_invalid(self):
        unknown = [[(0, 0, 5)]*100 for _ in range(100)]
        self.assertEqual(crossed_envelope(unknown), (0., 1.))
        for cells in ([], [[]], [[(1, 0, 0)], []], [[(0, 0, 0)]]):
            with self.assertRaises(ValueError): crossed_envelope(cells)

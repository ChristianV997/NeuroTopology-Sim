import unittest

from tools.behavioral_measurement.attrition import factorial_attrition
from tools.behavioral_measurement.factorial import FactorialAssignment
from tools.behavioral_measurement.prospective import ObservedEndpoint


def assignment(unit, report=False, confidence=False):
    return FactorialAssignment(unit, report, confidence, True, 1.)


def outcome(unit, value):
    return ObservedEndpoint(value, 2., 3., unit)


class FactorialAttritionTests(unittest.TestCase):
    def test_nonrandom_missingness_remains_in_cell_denominator(self):
        roster = [assignment("a"), assignment("b"), assignment("c", True),
                  assignment("d", True, True)]
        records = [(roster[0], outcome("a", 1.)), (roster[1], None),
                   (roster[2], outcome("c", 0.)), (roster[3], None)]
        cells = factorial_attrition(records, assignment_roster=roster)
        self.assertEqual((cells[0].assigned, cells[0].observed, cells[0].missing), (2, 1, 1))
        self.assertEqual(cells[0].mean_completion_bounds, (.5, 1.))
        self.assertEqual(cells[3].mean_completion_bounds, (0., 1.))
        self.assertEqual(cells[3].missing_fraction, 1.)

    def test_absent_cell_is_undefined(self):
        a = assignment("a")
        cells = factorial_attrition([(a, outcome("a", .2))], assignment_roster=[a])
        self.assertEqual(cells[1].assigned, 0)
        self.assertIsNone(cells[1].missing_fraction)
        self.assertIsNone(cells[1].mean_completion_bounds)

    def test_roster_cannot_drop_or_relabel_missing_units(self):
        a, b = assignment("a"), assignment("b", True)
        for records in ([(a, None)], [(a, None), (a, None)],
                        [(a, None), (assignment("b"), None)],
                        [(a, outcome("b", .5)), (b, None)]):
            with self.assertRaises(ValueError):
                factorial_attrition(records, assignment_roster=[a, b])
        with self.assertRaises(ValueError):
            factorial_attrition([(a, None)], assignment_roster=[a, a])
        with self.assertRaises(ValueError):
            factorial_attrition([(a, None)], assignment_roster=None)

    def test_signed_contrast_uses_opposing_completion_endpoints(self):
        from tools.behavioral_measurement.factorial import assigned_factorial_contrasts
        roster = [assignment("a"), assignment("b", True), assignment("c", False, True),
                  assignment("d", True, True)]
        records = [(roster[0], outcome("a", 1.)), (roster[1], None),
                   (roster[2], outcome("c", 0.)), (roster[3], outcome("d", 1.))]
        result = assigned_factorial_contrasts(records, endpoint="common", assignment_roster=roster)
        self.assertEqual(result.report.assigned_bounds, (0., .5))
        self.assertEqual(result.interaction.assigned_bounds, (1., 2.))


if __name__ == "__main__":
    unittest.main()

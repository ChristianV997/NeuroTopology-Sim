import unittest

from tools.behavioral_measurement.guarded_transfer import PairAssignment, PairRecord
from tools.behavioral_measurement.paired_roster import reconcile_paired_roster


class PairedRosterTests(unittest.TestCase):
    def setUp(self):
        self.roster = [PairAssignment("a", False), PairAssignment("b", True)]
        self.rows = [PairRecord("a", False), PairRecord("b", True)]

    def test_reorders_to_roster_without_changing_records(self):
        self.assertEqual(reconcile_paired_roster(reversed(self.rows), iter(self.roster)),
                         tuple(self.rows))

    def test_rejects_omitted_duplicate_unexpected_and_relabeled(self):
        for rows in (self.rows[:1], self.rows + self.rows[:1],
                     self.rows + [PairRecord("c", False)],
                     [PairRecord("a", True), self.rows[1]],
                     [PairRecord("a", 0), self.rows[1]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                reconcile_paired_roster(rows, self.roster)

    def test_rejects_invalid_independent_roster(self):
        for roster in (None, [], self.roster * 2, [PairAssignment(" a", False)],
                       [PairAssignment("a", 0)]):
            with self.subTest(roster=roster), self.assertRaises(ValueError):
                reconcile_paired_roster(self.rows, roster)

    def test_does_not_validate_outcome_or_opportunity(self):
        rows = [PairRecord("a", False), PairRecord("b", True)]
        self.assertEqual(reconcile_paired_roster(rows, self.roster), tuple(rows))


if __name__ == "__main__":
    unittest.main()

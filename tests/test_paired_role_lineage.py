"""Synthetic role-lineage checks; no participant data."""
from dataclasses import replace
import unittest
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from tools.paired_role_lineage import main

from tools.behavioral_measurement.guarded_transfer import Counts, RoleCounts, PairAssignment, Protocol
from tools.behavioral_measurement.paired_inference import paired_no_pretest_bounds
from tools.paired_role_lineage import RoleAssignment, RoleObservation, RolePayload, bind_role_observations


def fixture():
    c = Counts(1, 0)
    d = Counts(0, 1)
    controller = RoleCounts(c, d, c, d)
    replay = RoleCounts(d, c, d, c)
    roster = [RoleAssignment("p1", False, "u1", "u2"),
              RoleAssignment("p2", True, "u3", "u4")]
    rows = [RoleObservation("p1", False, "u1", "u2", RolePayload("p1", "u1", controller),
                           RolePayload("p1", "u2", replay)),
            RoleObservation("p2", True, "u3", "u4")]
    return roster, rows


class RoleLineageTests(unittest.TestCase):
    def test_order_and_counts_preserved(self):
        roster, rows = fixture()
        result = bind_role_observations(reversed(rows), assignment_roster=roster)
        self.assertEqual([r.pair_id for r in result], ["p1", "p2"])
        self.assertEqual(result[0].controller, rows[0].controller.counts)
        self.assertIsNone(result[1].controller)

    def test_role_swap_rejected_even_with_correct_pair_id(self):
        roster, rows = fixture()
        swapped = replace(rows[0], controller_id="u2", replay_id="u1",
                          controller=rows[0].replay, replay=rows[0].controller)
        with self.assertRaises(ValueError):
            bind_role_observations([swapped, rows[1]], assignment_roster=roster)

    def test_payload_swap_with_unchanged_role_labels_rejected(self):
        roster, rows = fixture()
        swapped = replace(rows[0], controller=rows[0].replay, replay=rows[0].controller)
        with self.assertRaises(ValueError):
            bind_role_observations([swapped, rows[1]], assignment_roster=roster)

    def test_foreign_pair_payload_rejected(self):
        roster, rows = fixture()
        foreign = replace(rows[0].controller, pair_id="p2")
        with self.assertRaises(ValueError):
            bind_role_observations([replace(rows[0], controller=foreign), rows[1]],
                                   assignment_roster=roster)

    def test_incomplete_or_duplicate_records_rejected(self):
        roster, rows = fixture()
        for bad in (rows[:1], rows + rows[:1], [replace(rows[0], pair_id="other"), rows[1]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bind_role_observations(bad, assignment_roster=roster)

    def test_cross_pair_participant_reuse_rejected(self):
        roster, rows = fixture()
        roster[1] = replace(roster[1], controller_id="u1")
        with self.assertRaises(ValueError):
            bind_role_observations(rows, assignment_roster=roster)

    def test_assignment_and_no_pretest_view_preserved(self):
        roster, rows = fixture()
        for bad in (replace(rows[0], pretested=True),
                    replace(rows[0], controller=None),
                    replace(rows[0], controller_id=" u1")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bind_role_observations([bad, rows[1]], assignment_roster=roster)
        with self.assertRaises(ValueError):
            bind_role_observations([rows[0], replace(rows[1], controller=rows[0].controller)],
                                   assignment_roster=roster)
        with self.assertRaises(ValueError):
            bind_role_observations(rows, assignment_roster=None)



class PairedRoleCLITests(unittest.TestCase):
    def document(self):
        from dataclasses import asdict
        roster, rows = fixture()
        return {"synthetic_only": True, "assignment_roster": [asdict(a) for a in roster],
                "observations": [asdict(r) for r in rows],
                "protocol": dict(signal=1, noise=1, valued=1, devalued=1),
                "p_pretest": .5, "assignment_design": "independent_bernoulli_pairs",
                "role_design": "independent_fair_pair_coins",
                "opportunities_defined_under_all_roles": True}

    def invoke(self, raw):
        from types import SimpleNamespace
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(raw))), redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--synthetic-paired-no-pretest"])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_explicit_cli_preserves_full_roster(self):
        code, out, err = self.invoke(json.dumps(self.document()).encode())
        self.assertEqual((code, err), (0, ""))
        result = json.loads(out)
        self.assertFalse(result["scientific_pass"])
        self.assertEqual(result["diagnostic"]["n_pairs"], 2)

    def test_rejects_non_synthetic_duplicate_keys_and_incomplete_roster(self):
        d = self.document()
        d["synthetic_only"] = False
        e = self.document()
        e["observations"].pop()
        for raw in (json.dumps(d).encode(), json.dumps(e).encode(),
                    b'{"synthetic_only":true,"synthetic_only":false}'):
            code, out, err = self.invoke(raw)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("rejected", err)


class StackedOpportunityTests(unittest.TestCase):
    def evaluate(self, roster, rows):
        records = bind_role_observations(rows, assignment_roster=roster)
        return paired_no_pretest_bounds(
            records, Protocol(1, 1, 1, 1), .5,
            assignment_design="independent_bernoulli_pairs",
            role_design="independent_fair_pair_coins",
            opportunities_defined_under_all_roles=True,
            assignment_roster=[PairAssignment(a.pair_id, a.pretested) for a in roster])

    def test_pretested_pair_remains_in_full_denominator(self):
        roster, rows = fixture()
        result = self.evaluate(roster, rows)
        self.assertEqual((result["n_pairs"], result["n_no_pretest"]), (2, 1))
        with self.assertRaises(ValueError):
            self.evaluate(roster, rows[:1])

    def test_missing_and_unavailable_are_distinct(self):
        roster, rows = fixture()
        payload = rows[0].controller
        missing = replace(payload.counts, hits=Counts(0, 0, missing=1))
        rows[0] = replace(rows[0], controller=replace(payload, counts=missing))
        result = self.evaluate(roster, rows)
        self.assertIsNotNone(result["sensitivity_rate_box"])
        unavailable = replace(missing, hits=Counts(0, 0, unavailable=1))
        rows[0] = replace(rows[0], controller=replace(payload, counts=unavailable))
        result = self.evaluate(roster, rows)
        self.assertEqual(result["sensitivity_status"], "ABSTAIN_OPPORTUNITY")
        self.assertIsNone(result["sensitivity_rate_box"])
        self.assertIsNotNone(result["valued_contrast_bounds"])

    def test_no_no_pretest_pairs_abstains(self):
        roster, rows = fixture()
        roster[0] = replace(roster[0], pretested=True)
        rows[0] = replace(rows[0], pretested=True, controller=None, replay=None)
        result = self.evaluate(roster, rows)
        self.assertEqual((result["n_pairs"], result["n_no_pretest"]), (2, 0))
        self.assertIsNone(result["valued_contrast_bounds"])
        self.assertEqual(result["dprime_lower"], float("-inf"))


if __name__ == "__main__":
    unittest.main()

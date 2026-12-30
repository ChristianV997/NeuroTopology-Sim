"""Synthetic contract tests for the independent #567 split/clock guard."""
import random
import runpy
import unittest
from dataclasses import replace
from itertools import repeat
from pathlib import Path
from unittest.mock import patch

from tools.rival_identifiability.sequential_recovery import (
    Policy, SplitDeclaration, evaluate, simulate,
)
from tools.rival_identifiability.sequential_split_guard import (
    ClockContract, ClockTick, MAX_TRIALS, SourceSpan, evaluate_guarded,
)


def fixture():
    settings = dict(participants=6, steps=4, truth=Policy("fixed", 2, .05, .3),
                    hazard=.2, reliability=.8)
    train = simulate(random.Random(1), prefix="train", **settings)
    test = simulate(random.Random(2), prefix="test", **settings)

    def metadata(rows, offset):
        aliases = sorted({r.participant for r in rows})
        spans = {p: SourceSpan("person/" + p, "trajectory/" + p, offset, offset + 4)
                 for p in aliases}
        clocks = {p: tuple(ClockTick(offset + i, 10 + i, 10.5 + i, i == 0)
                           for i in range(4)) for p in aliases}
        return spans, clocks

    ts, tc = metadata(train, 20)
    es, ec = metadata(test, 30)
    split = SplitDeclaration("train-stream", "test-stream",
                             {p: s.trajectory_id for p, s in ts.items()},
                             {p: s.trajectory_id for p, s in es.items()}, True)
    options = dict(split=split, train_sources=ts, test_sources=es, train_clocks=tc,
                   test_clocks=ec, clock_contract=ClockContract("immediate", "unit"),
                   hazard=.2, reliability=.8, bootstrap=100)
    return train, test, options


class SequentialSplitGuardTests(unittest.TestCase):
    def test_round6_discovery_selects_guard_pair(self):
        root = Path(__file__).resolve().parents[1]
        registry = runpy.run_path(str(root / ".github/workflows/round6_experimental_tests.py"))
        source = "tools/rival_identifiability/sequential_split_guard.py"
        test = "tests/test_sequential_split_guard.py"
        component = "sequential_split_identity_guard"
        for changed in ({source}, {test}, {source, test}):
            with self.subTest(changed=changed):
                self.assertEqual(registry["select_components"](changed), [component])
                self.assertEqual(registry["_unmapped_candidate_paths"](changed), [])
                result = registry["inspect_component"](component, root, changed)
                self.assertEqual(result["status"], "READY_TO_RUN")
                self.assertEqual(result["tests_to_run"], [test])

    def assert_rejected_before_scoring(self, train, test, options, message):
        with patch("tools.rival_identifiability.sequential_split_guard.evaluate") as scorer:
            with self.assertRaisesRegex(ValueError, message):
                evaluate_guarded(train, test, **options)
            scorer.assert_not_called()

    def test_valid_delegation_and_order_invariance(self):
        train, test, options = fixture()
        expected = evaluate(train, test, split=options["split"], hazard=.2,
                            reliability=.8, bootstrap=100)
        actual = evaluate_guarded(train[::-1], test[::-1], **options)
        self.assertEqual(actual.pop("source_identity_validation"), "DECLARED_METADATA_ONLY")
        self.assertEqual(actual.pop("clock_validation"), "IMMEDIATE_UNIT_DECLARED")
        self.assertEqual(actual, expected)

    def test_shared_person_with_distinct_sessions_and_aliases(self):
        train, test, options = fixture()
        alias = "test-0000"
        options["test_sources"][alias] = replace(
            options["test_sources"][alias], person_id=options["train_sources"]["train-0000"].person_id)
        self.assert_rejected_before_scoring(train, test, options, "same source person")

    def test_shared_person_within_split_rejected(self):
        train, test, options = fixture()
        options["train_sources"]["train-0001"] = replace(
            options["train_sources"]["train-0001"], person_id=options["train_sources"]["train-0000"].person_id)
        self.assert_rejected_before_scoring(train, test, options, "same source person")

    def test_normalized_source_and_stream_aliases_rejected(self):
        for field in ("person_id", "trajectory_id", "stream"):
            for spelling in ("case", "width"):
                with self.subTest(field=field, spelling=spelling):
                    train, test, options = fixture()
                    original = ("stream/train" if field == "stream" else
                                getattr(options["train_sources"]["train-0000"], field))
                    alias_id = (original.upper() if spelling == "case" else
                                "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c
                                        for c in original))
                    if field == "stream":
                        options["split"] = replace(options["split"], train_stream=original,
                                                   test_stream=alias_id)
                    else:
                        alias = "test-0000"
                        span = replace(options["test_sources"][alias], **{field: alias_id})
                        options["test_sources"][alias] = span
                        options["split"].test_trajectories[alias] = span.trajectory_id
                    self.assert_rejected_before_scoring(train, test, options, "ambiguous")

    def test_overlapping_and_reused_trajectory_intervals(self):
        for start, message in ((22, "overlapping source"), (24, "source trajectory reused")):
            with self.subTest(start=start):
                train, test, options = fixture()
                alias = "test-0000"
                span = replace(options["test_sources"][alias],
                               trajectory_id=options["train_sources"]["train-0000"].trajectory_id,
                               start=start, stop=start + 4)
                options["test_sources"][alias] = span
                options["test_clocks"][alias] = tuple(
                    ClockTick(start + i, 10 + i, 10.5 + i, i == 0) for i in range(4))
                options["split"].test_trajectories[alias] = span.trajectory_id
                self.assert_rejected_before_scoring(train, test, options, message)

    def test_clock_delay_gap_reset_and_source_shift(self):
        mutations = (
            (1, dict(feedback_tick=12.0), "invalid clock"),
            (1, dict(feedback_tick=11.0), "invalid clock"),
            (1, dict(feedback_tick=float("nan")), "invalid clock"),
            (1, dict(reset_before=True), "invalid clock"),
            (0, dict(reset_before=False), "invalid clock"),
            (1, dict(source_step=999), "invalid clock"),
            (1, dict(choice_tick=12, feedback_tick=12.5), "unit transitions"),
        )
        for index, change, message in mutations:
            with self.subTest(change=change):
                train, test, options = fixture()
                ticks = list(options["test_clocks"]["test-0000"])
                ticks[index] = replace(ticks[index], **change)
                options["test_clocks"]["test-0000"] = ticks
                self.assert_rejected_before_scoring(train, test, options, message)

    def test_incomplete_or_unbound_metadata_and_contract(self):
        for case in ("missing", "binding", "span", "clock", "contract"):
            with self.subTest(case=case):
                train, test, options = fixture()
                alias = "test-0000"
                if case == "missing":
                    del options["test_sources"][alias]
                elif case == "binding":
                    options["split"].test_trajectories[alias] = "other"
                elif case == "span":
                    options["test_sources"][alias] = replace(options["test_sources"][alias], stop=99)
                elif case == "clock":
                    options["test_clocks"][alias] = options["test_clocks"][alias][1:]
                else:
                    options["clock_contract"] = ClockContract("delayed", "unit")
                self.assert_rejected_before_scoring(train, test, options, "roster|span|clock|contract")

    def test_bounded_inputs_and_noncanonical_trials(self):
        train, test, options = fixture()
        self.assert_rejected_before_scoring(repeat(train[0], MAX_TRIALS + 1), test, options, "limit")
        self.assert_rejected_before_scoring([replace(train[0], participant=" bad ")], test,
                                            options, "noncanonical")
        options["bootstrap"] = 10_001
        self.assert_rejected_before_scoring(train, test, options, "bootstrap")


if __name__ == "__main__":
    unittest.main()

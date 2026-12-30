import math
import random
import runpy
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path

from tools.rival_identifiability.sequential_recovery import (
    Policy, SplitDeclaration, Trial, evaluate as evaluate_raw, fit, forecasts,
    run_recovery, simulate, synthetic_split,
)


def declaration(train, test):
    # Explicit fixture provenance; not a general-purpose independence checker.
    return SplitDeclaration('fixture-train', 'fixture-test',
                            {r.participant.strip(): 'train/' + r.participant.strip() for r in train},
                            {r.participant.strip(): 'test/' + r.participant.strip() for r in test}, True)


def evaluate(train, test, **kwargs):
    return evaluate_raw(train, test, split=declaration(train, test), **kwargs)


def chance_split(seed, train_participants=24, test_participants=16, steps=40):
    # Pure chance: choices and evidence are independent fair coins, so no
    # sequential policy has a true advantage over the no-update control.
    rng = random.Random(seed)

    def generate(prefix, count):
        return [Trial(f'{prefix}-{i:04d}', t, rng.randrange(2), rng.randrange(2))
                for i in range(count) for t in range(steps)]

    train, test = generate('train', train_participants), generate('test', test_participants)
    streams = f'chance-{seed}-train', f'chance-{seed}-test'
    origins = ({f'train-{i:04d}': f'{streams[0]}/{i}' for i in range(train_participants)},
               {f'test-{i:04d}': f'{streams[1]}/{i}' for i in range(test_participants)})
    return train, test, SplitDeclaration(streams[0], streams[1], *origins, True)


class SequentialRecoveryTests(unittest.TestCase):
    def test_round6_discovery_binds_only_the_sequential_pair(self):
        root = Path(__file__).resolve().parents[1]
        helper = runpy.run_path(str(root / '.github/workflows/round6_experimental_tests.py'))
        source = 'tools/rival_identifiability/sequential_recovery.py'
        test = 'tests/test_sequential_recovery.py'
        component = 'sequential_rival_recovery'
        self.assertEqual(helper['COMPONENT_OWNER_PRS'][component], (567,))
        for changed in ({source}, {test}, {source, test}):
            with self.subTest(changed=changed):
                self.assertEqual(helper['select_components'](changed), [component])
                self.assertEqual(helper['_unmapped_candidate_paths'](changed), [])
                result = helper['inspect_component'](component, root, changed)
                self.assertEqual(result['status'], 'READY_TO_RUN')
                self.assertEqual(result['tests_to_run'], [test])
        with tempfile.TemporaryDirectory() as temporary:
            isolated = Path(temporary)
            (isolated / source).parent.mkdir(parents=True)
            (isolated / source).write_text('# synthetic fixture\n', encoding='utf-8')
            result = helper['inspect_component'](component, isolated, {source})
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertIn(test, result['missing_required_tests'])

    def test_known_updates_are_past_only(self):
        rows = [Trial('p', 0, 1, 1), Trial('p', 1, 0, 0), Trial('p', 2, 1, 1)]
        bayes = Policy('bayes', 2, 0)
        fixed = Policy('fixed', 2, 0, .3)
        sigmoid = lambda z: 1 / (1 + math.exp(-z))
        for policy, next_prior in ((bayes, .74), (fixed, .65)):
            original = forecasts(rows, policy, hazard=.2, reliability=.8)['p']
            self.assertEqual(original[0], .5)
            self.assertAlmostEqual(original[1], sigmoid(2 * (2 * next_prior - 1)))
            changed = [replace(rows[0], choice=0, evidence=0), *rows[1:]]
            altered = forecasts(changed, policy, hazard=.2, reliability=.8)['p']
            self.assertEqual(original[0], altered[0])
            self.assertNotEqual(original[1], altered[1])
            for variant in ([replace(r, choice=1-r.choice) for r in rows],
                            [*rows[:2], replace(rows[2], evidence=0)]):
                self.assertEqual(forecasts(variant, policy, hazard=.2, reliability=.8)['p'], original)

    def test_zero_hazard_and_identical_forecasts_abstain(self):
        def sample(prefix, steps):
            return simulate(random.Random(4 if prefix == 'train' else 5), prefix=prefix, participants=6, steps=steps,
                            truth=Policy('bayes', 2, .05), hazard=0, reliability=.8)
        result = evaluate(sample('train', 4), sample('test', 4), hazard=0, reliability=.8)
        self.assertEqual(result['decision'], 'ABSTAIN_ZERO_HAZARD')
        self.assertFalse(result['mechanism_claim'])
        result = evaluate(sample('train', 1), sample('test', 1), hazard=.2, reliability=.8)
        self.assertEqual(result['decision'], 'ABSTAIN_IDENTICAL_FORECASTS')
        self.assertIsNone(result['conditional_bootstrap_95_ci'])

    def test_seeded_disjoint_scoring_and_order_invariance(self):
        rng = random.Random(12)
        settings = dict(truth=Policy('bayes', 2, .05), hazard=.15, reliability=.8,
                        participants=8, steps=20)
        train = simulate(rng, prefix='train', **settings)
        test = simulate(rng, prefix='test', **settings)
        options = dict(hazard=.15, reliability=.8, seed=19, bootstrap=100)
        result = evaluate(train, test, **options)
        self.assertEqual(result, evaluate(train[::-1], test[::-1], **options))
        self.assertEqual(result['test_participants'], 8)
        self.assertAlmostEqual(result['increment_nats_per_trial'],
                               result['bayes_log_score'] - result['fixed_log_score'])
        self.assertFalse(result['mechanism_claim'])
        self.assertEqual(result['fixed_policy'], asdict(fit(train, 'fixed', hazard=.15, reliability=.8)))
        self.assertEqual(train, simulate(random.Random(12), prefix='train', **settings))
        relabeled = evaluate(train, [replace(r, choice=1-r.choice) for r in test], **options)
        for key in ('fixed_policy', 'bayes_policy'):
            self.assertEqual(result[key], relabeled[key])

    def test_reject_overlap_invalid_steps_and_design(self):
        train = [Trial(' p ', 0, 1, 1)]
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            evaluate(train, [Trial('p', 0, 0, 0)], hazard=.2, reliability=.8)
        for bad in ([Trial('p', 1, 0, 0)], [*train, *train], [Trial('p', 0, True, 0)]):
            with self.assertRaises(ValueError):
                forecasts(bad, Policy('fixed', 1, 0), hazard=.2, reliability=.8)
        with self.assertRaises(ValueError):
            forecasts(train, Policy('fixed', 1, 0), hazard=-.1, reliability=.8)
        with self.assertRaises(ValueError):
            evaluate(train, [Trial('q', 0, 0, 0)], hazard=.2, reliability=.8, bootstrap=1)

    def test_small_heldout_set_abstains(self):
        train = [Trial('a', 0, 1, 1), Trial('a', 1, 1, 0)]
        test = [Trial('b', 0, 1, 1), Trial('b', 1, 1, 0)]
        result = evaluate(train, test, hazard=.2, reliability=.8)
        self.assertEqual(result['decision'], 'ABSTAIN_INSUFFICIENT_PARTICIPANTS')

    def test_recovery_counts_zero_hazard_controls(self):
        result = run_recovery(seed=2, repetitions=1, hazard=0)
        self.assertEqual(result, run_recovery(seed=2, repetitions=1, hazard=0))
        self.assertFalse(result['mechanism_claim'])
        for truth in ('fixed', 'bayes'):
            self.assertEqual(result['results'][truth]['decisions'], {'ABSTAIN_ZERO_HAZARD': 1})

    def test_hazard_resamples_rather_than_forces_a_flip(self):
        class AlwaysOne:
            def randrange(self, n):
                return 1

            def random(self):
                return 0.0

        rows = simulate(AlwaysOne(), prefix='p', participants=1, steps=4,
                        truth=Policy('bayes', 2, 0), hazard=1, reliability=.8)
        self.assertEqual([r.evidence for r in rows], [1, 1, 1, 1])

    def test_bayes_recovers_after_extreme_opposing_evidence(self):
        evidence = [1] * 100 + [0] * 100 + [1]
        rows = [Trial('p', i, 0, e) for i, e in enumerate(evidence)]
        predictions = forecasts(rows, Policy('bayes', 4, 0), hazard=0, reliability=.8)['p']
        self.assertAlmostEqual(predictions[200], .5, places=12)

    def test_uninformative_evidence_allows_no_update_and_abstains(self):
        rng = random.Random(7)
        settings = dict(truth=Policy('bayes', 2, .05), hazard=.2, reliability=.5,
                        participants=6, steps=8)
        # Opposite choices on identical evidence make no-update optimal.
        train = [Trial(f'train-{c}', i, c, i % 2) for c in (0, 1) for i in range(8)]
        test = simulate(rng, prefix='test', **settings)
        result = evaluate(train, test, hazard=.2, reliability=.5)
        self.assertEqual(result['fixed_policy']['alpha'], 0)
        self.assertEqual(result['decision'], 'ABSTAIN_IDENTICAL_FORECASTS')

    def test_short_histories_do_not_identify_rate_and_temperature(self):
        rows = [Trial('p', i, 0, 1) for i in range(3)]
        a = forecasts(rows, Policy('fixed', 2, 0, .3), hazard=.2, reliability=.8)['p']
        b = forecasts(rows, Policy('fixed', 1, 0, .6), hazard=.2, reliability=.8)['p']
        self.assertAlmostEqual(a[1], b[1])  # beta * alpha is the same
        self.assertNotAlmostEqual(a[2], b[2])

    def test_two_trial_design_has_off_grid_fixed_rate_alias(self):
        rows = [Trial(str(i), step, i % 2, (i + step) % 2)
                for i in range(4) for step in range(2)]
        # For one past observation, the Bayesian contrast is exactly
        # (1-hazard)*(2*reliability-1) times the signed evidence.
        bayes = Policy('bayes', 2, .05)
        fixed = Policy('fixed', 2, .05, (1-.2)*(2*.8-1))
        a = forecasts(rows, bayes, hazard=.2, reliability=.8)
        b = forecasts(rows, fixed, hazard=.2, reliability=.8)
        for p in a:
            for x, y in zip(a[p], b[p]):
                self.assertAlmostEqual(x, y)
        train = [Trial(f'train-{i}', step, (i % 2 if step == 0 else i % 2), i % 2)
                 for i in range(8) for step in range(2)]
        test = [replace(r, participant='test-' + r.participant) for r in train]
        result = evaluate(train, test, hazard=.2, reliability=.8)
        self.assertEqual(result['decision'], 'ABSTAIN_SHORT_HORIZON_ALIAS')
        self.assertIsNone(result['conditional_bootstrap_95_ci'])

    def test_short_training_cannot_identify_long_horizon_extrapolation(self):
        train = [Trial(f'train-{i}', 0, i % 2, i % 2) for i in range(8)]
        test = [Trial(f'test-{i}', step, i % 2, i % 2)
                for i in range(8) for step in range(5)]
        result = evaluate(train, test, hazard=.2, reliability=.8)
        self.assertEqual(result['decision'], 'ABSTAIN_SHORT_TRAINING_HORIZON')
        self.assertIsNone(result['conditional_bootstrap_95_ci'])

    def test_split_requires_explicit_distinct_streams_and_complete_origins(self):
        train, test = [Trial('a', 0, 1, 0)], [Trial('b', 0, 0, 1)]
        split = declaration(train, test)
        for invalid in (None, replace(split, independent_streams=False),
                        replace(split, test_stream=split.train_stream),
                        replace(split, test_trajectories={}),
                        replace(split, test_trajectories={'b': 'train/a'})):
            with self.assertRaises(ValueError):
                evaluate_raw(train, test, split=invalid, hazard=.2, reliability=.8)

    def test_cloned_long_trajectory_rejected_even_if_rekeyed(self):
        train = [Trial('a', i, i % 2, (i // 2) % 2) for i in range(20)]
        test = [replace(r, participant='b') for r in train]
        with self.assertRaisesRegex(ValueError, 'duplicate long trajectory'):
            evaluate_raw(train, test, split=declaration(train, test), hazard=.2, reliability=.8)

    def test_identical_short_trials_with_distinct_origins_are_allowed(self):
        train = [Trial('a', i, i % 2, 1) for i in range(2)]
        test = [replace(r, participant='b') for r in train]
        result = evaluate_raw(train, test, split=declaration(train, test), hazard=.2, reliability=.8)
        self.assertEqual(result['split_provenance'], 'DECLARED_NOT_PROVEN')

    def test_synthetic_split_is_reproducible_and_uses_distinct_streams(self):
        settings = dict(seed=17, repetition=0, truth=Policy('bayes', 2, .05),
                        hazard=.2, reliability=.8, train_participants=3, test_participants=3, steps=8)
        train, test, split = synthetic_split(**settings)
        self.assertEqual((train, test, split), synthetic_split(**settings))
        self.assertNotEqual(split.train_stream, split.test_stream)
        self.assertNotEqual([(r.choice, r.evidence) for r in train], [(r.choice, r.evidence) for r in test])
        self.assertEqual(evaluate_raw(train, test, split=split, hazard=.2, reliability=.8)['split_provenance'],
                         'DECLARED_NOT_PROVEN')

    def test_pure_chance_data_names_no_winner(self):
        named = []
        for seed in range(20):
            train, test, split = chance_split(seed)
            result = evaluate_raw(train, test, split=split, hazard=.15, reliability=.8, seed=seed)
            if result['decision'] in ('BAYES_PREDICTS_BETTER', 'FIXED_PREDICTS_BETTER'):
                named.append((seed, result['decision']))
        self.assertEqual(named, [])

    def test_planted_sequential_structure_still_names_a_winner(self):
        train, test, split = synthetic_split(seed=0, repetition=0, truth=Policy('bayes', 4., 0.),
                                             hazard=.15, reliability=.8, train_participants=24,
                                             test_participants=16, steps=40)
        result = evaluate_raw(train, test, split=split, hazard=.15, reliability=.8, seed=1)
        self.assertEqual(result['decision'], 'BAYES_PREDICTS_BETTER')


if __name__ == '__main__':
    unittest.main()

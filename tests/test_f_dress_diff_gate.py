"""Synthetic-only contracts for the f_dress migration audit."""
from dataclasses import replace
from fractions import Fraction
import json
import math
import unittest
import warnings

from tools.neurotech_benchmark.f_dress_diff_gate import (
    ChargeRoundingWarning, Estimand, FLOORED, LEGACY, ScoreRecord, audit_migration, evaluate,
    require_comparable, spearman,
)


OLD = Estimand(LEGACY, 'winding', 'mean_charges', 'plaquette_winding',
               'window_equal_slice_mean_v1', 1e-9)
NEW = Estimand(FLOORED, 'winding', 'mean_charges', 'plaquette_winding',
               'window_equal_slice_mean_v1')


def records(spec):
    return [ScoreRecord(key, qabs, net, spec, evaluate(qabs, net, spec))
            for key, qabs, net in [('a', 2., .5), ('b', 3., 1.), ('c', 4., 2.)]]


class FdressDiffGateTests(unittest.TestCase):
    def test_exact_zero_rejects_nonzero_recorded_score(self):
        for spec in (OLD, NEW):
            for false_score in (math.ulp(0.), 1e-13):
                with self.subTest(spec=spec, score=false_score):
                    old, new = records(OLD), records(NEW)
                    affected = old if spec == OLD else new
                    affected.append(ScoreRecord('zero', 0., 0., spec, false_score))
                    with self.assertRaisesRegex(ValueError, 'score does not match'):
                        audit_migration(old, new)

    def test_definitions_and_comparability(self):
        self.assertAlmostEqual(evaluate(2., .5, OLD), 3.)
        self.assertEqual(evaluate(2., -.5, NEW), 1.5)
        self.assertEqual(evaluate(4., 0., NEW), 4.)
        self.assertEqual(require_comparable([OLD, OLD]), OLD)
        for other in (NEW, replace(OLD, charge_unit='turns', quantity_kind='channel_phase_gradient_proxy'),
                      replace(OLD, quantity_kind='phase_grid_winding'),
                      replace(OLD, support_id='weighted_slice_mean_v1'),
                      replace(OLD, epsilon=1e-6), replace(OLD, aggregation='scalar_charges')):
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, 'mixed'):
                require_comparable([OLD, other])
        for invalid in ([], [None]):
            with self.assertRaises(ValueError):
                require_comparable(invalid)

    def test_invalid_estimands(self):
        base = dict(version=FLOORED, charge_unit='winding', aggregation='mean_charges',
                    quantity_kind='plaquette_winding', support_id='window_equal_slice_mean_v1')
        for changes in [dict(version='unknown'), dict(version=LEGACY),
                        dict(version=LEGACY, epsilon=0.), dict(version=LEGACY, epsilon=math.nan),
                        dict(epsilon=1e-9), dict(charge_unit=''), dict(charge_unit=' winding'),
                        dict(aggregation='unknown'), dict(support_id='')]:
            args = base | changes
            with self.subTest(args=args), self.assertRaises(ValueError):
                Estimand(**args)

    def test_invalid_charges(self):
        for qabs, net in [(0., 1.), (-1., 0.), (math.nan, 0.), (1., math.inf), (True, 0.)]:
            with self.subTest(qabs=qabs, net=net), self.assertRaises(ValueError):
                evaluate(qabs, net, NEW)

    def test_lossy_numeric_inputs_are_not_silently_rounded(self):
        # These integers collapse to the same float, hiding an invalid charge.
        with self.assertRaisesRegex(ValueError, 'representable'):
            evaluate(2**53, 2**53 + 1, NEW)
        with self.assertRaisesRegex(ValueError, 'representable'):
            spearman([2**53, 2**53 + 1], [1, 2])
        with self.assertRaisesRegex(ValueError, 'representable'):
            replace(OLD, epsilon=Fraction(1, 10))
        self.assertEqual(evaluate(2., Fraction(1, 2), NEW), 1.5)
        spec = replace(OLD, epsilon=Fraction(1, 2))
        self.assertIsInstance(spec.epsilon, float)

    def test_audit_preserves_recorded_scores_and_limits_claims(self):
        old, new = records(OLD), records(NEW)
        new[0] = replace(new[0], score=new[0].score + 1e-13)
        result = audit_migration(old, new)
        self.assertEqual(result['pairs'][0]['recorded_target_score'], new[0].score)
        self.assertEqual(result['pairs'][0]['target_score'], 1.5)
        self.assertEqual(result['support_provenance'], 'declared_not_verified')
        self.assertEqual(result['score_match_tolerance']['absolute'], 1e-12)
        json.dumps(result, allow_nan=False)
        new[0] = replace(new[0], qabs=.5, score=-1e-13)
        with self.assertRaisesRegex(ValueError, 'negative recorded score'):
            audit_migration(old, new)

    def test_zero_net_is_not_missing(self):
        for net in (0., -0.):
            with self.subTest(net=net):
                self.assertEqual(evaluate(4., net, OLD), 4. / OLD.epsilon)
                self.assertEqual(evaluate(4., net, NEW), 4.)
                self.assertEqual(evaluate(0., net, OLD), 0.)
                self.assertEqual(evaluate(0., net, NEW), 0.)

        old = records(OLD) + [ScoreRecord('zero', 4., 0., OLD, 4. / OLD.epsilon)]
        new = records(NEW) + [ScoreRecord('zero', 4., 0., NEW, 4.)]
        zero = next(r for r in audit_migration(old, new)['pairs'] if r['key'] == 'zero')
        self.assertEqual(zero['source_score'], 4. / OLD.epsilon)
        self.assertEqual(zero['target_score'], 4.)

    def test_missing_or_nonfinite_net_is_rejected(self):
        for net in (None, math.nan, math.inf, -math.inf):
            for spec in (OLD, NEW):
                with self.subTest(net=net, spec=spec), self.assertRaisesRegex(ValueError, 'net'):
                    evaluate(4., net, spec)
            for side in ('source', 'target'):
                old, new = records(OLD), records(NEW)
                affected = old if side == 'source' else new
                affected[0] = replace(affected[0], net=net)
                with self.subTest(net=net, side=side), self.assertRaisesRegex(ValueError, 'net'):
                    audit_migration(old, new)

    def test_roundoff_is_bounded_and_reported(self):
        qabs = math.nextafter(1., 0.)
        for spec in (OLD, NEW):
            with self.subTest(spec=spec), self.assertWarns(ChargeRoundingWarning):
                self.assertEqual(evaluate(qabs, -1., spec), 0.)
        old = records(OLD) + [ScoreRecord('rounded', qabs, -1., OLD,
                                          (qabs - 1.) / (1. + OLD.epsilon))]
        new = records(NEW) + [ScoreRecord('rounded', qabs, -1., NEW, qabs - 1.)]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            result = audit_migration(old, new)
        self.assertEqual(caught, [])  # audit returns diagnostics instead
        row = next(r for r in result['pairs'] if r['key'] == 'rounded')
        self.assertEqual(result['n_charge_rounding_adjustments'], 1)
        self.assertEqual(row['charge_rounding']['original_qabs'], qabs)
        self.assertEqual(row['charge_rounding']['effective_qabs'], 1.)
        self.assertEqual(row['source_score'], 0.)
        self.assertLess(row['recorded_target_score'], 0.)
        self.assertEqual(row['target_score'], 0.)
        new[-1] = replace(new[-1], score=-1e-13)
        with self.assertRaisesRegex(ValueError, 'rounded inputs'):
            audit_migration(old, new)

    def test_synthetic_plaquette_roundoff(self):
        # Scalar version of the wrapped four-edge plaquette calculation.
        a, b, c, d = (-2.4056161835351673, -1.7563982475289295,
                      1.8509193995971902, -1.0522064067067753)
        def wrap(x):
            return (x + math.pi) % (2 * math.pi) - math.pi
        local = (wrap(c-a) + wrap(d-c) + wrap(b-d) + wrap(a-b)) / (2 * math.pi)
        net, qabs = round(local), abs(local)
        self.assertEqual(net, -1)
        self.assertLess(qabs, abs(net))
        with self.assertWarns(ChargeRoundingWarning):
            self.assertEqual(evaluate(qabs, net, NEW), 0.)

    def test_material_and_subnormal_deficits_are_not_clipped(self):
        for qabs, net in [(1. - 1e-12, 1.), (0., math.ulp(0.)),
                          (math.nextafter(1e6, 0.), 1e6), (-math.ulp(0.), 0.)]:
            for spec in (OLD, NEW):
                with self.subTest(qabs=qabs, net=net, spec=spec), self.assertRaises(ValueError):
                    evaluate(qabs, net, spec)

    def test_level_t_aliases_are_not_ratio_versions(self):
        # The same charge pair yields three different numerical quantities.
        excess = 4. - abs(2.)
        bounded_ratio = excess / 4.
        self.assertEqual((excess, bounded_ratio, evaluate(4., 2., NEW)), (2., .5, 1.))
        for version in ('level_t_excess', 'level_t_qabs_ratio'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                replace(NEW, version=version)
        with self.assertRaises(ValueError):
            replace(NEW, quantity_kind='channel_mean_difference_proxy')

    def test_floor_uses_canonical_units_not_radians(self):
        proxy = Estimand(FLOORED, 'turns', 'scalar_charges',
                         'channel_phase_gradient_proxy', 'adjacent_channel_time_mean_v1')
        self.assertEqual(evaluate(2., .5, proxy), 1.5)
        # A numerical rescaling changes the fixed-floor score. Do not treat
        # radians as turns or silently apply the same floor in another unit.
        self.assertEqual(evaluate(4., 1., proxy), 3.)
        with self.assertRaises(ValueError):
            replace(proxy, charge_unit='radians')
        with self.assertRaises(ValueError):
            replace(proxy, epsilon=1e-9)

    def test_rank_correlation_ties_and_undefined_cases(self):
        self.assertAlmostEqual(spearman([1, 2, 2, 4], [4, 2, 2, 1]), -1.)
        for a, b in (([], []), ([1], [2]), ([1, 2], [1]),
                     ([1, 1], [1, 2]), ([1, 2], [3, 3]), ([1, math.nan], [1, 2])):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                spearman(a, b)

    def test_paired_migration_aligns_keys_not_input_order(self):
        result = audit_migration(records(OLD), reversed(records(NEW)))
        self.assertEqual(result['n_pairs'], 3)
        self.assertAlmostEqual(result['spearman'], .5)
        self.assertEqual([r['key'] for r in result['pairs']], ['a', 'b', 'c'])
        self.assertAlmostEqual(result['pairs'][0]['delta'], -1.5)
        self.assertEqual(result['source_estimand']['epsilon'], 1e-9)
        self.assertIsNone(result['target_estimand']['epsilon'])
        self.assertEqual(result['promotion'], 'not_assessed')

    def test_migration_rejects_missing_changed_or_untrusted_inputs(self):
        old, new = records(OLD), records(NEW)
        cases = [new[:-1], new + [new[0]],
                 [replace(new[0], qabs=3., score=2.5), *new[1:]],
                 [replace(new[0], score=999.), *new[1:]],
                 [replace(new[0], estimand=replace(NEW, charge_unit='turns',
                                                  quantity_kind='channel_phase_gradient_proxy')), *new[1:]],
                 [replace(r, estimand=replace(NEW, charge_unit='turns',
                                             quantity_kind='channel_phase_gradient_proxy')) for r in new],
                 [replace(r, estimand=replace(NEW, support_id='weighted_slice_mean_v1')) for r in new],
                 [replace(r, estimand=replace(NEW, aggregation='scalar_charges')) for r in new]]
        for target in cases:
            with self.subTest(target=target), self.assertRaises(ValueError):
                audit_migration(old, target)
        with self.assertRaises(ValueError):
            audit_migration(old, old)
        with self.assertRaises(ValueError):
            audit_migration([r.score for r in old], new)  # no score-only migration
        with self.assertRaisesRegex(ValueError, 'mixed'):
            audit_migration([old[0], replace(old[1], estimand=replace(OLD, epsilon=1e-6))], new)

    def test_migration_rejects_undefined_rank_correlation(self):
        old = [ScoreRecord(k, 1., 0., OLD, evaluate(1., 0., OLD)) for k in ('a', 'b')]
        new = [ScoreRecord(k, 1., 0., NEW, evaluate(1., 0., NEW)) for k in ('a', 'b')]
        with self.assertRaisesRegex(ValueError, 'undefined'):
            audit_migration(old, new)

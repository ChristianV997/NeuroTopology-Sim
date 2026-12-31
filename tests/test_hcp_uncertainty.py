import unittest
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np

from tools.hcp_connectomics.uncertainty import paired_family_interval, summarize_score
from tools.hcp_connectomics import evaluate_protocol_pairs, plan_family_split
from tools.hcp_connectomics.protocol import load_protocol
from tools.hcp_connectomics.transfer import covariance_digest
from tools.hcp_connectomics.compatibility import parcel_order_digest
from tools.hcp_connectomics.roster import freeze_roster
from tools.hcp_connectomics.roster import reconcile_roster


class FamilyIntervalTests(unittest.TestCase):
    def test_external_inventory_does_not_promote_domain_shift(self):
        path = Path(__file__).resolve().parents[1] / 'tools/hcp_connectomics/external_candidates.json'
        inventory = json.loads(path.read_text(encoding='utf-8'))
        self.assertFalse(inventory['independence_verified'])
        self.assertFalse(inventory['raw_data_accessed'])
        self.assertEqual({r['status'] for r in inventory['candidates']},
                         {'DOMAIN_SHIFT_ONLY_NOT_EXACT_REPLICATION', 'ABSTAIN_NO_VERIFIED_RUN_PAIR'})

    def test_protocol_payload_binding_rejects_swaps(self):
        spec = load_protocol()['protocol']
        spec.update(atlas_asset_digest='a' * 64, sheaf_groups_zero_based_half_open=[[0, 3], [1, 4]],
                    sheaf_edges=[[0, 1]])
        parcels = ('L1', 'L2', 'R1', 'R2')
        source = {k: spec[k] for k in ('atlas', 'modality', 'state', 'endpoint', 'reference',
                  'connectivity', 'censor_rule', 'duration_rule', 'run_pair_rule', 'qc_rule')}
        source.update(dataset=spec['source'], release=spec['source'], compatibility_review='reviewed',
                      evidence_reference='synthetic', parcel_order_digest=parcel_order_digest(parcels))
        rows = [dict(record_id=f'r{i}', participant=f'p{i}', family=f'f{i}', acquisition=f'a{i}',
                     target_acquisition=f't{i}', visit='v', session='s', run=spec['source_run'],
                     target_run=spec['target_run'], release=spec['source'], pipeline='test',
                     modality=spec['modality'], qc='pass', qc_reason='fixture') for i in range(8)]
        rows = plan_family_split(rows, seed=spec['seed'], test_fraction=spec['test_fraction'])['records']
        roster = [{k: r[k] for k in ('participant', 'family')} for r in rows]
        frozen = freeze_roster(roster, seed=spec['seed'], test_fraction=spec['test_fraction'])
        eligibility = {r['participant']: dict(status='eligible', reason='synthetic') for r in rows}
        eligibility_pin = reconcile_roster(roster, eligibility, rows, seed=spec['seed'],
            test_fraction=spec['test_fraction'], expected_sha256=frozen['sha256'])['eligibility_sha256']
        rng = np.random.default_rng(8)
        def covs():
            x = rng.normal(size=(8, 4, 4))
            return x @ x.swapaxes(1, 2) + np.eye(4)
        x, y = covs(), covs()
        bindings = {r['record_id']: dict(source_acquisition=r['acquisition'],
                    target_acquisition=r['target_acquisition'], target_participant=r['participant'],
                    target_family=r['family'], target_run=spec['target_run'], target_release=spec['source'],
                    source_sha256=covariance_digest(a),
                    target_sha256=covariance_digest(b)) for r, a, b in zip(rows, x, y)}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'protocol.json'
            raw = json.dumps(spec).encode()
            path.write_bytes(raw)
            args = dict(parcels=parcels, source_spec=source, protocol_path=path,
                        expected_protocol_sha256=hashlib.sha256(raw).hexdigest(),
                        atlas_asset_digest='a' * 64, payload_bindings=bindings,
                        full_roster=roster, eligibility=eligibility,
                        expected_roster_sha256=frozen['sha256'], expected_eligibility_sha256=eligibility_pin)
            result = evaluate_protocol_pairs(rows, x, y, **args)
            self.assertEqual(result['status'], 'DESCRIPTIVE_ONLY')
            self.assertIn('paired_family_uncertainty', result)
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                evaluate_protocol_pairs(rows, x[::-1], y, **args)
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                evaluate_protocol_pairs(rows, x, y[::-1], **args)
            with self.assertRaisesRegex(ValueError, 'payload bindings'):
                evaluate_protocol_pairs(rows, x, y, **dict(args, payload_bindings=None))
            bad = {k: dict(v) for k, v in bindings.items()}
            bad[rows[0]['record_id']]['target_participant'] = 'someone-else'
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                evaluate_protocol_pairs(rows, x, y, **dict(args, payload_bindings=bad))
            changed = {k: dict(v) for k, v in eligibility.items()}
            changed[rows[0]['participant']]['reason'] = 'changed after freeze'
            with self.assertRaisesRegex(ValueError, 'eligibility differs'):
                evaluate_protocol_pairs(rows, x, y, **dict(args, eligibility=changed))

    def test_paired_sign_and_reproducibility(self):
        people = [f'p{i}' for i in range(12)]
        families = [f'f{i // 2}' for i in range(12)]
        a = np.arange(12, dtype=float) + 2
        b = a - .5
        args = dict(draws=200, seed=7, min_families=2)
        result = paired_family_interval(people, families, a, b, **args)
        self.assertEqual(result, paired_family_interval(people, families, a, b, **args))
        self.assertEqual(result['interval'], [.5, .5])
        self.assertEqual(result['mean_difference'], .5)
        self.assertFalse(result['scientific_pass'])

    def test_cluster_resampling_preserves_participant_weights(self):
        result = paired_family_interval(['p0', 'p1', 'p2'], ['f0', 'f0', 'f1'],
                                        [1., 1., 0.], [0., 0., 0.],
                                        draws=1000, seed=4, min_families=2)
        self.assertAlmostEqual(result['mean_difference'], 2 / 3)
        self.assertEqual(result['interval'], [0., 1.])

    def test_abstain_for_small_family_count(self):
        result = paired_family_interval(['p0', 'p1'], ['f0', 'f0'], [1., 2.], [0., 1.])
        self.assertEqual(result['status'], 'ABSTAIN_TOO_FEW_FAMILIES')
        self.assertIsNone(result['interval'])

    def test_invalid_inputs(self):
        for people, families, a, b in [(['p', 'p'], ['a', 'b'], [1, 1], [0, 0]),
                (['p'], ['unknown'], [1], [0]), (['p'], ['a'], [float('nan')], [0]),
                (['p'], ['a'], [-1], [0]), (['p'], ['a'], [1], [0, 1]),
                (['p'], ['a'], np.ma.array([1], mask=[True]), [0])]:
            with self.subTest(people=people, families=families):
                with self.assertRaises(ValueError):
                    paired_family_interval(people, families, a, b)

    def test_score_summary_pairs_by_row(self):
        score = {'participants': [dict(participant=f'p{i}', family=f'f{i}',
                    mse={'ordinary_ridge': 2., 'airm_ridge': 1.}) for i in range(12)]}
        result = summarize_score(score, draws=100)
        self.assertEqual(result['airm_ridge']['interval'], [1., 1.])
        score['participants'][1]['mse'].pop('airm_ridge')
        with self.assertRaises(ValueError):
            summarize_score(score)

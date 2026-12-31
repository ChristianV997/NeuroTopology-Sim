import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.hcp_connectomics.preflight import preflight, read_manifest
from tools.hcp_connectomics.protocol import load_protocol
from tools.hcp_connectomics.roster import freeze_roster, reconcile_roster


class PreflightTests(unittest.TestCase):
    def test_metadata_review_never_authorizes_access(self):
        spec = load_protocol()['protocol']
        roster = [dict(participant=f'p{i}', family=f'f{i}') for i in range(12)]
        frozen = freeze_roster(roster, seed=spec['seed'], test_fraction=spec['test_fraction'])
        records = [dict(r, record_id=f"r{i}", acquisition=f'a{i}', target_acquisition=f't{i}',
                   visit='v1', session='s1', run=spec['source_run'], target_run=spec['target_run'],
                   release=spec['source'], pipeline='synthetic', modality=spec['modality'], qc='pass', qc_reason='toy')
                   for i, r in enumerate(frozen['rows'])]
        manifest = dict(roster=roster, records=records, eligibility={r['participant']:
                        dict(status='eligible', reason='synthetic') for r in roster})
        eligibility_pin = reconcile_roster(roster, manifest['eligibility'], records, seed=spec['seed'],
            test_fraction=spec['test_fraction'], expected_sha256=frozen['sha256'])['eligibility_sha256']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'protocol.json'
            raw = json.dumps(spec).encode()
            path.write_bytes(raw)
            kw = dict(protocol_path=path, expected_protocol_sha256=hashlib.sha256(raw).hexdigest(),
                      expected_roster_sha256=frozen['sha256'], expected_eligibility_sha256=eligibility_pin)
            result = preflight(manifest, **kw)
            self.assertEqual(result['status'], 'READY_FOR_HUMAN_REVIEW')
            self.assertEqual(result['raw_access'], 'NOT_AUTHORIZED')
            self.assertIn('ATLAS_DIGEST_NOT_PINNED', result['blockers'])
            self.assertNotIn('participant', json.dumps(result))
            self.assertFalse(result['scientific_pass'])
            records[0]['target_acquisition'] = records[1]['acquisition']
            self.assertEqual(preflight(manifest, **kw)['status'], 'ABSTAIN')

    def test_duplicate_manifest_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'manifest.json'
            path.write_text('{"roster": [], "roster": []}', encoding='utf-8')
            with self.assertRaises(ValueError):
                read_manifest(path)


if __name__ == '__main__':
    unittest.main()

"""Metadata-only experiment handoff. Never opens imaging files or grants access."""
import json

from .ledger import audit_records
from .protocol import _object, load_protocol
from .roster import reconcile_roster


def preflight(manifest, *, protocol_path, expected_protocol_sha256, expected_roster_sha256,
              expected_eligibility_sha256):
    """Reconcile private metadata without loading MRI or granting permission.

    A successful check is ready for human review, never permission to run.
    No participant IDs or file paths are included in the returned summary.
    """
    if (not isinstance(manifest, dict) or not expected_protocol_sha256 or not expected_roster_sha256
            or not expected_eligibility_sha256):
        raise ValueError("manifest and independently pinned protocol/roster required")
    bound = load_protocol(protocol_path, expected_sha256=expected_protocol_sha256)
    spec = bound['protocol']
    roster = reconcile_roster(manifest.get('roster'), manifest.get('eligibility'),
                              manifest.get('records'), seed=spec['seed'],
                              test_fraction=spec['test_fraction'], expected_sha256=expected_roster_sha256,
                              expected_eligibility_sha256=expected_eligibility_sha256)
    rows = manifest['records']
    audit = audit_records(rows)
    issues = []
    if audit['status'] != 'DECLARED_CONSISTENT':
        issues.append('RECORD_AUDIT_FAILED')
    if any(r.get('release') != spec['source'] or r.get('modality') != spec['modality']
           or r.get('run') != spec['source_run']
           or r.get('target_run') != spec['target_run'] or not isinstance(r.get('target_acquisition'), str)
           or not r['target_acquisition'].strip() or r['target_acquisition'] == r.get('acquisition')
           or r.get('qc') != 'pass' for r in rows):
        issues.append('RUN_PAIR_OR_QC_MISMATCH')
    targets = [r.get('target_acquisition') for r in rows]
    sources = {r.get('acquisition') for r in rows if isinstance(r.get('acquisition'), str)}
    if (any(not isinstance(t, str) for t in targets)
            or len(set(t for t in targets if isinstance(t, str))) != len(rows)
            or sources.intersection(t for t in targets if isinstance(t, str))):
        issues.append('TARGET_ID_NOT_UNIQUE')
    if any(roster['counts'][s]['eligible'] == 0 for s in ('train', 'test')):
        issues.append('EMPTY_ELIGIBLE_SPLIT')
    # These remain external decisions even if the declaration is well formed.
    blockers = ['HUMAN_DATA_ACCESS_AUTHORIZATION', 'INDEPENDENT_CROSSWALK_AND_QC_REVIEW',
                'VERIFIED_ATLAS_AND_PREPROCESSING', 'EXTERNAL_ENDPOINT_NOT_CLEARED']
    if spec['atlas_asset_digest'] == 'REQUIRES_VERIFIED_ASSET':
        blockers.append('ATLAS_DIGEST_NOT_PINNED')
    return {'schema': 'NTS.HCPMetadataPreflight.v1',
            'status': 'ABSTAIN' if issues else 'READY_FOR_HUMAN_REVIEW',
            'issues': issues, 'blockers': blockers, 'protocol_sha256': bound['sha256'],
            'roster_sha256': roster['sha256'], 'eligibility_sha256': roster['eligibility_sha256'],
            'split_counts': roster['counts'],
            'raw_access': 'NOT_AUTHORIZED', 'scientific_pass': False,
            'asankhata_firewall_intact': True, 'numerical_mode': 'DIAGNOSTIC_FLOAT_ONLY'}


def read_manifest(path):
    """Read only a local JSON metadata manifest; reject duplicate keys."""
    from pathlib import Path
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=_object,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError('nonfinite JSON')))

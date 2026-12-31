import json
from pathlib import Path
import tempfile
import unittest

from tools.hcp_connectomics.protocol import load_protocol


class ProtocolChoiceTests(unittest.TestCase):
    def test_invalid_choices_are_not_frozen(self):
        original = load_protocol()['protocol']
        changes = [dict(shrinkage=0), dict(shrinkage=1.1), dict(ridge_alpha=True),
                   dict(test_fraction=1), dict(retained_frames=2.5), dict(seed=-1),
                   dict(target_run=original['source_run']), dict(tr_seconds=float('inf')),
                   dict(atlas_asset_digest='unverified'), dict(sheaf_edges=[[0, 99]]),
                   dict(sheaf_edges=[[0, 2]]), dict(sheaf_groups_zero_based_half_open=[[3, 1]])]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'protocol.json'
            for change in changes:
                with self.subTest(change=change):
                    path.write_text(json.dumps(dict(original, **change)), encoding='utf-8')
                    with self.assertRaises(ValueError):
                        load_protocol(path)

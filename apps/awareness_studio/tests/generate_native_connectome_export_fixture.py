"""Generate a synthetic JSON contract fixture through the actual ds006644 exporter.

Run from the repo with numpy/scipy available. Does not read recordings.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(os.environ['NTS_REPO_ROOT']) if 'NTS_REPO_ROOT' in os.environ else Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.export_ds006644_connectome_for_command_center import build_payload
from tools.command_center.real_results_adapter import build_fmri_connectome_payload


def generate():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        graph_dir = root / 'graph_structure'
        graph_dir.mkdir()
        conn = np.zeros((100, 100))
        for i, j, w in [(0, 1, .7), (1, 2, -.5), (2, 3, .2)]:
            conn[i, j] = conn[j, i] = w
        np.savez(graph_dir / 'sub-01_verum_graph_structure.npz',
                 centroids=np.array([[i, i % 7, i % 11] for i in range(100)]),
                 connectivity=conn, labels=np.array([f'parcel-{i}' for i in range(100)], dtype=object))
        (root / 'manifest.json').write_text(json.dumps({'processed': {'sub-01': {'group': 'verum'}}}))
        exported = build_payload(root)
        (root / 'fmri_connectome_labeled.json').write_text(json.dumps(exported))
        return build_fmri_connectome_payload('ds006644', root)


if __name__ == '__main__':
    print(json.dumps(generate(), sort_keys=True, separators=(',', ':'), allow_nan=False))

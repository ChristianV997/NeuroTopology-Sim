"""Generate a synthetic scalp API envelope with the actual repository producer.

No recordings, network or anatomical registration are involved. Requires the
project's numpy/scipy and topology dependencies. Run from the repository root.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(os.environ['NTS_REPO_ROOT']) if 'NTS_REPO_ROOT' in os.environ else Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.command_center.real_results_adapter import build_pitnn_cohort_spatial_artifact
from tools.stream_pitnn_cohort_ds005620 import spatial_defect_snapshot, zone_band_power


def generate():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        xy = np.array([[-1., 0.], [0., 1.], [1., 0.], [0., -1.], [0.2, 0.1]])
        phase = np.array([[.1, .2], [1.4, 1.5], [2.5, 2.6], [-1.4, -1.3], [.4, .5]])
        snap = spatial_defect_snapshot(phase, xy, beta1=0)
        if snap is None:
            raise RuntimeError('Synthetic spatial triangulation unavailable')
        t = np.arange(1000) / 100.
        signals = np.stack([np.sin(2 * np.pi * (8 + i) * t) for i in range(5)], axis=1)
        snap.update(subject_id='sub-01', condition='awake',
                    zone_band_power=zone_band_power(signals, 100, ['Fz', 'Cz', 'Pz', 'Oz', 'T7'], xy))
        subjects = root / 'subjects'
        subjects.mkdir()
        (subjects / 'sub-01.json').write_text(json.dumps({'subject': 'sub-01', 'spatial': {'awake': snap}}))
        return build_pitnn_cohort_spatial_artifact(root)


if __name__ == '__main__':
    artifact = generate()
    # The API includes the local results directory. It is irrelevant to this
    # synthetic contract and must not be published with the fixture.
    artifact.pop('results_root', None)
    print(json.dumps(artifact, sort_keys=True, separators=(',', ':'), allow_nan=False))

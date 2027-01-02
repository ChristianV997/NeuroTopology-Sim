"""Synthetic exporter contract checks. No participant files or network."""
import hashlib
import json
import pathlib
import subprocess
import tempfile
import unittest

import numpy as np

from tools.connectome_export_handoff import prepare_connectome_handoff
from tools.export_ds006644_connectome_for_command_center import build_payload

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "apps/awareness_studio/src/awareness_studio/web/static"


class ExportHandoffTests(unittest.TestCase):
    def test_real_exporter_and_native_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "graph_structure").mkdir()
            (root / "manifest.json").write_text(json.dumps({
                "processed": {"sub-01": {"group": "verum"}}}), encoding="utf-8")
            matrix = np.zeros((100, 100))
            matrix[0, 1] = matrix[1, 0] = -0.5
            np.savez(root / "graph_structure/sub-01_verum_graph_structure.npz",
                     centroids=np.arange(300).reshape(100, 3),
                     connectivity=matrix, labels=np.array([f"parcel-{i}" for i in range(100)]))
            legacy = build_payload(root)
        before = json.dumps(legacy, sort_keys=True)
        result = prepare_connectome_handoff(legacy, source_ref="synthetic-fixture")
        self.assertEqual(before, json.dumps(legacy, sort_keys=True))
        self.assertNotIn("status", legacy)
        self.assertEqual(result["artifact_sha256"], hashlib.sha256(result["artifact_json"].encode()).hexdigest())
        self.assertEqual(result["inventory"][0]["native_evidence_status"], "UNAVAILABLE")
        self.assertIsNone(result["inventory"][0]["coordinate_frame"])
        self.assertFalse(result["anatomical_registration_verified"])
        # JS owns the graph digest encoding; avoid a second Python implementation
        # of JavaScript number serialization.
        script = """
import {nativeArtifactDigest,nativeGraphDigest} from './native_connectome_layer.mjs';
import {createHash} from 'node:crypto';
let s=''; for await (const chunk of process.stdin) s+=chunk;
const p=JSON.parse(s), g=p.subjects[0].graph;
const tuple=JSON.stringify(['MNI152NLin6Asym_mm',g.labels,g.centroids,g.edges.map(e=>[e.source,e.target,e.weight])]);
const independent=createHash('sha256').update(tuple,'utf8').digest('hex');
console.log(JSON.stringify([await nativeArtifactDigest(s),await nativeGraphDigest(g),independent]));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script], input=result["artifact_json"],
                              text=True, encoding="utf-8", cwd=STATIC, capture_output=True, check=True)
        artifact_sha, graph_sha, tuple_sha = json.loads(proc.stdout)
        self.assertEqual(artifact_sha, result["artifact_sha256"])
        self.assertRegex(graph_sha, r"^[a-f0-9]{64}$")
        self.assertEqual(graph_sha, tuple_sha)
        self.assertEqual(json.loads(result["artifact_json"])["subjects"][0]["graph"]["edges"][0]["weight"], -0.5)

    def test_invalid_and_legacy_inputs(self):
        base = {"dataset": "ds006644", "atlas": "Schaefer2018_100Parcels_7Networks",
                "session": "ses-02", "n_subjects": 1,
                "subjects": [{"id": "sub-01", "group": "verum", "graph": {}}]}
        for changed in [{"status": "unavailable"}, {"n_subjects": 2}, {"dataset": "other"},
                        {"n_subjects": 2, "subjects": base["subjects"] * 2}]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                prepare_connectome_handoff(base | changed)
        with self.assertRaises(ValueError):
            prepare_connectome_handoff(base, source_ref="C:/private")


if __name__ == "__main__":
    unittest.main()

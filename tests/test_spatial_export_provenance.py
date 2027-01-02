import math
import unittest

from tools.spatial_export_provenance import SENSOR_FRAME, connectome_metadata, scalp_metadata


class SpatialExportProvenanceTests(unittest.TestCase):
    def test_connectome_unknown_frame_is_not_registration(self):
        result = connectome_metadata(dataset_id='ds006644', subject_id='sub-01', session='ses-02',
                                     group='verum', connectivity_kind='correlation', edge_threshold=.3)
        self.assertIsNone(result['coordinate_frame'])
        self.assertIsNone(result['coordinate_units'])
        self.assertIsNone(result['source_sha256'])
        self.assertFalse(result['registration_verified'])
        self.assertEqual(result['edge_selection'], 'absolute_magnitude')
        self.assertEqual(result['edge_units'], 'correlation')

    def test_declared_frame_and_source_remain_unverified(self):
        result = connectome_metadata(dataset_id='ds006644', subject_id='sub-01', session='ses-02', group='placebo',
                                     source_id='synthetic-atlas-v1', source_sha256='A' * 64,
                                     coordinate_frame='MNI152NLin6Asym', coordinate_units='mm',
                                     orientation='RAS+', frame_evidence_id='atlas-manifest-v1')
        self.assertEqual(result['source_sha256'], 'a' * 64)
        self.assertFalse(result['registration_verified'])
        self.assertIsNone(result['edge_units'])

    def test_scalp_scopes_do_not_conflate_windows_with_band_power(self):
        result = scalp_metadata(dataset_id='ds005620', subject_id='sub-01', condition='awake',
                                n_samples=103, sfreq_hz=10, coordinate_frame=SENSOR_FRAME,
                                coordinate_units='m', complete_window_count=3, window_samples=30)
        self.assertEqual(result['band_power_scope'], 'analyzed_recording')
        self.assertEqual(result['topology_window'], {'scope': 'last_complete_h1_window',
                                                     'start_sample': 60, 'stop_sample_exclusive': 90})
        self.assertFalse(result['registration_verified'])

    def test_rejects_unbound_or_invalid_metadata(self):
        base = dict(dataset_id='ds005620', subject_id='sub-01', condition='awake', n_samples=100, sfreq_hz=10)
        for change in [dict(source_id='C:/Users/person/file'), dict(source_sha256='bad'), dict(sfreq_hz=math.nan),
                       dict(n_samples=True), dict(coordinate_units='mm'), dict(coordinate_frame='MNI152'),
                       dict(complete_window_count=2), dict(complete_window_count=4, window_samples=30)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                scalp_metadata(**(base | change))



class ContiguousWindowTests(unittest.TestCase):
    def test_non_divisible_and_short_recordings(self):
        base = dict(dataset_id="ds005620", subject_id="sub-01", condition="awake", sfreq_hz=10)
        result = scalp_metadata(**base, n_samples=100, complete_window_count=3, window_samples=30)
        self.assertEqual(result["topology_window"], {"scope": "last_complete_h1_window",
                         "start_sample": 60, "stop_sample_exclusive": 90})
        self.assertIsNone(scalp_metadata(**base, n_samples=20, complete_window_count=0,
                                        window_samples=30)["topology_window"])

    def test_rejects_inconsistent_or_invalid_counts(self):
        base = dict(dataset_id="ds005620", subject_id="sub-01", condition="awake", n_samples=100, sfreq_hz=10)
        for count in (0, 1, 2, 4, -1, True, 3.0):
            with self.subTest(count=count), self.assertRaises(ValueError):
                scalp_metadata(**base, complete_window_count=count, window_samples=30)

    def test_winding_is_final_sample_not_h1_window(self):
        base = dict(dataset_id="ds005620", subject_id="sub-01", condition="awake", n_samples=100, sfreq_hz=10,
                    complete_window_count=3, window_samples=30)
        result = scalp_metadata(**base, winding_snapshot=True)
        self.assertEqual(result["topology_window"]["stop_sample_exclusive"], 90)
        self.assertEqual(result["winding_snapshot"], {"scope": "final_analyzed_sample", "sample_index": 99})
        self.assertIsNone(scalp_metadata(**base)["winding_snapshot"])
        with self.assertRaises(ValueError):
            scalp_metadata(**base, winding_snapshot="yes")


if __name__ == '__main__':
    unittest.main()

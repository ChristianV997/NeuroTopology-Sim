"""The two real_bids producers refuse unvalidated filesystem-fallback records.

Discovery labels mne-bids records provenance="real_bids" and filesystem-fallback
records provenance="unvalidated_filesystem_fallback". NeuroBIDSAdapter and
load_plv_from_bids must not read a fallback record and stamp it real_bids.

The refusal runs before mne is imported, so these tests need no optional backend
and run in full-root-suite. neurotech-backends also lists this file: with mne
installed and NTS_STRICT_OPTIONAL_DEPS=1, a regression that drops the refusal
fails there instead of skipping.
"""
import unittest
from unittest.mock import patch

from data.bids_ingest import BIDSEEGRecord


def _read_must_not_happen(*args, **kwargs):
    raise AssertionError("a fallback record was read before it was refused")


def _record(provenance, subject="01", task="sedated"):
    return BIDSEEGRecord(
        path=f"/nonexistent/sub-{subject}/eeg/sub-{subject}_task-{task}_eeg.edf",
        relative_path=f"sub-{subject}/eeg/sub-{subject}_task-{task}_eeg.edf",
        subject_id=f"sub-{subject}",
        session_id=None,
        task_label=task,
        run_id=None,
        acq_label=None,
        extension=".edf",
        is_eeg_candidate=True,
        provenance=provenance,
    )


class StrictProducerTests(unittest.TestCase):
    def test_neuro_adapter_refuses_fallback_records_before_reading_any_file(self):
        from dual_engine.data_adapters import NeuroBIDSAdapter

        fallback = [_record("unvalidated_filesystem_fallback")]
        with patch("data.bids_ingest.discover_bids_eeg", return_value=fallback), \
                patch("data.bids_ingest._read_raw", side_effect=_read_must_not_happen) as read_raw:
            with self.assertRaisesRegex(ValueError, "unvalidated"):
                NeuroBIDSAdapter("/some/root").load_phase_windows(subject="01", task="sedated")
        read_raw.assert_not_called()

    def test_itct_loader_refuses_fallback_records_before_reading_any_file(self):
        from analysis.itct.itct_cessation_protocol_v3_full_stack import load_plv_from_bids

        fallback = [_record("unvalidated_filesystem_fallback")]
        with patch("data.bids_ingest.discover_bids_eeg", return_value=fallback), \
                patch("data.bids_ingest._read_raw", side_effect=_read_must_not_happen) as read_raw:
            with self.assertRaisesRegex(ValueError, "unvalidated"):
                load_plv_from_bids("/some/root", "01", "sedated")
        read_raw.assert_not_called()

    def test_fallback_for_another_subject_still_refuses_the_whole_tree(self):
        from analysis.itct.itct_cessation_protocol_v3_full_stack import load_plv_from_bids

        # The check runs on everything discovery returned, not only the selected subject.
        mixed = [_record("real_bids", subject="02"), _record("unvalidated_filesystem_fallback")]
        with patch("data.bids_ingest.discover_bids_eeg", return_value=mixed), \
                patch("data.bids_ingest._read_raw", side_effect=_read_must_not_happen) as read_raw:
            with self.assertRaisesRegex(ValueError, "unvalidated"):
                load_plv_from_bids("/some/root", "01", "sedated")
        read_raw.assert_not_called()


if __name__ == "__main__":
    unittest.main()

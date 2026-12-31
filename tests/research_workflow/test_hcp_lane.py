import unittest

from tools.research_workflow.lanes import hcp_synthetic_demo


class HCPLaneTests(unittest.TestCase):
    def test_delegates_family_aware_synthetic_only(self):
        result = hcp_synthetic_demo()
        self.assertEqual(result["status"], "SYNTHETIC_ONLY")
        self.assertFalse(result["protocol_executed"])
        self.assertFalse(result["raw_data_accessed"])
        self.assertFalse(result["scientific_pass"])
        self.assertGreater(result["train_participants"], 0)
        self.assertGreater(result["test_participants"], 0)
        self.assertEqual(result["paired_counts"]["PAIRED"], result["test_participants"])
        self.assertEqual(result, hcp_synthetic_demo())

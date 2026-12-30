"""Regression tests for full-record artifact receipt CI selection."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HELPER_PATH = ROOT / ".github/workflows/round6_experimental_tests.py"
SOURCE = "tools/artifact_receipt_verification.py"
TEST = "tests/artifact_receipt_verification/test_receipts.py"
COMPONENT = "artifact_receipt_verification"


def load_helper():
    spec = importlib.util.spec_from_file_location("round6_receipt_selection", HELPER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_fixture(root, path):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# synthetic fixture\n", encoding="utf-8")


class ReceiptSelectionTests(unittest.TestCase):
    def test_each_path_selects_the_replacement(self):
        helper = load_helper()
        self.assertEqual(helper.COMPONENT_OWNER_PRS[COMPONENT], (656,))
        for changes in ({SOURCE}, {TEST}, {SOURCE, TEST}):
            with self.subTest(changes=changes):
                self.assertEqual(helper.select_components(changes), [COMPONENT])
                self.assertEqual(helper._unmapped_candidate_paths(changes), [])

    def test_missing_companions_block_instead_of_skipping(self):
        helper = load_helper()
        for changed, missing in ((SOURCE, TEST), (TEST, SOURCE)):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                write_fixture(root, changed)
                result = helper.inspect_component(COMPONENT, root, {changed})
                self.assertEqual(result["status"], "BLOCKED")
                field = "missing_required_tests" if missing == TEST else "missing_implementations"
                self.assertIn(missing, result[field])
                write_fixture(root, missing)
                result = helper.inspect_component(COMPONENT, root, {changed})
                self.assertEqual(result["status"], "READY_TO_RUN")
                self.assertEqual(result["tests_to_run"], [TEST])

    def test_unregistered_test_is_not_silently_ignored(self):
        helper = load_helper()
        unknown = "tests/artifact_receipt_verification/test_unregistered.py"
        self.assertIn(COMPONENT, helper.select_components({unknown}))
        self.assertIn(unknown, helper._unmapped_candidate_paths({unknown}))


if __name__ == "__main__":
    unittest.main()

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "council"))
from verify_citations import verify_text  # noqa: E402


class TestVerifyCitations(unittest.TestCase):
    def test_valid_and_missing_citations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "app.py"
            target.write_text("def hello():\n    return 'world'\n", encoding="utf-8")

            doc = (
                "Good: [Verified: app.py:1/hello]\n"
                "Bad line: [Verified: app.py:99]\n"
                "Bad symbol: [Verified: app.py:1/missing_fn]\n"
                "Missing file: [Verified: nope.py:1]\n"
                "Explicit assumption: [Assumed: default timeout]\n"
            )
            updated, summary = verify_text(doc, root)
            self.assertEqual(summary["verified"], 1)
            self.assertEqual(summary["unverified"], 3)
            self.assertEqual(summary["assumed"], 1)
            self.assertIn("[Verified: app.py:1/hello]", updated)
            self.assertEqual(updated.count("[UNVERIFIED - DOWNWEIGHT:"), 3)


if __name__ == "__main__":
    unittest.main()

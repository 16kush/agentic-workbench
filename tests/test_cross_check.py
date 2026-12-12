import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cross_check import prepare_brief  # noqa: E402


class TestCrossCheck(unittest.TestCase):
    def test_prepare_brief_redacts_external_pii_and_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            brief = Path(tmp) / "brief.md"
            brief.write_text(
                'Check why auth fails for user@example.com with api_key = "secret-xyz-123".\n',
                encoding="utf-8",
            )
            cleaned, count = prepare_brief(brief)
            self.assertEqual(count, 2)
            self.assertNotIn("user@example.com", cleaned)
            self.assertNotIn("secret-xyz-123", cleaned)
            self.assertIn("[EMAIL]", cleaned)
            self.assertIn("[REDACTED]", cleaned)


if __name__ == "__main__":
    unittest.main()

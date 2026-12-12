import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from redact import MASK, redact  # noqa: E402


class TestRedact(unittest.TestCase):
    def test_tokens_masks_known_api_keys_and_preserves_fixture_passwords(self):
        sample = 'ghp_1234567890abcdef1234567890abcdef1234\npassword = "admin"\napi_key = "real-secret-value"'
        out, count = redact(sample, "tokens")
        self.assertEqual(count, 1)
        self.assertIn(MASK, out)
        self.assertIn('password = "admin"', out)
        self.assertIn('api_key = "real-secret-value"', out)

    def test_secrets_masks_key_value_but_keeps_safe_placeholders(self):
        sample = (
            'password = "admin"\n'
            'token = "<YOUR_TOKEN>"\n'
            'api_key = "my-secret-99"\n'
            'Authorization: Bearer supersecretvalue123'
        )
        out, count = redact(sample, "secrets")
        self.assertEqual(count, 2)
        self.assertIn('password = "admin"', out)
        self.assertIn('token = "<YOUR_TOKEN>"', out)
        self.assertIn(f'api_key = "{MASK}"', out)
        self.assertIn(f"Authorization: Bearer {MASK}", out)

    def test_external_masks_email_and_phone(self):
        sample = "Contact alice@example.com or +1 555-234-5678 for details."
        out, count = redact(sample, "external")
        self.assertEqual(count, 2)
        self.assertIn("[EMAIL]", out)
        self.assertIn("[PHONE]", out)
        self.assertNotIn("alice@example.com", out)
        self.assertNotIn("555-234-5678", out)

    def test_url_credentials_masked(self):
        sample = "postgres://dbuser:s3cr3tpass@localhost:5432/app"
        out, count = redact(sample, "tokens")
        self.assertEqual(count, 1)
        self.assertEqual(out, f"postgres://dbuser:{MASK}@localhost:5432/app")


if __name__ == "__main__":
    unittest.main()

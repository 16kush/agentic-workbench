import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "council"))
from anonymize_rank import (  # noqa: E402
    anonymize_submissions,
    redact_role_names,
    reverse_bundle,
    score_rankings,
)


class TestAnonymizeRank(unittest.TestCase):
    def test_redact_role_names(self):
        text = "As Adversarial Skeptic (Lens 2), I disagree with End User Flow."
        cleaned = redact_role_names(text)
        self.assertNotIn("Adversarial Skeptic", cleaned)
        self.assertNotIn("Lens 2", cleaned)
        self.assertNotIn("End User Flow", cleaned)
        self.assertIn("[REDACTED-ROLE]", cleaned)

    def test_anonymize_is_deterministic_with_seed_and_reversible(self):
        items = [
            {"role": "Lens 1", "stance": "pro", "text": "Lens 1 says ship it."},
            {"role": "Lens 2", "stance": "con", "text": "Adversarial Skeptic says wait."},
            {"role": "Lens 3", "stance": "neutral", "text": "Simple check."},
        ]
        res1 = anonymize_submissions(items, seed="fixed-seed")
        res2 = anonymize_submissions(items, seed="fixed-seed")
        self.assertEqual(res1, res2)
        labels = [b["label"] for b in res1["blind_bundle"]]
        self.assertEqual(labels, ["Submission A", "Submission B", "Submission C"])
        rev = reverse_bundle(res1["blind_bundle"])
        self.assertEqual([b["label"] for b in rev], ["Submission C", "Submission B", "Submission A"])

    def test_score_rankings_borda_and_tie(self):
        ballots = [
            {"reviewer": "r1", "order": ["Submission B", "Submission A"]},
            {"reviewer": "r2", "order": ["Submission B", "Submission A"]},
        ]
        res = score_rankings(ballots)
        self.assertFalse(res["tie"])
        self.assertEqual(res["standings"][0]["label"], "Submission B")
        self.assertEqual(res["standings"][0]["borda_points"], 4)
        self.assertEqual(res["standings"][0]["mean_rank"], 1.0)

        tied = score_rankings([
            {"reviewer": "r1", "order": ["Submission A", "Submission B"]},
            {"reviewer": "r2", "order": ["Submission B", "Submission A"]},
        ])
        self.assertTrue(tied["tie"])


if __name__ == "__main__":
    unittest.main()

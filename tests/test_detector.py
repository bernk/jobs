"""Tests for the keyword fallback detector (no API key / network needed).

Run with:  python -m pytest    (or: python -m unittest)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from union_jobs.detector import detect_work_available  # noqa: E402


class KeywordDetectorTests(unittest.TestCase):
    def detect(self, text):
        # No anthropic key -> forces the keyword path, which is deterministic.
        return detect_work_available(text, anthropic_api_key="")

    def test_clear_no_work(self):
        d = self.detect("Good morning. There is no work available today. Please check back tomorrow.")
        self.assertEqual(d.status, "none")
        self.assertFalse(d.work_available)
        self.assertEqual(d.method, "keyword")

    def test_clear_work_available(self):
        d = self.detect("Attention members: work is available. The following jobs are open, report to the hall.")
        self.assertEqual(d.status, "available")
        self.assertTrue(d.work_available)

    def test_no_calls_phrasing(self):
        d = self.detect("There are no calls at this time.")
        self.assertEqual(d.status, "none")

    def test_openings_phrasing(self):
        d = self.detect("We have several openings. Now dispatching.")
        self.assertEqual(d.status, "available")

    def test_empty_transcript_is_unclear(self):
        d = self.detect("")
        self.assertEqual(d.status, "unclear")

    def test_ambiguous_is_unclear(self):
        d = self.detect("Thank you for calling the hall. Office hours are nine to five.")
        self.assertEqual(d.status, "unclear")

    def test_both_signals_is_unclear(self):
        d = self.detect("No work for Group A, but jobs are available for Group B.")
        self.assertEqual(d.status, "unclear")


if __name__ == "__main__":
    unittest.main()

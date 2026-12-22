"""No network, PDF or database required for these evidence integrity tests."""

import unittest

from field import counts
from performance import check_budgets
from transfer import score


class EvidenceTests(unittest.TestCase):
    def test_candidates_remain_diagnostics(self):
        item = dict(
            assistant_ms=12,
            status="answered",
            review="candidate",
            expected=["one"],
            recalled=1,
            relevant_hits=1,
            citations=["draft"],
            verified_citations=1,
        )
        data = counts([item])
        self.assertEqual(data["verified"], 1)
        self.assertIsNone(data["precision5"])
        self.assertIsNone(data["recall5"])
        factual = dict(item, review="human_reviewed")
        missing = dict(factual, expected=[], recalled=0, relevant_hits=0)
        data = counts([factual, item, missing])
        self.assertEqual(data["precision5"], 0.2)
        self.assertEqual(data["recall5"], 1)
        self.assertEqual(data["human_reviewed"], 2)

    def test_unmodified_trial_fails(self):
        self.assertNotIn(
            "pass",
            score({"latest": lambda rows: {doc: v for _, doc, v, ready in rows if ready}}).values(),
        )

    def test_incomplete_performance_runs_fail(self):
        with self.assertRaisesRegex(ValueError, "sample count"):
            check_budgets([{"workloads": {}}])

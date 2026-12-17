"""No-network regression tests. Never pass the production transport to execute here."""

import sqlite3
import unittest
from unittest.mock import Mock

from model_budget import LUNA, UNIT, cost, execute, jobs, plans, projections, reserve


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.send = Mock(
            return_value=dict(
                usage=dict(
                    input_tokens=30, output_tokens=10, output_tokens_details={"reasoning_tokens": 3}
                ),
                output=[dict(content=[dict(type="output_text", text='{"quotes":[]}')])],
                status="completed",
            )
        )
        self.one, self.two = jobs(1)[:2]

    def test_no_spend(self):
        for cap, limit in [(0, 1), (1, 0), (-1, 1), (6, 3)]:
            with self.assertRaises(ValueError):
                execute(self.db, self.one, cap, limit, self.send)
        self.send.assert_not_called()

    def test_cache_and_count(self):
        a = execute(self.db, self.one, 1, 1, self.send)
        self.assertEqual(a, execute(self.db, self.one, 1, 1, self.send))
        with self.assertRaises(RuntimeError):
            execute(self.db, self.two, 1, 1, self.send)
        self.send.assert_called_once()

    def test_preflight(self):
        def probe(body):
            self.assertEqual(
                self.db.execute("select held from calls").fetchone()[0], reserve(body["model"])
            )
            self.assertFalse(self.db.in_transaction)
            return self.send(body)

        execute(self.db, self.one, 1, 2, probe)
        self.db.execute("UPDATE calls SET held=?", (UNIT - 1,))
        self.db.commit()
        with self.assertRaises(RuntimeError):
            execute(self.db, self.two, 1, 2, self.send)
        self.send.assert_called_once()

    def test_uncertain_request_blocks_all(self):
        self.send.side_effect = TimeoutError
        for task in [self.one, self.one, self.two]:
            with self.assertRaises(RuntimeError):
                execute(self.db, task, 1, 3, self.send)
        self.send.assert_called_once()

    def test_invalid_response(self):
        self.send.return_value["usage"]["output_tokens"] = 513
        with self.assertRaises(RuntimeError):
            execute(self.db, self.one, 1, 1, self.send)
        self.assertIsNone(self.db.execute("select record from calls").fetchone()[0])

    def test_long_prompt(self):
        self.one[2]["input"] = "क" * 600
        with self.assertRaises(ValueError):
            execute(self.db, self.one, 1, 3, self.send)
        self.send.assert_not_called()

    def test_rates(self):
        self.assertEqual(cost(LUNA, 1000, 100, 100), 141000)
        self.assertEqual(cost("text-embedding-3-small", 1000000), 20000000)
        with self.assertRaises(ValueError):
            cost(LUNA, 1, cached=2)
        with self.assertRaises(ValueError):
            cost(LUNA, -1)
        self.assertAlmostEqual(
            projections([dict(index_tokens=1000, chunks=2)])["indices"]["text-embedding-3-large"][
                "1000"
            ]["usd"],
            0.13,
        )

    def test_pairing(self):
        for cap in (1, 3, 5):
            batch = jobs(cap)
            self.assertEqual(len(batch), plans()[str(cap)]["calls"])
            self.assertLessEqual(plans()[str(cap)]["reserve"], cap)
            for index in {j[0] for j in batch}:
                rows = [j for j in batch if j[0] == index]
                self.assertEqual(len({j[2]["input"] for j in rows}), 1)
                self.assertEqual({j[1] for j in rows}, {0, 1, 2})

import csv
import random
import tempfile
import unittest
from datetime import date
from pathlib import Path
from app.domain import churn_probability, label_is_mature, retention_value, risk_signals
from app.generate import make_snapshot, write_history


class DomainTests(unittest.TestCase):
    def test_no_live_label_or_future_outcome(self):
        row = make_snapshot(random.Random(1), 1, date(2026, 12, 11), historical=False)
        self.assertIsNone(row["churn_30d"])
        self.assertIsNone(row["label_available_date"])
        self.assertGreater(churn_probability(row), 0)
        self.assertLess(churn_probability(row), 1)

    def test_horizon_boundary(self):
        self.assertFalse(label_is_mature("2026-11-12", "2026-12-11"))
        self.assertTrue(label_is_mature("2026-11-11", "2026-12-11"))

    def test_retention_cost_can_exceed_benefit(self):
        self.assertEqual(retention_value(0, 100), -10)
        self.assertAlmostEqual(retention_value(.5, 50), 11)

    def test_risk_signal_has_action(self):
        row = make_snapshot(random.Random(1), 1, date(2026, 12, 11))
        row.update(payment_failures_30d=2, usage_change=-.8)
        self.assertIn("Failed payments: offer billing assistance", risk_signals(row))

    def test_reproducible_history_and_separate_customer_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            one, two = Path(directory) / "one.csv", Path(directory) / "two.csv"
            write_history(one, 1200, date(2026, 12, 11))
            write_history(two, 1200, date(2026, 12, 11))
            self.assertEqual(one.read_bytes(), two.read_bytes())
            with one.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len({r["snapshot_id"] for r in rows}), 1200)
            self.assertEqual(len({r["customer_id"] for r in rows}), 1200)
            self.assertEqual({r["churn_30d"] for r in rows}, {"0", "1"})
            self.assertTrue(all(label_is_mature(r["observation_date"], "2026-12-11") for r in rows))


if __name__ == "__main__":
    unittest.main()


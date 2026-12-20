"""Unit tests for SQL reconciliation and anomaly classification."""

import unittest
from datetime import date
from pathlib import Path

from src.reconciler import run_reconciliation


class TestOperationalReconciler(unittest.TestCase):
    def test_sample_reconciliation_detects_all_anomaly_types(self) -> None:
        findings, summary = run_reconciliation(
            invoices_csv=Path("data/invoices.csv"),
            payments_csv=Path("data/payments.csv"),
            as_of_date=date(2026, 12, 20),
        )
        by_ref = {f.reference_id: f for f in findings}

        self.assertEqual(by_ref["INV-001"].status, "MATCHED")
        self.assertEqual(by_ref["INV-003"].status, "AMOUNT_MISMATCH")
        self.assertEqual(by_ref["INV-004"].status, "DUPLICATE_PAYMENT")
        self.assertEqual(by_ref["INV-005"].status, "LATE_PAYMENT")
        self.assertEqual(by_ref["INV-006"].status, "OVERDUE_UNPAID")
        self.assertEqual(by_ref["INV-009"].status, "PENDING_ON_TIME")
        self.assertEqual(by_ref["PAY-9010"].status, "ORPHAN_PAYMENT")

        self.assertEqual(summary.total_invoices, 12)
        self.assertEqual(summary.matched_count, 5)
        self.assertGreater(summary.anomaly_count, 0)


if __name__ == "__main__":
    unittest.main()

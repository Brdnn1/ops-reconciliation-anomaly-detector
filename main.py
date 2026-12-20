"""CLI entrypoint for Operational Reconciliation & Anomaly Detection."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from src.reconciler import export_reports, run_reconciliation


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reconcile operational invoices against payments via SQLite and flag anomalies."
    )
    parser.add_argument("--invoices", type=Path, default=Path("data/invoices.csv"))
    parser.add_argument("--payments", type=Path, default=Path("data/payments.csv"))
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 20))
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    findings, summary = run_reconciliation(
        invoices_csv=args.invoices,
        payments_csv=args.payments,
        as_of_date=args.as_of,
    )
    csv_path, json_path = export_reports(findings, summary, args.output_dir)

    print(
        f"Invoices: {summary.total_invoices} | Clean Match Rate: {summary.match_rate_pct:.1f}% "
        f"| Anomalies/Pending: {summary.anomaly_count}"
    )
    print(
        f"Expected: ${summary.total_expected_usd:,.2f} | Paid: ${summary.total_paid_usd:,.2f} "
        f"| Net Variance: ${summary.net_variance_usd:+,.2f}"
    )
    print("-" * 86)
    for f in findings:
        if f.status != "MATCHED":
            print(f"[{f.severity:<6}] {f.reference_id:<10} {f.status:<18} {f.detail}")
    print(f"\nExported reports:\n- {csv_path}\n- {json_path}")


if __name__ == "__main__":
    main()

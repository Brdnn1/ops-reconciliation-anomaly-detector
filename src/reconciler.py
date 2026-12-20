"""SQLite-backed operational reconciliation engine and anomaly classifier."""

from __future__ import annotations

import csv
import json
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class ReconciliationFinding:
    """Single reconciliation outcome for an invoice or orphan payment."""

    reference_id: str
    merchant_id: str
    expected_amount_usd: float
    total_paid_usd: float
    variance_usd: float
    payment_count: int
    due_date: str
    latest_payment_date: str
    status: str
    severity: str
    detail: str


@dataclass(frozen=True)
class ReconciliationSummary:
    """Executive KPI summary of a reconciliation run."""

    total_invoices: int
    matched_count: int
    anomaly_count: int
    match_rate_pct: float
    total_expected_usd: float
    total_paid_usd: float
    net_variance_usd: float
    status_breakdown: dict[str, int]


_SCHEMA_SQL = """
CREATE TABLE invoices (
    invoice_id TEXT PRIMARY KEY,
    merchant_id TEXT NOT NULL,
    expected_amount_usd REAL NOT NULL,
    due_date TEXT NOT NULL
);

CREATE TABLE payments (
    payment_id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL,
    paid_amount_usd REAL NOT NULL,
    payment_date TEXT NOT NULL,
    channel TEXT NOT NULL
);
"""

_INVOICE_AGG_SQL = """
SELECT
    i.invoice_id,
    i.merchant_id,
    i.expected_amount_usd,
    i.due_date,
    COUNT(p.payment_id) AS payment_count,
    COALESCE(SUM(p.paid_amount_usd), 0.0) AS total_paid_usd,
    MAX(p.payment_date) AS latest_payment_date,
    ROUND(COALESCE(SUM(p.paid_amount_usd), 0.0) - i.expected_amount_usd, 2) AS variance_usd
FROM invoices i
LEFT JOIN payments p ON i.invoice_id = p.invoice_id
GROUP BY i.invoice_id, i.merchant_id, i.expected_amount_usd, i.due_date
ORDER BY i.invoice_id;
"""

_ORPHAN_PAYMENTS_SQL = """
SELECT
    p.payment_id,
    p.invoice_id,
    p.paid_amount_usd,
    p.payment_date,
    p.channel
FROM payments p
LEFT JOIN invoices i ON p.invoice_id = i.invoice_id
WHERE i.invoice_id IS NULL
ORDER BY p.payment_id;
"""


def _load_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def run_reconciliation(
    invoices_csv: Path,
    payments_csv: Path,
    as_of_date: date,
    tolerance_usd: float = 0.01,
) -> tuple[list[ReconciliationFinding], ReconciliationSummary]:
    """Load CSV data into SQLite, execute SQL checks, and classify operational anomalies."""
    invoice_rows = _load_csv_rows(invoices_csv)
    payment_rows = _load_csv_rows(payments_csv)

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(_SCHEMA_SQL)
        conn.executemany(
            "INSERT INTO invoices (invoice_id, merchant_id, expected_amount_usd, due_date) "
            "VALUES (:invoice_id, :merchant_id, :expected_amount_usd, :due_date)",
            [
                {
                    "invoice_id": r["invoice_id"].strip(),
                    "merchant_id": r["merchant_id"].strip(),
                    "expected_amount_usd": float(r["expected_amount_usd"]),
                    "due_date": r["due_date"].strip(),
                }
                for r in invoice_rows
            ],
        )
        conn.executemany(
            "INSERT INTO payments (payment_id, invoice_id, paid_amount_usd, payment_date, channel) "
            "VALUES (:payment_id, :invoice_id, :paid_amount_usd, :payment_date, :channel)",
            [
                {
                    "payment_id": r["payment_id"].strip(),
                    "invoice_id": r["invoice_id"].strip(),
                    "paid_amount_usd": float(r["paid_amount_usd"]),
                    "payment_date": r["payment_date"].strip(),
                    "channel": r["channel"].strip(),
                }
                for r in payment_rows
            ],
        )

        findings: list[ReconciliationFinding] = []
        breakdown: dict[str, int] = {}

        for row in conn.execute(_INVOICE_AGG_SQL).fetchall():
            status, severity, detail = _classify_invoice_row(row, as_of_date, tolerance_usd)
            breakdown[status] = breakdown.get(status, 0) + 1
            findings.append(
                ReconciliationFinding(
                    reference_id=row["invoice_id"],
                    merchant_id=row["merchant_id"],
                    expected_amount_usd=round(row["expected_amount_usd"], 2),
                    total_paid_usd=round(row["total_paid_usd"], 2),
                    variance_usd=round(row["variance_usd"], 2),
                    payment_count=int(row["payment_count"]),
                    due_date=row["due_date"],
                    latest_payment_date=row["latest_payment_date"] or "",
                    status=status,
                    severity=severity,
                    detail=detail,
                )
            )

        for orphan in conn.execute(_ORPHAN_PAYMENTS_SQL).fetchall():
            status = "ORPHAN_PAYMENT"
            breakdown[status] = breakdown.get(status, 0) + 1
            findings.append(
                ReconciliationFinding(
                    reference_id=orphan["payment_id"],
                    merchant_id="UNKNOWN",
                    expected_amount_usd=0.0,
                    total_paid_usd=round(orphan["paid_amount_usd"], 2),
                    variance_usd=round(orphan["paid_amount_usd"], 2),
                    payment_count=1,
                    due_date="",
                    latest_payment_date=orphan["payment_date"],
                    status=status,
                    severity="HIGH",
                    detail=f"Payment references missing invoice '{orphan['invoice_id']}' via {orphan['channel']}.",
                )
            )

        total_invoices = len(invoice_rows)
        matched_count = breakdown.get("MATCHED", 0)
        anomaly_count = sum(c for k, c in breakdown.items() if k != "MATCHED")
        match_rate = (matched_count / total_invoices * 100.0) if total_invoices > 0 else 0.0
        total_expected = sum(float(r["expected_amount_usd"]) for r in invoice_rows)
        total_paid = sum(float(r["paid_amount_usd"]) for r in payment_rows)

        summary = ReconciliationSummary(
            total_invoices=total_invoices,
            matched_count=matched_count,
            anomaly_count=anomaly_count,
            match_rate_pct=round(match_rate, 2),
            total_expected_usd=round(total_expected, 2),
            total_paid_usd=round(total_paid, 2),
            net_variance_usd=round(total_paid - total_expected, 2),
            status_breakdown=breakdown,
        )
        return findings, summary
    finally:
        conn.close()


def _classify_invoice_row(
    row: sqlite3.Row,
    as_of_date: date,
    tolerance_usd: float,
) -> tuple[str, str, str]:
    payment_count = int(row["payment_count"])
    variance = float(row["variance_usd"])
    due = date.fromisoformat(row["due_date"])

    if payment_count == 0:
        if as_of_date > due:
            days_late = (as_of_date - due).days
            return "OVERDUE_UNPAID", "HIGH", f"Unpaid invoice overdue by {days_late} day(s)."
        return "PENDING_ON_TIME", "LOW", "Invoice still within due date window."

    if payment_count > 1:
        return (
            "DUPLICATE_PAYMENT",
            "HIGH",
            f"Detected {payment_count} payments totaling ${row['total_paid_usd']:,.2f}.",
        )

    if abs(variance) > tolerance_usd:
        return (
            "AMOUNT_MISMATCH",
            "HIGH" if variance < 0 else "MEDIUM",
            f"Paid amount differs by ${variance:+,.2f} vs expected.",
        )

    paid_dt = date.fromisoformat(row["latest_payment_date"])
    if paid_dt > due:
        days_late = (paid_dt - due).days
        return "LATE_PAYMENT", "MEDIUM", f"Settled in full but {days_late} day(s) after due date."

    return "MATCHED", "NONE", "Exact amount reconciled on or before due date."


def export_reports(
    findings: list[ReconciliationFinding],
    summary: ReconciliationSummary,
    output_dir: Path,
) -> tuple[Path, Path]:
    """Export detailed anomalies CSV and executive KPI JSON report."""
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "reconciliation_report.csv"
    json_path = output_dir / "executive_summary.json"

    fieldnames = [
        "reference_id",
        "merchant_id",
        "status",
        "severity",
        "expected_amount_usd",
        "total_paid_usd",
        "variance_usd",
        "payment_count",
        "due_date",
        "latest_payment_date",
        "detail",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for f in findings:
            writer.writerow(
                {
                    "reference_id": f.reference_id,
                    "merchant_id": f.merchant_id,
                    "status": f.status,
                    "severity": f.severity,
                    "expected_amount_usd": f.expected_amount_usd,
                    "total_paid_usd": f.total_paid_usd,
                    "variance_usd": f.variance_usd,
                    "payment_count": f.payment_count,
                    "due_date": f.due_date,
                    "latest_payment_date": f.latest_payment_date,
                    "detail": f.detail,
                }
            )

    summary_payload = {
        "total_invoices": summary.total_invoices,
        "matched_count": summary.matched_count,
        "anomaly_count": summary.anomaly_count,
        "match_rate_pct": summary.match_rate_pct,
        "total_expected_usd": summary.total_expected_usd,
        "total_paid_usd": summary.total_paid_usd,
        "net_variance_usd": summary.net_variance_usd,
        "status_breakdown": summary.status_breakdown,
    }
    json_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    return csv_path, json_path

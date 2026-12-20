-- Analytical SQL queries for operational invoice-to-payment reconciliation

-- 1. Invoice-level payment aggregation and variance check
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
LEFT JOIN payments p
    ON i.invoice_id = p.invoice_id
GROUP BY
    i.invoice_id,
    i.merchant_id,
    i.expected_amount_usd,
    i.due_date
ORDER BY i.invoice_id;

-- 2. Orphan payments with no matching invoice record
SELECT
    p.payment_id,
    p.invoice_id,
    p.paid_amount_usd,
    p.payment_date,
    p.channel
FROM payments p
LEFT JOIN invoices i
    ON p.invoice_id = i.invoice_id
WHERE i.invoice_id IS NULL
ORDER BY p.payment_id;

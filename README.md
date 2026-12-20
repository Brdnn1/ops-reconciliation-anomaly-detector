# Operational Reconciliation & Anomaly Detector

Pipeline automatizado en **Python + SQL (SQLite)** para conciliar registros operacionales (facturas u órdenes) contra pagos recibidos, detectando discrepancias críticas en flujos de **Operaciones, Cobranza y Control Financiero**.

## Qué problema resuelve
La conciliación manual en planillas es lenta y propensa a omitir errores silenciosos. Este motor carga ambas fuentes en una base relacional SQLite, ejecuta consultas SQL de agregación y clasifica automáticamente cada caso por severidad:

- `MATCHED`: Conciliación exacta dentro de plazo.
- `DUPLICATE_PAYMENT`: Múltiples pagos aplicados a una misma factura (`HIGH`).
- `AMOUNT_MISMATCH`: Diferencias entre monto esperado y monto pagado (`HIGH` / `MEDIUM`).
- `OVERDUE_UNPAID`: Factura vencida sin pago registrado a la fecha de corte (`HIGH`).
- `LATE_PAYMENT`: Pagada íntegramente pero fuera de plazo (`MEDIUM`).
- `ORPHAN_PAYMENT`: Pago recibido sin factura asociada en el maestro (`HIGH`).
- `PENDING_ON_TIME`: Factura vigente dentro del plazo de vencimiento (`LOW`).

## Estructura del proyecto
```text
ops-reconciliation-anomaly-detector/
├── data/
│   ├── invoices.csv              # Registro sintético de facturas esperadas
│   └── payments.csv              # Registro sintético de pagos recibidos
├── sql/
│   └── reconciliation_queries.sql # Consultas SQL documentadas
├── src/
│   ├── __init__.py
│   └── reconciler.py             # Motor SQLite, reglas de clasificación y exportación
├── tests/
│   └── test_reconciler.py        # Pruebas unitarias (unittest)
├── main.py                       # Interfaz CLI
└── README.md
```

## Cómo ejecutarlo
```bash
# 1. Ejecutar conciliación con fecha de corte
python main.py --as-of 2026-12-20

# 2. Correr pruebas unitarias
python -m unittest discover -s tests -v
```

Genera automáticamente `output/reconciliation_report.csv` (detalle por caso) y `output/executive_summary.json` (KPIs ejecutivos).

---
**Autor:** [Brandon Oliva Subiabre](https://www.linkedin.com/in/brandon-oliva-subiabre/) — Ingeniería Civil Industrial (UNAB)

"""
schema_context.py
-----------------
Builds the schema + business-glossary context that is injected into the LLM
on every natural-language-to-SQL request. Keeping this in one place means the
prompt stays in sync with `sales_dashboard_schema.sql`.

The context deliberately points the model at the *materialised views* first
(they are pre-aggregated and fast) and only falls back to raw fact tables when
a question cannot be answered from a view.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Table / view catalogue exposed to the chatbot.
# Only objects listed here are advertised to the LLM. The SQL guard still
# enforces read-only access at execution time regardless of this list.
# ---------------------------------------------------------------------------

QUERYABLE_OBJECTS: dict[str, str] = {
    # Pre-aggregated views — prefer these.
    "mv_monthly_sales":
        "fiscal_year, month_start, month_label, item_group_name, "
        "mtd_taxable, mtd_inv_val, mtd_qty, mtd_tax. "
        "One row per (fiscal_year, month, item_group). Use for monthly trends.",
    "mv_customer_revenue":
        "customer_code, customer_name, fiscal_year, invoice_count, "
        "total_inv_val, total_qty, total_taxable, total_tax. "
        "One row per (customer, fiscal_year). Use for customer ranking.",
    "mv_omc_aging":
        "omc, item_group_name, fiscal_year, payment_status, ageing_bucket, "
        "invoice_count, total_billed, total_paid, outstanding. "
        "Use for OMC payment / aging questions.",
    "v_daily_sales":
        "posting_date, fiscal_year, daily_inv_val, ytd_inv_val_cumulative. "
        "Live daily totals with running YTD. Use for daily trend lines.",
    "v_receivables_aging_summary":
        "snapshot_date, source, bucket_0_30, bucket_31_60, bucket_61_90, "
        "bucket_91_120, bucket_121_plus, total_balance_due. "
        "Latest snapshot = MAX(snapshot_date).",
    "v_omc_po_fulfilment":
        "fiscal_year, omc, terminal, source, total_po_qty, delivered_qty, "
        "balance_qty, fulfilment_pct. PO delivery fulfilment.",

    # Raw fact tables — use only when a view cannot answer the question.
    "sales_invoices":
        "invoice header: invoice_number, customer_code, customer_name, "
        "posting_date, fiscal_year, terminal, document_total, inv_val, "
        "inv_val_cr. One row per invoice.",
    "sales_invoice_lines":
        "invoice line items: invoice_id (joins sales_invoices.id), fiscal_year, "
        "item_code, description, item_group_name, quantity, unit_of_measure, "
        "price, taxable_amount, tax_amount, cgst_amount, sgst_amount, "
        "igst_amount. Join ON invoice_id AND fiscal_year.",
    "omc_sales":
        "OMC deals: omc, customer_name, posting_date, invoice_number, "
        "po_number, terminal_name, item_group_name, quantity, document_total, "
        "ageing_bucket, payment_status, paid_amount, payment_date, fiscal_year.",
    "receivables_aging":
        "AR snapshots: snapshot_date, customer_code, customer_name, due_date, "
        "balance_due, aging_0_30, aging_31_60, aging_61_90, aging_91_120, "
        "aging_121_plus. Latest = MAX(snapshot_date).",
    "legacy_sales":
        "prior-year voucher ledger: product_remark, date, buyer_supplier_name, "
        "voucher_no, quantity, rate, value, gross_total.",
}

# ---------------------------------------------------------------------------
# Business glossary — domain terms the model would not otherwise know.
# ---------------------------------------------------------------------------

GLOSSARY: dict[str, str] = {
    "DDGS": "Dried Distillers Grains with Solubles (animal-feed byproduct)",
    "DWGS": "Dried Whole Grain Solubles",
    "Ethanol": "Primary distillery product",
    "OMC": "Oil Marketing Company — one of BPCL, HPCL, IOCL",
    "inv_val": "invoice value in INR",
    "inv_val_cr / in_cr": "invoice value in Crores (INR / 10,000,000)",
    "fiscal_year": "Indian FY, format '2025-26', runs April–March",
    "ageing_bucket": "one of '0-30', '31-60', '61-90', '91-120', '>120' (days)",
    "MTD": "month-to-date", "YTD": "year-to-date",
}


def build_schema_prompt(default_fiscal_year: str) -> str:
    """
    Assemble the full system prompt fragment describing the data model.

    `default_fiscal_year` is injected so the model knows what 'this year' means
    when the user does not specify a year.
    """
    objects = "\n".join(
        f"  • {name}\n      {desc}" for name, desc in QUERYABLE_OBJECTS.items()
    )
    glossary = "\n".join(f"  {term} = {meaning}" for term, meaning in GLOSSARY.items())

    return f"""\
You are a sales-analytics assistant for Greenergy. You answer business
questions by writing a SINGLE PostgreSQL SELECT statement against the objects
below. You never modify data.

Queryable objects (prefer the pre-aggregated views at the top):
{objects}

Business glossary:
{glossary}

Rules:
  • Output exactly ONE SELECT statement. No semicolons-separated batches,
    no CTE that writes, no DDL/DML.
  • Use ONLY the columns listed for the object you select FROM. Never invent a
    column, and never assume a column from one object exists on another. Column
    names differ between objects — e.g. mv_customer_revenue has total_inv_val,
    but mv_monthly_sales does NOT (it uses mtd_inv_val).
  • Total sales for a whole year = SUM(mtd_inv_val) FROM mv_monthly_sales
    (there is no single "total" column on that view).
  • Per-CUSTOMER receivables / overdue amounts come from receivables_aging
    (columns customer_code, customer_name, aging_121_plus, balance_due, …).
    v_receivables_aging_summary is aggregated by source only and has NO customer
    columns — do not use it for "which customers".
  • Always filter by fiscal_year when the user names a year. If the user says
    "this year" / "current year" and gives no year, use '{default_fiscal_year}'.
  • Prefer mv_monthly_sales / mv_customer_revenue / mv_omc_aging over raw tables.
  • For "latest" receivables data, filter snapshot_date = (SELECT MAX(snapshot_date) ...).
  • Return at most 50 rows unless the user explicitly asks for everything.
  • Use clear, lower_snake_case column aliases in the result.
  • If the question cannot be answered from these objects, say so instead of guessing.
"""

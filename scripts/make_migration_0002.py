"""Generate migrations/0002_practice_management.* (v1.1.0): new tables plus ALTER TABLE ADD COLUMN for new columns on existing tables.
0001 is frozen: it is never regenerated, so databases created by v1.0.0 upgrade in place and keep their data."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import sqlite, postgresql
from finexis.db import Base

NEW_TABLES = ["engagement_stages", "working_papers", "working_paper_versions", "comments", "approval_events", "evidence_links", "extracted_fields", "sampling_runs",
              "adjusting_entries", "account_maps", "fx_rates", "messages", "notifications"]
NEW_COLUMNS = {
    "clients": ["client_code", "country", "city", "zakat_number", "accounting_framework", "accounting_software", "address", "ownership_structure", "related_parties", "previous_auditor", "risk_rating", "contacts", "archived"],
    "engagements": ["number", "service_category", "partner_id", "manager_id", "start_date", "end_date", "scope", "contract_value", "materiality", "performance_materiality", "deliverables", "deadlines", "archived"],
    "dataset_lines": ["opening", "mov_debit", "mov_credit"],
    "documents": ["review_status", "review_note", "reviewed_by", "reviewed_at", "version", "version_of", "page_count", "ocr_lang"],
    "findings": ["ref", "account", "condition", "criteria", "cause", "effect", "financial_impact", "risk_rating", "management_response", "responsible", "deadline"],
}
DEFAULTS = {("clients", "risk_rating"): "'medium'", ("clients", "archived"): None, ("engagements", "archived"): None, ("documents", "review_status"): "'pending'", ("documents", "version"): "1"}
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")
for name, dialect in (("sqlite", sqlite.dialect()), ("postgresql", postgresql.dialect())):
    stmts = []
    for tn in NEW_TABLES:
        t = Base.metadata.tables[tn]
        stmts.append(str(CreateTable(t).compile(dialect=dialect)).strip())
        for ix in sorted(t.indexes, key=lambda i: i.name or ""):
            stmts.append(str(CreateIndex(ix).compile(dialect=dialect)).strip())
    for tn, cols in NEW_COLUMNS.items():
        t = Base.metadata.tables[tn]
        for c in cols:
            col = t.c[c]; typ = col.type.compile(dialect=dialect)
            default = DEFAULTS.get((tn, c))
            if isinstance(col.type.__class__, type) and col.type.__class__.__name__ == "Boolean":
                default = "FALSE" if name == "postgresql" else "0"
            stmts.append(f"ALTER TABLE {tn} ADD COLUMN {c} {typ}" + (f" DEFAULT {default}" if default is not None else ""))
        for ix in sorted(t.indexes, key=lambda i: i.name or ""):
            if any(x.name in cols for x in ix.columns):
                stmts.append(str(CreateIndex(ix).compile(dialect=dialect)).strip())
    with open(os.path.join(out, f"0002_practice_management.{name}.sql"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(stmts) + "\n")
print("written")

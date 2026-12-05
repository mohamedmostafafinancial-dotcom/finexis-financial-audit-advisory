"""Generate migrations/0003_production_readiness.* (v1.2.0): backup_records, login_attempts, system_settings,
mfa_recovery_codes, ai_usage + engagements.locked. 0001/0002 stay frozen."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import sqlite, postgresql
from finexis.db import Base

NEW_TABLES = ["backup_records", "login_attempts", "system_settings", "mfa_recovery_codes", "ai_usage"]
NEW_COLUMNS = {"engagements": ["locked"]}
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
            default = "FALSE" if (name == "postgresql") else "0" if col.type.__class__.__name__ == "Boolean" else None
            stmts.append(f"ALTER TABLE {tn} ADD COLUMN {c} {typ}" + (f" DEFAULT {default}" if default is not None else ""))
    with open(os.path.join(out, f"0003_production_readiness.{name}.sql"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(stmts) + "\n")
print("written 0003")

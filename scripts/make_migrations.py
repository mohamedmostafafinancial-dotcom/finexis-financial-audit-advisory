"""Regenerate migrations/0001_initial.* from the SQLAlchemy models (DDL for both dialects)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import sqlite, postgresql
from finexis.db import Base

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")
if os.environ.get("FINEXIS_REGEN_0001") != "1":
    sys.exit("0001 is frozen since v1.0.0; see make_migration_0002.py")
for name, dialect in (("sqlite", sqlite.dialect()), ("postgresql", postgresql.dialect())):
    stmts = []
    for t in Base.metadata.sorted_tables:
        if t.name == "schema_migrations":
            continue
        stmts.append(str(CreateTable(t).compile(dialect=dialect)).strip())
        for ix in sorted(t.indexes, key=lambda i: i.name or ""):
            stmts.append(str(CreateIndex(ix).compile(dialect=dialect)).strip())
    with open(os.path.join(out, f"0001_initial.{name}.sql"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(stmts) + "\n")
print("written")

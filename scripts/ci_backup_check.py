"""Backup & restore validation for the Docker CI workflow (Job 5).

Creates a real backup of the running stack's database, restores it, and verifies
record counts, relationships and financial balances survive the round trip.
"""
import sys
from sqlalchemy import text
from finexis.config import Settings
from finexis.app import make_app
from finexis.backup import make_backup, restore_backup
from finexis.db import Client, Engagement

def main():
    s = Settings(); app = make_app(s)
    db = app.ctx["Session"]()
    before = {"clients": db.query(Client).count(), "engagements": db.query(Engagement).count(),
              "stages": db.execute(text("SELECT count(*) FROM engagement_stages")).scalar(),
              "balances": db.execute(text("SELECT COALESCE(sum(debit - credit), 0) FROM dataset_lines")).scalar()}
    db.close()
    path = make_backup(s)
    print("backup created:", path)
    restore_backup(s, path)
    db = app.ctx["Session"]()
    after = {"clients": db.query(Client).count(), "engagements": db.query(Engagement).count(),
             "stages": db.execute(text("SELECT count(*) FROM engagement_stages")).scalar(),
             "balances": db.execute(text("SELECT COALESCE(sum(debit - credit), 0) FROM dataset_lines")).scalar()}
    db.close()
    for k in ("clients", "engagements", "stages", "balances"):
        assert str(after[k]) == str(before[k]), f"{k} changed after restore: {before[k]} -> {after[k]}"
    print(f"restore verified: clients={after['clients']} engagements={after['engagements']} stage_rows={after['stages']} net_balance={after['balances']}")
    print("BACKUP RESTORE OK")

if __name__ == "__main__":
    main()

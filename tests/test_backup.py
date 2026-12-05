"""v1.2.0 backup system tests: per-dialect adapters, real backup + real restore, retention,
encryption, integrity verification, history records. PostgreSQL tests run against a real local
server (pgserver) and are skipped when it is unavailable."""
import os, shutil, sqlite3, tarfile, tempfile, unittest
import sqlalchemy as sa
from finexis.config import Settings
from finexis import backup as bk
from finexis.migrate import migrate
from finexis.db import make_engine, make_sessionmaker, Client, Tenant

def mk_settings(url, tmp):
    os.environ["FINEXIS_ENV"] = "test"
    s = Settings.__new__(Settings); Settings.__init__(s)
    s.env = "test"; s.data_dir = tmp; s.doc_dir = os.path.join(tmp, "documents_test")
    s.database_url = url; s.secret_key = "backup-test-secret"; s.backup_keep = 3; s.backup_encrypt = False
    return s

def seed_rows(url, n_clients=3):
    eng = make_engine(url); migrate(eng)
    db = make_sessionmaker(eng)()
    db.add(Tenant(id="t1", name="Firm")); db.flush()
    for i in range(n_clients):
        db.add(Client(id=f"c{i}", tenant_id="t1", name_en=f"Client {i}"))
    db.commit(); db.close(); eng.dispose()

def count_clients(url):
    eng = make_engine(url)
    if url.startswith("sqlite"):
        with eng.connect() as c:
            n = c.execute(sa.text("select count(*) from clients")).scalar()
    else:
        with eng.connect() as c:
            n = c.execute(sa.text("select count(*) from clients")).scalar()
    eng.dispose(); return n

class TestSqliteAdapter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.url = f"sqlite:///{self.tmp}/a.db"
        self.s = mk_settings(self.url, self.tmp); seed_rows(self.url)
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
    def test_roundtrip_and_history(self):
        out = bk.make_backup(self.s, created_by="u1")
        hist = bk.backup_history(self.s)   # checked before restore: a full restore replaces the records table too
        self.assertEqual(hist[0]["dialect"], "sqlite"); self.assertEqual(hist[0]["status"], "ok"); self.assertEqual(hist[0]["created_by"], "u1")
        self.assertEqual(hist[0]["sha256"], bk._sha(out))
        os.remove(f"{self.tmp}/a.db")
        self.assertGreaterEqual(bk.restore_backup(self.s, out), 1)
        self.assertEqual(count_clients(self.url), 3)
    def test_retention_prunes(self):
        paths = [bk.make_backup(self.s) for _ in range(5)]
        left = [p for p in paths if os.path.exists(p)]
        self.assertEqual(len(left), self.s.backup_keep)
    def test_encryption_roundtrip(self):
        self.s.backup_encrypt = True
        out = bk.make_backup(self.s); self.assertTrue(out.endswith(".enc"))
        v = bk.verify_archive(self.s, out); self.assertTrue(v["checksums_ok"])
        os.remove(f"{self.tmp}/a.db")
        bk.restore_backup(self.s, out); self.assertEqual(count_clients(self.url), 3)
    def test_verify_archive(self):
        out = bk.make_backup(self.s)
        v = bk.verify_archive(self.s, out)
        self.assertTrue(v["checksums_ok"]); self.assertEqual(v["dialect"], "sqlite")

class TestPostgresAdapter(unittest.TestCase):
    def setUp(self):
        try:
            import pgserver
        except ImportError:
            self.skipTest("pgserver not installed")
        self.pg_tmp = tempfile.mkdtemp(); self.tmp = tempfile.mkdtemp()
        self.srv = pgserver.get_server(self.pg_tmp)
        self.url = self.srv.get_uri()
        self.s = mk_settings(self.url, self.tmp)
        seed_rows(self.url, n_clients=4)
    def tearDown(self):
        try: self.srv.cleanup()
        except Exception: pass
        shutil.rmtree(self.pg_tmp, ignore_errors=True); shutil.rmtree(self.tmp, ignore_errors=True)
    def _drop_schema(self):
        e = sa.create_engine(self.url)
        with e.begin() as c:
            c.execute(sa.text("DROP SCHEMA public CASCADE")); c.execute(sa.text("CREATE SCHEMA public"))
        e.dispose()
    def test_pg_dump_restore_real(self):
        out = bk.make_backup(self.s, created_by="u9")
        hist = bk.backup_history(self.s)
        self.assertEqual(hist[0]["dialect"], "postgresql"); self.assertEqual(hist[0]["status"], "ok"); self.assertEqual(hist[0]["created_by"], "u9")
        v = bk.verify_archive(self.s, out)
        self.assertTrue(v["checksums_ok"]); self.assertTrue(v.get("pg_dump_readable")); self.assertGreater(v.get("toc_entries", 0), 10)
        self._drop_schema()
        with self.assertRaises(Exception):
            count_clients(self.url)   # table is really gone
        n = bk.restore_backup(self.s, out); self.assertGreaterEqual(n, 1)
        self.assertEqual(count_clients(self.url), 4)
        # relations and indexes came back
        e = sa.create_engine(self.url)
        with e.connect() as c:
            idx = c.execute(sa.text("SELECT count(*) FROM pg_indexes WHERE schemaname='public'")).scalar()
            fks = c.execute(sa.text("SELECT count(*) FROM information_schema.table_constraints WHERE constraint_type='FOREIGN KEY'")).scalar()
        e.dispose()
        self.assertGreater(idx, 20); self.assertGreater(fks, 10)
    def test_pg_tamper_detected(self):
        out = bk.make_backup(self.s); d = tempfile.mkdtemp()
        tarfile.open(out).extractall(d, filter="data")
        open(os.path.join(d, "database.dump"), "ab").write(b"x")
        bad = os.path.join(d, "bad.tar.gz")
        with tarfile.open(bad, "w:gz") as t:
            for f in ("database.dump", "manifest.json"): t.add(os.path.join(d, f), f)
        with self.assertRaises(RuntimeError): bk.restore_backup(self.s, bad)
        shutil.rmtree(d)
    def test_pg_dialect_mismatch_refused(self):
        out = bk.make_backup(self.s)
        s2 = mk_settings(f"sqlite:///{self.tmp}/other.db", self.tmp)
        with self.assertRaises(RuntimeError): bk.restore_backup(s2, out)

if __name__ == "__main__":
    unittest.main()

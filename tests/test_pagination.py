import unittest
from tests.test_api import Base

class TestPagination(Base):
    def setUp(self):
        super().setUp()
        self.t = self.login("manager")

    def test_legacy_array_without_params(self):
        c, b = self.api("GET", "/api/clients", self.t)
        self.assertEqual(c, 200); self.assertIsInstance(b, list)

    def test_envelope_contract(self):
        c, b = self.api("GET", "/api/clients?page=1&page_size=2", self.t)
        self.assertEqual(c, 200, b)
        for k in ("items", "page", "page_size", "total_records", "total_pages", "has_next", "has_prev"):
            self.assertIn(k, b)
        self.assertEqual(b["page"], 1); self.assertEqual(b["page_size"], 2)
        self.assertEqual(len(b["items"]), min(2, b["total_records"]))
        self.assertEqual(b["total_pages"], (b["total_records"] + 1) // 2)
        self.assertFalse(b["has_prev"])
        self.assertEqual(b["has_next"], b["total_pages"] > 1)

    def test_page_beyond_last_is_400(self):
        c, b = self.api("GET", "/api/clients?page=9999&page_size=5", self.t)
        self.assertEqual(c, 400); self.assertIn("beyond the last page", b["error"])

    def test_bad_params(self):
        self.assertEqual(self.api("GET", "/api/clients?page=abc", self.t)[0], 400)
        self.assertEqual(self.api("GET", "/api/clients?page=0", self.t)[0], 400)
        self.assertEqual(self.api("GET", "/api/clients?page_size=0", self.t)[0], 400)
        self.assertEqual(self.api("GET", "/api/clients?page_size=201", self.t)[0], 400)
        self.assertEqual(self.api("GET", "/api/clients?page=1&order=sideways", self.t)[0], 400)

    def test_sort_whitelist_rejects_injection(self):
        c, _ = self.api("GET", "/api/clients?page=1&sort_by=name_en", self.t)
        self.assertEqual(c, 200)
        for bad in ("cr_number; DROP TABLE clients", "1=1", "name_en DESC;--", "nonexistent_col"):
            c, b = self.api("GET", f"/api/clients?page=1&sort_by={bad.replace(' ', '%20')}", self.t)
            self.assertEqual(c, 400, bad); self.assertIn("sort_by", b["error"])

    def test_search_inside_envelope(self):
        c, b = self.api("GET", "/api/clients?page=1&q=alfa", self.t)
        self.assertEqual(c, 200)
        self.assertTrue(all("alfa" in x["name_en"].lower() for x in b["items"]))
        self.assertGreaterEqual(b["total_records"], 1)

    def test_engagements_and_working_papers_paginate(self):
        for path in ("/api/engagements?page=1&page_size=3", "/api/working-papers?page=1&page_size=3"):
            c, b = self.api("GET", path, self.t)
            self.assertEqual(c, 200, path); self.assertIn("items", b, path)

if __name__ == "__main__":
    unittest.main()

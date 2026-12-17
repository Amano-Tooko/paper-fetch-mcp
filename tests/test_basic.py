# -*- coding: utf-8 -*-
"""Offline basic tests: python -m unittest discover -s tests -v"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from paper_fetch_mcp import server


class TestBasics(unittest.TestCase):
    def test_doi_safe(self):
        self.assertEqual(server._doi_safe("10.1007/S40435-026-02147-5"),
                         "10.1007_s40435-026-02147-5")
        self.assertEqual(server._doi_safe("10.1007/a b?c=1"), "10.1007_a_b_c_1")

    def test_invalid_doi(self):
        r = server.paper_fetch("not-a-doi")
        self.assertFalse(r.ok)
        self.assertIn("不像合法DOI", r.message)

    def test_invalid_url(self):
        r = server.paper_fetch_url("ftp://example.com/x.pdf")
        self.assertFalse(r.ok)
        self.assertIn("不像URL", r.message)

    def test_empty_query(self):
        r = server.paper_search("   ")
        self.assertFalse(r.ok)

    def test_cache_hit(self):
        d = tempfile.mkdtemp()
        pdf = Path(d) / "10.1007_s40435-026-02147-5.pdf"
        pdf.write_bytes(b"%PDF-1.4\n" + b"x" * 60_000)
        with mock.patch.object(server, "UNPAYWALL_EMAIL", "test@example.com"):
            r = server.paper_fetch("10.1007/s40435-026-02147-5", out_dir=d, extract_text=False)
        self.assertTrue(r.ok)
        self.assertEqual(r.source, "cache")
        self.assertEqual(r.path, str(pdf.resolve()))

    def test_cache_ignores_invalid_file(self):
        d = tempfile.mkdtemp()
        pdf = Path(d) / "10.1007_s40435-026-02147-5.pdf"
        pdf.write_bytes(b"not a pdf" + b"x" * 60_000)
        self.assertFalse(server._is_pdf_file(pdf))

    def test_openalex_oa(self):
        fake = json.dumps({"best_oa_location": {"pdf_url": "https://oa.example/x.pdf"}}).encode()
        with mock.patch.object(server, "_http_get", return_value=fake):
            self.assertEqual(server._openalex_oa("10.1007/x"), "https://oa.example/x.pdf")

    def test_openalex_oa_empty(self):
        fake = json.dumps({"best_oa_location": {}}).encode()
        with mock.patch.object(server, "_http_get", return_value=fake):
            self.assertIsNone(server._openalex_oa("10.1007/x"))

    def test_fetch_uses_openalex_oa(self):
        d = tempfile.mkdtemp()
        pdf_data = b"%PDF-1.4\n" + b"x" * 60_000

        def fake_http(url, timeout=90, binary=False):
            if "unpaywall" in url:
                return json.dumps({"title": "T"}).encode()
            if "openalex" in url:
                return json.dumps({"best_oa_location": {"pdf_url": "https://oa.example/x.pdf"}}).encode()
            return b""

        with mock.patch.object(server, "UNPAYWALL_EMAIL", "test@example.com"), \
                mock.patch.object(server, "_http_get", side_effect=fake_http), \
                mock.patch.object(server, "_try_pdf", return_value=pdf_data):
            r = server.paper_fetch("10.1007/s40435-026-02147-5", out_dir=d, extract_text=False)
        self.assertTrue(r.ok)
        self.assertEqual(r.source, "openalex-oa")

    def test_fetch_many(self):
        from paper_fetch_mcp.server import FetchResult
        seq = [FetchResult(ok=True), FetchResult(ok=False, message="x"), FetchResult(ok=True)]
        with mock.patch.object(server, "paper_fetch", side_effect=seq), \
                mock.patch.object(server.time, "sleep"):
            r = server.paper_fetch_many(["10.1/a", "10.1/b", "10.1/a"])
        self.assertEqual(r.total, 2)
        self.assertEqual(r.succeeded, 1)

    def test_arxiv_by_title(self):
        xml = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
               '<entry><title>Respecting causality is all you need for training physics-informed neural networks</title>'
               '<id>http://arxiv.org/abs/2203.07404v1</id></entry></feed>').encode()
        with mock.patch.object(server, "_http_get", return_value=xml):
            self.assertEqual(
                server._arxiv_by_title("Respecting causality for training physics-informed neural networks"),
                "http://arxiv.org/pdf/2203.07404v1")

    def test_failure_has_page_url(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(server, "UNPAYWALL_EMAIL", "test@example.com"), \
                mock.patch.object(server, "_http_get", side_effect=RuntimeError("no net")):
            r = server.paper_fetch("10.1016/j.cma.2024.116813", out_dir=d, extract_text=False)
        self.assertFalse(r.ok)
        self.assertEqual(r.page_url, "https://doi.org/10.1016/j.cma.2024.116813")

    def test_arxiv_fallback(self):
        d = tempfile.mkdtemp()
        pdf_data = b"%PDF-1.4\n" + b"x" * 60_000
        xml = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
               '<entry><title>Respecting causality is all you need for training physics-informed neural networks</title>'
               '<id>http://arxiv.org/abs/2203.07404v1</id></entry></feed>')

        def fake_http(url, timeout=90, binary=False):
            if "unpaywall" in url:
                return json.dumps({"title": "Respecting causality for training physics-informed neural networks"}).encode()
            if "openalex" in url:
                return json.dumps({"best_oa_location": {}}).encode()
            if "arxiv" in url:
                return xml.encode()
            return b""

        with mock.patch.object(server, "UNPAYWALL_EMAIL", "test@example.com"), \
                mock.patch.object(server, "_http_get", side_effect=fake_http), \
                mock.patch.object(server, "_try_pdf", return_value=pdf_data):
            r = server.paper_fetch("10.1016/j.cma.2024.116813", out_dir=d, extract_text=False)
        self.assertTrue(r.ok)
        self.assertEqual(r.source, "arxiv-oa")


if __name__ == "__main__":
    unittest.main()

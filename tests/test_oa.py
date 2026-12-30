import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paper_fetch_mcp import server as s

DOI = "10.1007/mock"
TITLE = "Synthetic control of water pumps"
PDF = b"%PDF-1.4\n" + b"x" * 60000


def metadata(doi=DOI, title=TITLE, version="publishedVersion"):
    return json.dumps({"doi": doi, "title": title, "best_oa_location": {
        "pdf_url": "https://example.invalid/mock.pdf", "version": version}}).encode()


class Offline(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        for name, context in [
            ("env", patch.dict(os.environ, {"PAPER_FETCH_ALLOW_SUBSCRIPTION": "",
                                            "PAPER_FETCH_ZOTERO_CSL_JSON": ""})),
            ("mail", patch.object(s, "UNPAYWALL_EMAIL", "")),
            ("http", patch.object(s, "_http_get", return_value=b"{}")),
            ("pdf", patch.object(s, "_try_pdf", return_value=PDF)),
            ("front", patch("paper_fetch_mcp.identity._front", return_value=("", ""))),
        ]:
            setattr(self, name, context.start())
            self.addCleanup(context.stop)

    def fetch(self, **kwargs):
        return s.paper_fetch(DOI, out_dir=str(self.root), extract_text=False, **kwargs)

    def test_default_no_subscription_or_email(self):
        r = self.fetch()
        self.assertFalse(r.ok)
        self.pdf.assert_not_called()
        self.assertNotIn("unpaywall", str(self.http.call_args_list))
        self.assertNotIn("springer", str(r.attempts))

    def test_subscription_opt_in_and_cache_policy(self):
        with patch.dict(os.environ, PAPER_FETCH_ALLOW_SUBSCRIPTION="true"):
            r = self.fetch()
            self.assertEqual(r.source, "springer-direct")
            self.assertTrue(r.ok)
            self.assertEqual(r.version, "unknown")
        self.assertFalse(self.fetch().ok)

    def test_failed_pdf_fallback(self):
        s.UNPAYWALL_EMAIL = "synthetic@example.invalid"
        self.http.return_value = metadata()
        self.pdf.side_effect = [s.RateLimited(), PDF]
        r = self.fetch()
        self.assertEqual(r.source, "openalex-oa")
        self.assertTrue(r.ok)
        self.assertEqual(r.evidence.verification, "unknown")
        self.assertEqual(r.evidence.doi_check, "match")

    def test_check_only(self):
        self.http.return_value = metadata(version="acceptedVersion")
        r = self.fetch(check_only=True)
        self.assertEqual(r.version, "accepted")
        self.assertFalse(r.ok)
        self.pdf.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    def test_provider_doi_conflict(self):
        self.http.return_value = metadata("10.9999/wrong")
        r = self.fetch()
        self.assertEqual(r.evidence.doi_check, "mismatch")
        self.pdf.assert_not_called()
        self.assertFalse(r.ok)

    def test_title_conflict(self):
        self.http.return_value = metadata()
        r = self.fetch(expected_title="Medieval French literature")
        self.assertEqual(r.evidence.title_check, "mismatch")
        self.pdf.assert_not_called()

    def test_pdf_conflicts(self):
        self.http.return_value = metadata()
        for front in [(TITLE, "DOI: 10.9999/unrelated"), ("Ancient Roman history", "doi:" + DOI)]:
            self.front.return_value = front
            r = self.fetch()
            self.assertFalse(r.ok)
            self.assertEqual(r.evidence.verification, "mismatch")
            self.assertFalse(list(self.root.iterdir()))

    def test_positive_and_cache(self):
        self.http.return_value = metadata("https://doi.org/10.1007/MOCK")
        self.front.return_value = TITLE, "https://doi.org/" + DOI
        r = self.fetch(expected_title=TITLE)
        self.assertEqual(r.evidence.verification, "doi_match")
        self.assertEqual(r.version, "published")
        cached = self.fetch()
        self.assertEqual(cached.origin, "openalex-oa")
        self.assertEqual(cached.source, "cache")
        self.assertEqual(cached.version, "published")
        self.assertFalse(self.fetch(expected_title="Medieval French literature").ok)
        self.pdf.assert_called_once()

    def test_pmc_requires_oa(self):
        row = {"doi": DOI, "pmcid": "PMC123", "isOpenAccess": "N"}
        for flag in ("N", "Y"):
            row["isOpenAccess"] = flag
            self.http.side_effect = [TimeoutError(), json.dumps({"resultList": {"result": [row]}}).encode()]
            r = self.fetch()
            self.assertEqual(r.ok, flag == "Y")
        self.assertEqual(r.source, "pmc-oa")
        self.pdf.assert_called_once_with("https://pmc.ncbi.nlm.nih.gov/articles/PMC123/pdf/")

    def test_preprint_and_unrelated_arxiv(self):
        for title in ("Control of particles in other systems", TITLE):
            xml = f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>{title}</title><id>http://arxiv.org/abs/1234.56789</id></entry></feed>'
            self.http.side_effect = lambda url, **kw: xml.encode() if "arxiv" in url else b"{}"
            r = self.fetch(expected_title=TITLE)
            self.assertEqual(r.ok, title == TITLE)
        self.assertEqual(r.version, "preprint")
        self.assertEqual(r.evidence.doi_check, "unknown")
        self.assertEqual(r.evidence.title_check, "match")
        self.assertEqual(r.evidence.verification, "unknown")

    def test_url_requires_confirmation(self):
        url = "https://example.invalid/test.pdf"
        self.assertFalse(s.paper_fetch_url(url, out_dir=str(self.root)).ok)
        self.pdf.assert_not_called()
        self.assertTrue(s.paper_fetch_url(url, out_dir=str(self.root), extract_text=False, open_access=True).ok)

    def test_search_fallback(self):
        self.http.side_effect = [TimeoutError(), b'{"results":[{"title":"X","display_name":"X"}]}']
        self.assertEqual(s.paper_search("X").items[0].title, "X")

    def test_bibtex(self):
        r = s.paper_bibtex(DOI, "A & B", ["One", "Two"], 2025, preprint=True)
        self.assertIn(r"A \& B", r.bibtex)
        self.assertIn("One and Two", r.bibtex)
        self.assertIn("Preprint", r.bibtex)
        self.http.assert_not_called()

    def test_zotero_export(self):
        self.assertFalse(s.paper_zotero("pump").ok)
        file = self.root / "synthetic.json"
        data = json.dumps([{"title": "Alpha", "DOI": None, "note": "private"},
                           {"title": TITLE, "DOI": DOI, "note": "private"}])
        file.write_text(data, "utf8")
        os.environ["PAPER_FETCH_ZOTERO_CSL_JSON"] = str(file)
        for query, title, doi in [("alpha", "Alpha", ""), ("pump", TITLE, DOI), (DOI, TITLE, DOI)]:
            with self.subTest(query=query):
                r = s.paper_zotero(query)
                self.assertTrue(r.ok, r.message)
                self.assertEqual([(item.title, item.doi) for item in r.items], [(title, doi)])
                self.assertNotIn("private", str(r))
        self.assertEqual(file.read_text("utf8"), data)
        self.http.assert_not_called()

    def test_zotero_rejects_non_list_export(self):
        file = self.root / "synthetic.json"
        file.write_text(json.dumps({"title": TITLE, "DOI": DOI}), "utf8")
        os.environ["PAPER_FETCH_ZOTERO_CSL_JSON"] = str(file)
        self.assertFalse(s.paper_zotero("pump").ok)
        self.http.assert_not_called()

    def test_closed_location_and_wrong_cache(self):
        self.http.return_value = b'{"best_oa_location":{"is_oa":false,"pdf_url":"https://example.invalid/x"}}'
        self.assertFalse(self.fetch().ok)
        self.pdf.assert_not_called()
        self.http.return_value = metadata()
        r = self.fetch()
        Path(r.path).write_bytes(PDF + b"change")
        self.assertFalse(self.fetch().ok)
        self.assertEqual(Path(r.path).read_bytes(), PDF + b"change")


class ParserUnavailable(unittest.TestCase):
    def test_unknown_without_parser(self):
        from paper_fetch_mcp.identity import inspect_pdf, Evidence
        ev = Evidence(requested_doi=DOI)
        with patch.dict("sys.modules", {"pymupdf": None}):
            inspect_pdf(PDF, ev, TITLE)
        self.assertEqual(ev.verification, "unknown")

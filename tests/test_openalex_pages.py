"""Synthetic page, checkpoint and failure cases. Never calls the live API."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from paper_fetch_mcp.hotspots import paper_hotspots


def page(ids, count=8, **extra):
    rows = [dict(id=f"W{i}", title="Solar", publication_year=2020) for i in ids]
    return response(rows, count, **extra)


def response(rows, count, **extra):
    return io.BytesIO(json.dumps(dict(results=rows, meta=dict(count=count, **extra))).encode())


class Paging(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name, target in [("http", "urllib.request.urlopen"), ("pace", "paper_fetch_mcp.openalex_pages._pace")]:
            mock = patch(target)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)

    def get(self, **options):
        args = dict(topics={"Solar": ["solar"], "Wind": ["wind"]}, source="openalex",
                    query="solar power", start_year=2020, end_year=2021, limit=8,
                    page_budget=1, page_size=2, out_dir=str(self.root))
        args.update(options)
        return paper_hotspots(**args)

    def test_ten_thousand_and_cross_page_aliases(self):
        def provider(url, timeout):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual(set(q), {"search", "filter", "page", "per_page", "select"})
            self.assertEqual(q["per_page"], ["100"])
            n = int(q["page"][0])
            self.assertEqual(n, self.http.call_count)
            rows = [dict(id=f"W{i}", title="Solar", doi=f"10.1234/{i}", publication_year=2020)
                    for i in range((n-1)*100, n*100)]
            if n == 100:
                rows[0]["doi"] = "https://doi.org/10.1234/1"
                rows[1]["id"] = "https://openalex.org/W2"
            return response(rows, 20000, page=n, per_page=100)

        self.http.side_effect = provider
        r = self.get(limit=10000, page_size=100, page_budget=100)
        self.assertTrue(r.ok and r.truncated)
        self.assertEqual((r.pages_fetched, r.sample_size, r.stop_reason), (100, 9998, "limit"))
        scope = json.loads(Path(r.data).read_text("utf8"))["scope"]
        self.assertEqual((scope["input_rows"], scope["duplicates"]), (10000, 2))
        self.assertEqual(self.pace.call_count, 100)
        self.assertEqual(len(Path(r.snapshot).read_bytes().splitlines()), 10000)

    def test_boundary_and_terminal_replay(self):
        self.http.side_effect = [page([1, 2], 3), page([3], 3)]
        first = self.get()
        self.assertTrue(first.ok and first.resumable and first.truncated)
        self.assertEqual(first.stop_reason, "page_budget")
        second = self.get(resume_from=first.checkpoint)
        self.assertEqual((second.pages_fetched, second.stop_reason), (2, "exhausted"))
        self.assertFalse(second.truncated or second.resumable)
        again = self.get(resume_from=second.checkpoint)
        self.assertEqual(again.sample_size, 3)
        self.assertEqual(self.http.call_count, 2)
        self.assertEqual(len(Path(first.snapshot).read_bytes().splitlines()), 2)
        scope = json.loads(Path(second.data).read_text("utf8"))["scope"]
        self.assertNotIn(str(self.root), str(scope))
        self.assertNotIn("cursor", str(scope))

    def test_fixed_page_size_on_non_multiple(self):
        self.http.side_effect = [page([1, 2]), page([3, 4])]
        r = self.get(limit=3, page_budget=2)
        self.assertEqual((r.sample_size, r.stop_reason), (3, "limit"))
        self.assertIn("per_page=2", self.http.call_args.args[0])

    def test_partial_and_recovery(self):
        for exc, reason in [
            (HTTPError("private", 429, "sensitive", {}, None), "rate_limit"),
            (HTTPError("private", 503, "sensitive", {}, None), "http_error"),
            (TimeoutError("sensitive"), "network_error"),
            (KeyboardInterrupt(), "interrupted"),
            (io.BytesIO(b"secret response"), "invalid_response"),
            (page([3, 4], timed_out=True), "invalid_response"),
            (page([3, 4], 9), "inconsistent_total"),
            (page([2, 1]), "repeated_page"),
            (page([3, 4], page=1), "invalid_response"),
        ]:
            with self.subTest(reason=reason):
                self.http.side_effect = [page([1, 2]), exc, page([3, 4])]
                r = self.get(page_budget=5)
                self.assertEqual((r.stop_reason, r.sample_size), (reason, 2))
                self.assertTrue(r.resumable and r.truncated)
                self.assertNotIn("sensitive", r.message + Path(r.data).read_text("utf8"))
                resumed = self.get(resume_from=r.checkpoint)
                self.assertEqual((resumed.pages_fetched, resumed.sample_size), (2, 4))
                self.assertIn("page=2&", self.http.call_args.args[0])

    def test_corrupt_or_mismatched_resume_is_offline(self):
        self.http.side_effect = [page([1, 2])]
        r = self.get()
        self.http.reset_mock()
        for change in [dict(query="other"), dict(start_year=2019), dict(end_year=2022),
                       dict(page_size=3), dict(limit=4)]:
            self.assertFalse(self.get(resume_from=r.checkpoint, **change).ok)
        with patch("paper_fetch_mcp.openalex_pages.SCHEMA", 999):
            self.assertFalse(self.get(resume_from=r.checkpoint).ok)
        with patch("paper_fetch_mcp.openalex_pages.time.time", return_value=9999999999):
            self.assertFalse(self.get(resume_from=r.checkpoint).ok)
        for path in [Path(r.snapshot), Path(r.snapshot).parent / "page-1.jsonl", Path(r.checkpoint)]:
            raw = path.read_bytes()
            path.write_bytes(raw.replace(b"W1", b"W9") if b"W1" in raw else b"{}")
            self.assertFalse(self.get(resume_from=r.checkpoint).ok)
            path.write_bytes(raw)
        self.http.assert_not_called()

    def test_no_result_and_offline_errors(self):
        for bad in [dict(page_size=101), dict(page_budget=0), dict(limit=10000, page_size=99),
                    dict(source="local", jsonl_path="nonexistent", resume_from="bad")]:
            self.assertFalse(self.get(**bad).ok)
        self.http.assert_not_called()
        self.http.side_effect = [page([], 0)]
        r = self.get()
        self.assertFalse(r.ok or r.truncated)
        self.assertEqual(r.stop_reason, "exhausted")

    def test_overlap_never_complete(self):
        self.http.side_effect = [page([1, 2], 4), page([2, 3], 4)]
        r = self.get(page_budget=2)
        self.assertEqual((r.stop_reason, r.truncated, r.sample_size), ("overlap", True, 3))

    def test_first_page_error_resumes(self):
        self.http.side_effect = [TimeoutError(), page([1, 2])]
        r = self.get()
        self.assertFalse(r.ok)
        self.assertEqual(r.pages_fetched, 0)
        resumed = self.get(resume_from=r.checkpoint)
        self.assertEqual(resumed.sample_size, 2)

    def test_crash_after_committed_page(self):
        self.http.side_effect = [page([1, 2]), SystemExit(), page([3, 4])]
        with self.assertRaises(SystemExit):
            self.get(page_budget=3)
        checkpoint, = self.root.glob("openalex-*/checkpoint.json")
        self.assertFalse((checkpoint.parent / "works.jsonl").exists())
        r = self.get(resume_from=str(checkpoint))
        self.assertEqual((r.sample_size, r.pages_fetched), (4, 2))
        self.assertIn("page=2&", self.http.call_args.args[0])

    def test_saved_snapshot_roundtrip_without_network(self):
        self.http.side_effect = [page([1, 2])]
        online = self.get()
        self.http.reset_mock()
        local = paper_hotspots({"Solar": ["solar"], "Wind": ["wind"]}, online.snapshot, str(self.root))
        self.assertTrue(local.ok)
        self.assertEqual(local.sample_size, online.sample_size)
        self.assertEqual(local.stop_reason, "local")
        self.http.assert_not_called()

import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from paper_fetch_mcp.hotspots import paper_hotspots


TOPICS = {"Sun": ["sun", "solar", "solar power"], "Wind": ["wind"]}


class Hotspots(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.src = self.folder / "fixture.jsonl"
        network = patch("urllib.request.urlopen")
        self.http = network.start()
        self.addCleanup(network.stop)

    def local(self, rows, topics=TOPICS, **options):
        self.src.write_text("\n".join(json.dumps(r) for r in rows), "utf-8-sig")
        r = paper_hotspots(topics, str(self.src), str(self.folder), **options)
        self.http.assert_not_called()
        self.assertTrue(r.ok, r.message)
        self.root = Path(r.data).parent
        self.html = Path(r.report).read_text("utf8")
        return json.loads(Path(r.data).read_text("utf8"))

    def test_transitive_dedup_and_direction(self):
        data = self.local([
            {"id": "W1", "title": "Sun", "refs": ["W3", "W3", "W1", "W9"]},
            {"doi": "https://doi.org/10.1234/ABC", "year": 2020},
            {"id": "https://openalex.org/W1", "doi": "10.1234/abc"},
            {"id": "W2", "doi": "10.1234/ABC", "referenced_works": ["W3", "W4"]},
            {"id": "W3", "title": "Wind", "refs": []},
            {"id": "W4", "title": "Solar", "refs": ["W2"]},
            {"title": "Sun"},
        ])
        self.assertEqual(data["scope"]["duplicates"], 3)
        self.assertEqual(data["scope"]["sample_size"], 3)
        self.assertEqual(data["scope"]["internal_edges"], 3)
        self.assertEqual(data["scope"]["skipped_no_id"], 1)
        self.assertEqual([r["edges"] for r in data["citations"]], [2, 1, 0, 0])
        self.assertEqual(data["citations"][1]["kind"], "cross")
        self.assertEqual(data["annual"][0]["year"], 2020)

    def test_unknown_references_and_year(self):
        d = self.local([{"id": "W1", "title": "Wind", "roles": ["citer"]}])
        self.assertTrue(d["scope"]["expansion_detected"])
        self.assertEqual(d["scope"]["missing_year"], 1)
        self.assertIsNone(d["citations"][0]["edges"])
        self.assertEqual(d["annual"], [])
        self.assertIn("Unavailable", self.html)
        self.assertEqual(len(d["scope"]["input_sha256"]), 64)
        self.assertEqual(d["method"]["field"], "title")
        self.assertNotIn(str(self.src), json.dumps(d))

    def test_doi_only_without_reference_targets(self):
        d = self.local([{"doi": "10.1234/x", "title": "Wind", "refs": ["W1"]}])
        self.assertEqual(d["scope"]["citation_status"], "unavailable")
        self.assertTrue(all(row["edges"] is None for row in d["citations"]))

    def test_untrusted_query_and_unknown_coverage(self):
        self.http.return_value.__enter__.return_value.read.return_value = json.dumps(
            {"results": [{"id": "W1", "publication_year": 2020, "title": "Sun"}]})
        r = paper_hotspots(TOPICS, source="openalex", query="<script>x</script>", start_year=2020,
                           end_year=2021, out_dir=str(self.folder))
        self.assertTrue(r.ok)
        self.assertIsNone(r.truncated)
        self.assertIn("&lt;script&gt;", Path(r.report).read_text("utf8"))

    def test_year_gaps_and_small_base(self):
        y = date.today().year
        data = self.local([{"id": "W1", "publication_year": y-2, "title": "SUN", "refs": []},
                           {"id": "W2", "year": y-2}, {"id": "W3", "year": y},
                           {"id": "W4", "title": "Sun"}], incomplete_years=[y-2])
        a, gap, now = data["annual"][::2]
        self.assertEqual(a["share"], .5)
        self.assertTrue(a["incomplete"] and now["incomplete"] and a["small"])
        self.assertIsNone(gap["share"])
        self.assertEqual(now["share"], 0)
        self.assertEqual(data["scope"]["citation_status"], "partial")
        self.assertEqual(data["cooccurrence"][0]["papers"], 2)

    def test_year_filter(self):
        d = self.local([{"id": "W1", "title": "Wind"}, {"id": "W2", "year": 2020},
                        {"id": "W3", "year": 2018}], start_year=2019, end_year=2021)
        self.assertEqual(d["scope"]["sample_size"], 1)
        self.assertEqual(len(d["annual"]), 6)
        self.assertEqual(d["papers"], [])

    def test_overlapping_literals(self):
        d = self.local([{"id": "W1", "title": "SUN solar power and wind wind"},
                        {"id": "W2", "title": "Sunday windows"}])
        self.assertEqual([r["papers"] for r in d["cooccurrence"]], [1]*4)
        d = self.local([{"id": "W1", "title": "轴承的C++应用"}],
                       {"中文": ["轴承"], "language": ["C++"]})
        self.assertEqual(len(d["papers"][0]["tags"]), 2)

    def test_unsafe_text(self):
        title = '=HYPERLINK("bad") <script>alert(1)</script> Solar & wind'
        topics = {" \t@sum(1)": ["solar"], "</style><img src=x>": ["wind"]}
        self.local([{"id": "W1", "title": title, "year": 2023}], topics)
        self.assertNotIn("<script>", self.html)
        self.assertNotIn("<img", self.html)
        self.assertIn("&lt;script&gt;", self.html)
        self.assertIn("default-src 'none'", self.html)
        for table, key in [("papers", "title"), ("annual", "topic"), ("cooccurrence", "topic"),
                           ("citations", "citing")]:
            with (self.root / (table + ".csv")).open(encoding="utf-8-sig", newline="") as f:
                self.assertTrue(next(csv.DictReader(f))[key].startswith("'"))

    def test_bad_inputs_are_offline(self):
        self.src.write_text("{bad")
        for args in [dict(query="x"), dict(jsonl_path=str(self.src)),
                     dict(source="openalex", query="x", start_year=2020, end_year=2021, limit=10001),
                     dict(source="openalex", query="x", jsonl_path=str(self.src), start_year=2020, end_year=2021),
                     dict(source="openalex", query="x", start_year=2021, end_year=2020)]:
            self.assertFalse(paper_hotspots(TOPICS, **args).ok)
        self.http.assert_not_called()

    def public(self):
        return paper_hotspots(TOPICS, source="openalex", query="public text", start_year=2020,
                              end_year=2021, limit=2, out_dir=str(self.folder))

    def test_public_truncation(self):
        rows = [{"id": f"W{i}", "year": 2020} for i in range(4)]
        self.http.return_value.__enter__.return_value.read.return_value = json.dumps(
            {"meta": {"count": 10}, "results": rows})
        r = self.public()
        self.assertTrue(r.ok and r.truncated)
        self.assertEqual(r.sample_size, 2)
        self.http.assert_called_once()
        url = self.http.call_args.args[0]
        self.assertIn("public+text", url)
        for private in ("mailto", "api_key", "solar", "fixture"):
            self.assertNotIn(private, url)
        self.assertIn("Truncated", Path(r.report).read_text("utf8"))

    def test_rate_limit(self):
        self.http.side_effect = HTTPError("url", 429, "limited", {}, None)
        r = self.public()
        self.assertFalse(r.ok)
        self.assertIn("429", r.message)
        self.http.assert_called_once()

"""Report and packaged-asset regressions, entirely offline."""
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from paper_fetch_mcp.hotspots import paper_hotspots


class Report(unittest.TestCase):
    def setUp(self):
        out = tempfile.TemporaryDirectory()
        self.addCleanup(out.cleanup)
        self.root = Path(out.name)
        self.infile = self.root / "test.jsonl"
        self.infile.write_text("\n".join(json.dumps(x) for x in [
            dict(id="W1", title="Solar </template><script>invalid()</script>", year=2022),
            dict(id="W2", title="Solar plus grid", year=2023, refs=["W1"]),
            dict(id="W3", title="Grid", year=2024, refs=[]),
        ]), encoding="utf8")
        self.opts = dict(topics={"Solar": ["solar"], "Grid": ["grid"]}, out_dir=str(self.root))

    def doc(self, **kw):
        result = paper_hotspots(jsonl_path=str(self.infile), **self.opts, **kw)
        self.assertTrue(result.ok, result.message)
        return Path(result.report).read_text("utf8")

    def test_script_integrity_and_safe_template(self):
        text = self.doc(report_title='</title><script>no()</script>')
        scripts = re.findall(r'<script type="text/javascript">(.*?)</script>', text, re.S)
        self.assertEqual(len(scripts), 1)
        self.assertEqual(text.count("</script>"), 1)
        self.assertNotIn("innerHTML", scripts[0])
        fingerprint = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + fingerprint + "'", text)
        self.assertNotIn(str(self.root), text)
        obj = json.loads(html.unescape(text.split('<template id="dataset">')[1].split('</template>')[0]))
        self.assertEqual(obj["labels"], ["Solar", "Grid"])
        self.assertIn("Solar </template><script>invalid()</script>", [p["title"] for p in obj["papers"]])
        self.assertIn("Annual sample shares", text)
        self.assertIn("data-row=", text)

    def test_auto_and_explicit_locales(self):
        zh = self.doc(report_title="太阳能")
        self.assertIn('lang="zh-CN"', zh)
        self.assertIn("年度变化", zh)
        self.assertIn("太阳能", zh)
        self.assertIn('lang="en"', self.doc(report_language="en", report_title="太阳能"))
        self.assertIn("数据与统计口径", self.doc(report_language="zh"))
        self.assertIn('lang="en"', self.doc())

    @patch("urllib.request.urlopen")
    def test_invalid_options_are_offline(self, request):
        for opt in [dict(report_language="other"), dict(report_title="x"*161)]:
            result = paper_hotspots(**self.opts, source="openalex", query="wind",
                                    start_year=2021, end_year=2024, **opt)
            self.assertFalse(result.ok)
        request.assert_not_called()

    @patch("urllib.request.urlopen")
    def test_page_budget_and_private_heading(self, request):
        request.return_value.__enter__.return_value.read.return_value = json.dumps({
            "meta": {"count": 17}, "results": [{"id": "W2", "title": "solar", "year": 2021}]})
        r = paper_hotspots(**self.opts, source="openalex", query="solar", start_year=2021,
                           end_year=2024, limit=6, page_size=1, page_budget=1,
                           report_title="Private heading", report_language="zh")
        self.assertTrue(r.ok)
        text = Path(r.report).read_text("utf8")
        self.assertNotIn("Private", request.call_args.args[0])
        self.assertIn("部分结果", text)
        self.assertIn("本轮页数已用完", text)
        self.assertIn("1 / 17", text)
        self.assertIn("Private heading", text)
        self.assertNotIn(r.checkpoint, text)
        self.assertNotIn(str(self.root), text)

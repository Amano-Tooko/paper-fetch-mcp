# Research topics in a sample

[中文](HOTSPOTS.zh-CN.md) · [Synthetic works](examples/topics.jsonl) · [Tool arguments](examples/hotspots.json)

This optional tool is in the local 0.3.0 candidate. Package metadata stays at 0.2.0 until release. Install this checkout with `python -m pip install .` in a clean environment. The existing MCP dependency is sufficient. No plotting package, PDF extra, account or cloud service is needed.

## Try the offline report

From the checkout root, pass [these arguments](examples/hotspots.json) to `paper_hotspots` or run the following command. If your MCP server starts elsewhere, use absolute paths.

```sh
python -c "import json; from paper_fetch_mcp.hotspots import paper_hotspots; print(paper_hotspots(**json.load(open('examples/hotspots.json'))))"
```

Open the returned `report` path in a browser. The HTML has inline styles and no scripts or remote resources. Keep its sibling files for the download links. The example has eight synthetic works and eight unique internal edges. Solar cites Storage three times and Storage cites Solar four times. The IDs are fictional.

**Local input.** Default `source="local"` reads UTF-8 JSONL, one OpenAlex work per line. Supply `jsonl_path` and omit `query`. This mode makes no network requests. Input should fit in memory. Each work needs a W-number (short or OpenAlex URL) or DOI. Supported fields are `id`, `doi`, `title` (fallback `display_name`), `publication_year` (or `year`) and `referenced_works` (or `refs`, a list of OpenAlex work IDs). Optional `roles` containing ref or citer indicate a citation-expanded sample. Other expansion or truncation may be undetectable. Supply both inclusive year bounds to filter out undated and out-of-range works.

**Explicit public input.** Use only public keywords. Omit the local path. This example sends the query, year filter, field selection and page size to the [OpenAlex API](https://help.openalex.org/api/authentication/). Topic definitions remain local.

```json
{"source":"openalex","query":"renewable energy","start_year":2021,"end_year":2024,"limit":50,"topics":{"Solar":["solar","photovoltaics"],"Storage":["battery","energy storage"]}}
```

One anonymous search page in provider order, 1–100 rows before deduplication. No key, email, paid fallback, automatic retries or citation expansion. On HTTP 429 wait or switch to a local file. A result limit can bias every year. Check `scope.available`, `scope.truncated` (null if unknown), source, date and query before interpretation. OpenAlex search and local title matching have different scopes.

## Interpret the charts

- **Co-occurrence.** Supply 2–20 topic labels with 1–30 literal title phrases each. Matching folds case and whitespace, checks ASCII word boundaries and allows unsegmented CJK text. Add spelling and plural variants explicitly. A work counts once per matching topic, including overlapping topics. Diagonals count matching works. Example papers are the newest three matches per topic with year and DOI or OpenAlex ID. Check the full text before drawing substantive conclusions.
- **Annual shares.** Hits divided by all retained works in that year, including untitled works. Zero denominator gives a blank share. Years with fewer than 30 works and cells below five hits are flagged. Pass historical partial years in `incomplete_years`. Current and future years are flagged automatically. Without a year filter, undated works enter matrices only. The sample cannot establish field-wide change or research gaps.
- **Directed flows.** Rows cite columns. Every unique internal citing → cited work pair counts once per ordered pair of labels. Diagonal means within-topic. Off-diagonal means cross-topic. Overlap can make cell totals exceed edge totals. Self-links and external targets are excluded. Missing lists differ from explicit empty lists. Without usable reference lists or target IDs the matrix is unavailable (null). Partial coverage can undercount edges. An observed list may itself be incomplete.

Records sharing a normalized DOI or OpenAlex ID merge transitively before year filtering. The first usable title, year and identifiers win. Reference lists are combined. Records without either identifier are counted and skipped. The local SHA-256 identifies the input without embedding its path.

Each call creates a new directory under `out_dir` (default `papers`). Keep reports private when inputs are sensitive. `data.json` contains scope, synonyms, matched papers and the three tables. CSV files use UTF-8 BOM and quote fields. Formula-like text is prefixed with an apostrophe in CSV only. HTML escapes text. No telemetry or upload is added.

## Verify locally

Run `python -B -m unittest discover -s tests -v` and `python -B tests/stdio_smoke.py`. The latter starts a real stdio server and checks all seven tools and the synthetic report. Public responses are mocked in unit tests. For the separately supplied public regression snapshot, use an installed checkout and `python -B tests/snapshot_check.py PATH_TO_JSONL`. That check is specific to the reference snapshot. No snapshot or generated report is distributed.

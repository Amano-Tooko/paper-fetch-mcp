# Research topics in a sample

[中文](HOTSPOTS.zh-CN.md) · [Synthetic works](examples/topics.jsonl) · [Tool arguments](examples/hotspots.json)

Install `paper_hotspots` with `python -m pip install -U "paper-fetch-mcp>=0.3.0"`. For the included examples, download the [repository](https://github.com/Amano-Tooko/paper-fetch-mcp) and work from its root. It uses the existing MCP dependency and works without a plotting package, PDF parser, account or cloud service.

## Try the offline report

From the checkout root, pass [these arguments](examples/hotspots.json) to `paper_hotspots` or run the following command. If your MCP server starts elsewhere, use absolute paths.

```sh
python -c "import json; from paper_fetch_mcp.hotspots import paper_hotspots; print(paper_hotspots(**json.load(open('examples/hotspots.json'))))"
```

Open the returned `report` path in a browser. The HTML embeds styles, the matched records and one hash-pinned local script. It makes no automatic network requests. Only following a paper link opens an external site. Review the query and matched titles before sharing the HTML itself. Keep its sibling files for the download links. The example has eight synthetic works and eight unique internal edges. Solar cites Storage three times and Storage cites Solar four times. The IDs are fictional.

**Local input.** Default `source="local"` reads UTF-8 JSONL, one OpenAlex work per line. Supply `jsonl_path` and omit `query`. This mode makes no network requests. Input should fit in memory. Each work needs a W-number (short or OpenAlex URL) or DOI. Supported fields are `id`, `doi`, `title` (fallback `display_name`), `publication_year` (or `year`) and `referenced_works` (or `refs`, a list of OpenAlex work IDs). Optional `roles` containing ref or citer indicate a citation-expanded sample. Other expansion or truncation may be undetectable. Supply both inclusive year bounds to filter out undated and out-of-range works.

**Explicit public input.** Use only public keywords. Omit the local path. This example sends the query, year filter, field selection and page size to the [OpenAlex API](https://help.openalex.org/api/authentication/). Topic definitions remain local.

```json
{"source":"openalex","query":"renewable energy","start_year":2021,"end_year":2024,"limit":50,"topics":{"Solar":["solar","photovoltaics"],"Storage":["battery","energy storage"]}}
```

**Anonymous paging and recovery.** The default total `limit` is 50 raw rows before deduplication. Set it to 1–10,000. `page_size` defaults to 100 (range 1–100, capped at the limit). The last page can return more rows than requested overall. Excess rows are discarded. Use size 100 for 10,000 rows. [OpenAlex paging](https://help.openalex.org/api/paging/) requires page number × page size ≤ 10,000 and recommends at most 100 rows per page. Following a deep cursor requires a key, so this anonymous tool uses numbered pages only.

- `page_budget` limits each invocation to 1–100 pages (default 5). For example, start with `limit=10000, page_size=100, page_budget=5` to retrieve at most 500 rows this call. The process spaces request starts by at least 1.05 seconds. No API key, email, automatic retries, paid fallback or citation expansion. [Shared network quotas](https://help.openalex.org/api/authentication/) can interrupt a run before its target. On 429, wait before continuing.
- If `resumable` is true, call again with the same public search, years, limit and page size and set `resume_from` to the latest returned `checkpoint` path. You can change the page budget and topic definitions. Each invocation creates a new directory under `out_dir` and leaves earlier snapshots intact. Keep the checkpoint with all its files. A completed page is committed before the next request. After a hard stop, use the last valid `openalex-*/checkpoint.json` for that query. Page files are JSONL. The combined `snapshot` is written when the call returns. Use that path as `jsonl_path` in local mode for offline replay.
- Resume checks the retrieval schema, search settings, age (24 hours from creation), page hashes and any committed combined export. Use trusted local checkpoints only. These checks detect accidental edits. They do not authenticate the author. Restart from scratch if the index count changes or pages repeat. Rankings can shift even with stable counts. Look at `scope.available`, `scope.input_rows`, `scope.sample_size` and `scope.pages_fetched` (cumulative accepted pages).
- `ok` indicates a usable report. Check `stop_reason` and `truncated` separately. Only `exhausted` confirms the reported row count with distinct IDs. `unknown_total` means coverage is unknown. `limit`, `page_budget`, `rate_limit`, `network_error`, `http_error`, `interrupted`, `invalid_response`, `repeated_page`, `overlap` and `inconsistent_total` indicate incomplete retrieval. Earlier accepted pages remain usable. An empty result has no report. All analyses are sample-specific. Search ranking and truncation can bias every year.

Run `python -B tests/net_stdio_smoke.py` for two real MCP calls with synthetic provider responses, then offline replay. Adding `--live` explicitly enables up to two anonymous public requests of two works each.

## Explore the report

Set an optional `report_title` of up to 160 characters and `report_language` of `auto`, `zh` or `en`. Auto uses Chinese when the heading or topic labels contain Han characters. Both options stay local. Paper titles retain their original language.

- Select a heatmap cell to browse the matching papers. For more than three papers, filter by title, year, DOI or OpenAlex ID. Save IDs exports all filtered matches across pages.
- Change topic, counts, shares or time window on the bar chart. It starts with the last 12 years in the sample or fewer. Stripes denote known incomplete years.
- Select a citation cell to compare both directions, scaled to the larger count.
- Without scripts the matrices and annual table remain readable. Keep the sibling CSV and JSON files next to the HTML for downloads.

## Interpret the charts

- **Co-occurrence.** Supply 2–20 topic labels with 1–30 literal title phrases each. Matching folds case and whitespace, checks ASCII word boundaries and allows unsegmented CJK text. Add spelling and plural variants explicitly. A work counts once per matching topic, including overlapping topics. Diagonals count matching works. Matches list three papers per page, newest first, with year and DOI or OpenAlex ID. Check the full text before drawing substantive conclusions.
- **Annual shares.** Hits divided by all retained works in that year, including untitled works. Zero denominator gives a blank share. Years with fewer than 30 works and cells below five hits are flagged. Pass historical partial years in `incomplete_years`. Current and future years are flagged automatically. Without a year filter, undated works enter matrices only. The sample cannot establish field-wide change or research gaps.
- **Directed flows.** Rows cite columns. Every unique internal citing → cited work pair counts once per ordered pair of labels. Diagonal means within-topic. Off-diagonal means cross-topic. Overlap can make cell totals exceed edge totals. Self-links and external targets are excluded. Missing lists differ from explicit empty lists. Without usable reference lists or target IDs the matrix is unavailable (null). Partial coverage can undercount edges. An observed list may itself be incomplete.

Records sharing a normalized DOI or OpenAlex ID merge transitively before year filtering. The first usable title, year and identifiers win. Reference lists are combined. Records without either identifier are counted and skipped. The local SHA-256 identifies the input without embedding its path.

Each call creates a new directory under `out_dir` (default `papers`). Keep reports private when inputs are sensitive. `data.json` contains scope, synonyms, matched papers and the three tables. CSV files use UTF-8 BOM and quote fields. Formula-like text is prefixed with an apostrophe in CSV only. HTML escapes text. No telemetry or upload is added.

## Verify locally

Run `python -B -m unittest discover -s tests -v` and `python -B tests/stdio_smoke.py`. The latter starts a real stdio server and checks all seven tools and the synthetic report. Public responses are mocked in unit tests. For the separately supplied public regression snapshot, use an installed checkout and `python -B tests/snapshot_check.py PATH_TO_JSONL`. That check is specific to the reference snapshot. The example report uses only the eight synthetic works. The research snapshot and its report are excluded.

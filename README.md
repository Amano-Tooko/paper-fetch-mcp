# Paper Fetch MCP

<!-- mcp-name: io.github.Amano-Tooko/paper-fetch-mcp -->

[中文说明](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/README.zh-CN.md) · [Topic analysis](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/HOTSPOTS.md) · [Offline demo](https://github.com/Amano-Tooko/paper-fetch-mcp/raw/refs/heads/main/examples/hotspots-demo.zip) · [Example evidence](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/evidence.example.json) · [MIT](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/LICENSE) · [Contributing](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/CONTRIBUTING.md) · [Good first issues](https://github.com/Amano-Tooko/paper-fetch-mcp/issues?q=is%3Aissue+is%3Aopen+no%3Aassignee+label%3A%22good+first+issue%22)

Search papers over MCP, click a topic pair to see matching titles, and export DOIs or OpenAlex IDs for your reading list. For the papers you select, look for open-access PDFs, extract text and check the source and version.

**Try it without Python.** [Download the demo](https://github.com/Amano-Tooko/paper-fetch-mcp/raw/refs/heads/main/examples/hotspots-demo.zip), unzip it and open `report.html`. Click the 2 where Solar meets Storage to see both matching titles. All eight records are fictional.

![The Solar and Storage cell opens a list of two matching titles](https://raw.githubusercontent.com/Amano-Tooko/paper-fetch-mcp/v0.3.0/examples/hotspots-preview.png)

`paper_hotspots` reads local OpenAlex JSONL by default. Optionally, search OpenAlex in batches and resume from a checkpoint. The report shows title co-occurrence, annual shares and citation direction within your sample. A zero count alone cannot establish a research gap.

## Install from PyPI

```sh
python -m pip install -U "paper-fetch-mcp[pdf]>=0.3.1"
python -m paper_fetch_mcp
```

Version 0.3.1 fixes Zotero searches when a record has a null DOI. All seven tools, including `paper_hotspots`, remain available. Restart your MCP client after upgrading. PDF retrieval defaults to open access and needs no account or email.

## Run from this checkout

```sh
python -m pip install -e ".[pdf]"
python -m paper_fetch_mcp
```

The optional `pdf` extra enables first-page checks and text extraction. Install with `python -m pip install -e .` for metadata and download only. The console command `paper-fetch-mcp` and `python server.py` also work. Use the absolute path to the installed interpreter in your client.

```json
{"mcpServers":{"paper":{"command":"/absolute/path/to/python","args":["-m","paper_fetch_mcp"]}}}
```

## Access and privacy

- Leave `PAPER_FETCH_ALLOW_SUBSCRIPTION` unset for OA only. Set it to `true` or `1` in the server environment **only if you have permission** for the requested material and automated retrieval. This allows a final Springer route for 10.1007 DOIs and user-supplied authorized URLs. No credentials, challenge bypass or entitlement checks are provided. Restart after changing settings.
- Optional `UNPAYWALL_EMAIL` enables Unpaywall. It is sent to Unpaywall and as search contact to Crossref/OpenAlex. Queries, DOIs and titles may reach the respective search and fallback services. Use trusted URLs and trusted MCP clients only.
- OA status relies on provider labels or your explicit confirmation for arbitrary links. Check reuse rights separately. PDF requests are limited per host to six per minute with a four-second gap. Provider limits can still apply.

## Tools

| Tool | Behavior |
| --- | --- |
| `paper_hotspots` | Analyze local records or opt into OpenAlex search. Export an interactive offline report, four CSVs and JSON. Online retrieval defaults to 50 rows with a configurable cap of 10,000 before deduplication. Page budgets and quotas can limit coverage. See [examples and recovery](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/HOTSPOTS.md). |
| `paper_search(query, limit=5, source="crossref")` | Search Crossref or OpenAlex, switching on provider failure. Limit 1–20. |
| `paper_fetch(doi, out_dir="", check_only=False, extract_text=True, expected_title="")` | Try Unpaywall, OpenAlex, PMC OA via Europe PMC and a close arXiv title match. A broken link falls through. Supply an independent title when possible. Check-only returns a candidate with `ok=false` and writes nothing. |
| `paper_fetch_url(url, name="", out_dir="", extract_text=True, open_access=False)` | Standard arXiv PDF URLs work directly. For other public PDFs, set `open_access=true` only after confirming OA. Arbitrary URLs lack a reference identity. |
| `paper_fetch_many(dois, out_dir="", extract_text=True)` | Up to 200 unique DOIs. Inspect each result and respect source terms. |
| `paper_bibtex(doi, title, authors, year=None, journal="", preprint=False)` | Format supplied metadata offline. Pass an array of author names. Use the appropriate DOI and preprint flag for the version cited. |
| `paper_zotero(query, limit=5)` | Set `PAPER_FETCH_ZOTERO_CSL_JSON` to a local Zotero CSL JSON export. Read-only title or DOI search. Refresh the export manually. No live database, notes or attachments are accessed separately. |

## Read a result

A successful fetch means a local file passed the PDF header and size (>50,000 bytes) checks. Small files can be missed. Inspect `source`, `attempts`, `page_url` and `version` (published, accepted, preprint or unknown). Version reflects provider information. A preprint may differ from the final article.

`evidence.doi_check` and `title_check` compare provider data against the request or a previous title. PDF checks use document metadata and first-page text even when text export is disabled. `verification` is doi_match, title_match, unknown or mismatch. Conflicts reject that candidate. Missing evidence, scans or unavailable parsing can leave **unknown** even after a successful download. Title similarity and first-page DOI detection are heuristics. Review the document before citing it.

Files default to `./papers`. A local `.paper.json` sidecar binds the PDF digest to its source and evidence. Cache hits report `source=cache` and `origin` when known. Legacy DOI files without a sidecar have unknown provenance. Use a fresh directory for strict separation of access modes. Keep sidecars and extracted text private.

Run `python -B -m unittest discover -s tests -v` for offline tests. See [local validation notes](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/PAPER-OA-01.md) for smoke tests.

## Thanks to our contributors

- [shipidy](https://github.com/shipidy) fixed title and DOI searches when a Zotero record has a null DOI [#4](https://github.com/Amano-Tooko/paper-fetch-mcp/pull/4).

[All contributors](https://github.com/Amano-Tooko/paper-fetch-mcp/graphs/contributors) · [How to contribute](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/CONTRIBUTING.md)

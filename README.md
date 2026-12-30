# paper-fetch-mcp

[Optional topic analysis](HOTSPOTS.md) · Local 0.3.0 candidate only. Use this checkout for `paper_hotspots`.

Public retrieval is opt-in. The default is 50 rows. Anonymous numbered pages support up to 10,000 rows with a per-call budget and checked resume. See [retrieval and recovery](HOTSPOTS.md).


<!-- mcp-name: io.github.Amano-Tooko/paper-fetch-mcp -->

[中文说明](README.zh-CN.md) · [Synthetic evidence](evidence.example.json) · [MIT](LICENSE)

Search papers and retrieve open-access PDFs over MCP stdio. Version 0.2.0 defaults to **OA only** and needs no account or email.

## Install from PyPI

```sh
python -m pip install -U "paper-fetch-mcp[pdf]>=0.2.0"
python -m paper_fetch_mcp
```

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

Run `python -B -m unittest discover -s tests -v` for offline tests. See [local validation notes](PAPER-OA-01.md) for smoke tests.

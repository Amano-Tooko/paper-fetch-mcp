# PAPER-OA-01 local delivery

Branch `feat/oa-international-01` from `db3d349`. Local development only. The dispatching conversation owns independent retesting and Quest integration. No release, push, live configuration changes or institutional access.

The four original tools remain registered. Changes cover OA defaults, server-side subscription opt-in, provider failure handling, version and identity evidence, English and Chinese documentation, PMC OA discovery, offline BibTeX, read-only Zotero CSL JSON export search and [synthetic verifier cases](evidence.example.json). Invalid DOI and URL messages retain legacy Chinese substrings after the English error for compatibility.

## Reproduction in PowerShell at repository root

```powershell
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/stdio_smoke.py
$env:PYTHONPATH='.;tests'
.venv/Scripts/python.exe -B -c "import json,evidence_sample; assert evidence_sample.sample()==json.load(open('evidence.example.json'))"
```

All 29 tests passed locally, including 13 unchanged baseline tests and 16 new tests. Network responses, licensed access, PMC status and Zotero records were simulated. Local MCP stdio initialized, discovered six tools and returned the invalid DOI response. All three example records reproduced exactly.

Optional parser smoke test with isolated dependencies, run in a disposable target directory.

```powershell
uv pip install --no-cache --target build/oa-parser-test --python .venv/Scripts/python.exe "pymupdf==2.3"
$env:PYTHONPATH='.;build/oa-parser-test'
.venv/Scripts/python.exe -B tests/parser_smoke.py
```

PyMuPDF parsed two generated in-memory PDFs. The matching identifier produced doi_match and the differing identifier produced mismatch. The base environment has no PyMuPDF.

## Limits

No live paper service, account, private document, real batch or Quest Verifier was tested. Actual API availability and PMC PDF redirects remain unverified. Zotero uses an exported snapshot. Arbitrary public links rely on caller confirmation. The size/header filter cannot establish document identity. PDF title and first-page DOI checks are heuristic. Legacy files without sidecars have unknown provenance. See the README for details.

"""Run with the optional pdf extra. Uses only generated in-memory documents."""
import pymupdf

from paper_fetch_mcp.identity import Evidence, inspect_pdf

title = "Synthetic control of water pumps"
for suffix, expected in [("mock", "doi_match"), ("other", "mismatch")]:
    with pymupdf.open() as doc:
        doc.set_metadata({"title": title})
        page = doc.new_page()
        page.insert_text((80, 80), f"{title}\nDOI: 10.1007/{suffix}")
        data = doc.tobytes()
    ev = Evidence(requested_doi="10.1007/mock")
    inspect_pdf(data, ev, title)
    assert ev.verification == expected, ev
    assert ev.pdf_title_check == "match", ev
    print(expected, "OK")

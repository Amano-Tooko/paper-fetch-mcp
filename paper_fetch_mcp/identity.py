"""Keep provider claims separate from observations in the PDF."""
import re
import unicodedata
from difflib import SequenceMatcher

from pydantic import BaseModel


class Evidence(BaseModel):
    requested_doi: str = ""
    expected_title: str = ""
    metadata_doi: str = ""
    metadata_title: str = ""
    doi_check: str = "unknown"
    title_check: str = "unknown"
    pdf_doi: str = ""
    pdf_title: str = ""
    pdf_doi_check: str = "unknown"
    pdf_title_check: str = "unknown"
    verification: str = "unknown"


def normalize(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "",
                  (value or "").strip(), flags=re.I).casefold()


def compare_doi(a, b):
    if not a or not b:
        return "unknown"
    return "match" if normalize(a) == normalize(b) else "mismatch"


def compare_title(a, b):
    def words(s):
        return re.findall(r"\w+", unicodedata.normalize("NFKC", s or "").casefold())
    x, y = words(a), words(b)
    if not x or not y:
        return "unknown"
    if x == y:
        return "match"
    common = len(set(x) & set(y))
    if common >= 4 and common / min(len(set(x)), len(set(y))) >= .85 and common / max(len(set(x)), len(set(y))) >= .55:
        return "match"
    ratio = SequenceMatcher(None, " ".join(x), " ".join(y)).ratio()
    if ratio >= .92:
        return "match"
    if ratio < .55 and common / max(len(x), len(y)) < .35:
        return "mismatch"
    return "unknown"


def _front(data):
    try:
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            return (doc.metadata or {}).get("title") or "", doc[0].get_text()[:3000]
    except Exception:
        return "", ""


def inspect_pdf(data, evidence, title):
    evidence.verification = "unknown"
    pdf_title, front = _front(data)
    if re.match(r"(?i)^(untitled|microsoft word|document\d*|.*\.docx?)$", pdf_title.strip()):
        pdf_title = ""
    # Avoid treating bibliography DOIs as article identifiers.
    front = re.split(r"(?im)^\s*(?:references|bibliography)\s*$", front)[0]
    matches = re.findall(r"(?i)(?:doi\s*:?\s*|doi\.org/)(10\.\d{4,9}/[^\s<>]+)", front)
    ids = {normalize(m.rstrip(".,;")) for m in matches}
    evidence.pdf_doi = ids.pop() if len(ids) == 1 else ""
    evidence.pdf_doi_check = compare_doi(evidence.requested_doi, evidence.pdf_doi)
    evidence.pdf_title = pdf_title[:500]
    evidence.pdf_title_check = compare_title(title, evidence.pdf_title)
    if (evidence.pdf_title_check == "unknown" and title and len(title) >= 12
            and " ".join(title.lower().split()) in " ".join(front[:800].lower().split())):
        evidence.pdf_title_check = "match"
    checks = (evidence.pdf_doi_check, evidence.pdf_title_check)
    if "mismatch" in checks:
        evidence.verification = "mismatch"
    elif evidence.pdf_doi_check == "match":
        evidence.verification = "doi_match"
    elif evidence.pdf_title_check == "match":
        evidence.verification = "title_match"

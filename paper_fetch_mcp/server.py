"""Open-access paper discovery and evidence-aware retrieval."""
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
import collections
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from .hotspots import paper_hotspots
from .identity import Evidence, compare_doi, compare_title, inspect_pdf, normalize

try:  # mcp >= 2.x (MCPServer)
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x (FastMCP)
    from mcp.server.fastmcp import FastMCP as _Server

mcp = _Server("paper")
mcp.tool()(paper_hotspots)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")
UNPAYWALL_EMAIL = os.environ.get("UNPAYWALL_EMAIL", "").strip()

# ── 限速(防滥用/防机构IP被出版社封):每个出版社域名 6次/分钟 + 相邻请求≥4s ──
_RATE_PER_MIN = 6
_RATE_MIN_GAP = 4.0
_REQ_LOG: dict = collections.defaultdict(list)


class RateLimited(RuntimeError):
    pass


def _rate_limit(url: str):
    host = urllib.parse.urlparse(url).netloc
    now = time.time()
    _REQ_LOG[host] = [t for t in _REQ_LOG[host] if now - t < 60]
    if len(_REQ_LOG[host]) >= _RATE_PER_MIN:
        raise RateLimited(f"{host} exceeded the PDF limit of {_RATE_PER_MIN}/minute. Try later.")
    if _REQ_LOG[host] and now - _REQ_LOG[host][-1] < _RATE_MIN_GAP:
        time.sleep(_RATE_MIN_GAP - (now - _REQ_LOG[host][-1]))
    _REQ_LOG[host].append(time.time())


def _authorized():
    return os.getenv("PAPER_FETCH_ALLOW_SUBSCRIPTION", "").strip().lower() in {"1", "true"}


class FetchResult(BaseModel):
    ok: bool
    path: Optional[str] = None
    txt_path: Optional[str] = None
    pages: Optional[int] = None
    source: Optional[str] = None
    size_kb: int = 0
    title: Optional[str] = None
    page_url: Optional[str] = None
    message: str = ""
    version: str = "unknown"
    evidence: Evidence = Field(default_factory=Evidence)
    attempts: list[str] = Field(default_factory=list)
    origin: Optional[str] = None


class SearchItem(BaseModel):
    title: str = Field(default="")
    doi: str = Field(default="")
    year: Optional[int] = Field(default=None)
    venue: str = Field(default="")
    authors: str = Field(default="")


class SearchResult(BaseModel):
    ok: bool = Field(default=True)
    message: str = Field(default="")
    items: list[SearchItem] = Field(default_factory=list)


def _pdf_to_text(pdf_path: Path):
    """PDF→全文txt(整合自 piml_fingertip/lit/fetch_pdfs.py 的 fitz 管线,2026-10-31)。
    PyMuPDF 缺失时返回 None 不阻塞下载。"""
    try:
        import pymupdf  # 1.28+ 新名;旧环境 fallback fitz
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError:
            return None
    try:
        doc = pymupdf.open(str(pdf_path))
        parts = [f"\n===== PAGE {i + 1} =====\n" + page.get_text() for i, page in enumerate(doc)]
        txt = pdf_path.with_suffix(".txt")
        txt.write_text("".join(parts), encoding="utf-8")
        n = doc.page_count
        doc.close()
        return str(txt), n
    except Exception:
        return None


def _http_get(url: str, timeout: int = 90, binary: bool = False):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "en-US,en;q=0.9",
        **({} if binary else {"Accept": "text/html,application/pdf,*/*"}),
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    return data


def _try_pdf(url: str) -> Optional[bytes]:
    """限速后下载并校验是PDF（%PDF头且>50KB），失败返回None。"""
    for attempt in range(2):
        try:
            _rate_limit(url)
            data = _http_get(url, binary=True)
            if data[:4] == b"%PDF" and len(data) > 50_000:
                return data
        except RateLimited:
            raise
        except Exception:
            if attempt == 0:
                time.sleep(1.0)
    return None


def _doi_safe(doi: str) -> str:
    return re.sub(r"[^0-9A-Za-z._-]", "_", doi.strip().lower())


def _is_pdf_file(p: Path) -> bool:
    try:
        if p.stat().st_size <= 50_000:
            return False
        with p.open("rb") as f:
            return f.read(4) == b"%PDF"
    except OSError:
        return False


def _fill_text(res: FetchResult, out: Path):
    if res.txt_path:
        return
    r_ = _pdf_to_text(out)
    if r_:
        res.txt_path, res.pages = r_
    else:
        note = 'Text unavailable. Install the pdf extra and check for a text layer.'
        res.message = (res.message + ' ' + note).strip()


_STOP = {"a", "an", "the", "of", "for", "and", "in", "on", "to", "with", "by", "via",
         "using", "from", "is", "are", "all", "you", "need", "your", "its"}


def _arxiv_match(title: str):
    """按标题在 arXiv 找预印本 PDF（Elsevier 等订阅墙内文章的常见兜底）。"""
    if not title:
        return None
    words = re.findall(r"[A-Za-z][A-Za-z0-9-]*", title)
    if len(words) < 3:
        return None
    want = {w.lower() for w in words if w.lower() not in _STOP}
    if not want:
        return None
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom"}
    best = None
    for k in (4, 3, 2):
        q = " ".join(words[:k])
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
            {"search_query": 'ti:"%s"' % q, "max_results": 8})
        try:
            body = _http_get(url, timeout=20)
            if isinstance(body, bytes):
                body = body.decode("utf-8", "replace")
            root = ET.fromstring(body)
            entries = root.findall("a:entry", ns)
        except Exception:
            continue
        for e in entries:
            t = (e.findtext("a:title", default="", namespaces=ns) or "").strip().replace("\n", " ")
            aid = e.findtext("a:id", default="", namespaces=ns) or ""
            if not aid:
                continue
            wset = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9-]*", t)}
            if not wset:
                continue
            score = len(want & wset) / len(want)
            if compare_title(title, t) == "match" and (best is None or score > best[0]):
                best = (score, aid, t, e.findtext("{http://arxiv.org/schemas/atom}doi"))
        if best is not None:
            break
    if best is None:
        return None
    aid = best[1].strip()
    if re.fullmatch(r"https?://arxiv\.org/abs/[\w./-]+", aid):
        return aid.replace("/abs/", "/pdf/"), best[2], best[3]


def _arxiv_by_title(title: str) -> Optional[str]:
    match = _arxiv_match(title)
    return match[0] if match else None


def _openalex_oa(doi: str) -> Optional[str]:
    try:
        return _lookup("openalex-oa", doi).url or None
    except Exception:
        return None


def _openalex_search(q: str, limit: int) -> "SearchResult":
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode({
        "search": q,
        "per-page": limit,
        **({"mailto": UNPAYWALL_EMAIL} if UNPAYWALL_EMAIL else {}),
    })
    try:
        data = json.loads(_http_get(url, timeout=30))
    except Exception:
        return SearchResult(ok=False, message="OpenAlex search failed.")
    items = []
    for w in (data.get("results") or []):
        doi = str(w.get("doi") or "").replace("https://doi.org/", "")
        names = []
        for a in (w.get("authorships") or [])[:4]:
            nm = ((a.get("author") or {}).get("display_name") or "").strip()
            if nm:
                names.append(nm)
        if len(w.get("authorships") or []) > 4:
            names.append("et al.")
        venue = (((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "")
        items.append(SearchItem(
            title=(w.get("display_name") or ""),
            doi=doi,
            year=w.get("publication_year"),
            venue=venue,
            authors=", ".join(names),
        ))
    return SearchResult(ok=True, items=items)


def _search(query, limit, source):
    q = (query or "").strip()
    if not q:
        return SearchResult(ok=False, message="Enter a non-empty query.")
    try:
        limit = max(1, min(int(limit or 5), 20))
    except Exception:
        limit = 5
    if str(source or "").strip().lower() == "openalex":
        return _openalex_search(q, limit)
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({
        "query.bibliographic": q,
        "rows": limit,
        "select": "DOI,title,author,issued,container-title",
        **({"mailto": UNPAYWALL_EMAIL} if UNPAYWALL_EMAIL else {}),
    })
    try:
        data = json.loads(_http_get(url, timeout=30))
    except Exception:
        return SearchResult(ok=False, message="Crossref search failed.")
    items = []
    for it in ((data.get("message") or {}).get("items") or []):
        titles = it.get("title") or [""]
        au = it.get("author") or []
        names = []
        for a in au[:4]:
            nm = (a.get("family") or "") + (" " + a.get("given") if a.get("given") else "")
            if nm.strip():
                names.append(nm.strip())
        if len(au) > 4:
            names.append("et al.")
        issued = ((it.get("issued") or {}).get("date-parts") or [[None]])[0]
        items.append(SearchItem(
            title=(titles[0] if titles else ""),
            doi=it.get("DOI") or "",
            year=(issued[0] if issued else None),
            venue=((it.get("container-title") or [""]) or [""])[0],
            authors=", ".join(names),
        ))
    return SearchResult(ok=True, items=items)


@mcp.tool()
def paper_search(query: str, limit: int = 5, source: str = "crossref") -> SearchResult:
    """Search Crossref or OpenAlex for titles, DOIs, years, venues and authors. Limit 1–20."""
    if not query.strip():
        return SearchResult(ok=False, message="Enter a non-empty query.")
    first = source.strip().lower()
    if first not in ("crossref", "openalex"):
        return SearchResult(ok=False, message="Choose crossref or openalex.")
    for provider in (first, "openalex" if first == "crossref" else "crossref"):
        try:
            result = _search(query, limit, provider)
            if result.ok:
                result.message = f"Results from {provider}."
                return result
        except Exception:
            continue
    return SearchResult(ok=False, message="Search providers unavailable.")


@dataclass
class Candidate:
    url: str = ""
    doi: str = ""
    title: str = ""
    version: str = "unknown"


def _lookup(source, doi):
    key = urllib.parse.quote(doi, safe="/")
    if source == "pmc-oa":
        if not re.fullmatch(r"10\.\d{4,9}/[\w./();:-]+", doi):
            return Candidate()
        query = urllib.parse.urlencode({"query": f'DOI:"{doi}" AND OPEN_ACCESS:Y',
                                        "format": "json", "resultType": "core"})
        data = json.loads(_http_get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + query, timeout=20))
        for row in data["resultList"]["result"]:
            pmcid = row.get("pmcid", "")
            if row.get("isOpenAccess") == "Y" and row.get("doi") and re.fullmatch(r"PMC\d+", pmcid):
                return Candidate(f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/",
                                 row["doi"], row.get("title") or "")
        return Candidate()
    if source == "unpaywall-oa":
        url = "https://api.unpaywall.org/v2/" + key + "?" + urllib.parse.urlencode({"email": UNPAYWALL_EMAIL})
    else:
        url = "https://api.openalex.org/works/https://doi.org/" + key
    meta = json.loads(_http_get(url, timeout=30))
    best = meta.get("best_oa_location") or {}
    access = meta.get("open_access") or {}
    link = best.get("pdf_url") or best.get("url_for_pdf") or best.get("url") or best.get("landing_page_url")
    if any(obj.get("is_oa") is False for obj in (meta, best, access)):
        link = ""
    elif not link and access.get("is_oa") is True:
        link = access.get("oa_url")
        best = {}
    version = {"publishedVersion": "published", "acceptedVersion": "accepted",
               "submittedVersion": "preprint"}.get(best.get("version"), "unknown")
    if (meta.get("type") == "preprint"
            or doi.startswith("10.48550/arxiv.") or _arxiv_url(link or "")):
        version = "preprint"
    return Candidate(link or "", meta.get("doi") or "", meta.get("title") or meta.get("display_name") or "", version)


def _arxiv_url(url):
    return bool(re.fullmatch(r"https?://arxiv\.org/pdf/(?:[a-zA-Z.-]+/)?\d+(?:\.\d+)?(?:v\d+)?(?:\.pdf)?", url))


def _valid_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        return u.scheme in ("https", "http") and bool(u.hostname) and u.username is None
    except ValueError:
        return False


def _cached(out, key, result):
    if not _is_pdf_file(out):
        return False
    side = out.with_suffix(".paper.json")
    if side.exists():
        try:
            record = json.loads(side.read_text("utf8"))
            if record["key"] != key or hashlib.sha256(out.read_bytes()).hexdigest() != record["sha256"]:
                return False
            if record["restricted"] and not _authorized():
                return False
            result.origin = record["source"]
            result.version = record["version"]
            result.title = record["title"]
            result.evidence = Evidence(**record["evidence"])
        except Exception:
            return False
    elif key.startswith("url-"):
        return False
    return True


def _save(out, key, result, data, extract, restricted=False):
    if out.exists():
        result.message = "Existing file has different or invalid provenance. Choose another directory or name."
        return result
    out.parent.mkdir(parents=True, exist_ok=True)
    record = dict(key=key, sha256=hashlib.sha256(data).hexdigest(), source=result.source,
                  title=result.title, version=result.version, restricted=restricted,
                  evidence=result.evidence.model_dump())
    out.with_suffix(".paper.json").write_text(json.dumps(record), "utf8")
    out.write_bytes(data)
    return _finish(out, result, extract)


def _finish(out, result, extract):
    result.ok = True
    result.path = str(out.resolve())
    result.size_kb = out.stat().st_size // 1024
    result.message = f"PDF available from {result.source}. Content check: {result.evidence.verification}."
    if extract:
        _fill_text(result, out)
    return result


@mcp.tool()
def paper_fetch(doi: str, out_dir: str = "", check_only: bool = False,
                extract_text: bool = True, expected_title: str = "") -> FetchResult:
    """Fetch by DOI, OA only by default. Supply expected_title for independent comparison.
    check_only discovers a candidate without downloading. Inspect version and evidence before citing.
    Subscription fallback requires server opt-in and lawful access.
    """
    doi = normalize(doi)
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        return FetchResult(ok=False, message="Invalid DOI (不像合法DOI). Expected 10.xxxx/suffix.")
    page = "https://doi.org/" + urllib.parse.quote(doi, safe="/")
    out = (Path(out_dir) if out_dir else Path.cwd() / "papers") / f"{_doi_safe(doi)}.pdf"
    result = FetchResult(ok=False, page_url=page, evidence=Evidence(requested_doi=doi))
    if not check_only and _cached(out, doi, result):
        result.source = "cache"
        ev = result.evidence
        if expected_title:
            ev.expected_title = expected_title
            ev.title_check = compare_title(expected_title, ev.metadata_title)
        inspect_pdf(out.read_bytes(), ev, expected_title or result.title)
        if ev.title_check == "mismatch" or ev.verification == "mismatch":
            ev.verification = "mismatch"
            result.message = "Cached paper mismatched. Check the DOI and title."
            return result
        return _finish(out, result, extract_text)

    reference = expected_title.strip()
    rejected = None
    attempts = []
    sources = ["unpaywall-oa", "openalex-oa", "pmc-oa", "arxiv-oa"]
    if _authorized() and doi.startswith("10.1007/"):
        sources.append("springer-direct")
    for source in sources:
        if source == "unpaywall-oa" and not UNPAYWALL_EMAIL:
            attempts.append("unpaywall-oa: skipped (no email)")
            continue
        try:
            if source == "springer-direct":
                c = Candidate("https://link.springer.com/content/pdf/" + urllib.parse.quote(doi, safe="/") + ".pdf")
            elif source == "arxiv-oa":
                match = _arxiv_match(reference)
                if not match:
                    attempts.append("arxiv-oa: no close title")
                    continue
                c = Candidate(match[0].replace("http:", "https:"), match[2] or "", match[1], "preprint")
            else:
                c = _lookup(source, doi)
            ev = Evidence(requested_doi=doi, expected_title=reference,
                          metadata_doi=normalize(c.doi), metadata_title=c.title,
                          doi_check=compare_doi(doi, c.doi), title_check=compare_title(reference, c.title))
            result = FetchResult(ok=False, page_url=page, source=source, version=c.version,
                                 evidence=ev, title=c.title or reference or None)
            if "mismatch" in (ev.doi_check, ev.title_check):
                ev.verification = "mismatch"
            else:
                reference = reference or c.title
                if not _valid_url(c.url):
                    attempts.append(source + ": no PDF link")
                    continue
                if check_only:
                    result.attempts = attempts + [source + ": candidate"]
                    result.message = "Candidate found. PDF not downloaded or verified."
                    return result
                data = _try_pdf(c.url)
                if not data:
                    attempts.append(source + ": PDF unavailable")
                    continue
                inspect_pdf(data, ev, reference)
            if ev.verification == "mismatch":
                attempts.append(source + ": mismatch")
                rejected = result
                continue
        except RateLimited:
            attempts.append(source + ": rate limited")
            continue
        except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError, IndexError):
            attempts.append(source + ": unavailable")
            continue
        result.attempts = attempts + [source + ": downloaded"]
        return _save(out, doi, result, data, extract_text, source == "springer-direct")
    result = rejected or result
    if not rejected:
        result.source = None
        result.version = "unknown"
    result.attempts = attempts
    result.message = ("Identity mismatch. " if rejected else "") + "No usable PDF. Check page_url for authorized access."
    return result


@mcp.tool()
def paper_fetch_url(url: str, name: str = "", out_dir: str = "",
                    extract_text: bool = True, open_access: bool = False) -> FetchResult:
    """Fetch an arXiv PDF or a user-confirmed OA link (open_access=True).
    Other links require server opt-in and lawful authorization. Never supply login credentials.
    """
    if not _valid_url(url):
        return FetchResult(ok=False, message="Invalid HTTP(S) URL (不像URL).")
    arxiv = _arxiv_url(url)
    restricted = not (arxiv or open_access)
    if restricted and not _authorized():
        return FetchResult(ok=False, message="OA only. Confirm public access before setting open_access=True.")
    stem = _doi_safe(name or urllib.parse.urlsplit(url).path.split("/")[-1])[:80] or "paper"
    out = (Path(out_dir) if out_dir else Path.cwd() / "papers") / f"{stem}.pdf"
    key = "url-" + hashlib.sha256(url.encode()).hexdigest()
    result = FetchResult(ok=False, source="direct-url", version="preprint" if arxiv else "unknown")
    if _cached(out, key, result):
        result.source = "cache"
        return _finish(out, result, extract_text)
    try:
        data = _try_pdf(url)
    except Exception:
        data = None
    if not data:
        return FetchResult(ok=False, message="No usable PDF. Check the URL and access rights.")
    return _save(out, key, result, data, extract_text, restricted)



class BatchResult(BaseModel):
    ok: bool = Field(default=True)
    total: int = Field(default=0)
    succeeded: int = Field(default=0)
    results: list[FetchResult] = Field(default_factory=list)


@mcp.tool()
def paper_fetch_many(dois: list[str], out_dir: str = "", extract_text: bool = True) -> BatchResult:
    """Fetch up to 200 unique DOIs sequentially using the same access policy as paper_fetch."""
    ds = []
    for d in (dois or []):
        s = normalize(d)
        if s and s not in ds:
            ds.append(s)
    ds = ds[:200]
    out = []
    ok = 0
    for d in ds:
        try:
            r = paper_fetch(d, out_dir=out_dir, extract_text=extract_text)
        except OSError:
            r = FetchResult(ok=False, message="Cannot access the output directory.")
        out.append(r)
        if r.ok:
            ok += 1
        time.sleep(0.25)
    return BatchResult(ok=True, total=len(ds), succeeded=ok, results=out)


class CitationResult(BaseModel):
    ok: bool
    bibtex: str = ""
    message: str = ""


@mcp.tool()
def paper_bibtex(doi: str, title: str, authors: list[str], year: Optional[int] = None,
                 journal: str = "", preprint: bool = False) -> CitationResult:
    """Format supplied metadata offline. Use one author per list item and preprint=True for unpublished work."""
    doi = normalize(doi)
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or not title.strip():
        return CitationResult(ok=False, message="A DOI and title are required.")

    def escape(value):
        special = {"\\": r"\textbackslash{}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
        return re.sub(r"[\\{}%&#_$~^]", lambda m: special.get(m[0], "\\" + m[0]), " ".join(value.split()))

    kind = "misc" if preprint or not journal else "article"
    fields = {"title": title, "author": " and ".join(authors), "year": str(year or ""),
              "journal": "" if preprint else journal, "note": "Preprint" if preprint else "", "doi": doi}
    lines = [f"@{kind}{{{_doi_safe(doi)},"]
    lines.extend(f"  {key} = {{{escape(value)}}}," for key, value in fields.items() if value)
    return CitationResult(ok=True, bibtex="\n".join(lines + ["}"]))


@mcp.tool()
def paper_zotero(query: str, limit: int = 5) -> SearchResult:
    """Search a local Zotero CSL JSON export read-only. Requires PAPER_FETCH_ZOTERO_CSL_JSON.
    Returns bibliographic fields only. No network, attachments or notes.
    """
    path = os.getenv("PAPER_FETCH_ZOTERO_CSL_JSON")
    if not path or not query.strip():
        return SearchResult(ok=False, message="Set PAPER_FETCH_ZOTERO_CSL_JSON and supply a search term.")
    try:
        records = json.loads(Path(path).read_text("utf-8-sig"))
        if not isinstance(records, list):
            raise ValueError()
        items = []
        for entry in records:
            title, doi = entry.get("title", ""), entry.get("DOI") or ""
            if query.strip().casefold() not in (title + " " + doi).casefold():
                continue
            authors = [a.get("literal") or (a.get("given", "") + " " + a.get("family", "")).strip()
                       for a in entry.get("author", [])]
            dates = entry.get("issued", {}).get("date-parts") or [[]]
            items.append(SearchItem(title=title, doi=doi, authors=", ".join(authors),
                                    venue=entry.get("container-title", ""), year=dates[0][0] if dates[0] else None))
            if len(items) >= max(1, min(limit, 20)):
                break
        return SearchResult(items=items)
    except (ValueError, OSError, TypeError, AttributeError, IndexError, KeyError):
        return SearchResult(ok=False, message="Cannot read the configured CSL JSON export.")


def main():
    mcp.run()


if __name__ == "__main__":
    main()

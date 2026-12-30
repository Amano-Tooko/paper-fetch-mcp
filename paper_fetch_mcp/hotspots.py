"""Title-based sample analysis. Local and anonymous public input are mutually exclusive."""
import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from .identity import normalize
from .hotspot_report import write_report


class HotspotResult(BaseModel):
    ok: bool
    message: str
    report: Optional[str] = None
    data: Optional[str] = None
    sample_size: int = 0
    truncated: Optional[bool] = None
    citation_status: str = "unavailable"


def _public(query, start, end, limit):
    params = urllib.parse.urlencode({
        "search": query, "filter": f"publication_year:{start}-{end}",
        "per-page": limit, "select": "id,doi,title,publication_year,referenced_works",
    })
    try:
        with urllib.request.urlopen("https://api.openalex.org/works?" + params, timeout=25) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise ValueError("OpenAlex rate limit (429). Retry later or use local JSONL.")
        raise ValueError(f"OpenAlex HTTP {exc.code}. Use a local snapshot instead.")
    except (OSError, ValueError):
        raise ValueError("OpenAlex unavailable or invalid response. Use local JSONL.")
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Unexpected OpenAlex results.")
    rows = payload["results"]
    meta = payload.get("meta")
    total = meta.get("count") if isinstance(meta, dict) else None
    total = total if type(total) is int and total >= len(rows) else None
    cut = True if len(rows) > limit else (total > len(rows) if total is not None else None)
    return rows[:limit], total, cut


def _local(path):
    rows = []
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for number, raw in enumerate(stream, 1):
            digest.update(raw)
            line = raw.decode("utf-8-sig")
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    raise ValueError(f"Invalid JSONL at line {number}.")
    return rows, digest.hexdigest()


def _wid(value):
    if isinstance(value, str):
        match = re.fullmatch(r"(?:https?://openalex\.org/)?(W\d+)/?", value.strip(), re.I)
        if match:
            return match[1].upper()
    return ""


def _year(value):
    if re.fullmatch(r"[1-9]\d{3}", str(value)):
        return int(value)


def _deduplicate(rows):
    # Join transitively when one record bridges an ID-only and DOI-only record.
    parents, aliases, records = [], {}, []

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Every record must be a JSON object.")
        wid = _wid(row.get("id"))
        doi = normalize(row["doi"]) if isinstance(row.get("doi"), str) else ""
        if not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
            doi = ""
        if not (wid or doi):
            continue
        i = len(records)
        records.append((row, wid, doi))
        parents.append(i)
        for key in (wid, doi):
            if key:
                a, b = root(i), root(aliases.setdefault(key, i))
                parents[max(a, b)] = min(a, b)
    works = {}
    for i, (row, wid, doi) in enumerate(records):
        work = works.setdefault(root(i), dict(id="", doi="", title="", year=None, refs=set(),
                                              known=False, expanded=False))
        work["id"] = work["id"] or wid
        work["doi"] = work["doi"] or doi
        title = row.get("title") or row.get("display_name")
        if isinstance(title, str) and not work["title"]:
            work["title"] = " ".join(title.split())
        work["year"] = work["year"] or _year(row.get("publication_year")) or _year(row.get("year"))
        roles = row.get("roles")
        if isinstance(roles, list) and any(role in ("ref", "citer") for role in roles):
            work["expanded"] = True
        refs = row.get("referenced_works")
        if refs is None:
            refs = row.get("refs")
        if isinstance(refs, list):
            ids = [_wid(ref) for ref in refs]
            work["known"] |= not refs or any(ids)
            work["refs"].update(ref for ref in ids if ref)
    return works, {k: root(i) for k, i in aliases.items()}, len(records)


def _patterns(topics):
    if not 2 <= len(topics) <= 20:
        raise ValueError("Provide 2–20 topics.")
    compiled = {}
    for label, phrases in topics.items():
        if not label.strip() or len(label) > 80 or not 1 <= len(phrases) <= 30:
            raise ValueError("Use nonempty labels up to 80 characters and 1–30 synonyms per topic.")
        terms = []
        for raw in phrases:
            phrase = " ".join(raw.casefold().split())
            if not phrase or len(phrase) > 120:
                raise ValueError("Use nonempty phrases up to 120 characters.")
            # Preserve Latin word boundaries without requiring spaces in CJK text.
            boundary = r"[a-z0-9_]"
            left = f"(?<!{boundary})" if re.match(boundary, phrase) else ""
            right = f"(?!{boundary})" if re.match(boundary, phrase[-1]) else ""
            terms.append(left + re.escape(phrase) + right)
        compiled[label] = re.compile("|".join(terms))
    return compiled


def _analyze(rows, topics, patterns, start, end, incomplete, scope):
    works, aliases, valid = _deduplicate(rows)
    missing = sum(w["year"] is None for w in works.values())
    if start is not None:
        works = {i: w for i, w in works.items() if w["year"] and start <= w["year"] <= end}
    if not works:
        raise ValueError("No usable records in scope. Check identifiers and years.")
    totals, counts, pairs, flows = Counter(), Counter(), Counter(), Counter()
    papers = []
    for work in works.values():
        text = work["title"].casefold()
        tags = [key for key, pattern in patterns.items() if pattern.search(text)]
        work["tags"] = tags
        year = work["year"]
        if year:
            totals[year] += 1
        for tag in tags:
            counts[year, tag] += 1
            for other in tags:
                pairs[tag, other] += 1
        if tags:
            papers.append({k: work[k] for k in ("id", "doi", "title", "year", "tags")})
    papers.sort(key=lambda p: (-(p["year"] or 0), p["id"], p["doi"]))
    edges = set()
    for i, work in works.items():
        for ref in work["refs"]:
            j = aliases.get(ref)
            if j in works and i != j:
                edges.add((i, j))
    grouped = 0
    for i, j in edges:
        if works[i]["tags"] and works[j]["tags"]:
            grouped += 1
        for a in works[i]["tags"]:
            for b in works[j]["tags"]:
                flows[a, b] += 1
    known = sum(w["known"] for w in works.values())
    targets = sum(bool(w["id"]) for w in works.values())
    status = ("unavailable" if not known or not targets else
              "partial" if min(known, targets) < len(works) else "observed")
    today = date.today()
    scope.update(as_of=today.isoformat(), incomplete_years=incomplete, input_rows=len(rows),
                 skipped_no_id=len(rows) - valid,
                 duplicates=valid - len(set(aliases.values())), missing_year=missing,
                 sample_size=len(works), missing_title=sum(not w["title"] for w in works.values()),
                 expansion_detected=any(w["expanded"] for w in works.values()),
                 reference_lists=known, openalex_ids=targets, citation_status=status,
                 internal_edges=len(edges) if status != "unavailable" else None,
                 tagged_edges=grouped if status != "unavailable" else None)
    annual = []
    if totals:
        for year in range(start or min(totals), (end or max(totals)) + 1):
            n = totals[year]
            for tag in topics:
                hits = counts[year, tag]
                annual.append(dict(year=year, topic=tag, hits=hits, denominator=n,
                                   share=hits / n if n else None, small=n < 30,
                                   low_hits=hits < 5, incomplete=year >= today.year or year in incomplete))
    method = {
        "field": "title",
        "matching": "Case-folded literal synonyms with ASCII word boundaries, one hit per topic per work.",
        "deduplication": "OpenAlex ID or DOI, transitive, before year filtering.",
        "denominator": "All retained works dated to that year, including missing titles.",
        "small_year_below": 30, "low_hits_below": 5,
        "direction": "citing to cited, internal non-self work pairs only",
        "limits": [
            "Sample only. Coverage, ranking, truncation and expansion may bias trends.",
            "Overlapping labels can count an edge in multiple cells.",
            "Missing references may undercount flows. Null means unavailable.",
            "Title frequencies do not establish research gaps.",
        ],
    }
    return dict(scope=scope, method=method, topics=topics, papers=papers, annual=annual,
                cooccurrence=[dict(topic=a, other=b, papers=pairs[a, b]) for a in topics for b in topics],
                citations=[dict(citing=a, cited=b, kind="within" if a == b else "cross",
                                edges=flows[a, b] if status != "unavailable" else None)
                           for a in topics for b in topics])


def paper_hotspots(topics: dict[str, list[str]], jsonl_path: str = "", out_dir: str = "",
                   source: str = "local", query: str = "", start_year: Optional[int] = None,
                   end_year: Optional[int] = None, limit: int = 50,
                   incomplete_years: Optional[list[int]] = None) -> HotspotResult:
    """Analyze title synonyms, annual sample shares and citing → cited topic flows.
    Map 2–20 topic labels to literal phrases. Default local mode reads OpenAlex JSONL offline.
    Only source='openalex' sends a public query with both years (one page, 1–100 works).
    Returns a new local HTML report, JSON and CSVs. Mark partial historical years via incomplete_years.
    """
    try:
        patterns = _patterns(topics)
        if (start_year is None) != (end_year is None) or (
                start_year is not None and not 1000 <= start_year <= end_year <= 9999):
            raise ValueError("Supply both four-digit years in ascending order or neither.")
        scope = dict(source=source, query=query, start_year=start_year, end_year=end_year,
                     limit=None, available=None, truncated=None)
        if source == "local" and jsonl_path and not query:
            rows, scope["input_sha256"] = _local(jsonl_path)
        elif source == "openalex" and query.strip() and not jsonl_path and start_year is not None:
            if not 1 <= limit <= 100 or len(query) > 250:
                raise ValueError("Use a public query up to 250 characters and a limit of 1–100.")
            rows, total, cut = _public(query, start_year, end_year, limit)
            scope.update(limit=limit, available=total, truncated=cut)
        else:
            raise ValueError("Choose local with jsonl_path only, or openalex with query and both years.")
        result = _analyze(rows, topics, patterns, start_year, end_year, incomplete_years or [], scope)
        folder = write_report(result, Path(out_dir or "papers"))
        note = "Sample only. " + {True: "Truncated OpenAlex results.", False: "One OpenAlex page.",
                                  None: "Coverage unknown."}[scope["truncated"]]
        return HotspotResult(ok=True, message=note, report=str(folder / "report.html"),
                             data=str(folder / "data.json"), sample_size=scope["sample_size"], truncated=scope["truncated"],
                             citation_status=scope["citation_status"])
    except (OSError, UnicodeError):
        return HotspotResult(ok=False, message="Cannot read JSONL or write report. Check paths and UTF-8.")
    except ValueError as exc:
        return HotspotResult(ok=False, message=str(exc))

"""Anonymous OpenAlex page retrieval. Only the public search parameters leave this process."""
import hashlib
import http.client
import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENDPOINT = "https://api.openalex.org/works"
FIELDS = "id,doi,title,publication_year,referenced_works"
SCHEMA = 1
MAX_AGE = 86400
_lock = threading.Lock()
_next_request = 0.0


def _pace():
    # Include complex Boolean searches in the same conservative process-wide limit.
    global _next_request
    with _lock:
        time.sleep(max(0, _next_request - time.monotonic()))
        _next_request = time.monotonic() + 1.05


class Stop(Exception):
    """A safe public reason code, never a provider response or exception message."""


def _fetch(spec, page):
    params = urllib.parse.urlencode({
        "search": spec["query"], "filter": f'publication_year:{spec["start"]}-{spec["end"]}',
        "page": page, "per_page": spec["size"], "select": FIELDS,
    })
    _pace()
    try:
        with urllib.request.urlopen(ENDPOINT + "?" + params, timeout=25) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        raise Stop("rate_limit" if exc.code == 429 else "http_error") from None
    except (OSError, http.client.HTTPException):
        raise Stop("network_error") from None
    except (ValueError, RecursionError):
        raise Stop("invalid_response") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise Stop("invalid_response")
    meta = payload.get("meta", {})
    if not isinstance(meta, dict) or meta.get("timed_out"):
        raise Stop("invalid_response")
    if meta.get("page", page) != page or meta.get("per_page", spec["size"]) != spec["size"]:
        raise Stop("invalid_response")
    total = meta.get("count")
    if total is not None and (type(total) is not int or total < 0):
        raise Stop("invalid_response")
    return payload["results"], total


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _save(path, raw):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def _checkpoint(folder, state):
    _save(folder / "checkpoint.json", _encode(dict(state=state, sha256=_hash(_encode(state)))))


def _load(path, spec):
    """Read a prior run without writing to it. Only numbered sibling pages are accepted."""
    try:
        path = Path(path)
        document = json.loads(path.read_bytes())
        state = document["state"]
        if document["sha256"] != _hash(_encode(state)) or state["spec"] != spec:
            raise ValueError
        if not 0 <= time.time() - state["created"] <= MAX_AGE:
            raise ValueError
        pages = state["pages"]
        if (not isinstance(pages, list) or state["terminal"] not in
                ("", "limit", "exhausted", "unknown_total", "overlap")
                or len(pages) > (spec["limit"] + spec["size"] - 1) // spec["size"]):
            raise ValueError
        blobs = []
        for i, digest in enumerate(pages, 1):
            blob = (path.parent / f"page-{i}.jsonl").read_bytes()
            if _hash(blob) != digest:
                raise ValueError
            blobs.append(blob)
        if state["exported"]:
            if (path.parent / "works.jsonl").read_bytes() != b"".join(blobs):
                raise ValueError
        rows = [json.loads(line) for blob in blobs for line in blob.splitlines()]
        if len(rows) != state["rows"] or len(rows) > spec["limit"]:
            raise ValueError
        if not state["terminal"] and len(rows) != len(pages) * spec["size"]:
            raise ValueError
        for row in rows:
            _identity(row, spec)
        return state, rows, blobs
    except (ValueError, OSError, KeyError, TypeError, RecursionError, Stop):
        raise ValueError("Checkpoint mismatched, incomplete, damaged or older than 24 hours. "
                         "Start a new search or analyze the saved JSONL offline.") from None


def _identity(row, spec):
    if not isinstance(row, dict):
        raise Stop("invalid_response")
    wid = row.get("id")
    year = row.get("publication_year", row.get("year"))
    if (not isinstance(wid, str) or not re.fullmatch(r"(?:https?://openalex\.org/)?W\d+/?", wid, re.I)
            or not re.fullmatch(r"\d{4}", str(year)) or not spec["start"] <= int(year) <= spec["end"]):
        raise Stop("invalid_response")
    return wid.rstrip("/").split("/")[-1].upper()


def retrieve(query, start, end, limit, page_size, page_budget, resume_from, parent):
    if not 1 <= limit <= 10000 or not 1 <= page_budget <= 100 or not 1 <= page_size <= 100 or len(query) > 250:
        raise ValueError("Use 1–10000 records, 1–100 pages per call, 1–100 rows per page and up to 250 characters.")
    size = min(limit, page_size)
    if ((limit + size - 1) // size) * size > 10000:
        raise ValueError("Anonymous paging ends at page × per_page = 10000. Use page_size=100.")
    spec = dict(schema=SCHEMA, endpoint=ENDPOINT, fields=FIELDS, query=query, start=start,
                end=end, limit=limit, size=size, requested_size=page_size)
    if resume_from:
        state, rows, blobs = _load(resume_from, spec)
    else:
        state = dict(spec=spec, created=time.time(), pages=[], rows=0, available=None,
                     terminal="", exported=False)
        rows, blobs = [], []
    seen = {_identity(row, spec) for row in rows}
    # A new directory per invocation keeps all earlier snapshots stable, even on concurrent resumes.
    parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="openalex-", dir=parent)).resolve()
    for index, blob in enumerate(blobs, 1):
        _save(folder / f"page-{index}.jsonl", blob)
    state["exported"] = False
    _checkpoint(folder, state)
    reason = state["terminal"] or "page_budget"
    for _ in range(page_budget):
        if state["terminal"]:
            break
        page = len(blobs) + 1
        try:
            batch, total = _fetch(spec, page)
            if total is not None and state["available"] not in (None, total):
                raise Stop("inconsistent_total")
            if total is None and state["available"] is not None:
                raise Stop("invalid_response")
            n = len(rows)
            remaining = limit - n
            if len(batch) > size and remaining > size:
                raise Stop("invalid_response")
            if total is not None and total < n + len(batch):
                raise Stop("inconsistent_total")
            if len(batch) < min(size, remaining) and total is not None and n + len(batch) < total:
                raise Stop("inconsistent_total")
            kept = batch[:remaining]
            ids = {_identity(row, spec) for row in kept}
            if kept and not ids.difference(seen):
                raise Stop("repeated_page")
            blob = b"".join(_encode(row) + b"\n" for row in kept)
        except Stop as exc:
            reason = exc.args[0]
            break
        except KeyboardInterrupt:
            reason = "interrupted"
            break
        except (UnicodeError, RecursionError):
            reason = "invalid_response"
            break

        count = n + len(kept)
        terminal = ""
        if len(batch) > remaining:
            terminal = "limit"
        elif total == count:
            terminal = "exhausted" if len(seen | ids) == count else "overlap"
        elif count == limit:
            terminal = "limit"
        elif len(batch) < size:
            terminal = "unknown_total"
        _save(folder / f"page-{page}.jsonl", blob)
        blobs.append(blob)
        rows.extend(kept)
        seen.update(ids)
        state["pages"].append(_hash(blob))
        state.update(rows=count, available=total, terminal=terminal)
        _checkpoint(folder, state)
        if terminal:
            reason = terminal
            break

    snapshot = b"".join(blobs)
    _save(folder / "works.jsonl", snapshot)
    state["exported"] = True
    _checkpoint(folder, state)
    scope = dict(limit=limit, available=state["available"], pages_fetched=len(blobs),
                 page_size=size, page_budget=page_budget, stop_reason=reason,
                 truncated=None if reason == "unknown_total" else reason != "exhausted",
                 input_sha256=_hash(snapshot))
    output = dict(checkpoint=str(folder / "checkpoint.json"), snapshot=str(folder / "works.jsonl"),
                  resumable=not bool(state["terminal"]), pages_fetched=len(blobs),
                  stop_reason=reason, available=state["available"], truncated=scope["truncated"])
    return rows, scope, output

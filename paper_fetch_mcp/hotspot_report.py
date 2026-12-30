"""Static, script-free report. Only numeric values enter CSS."""
import csv
import html
import json
import tempfile
from pathlib import Path

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f5f4;color:#173541;font:15px/1.55 system-ui,sans-serif}
main{max-width:1120px;margin:auto;padding:32px 20px}header,section{padding:24px 28px;border-radius:14px;margin-bottom:18px;background:white}
header{background:#123645;color:white}h1{font-size:clamp(26px,4vw,40px);margin:6px 0 12px;line-height:1.2}
h2{font-size:22px;margin:0 0 8px}p{margin:6px 0 14px}small{letter-spacing:.1em;font-weight:700;color:#95e4cd}
.stats{display:flex;gap:32px;flex-wrap:wrap}.stats strong{display:block;font-size:27px}
.wrap{overflow:auto;max-height:560px}table{border-collapse:separate;border-spacing:3px;min-width:100%;font-variant-numeric:tabular-nums}
td,th{padding:9px 12px;text-align:left;overflow-wrap:anywhere;background:#f3f7f7}
th{background:#e6eeee;position:sticky;top:0;z-index:1;min-width:106px}
tbody th{left:0;z-index:0;max-width:220px}td.num{text-align:center;font-weight:650}
td.diag{box-shadow:inset 0 0 0 2px #335d6d}summary{font-weight:650;cursor:pointer;padding:8px 0}
i{display:block;background:#12786e;height:7px;border-radius:4px;margin-top:5px}
em{font-style:normal;color:#9a451a;font-size:12px;display:block}
a{color:#116a70}header a{color:#adf1da}section p{color:#49616a}
details,header,section{overflow-wrap:anywhere}li{margin:8px 0}.id{font-size:13px;color:#52646a}
@media(max-width:600px){main{padding:8px}header,section{padding:16px}.stats{gap:15px}}
@media print{.wrap{overflow:visible;max-height:none}body{font-size:10px}th{min-width:0}}
"""


def esc(value):
    return html.escape(str(value if value is not None else "—"), quote=True)


def _table(headers, rows):
    head = "".join(f'<th scope="col">{esc(h)}</th>' for h in headers)
    return (f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>'
            + "".join(rows) + "</tbody></table></div>")


def _matrix(data, flow=False):
    labels = list(data["topics"])
    table, field = ("citations", "edges") if flow else ("cooccurrence", "papers")
    values = [row[field] for row in data[table]]
    if values[0] is None:
        return "<p><b>Unavailable.</b> No usable reference lists or target IDs. Counts are unknown.</p>"
    peak = max(values) or 1
    rows = []
    for i, label in enumerate(labels):
        cells = []
        for j in range(len(labels)):
            count = values[i * len(labels) + j]
            level = (count / peak) ** .5
            color = "white" if level > .68 else "#173541"
            rgb = "29,87,146" if flow else "10,108,99"
            diag = " diag" if i == j else ""
            cells.append(f'<td class="num{diag}" style="background:rgba({rgb},{level:.3f});'
                         f'color:{color}">{count:,}</td>')
        rows.append(f'<tr><th scope="row">{esc(label)}</th>{"".join(cells)}</tr>')
    return _table(["Citing ↓ / Cited →" if flow else "Title pairs", *labels], rows)


def _trends(data):
    cols = list(data["topics"])
    rows = []
    for i in range(0, len(data["annual"]), len(cols)):
        group = data["annual"][i:i + len(cols)]
        first = group[0]
        flags = ("Incomplete " if first["incomplete"] else "") + ("Small N" if first["small"] else "")
        row = f'<tr><th scope="row">{first["year"]}<em>{flags}</em></th><td>{first["denominator"]}</td>'
        for item in group:
            share = item["share"]
            if share is None:
                row += "<td>—</td>"
            else:
                mark = "*" if item["low_hits"] else ""
                row += (f'<td>{item["hits"]}{mark} · {share:.1%}'
                        f'<i style="width:{100*share:.3f}%"></i></td>')
        rows.append(row + "</tr>")
    return _table(["Year", "Sample N", *cols], rows) if rows else "<p>Unavailable. No dated records.</p>"


def render(data):
    s = data["scope"]
    stats = [("Unique works", s["sample_size"]), ("Title matches", len(data["papers"])),
             ("Internal edges", s["internal_edges"]), ("Reference lists", s["reference_lists"])]
    summary = "".join(f"<div><strong>{esc(n)}</strong>{label}</div>" for label, n in stats)
    source = "OpenAlex · local JSONL" if s["source"] == "local" else (
        f'OpenAlex · search “{esc(s["query"])}” · first page up to {s["limit"]} of {esc(s["available"])}')
    cut = {True: "Truncated sample", False: "No page truncation reported", None: "Coverage unknown"}[s["truncated"]]
    expansion = "Citation expansion detected." if s["expansion_detected"] else "Expansion status unknown."
    period = f'{s["start_year"]}–{s["end_year"]}' if s["start_year"] else "All supplied years"
    digest = s.get("input_sha256")
    provenance = f"<p>Input SHA-256 · <code>{digest}</code></p>" if digest else ""
    glossary, examples = [], []
    for name, terms in data["topics"].items():
        glossary.append(f'<li><b>{esc(name)}</b> · {esc(" / ".join(terms))}</li>')
        hits = [p for p in data["papers"] if name in p["tags"]]
        items = "".join(f'<li>{esc(p["title"])}<div class="id">{esc(p["year"])} · '
                        f'{esc(p["doi"] or p["id"])}</div></li>' for p in hits[:3])
        examples.append(f'<details><summary>{esc(name)} · {len(hits)}</summary><ol>{items}</ol></details>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Research topics · Sample report</title><style>{STYLE}</style></head><body><main>
<header><small>PAPER FETCH / SAMPLE REPORT · {s["as_of"]}</small><h1>Research topics</h1>
<p>{source} · {period} · {cut}<br>{expansion} Results describe this sample only.</p>
<div class="stats">{summary}</div></header>
<section><h2>01 &nbsp; Title co-occurrence</h2>
<p>One count per work per pair. Outlined cells show topic totals. Darker cells mean more works.</p>
{_matrix(data)}<details><summary>Title phrases and synonyms</summary><ul>{"".join(glossary)}</ul></details>
<a href="cooccurrence.csv">Pair counts CSV</a></section>
<section><h2>02 &nbsp; Annual sample shares</h2>
<p>Hits · share of all dated works in each year. Bars span 0–100%. Small N &lt; 30. * Fewer than 5 hits.
A dash means no denominator. Current, future and declared partial years are incomplete.</p>
{_trends(data)}<a href="annual.csv">Annual counts CSV</a></section>
<section><h2>03 &nbsp; Who cites whom?</h2>
<p>Read rows → columns. Outlined cells are within-topic, others cross-topic. Darker cells mean more edges.
Reference coverage: <b>{s["citation_status"]}</b>. {s["openalex_ids"]} targets have OpenAlex IDs.
{esc(s["tagged_edges"])} unique internal edges have topics at both ends.</p>
{_matrix(data, True)}<p>Each directed work pair counts once, excluding self-links and outside targets.
Overlapping labels can place an edge in several cells. Missing lists may undercount citations.</p>
<a href="citations.csv">Directed counts CSV</a></section>
<section><h2>04 &nbsp; Example papers</h2><p>Up to three newest matches per topic, then sorted by ID.
Title matches only. Check abstracts and full texts separately.</p>{"".join(examples)}
<a href="papers.csv">All matched titles CSV</a></section>
<section><h2>Scope and limits</h2><p>{s["input_rows"]} input rows · {s["duplicates"]} duplicates merged ·
{s["skipped_no_id"]} without usable ID or DOI skipped · {s["missing_year"]} undated before year filtering ·
{s["missing_title"]} missing titles in sample.</p><p>Literal case-insensitive title matching. Synonyms count once per topic.
Undated works enter unfiltered matrices only. Coverage and indexing can vary by year.
Neither sparse counts nor changes establish research gaps or field-wide trends.</p>
{provenance}<a href="data.json">Complete JSON</a></section></main></body></html>"""


def _cell(value):
    if isinstance(value, list):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, str):
        clean = value.lstrip().lstrip("\ufeff").lstrip()
        if clean.startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) or value.startswith(("\t", "\r", "\n")):
            return "'" + value
    return value


def write_report(data, parent):
    parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="hotspots-", dir=parent)).resolve()
    (folder / "report.html").write_text(render(data), encoding="utf8")
    (folder / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    for table, fields in {
        "papers": ["id", "doi", "title", "year", "tags"],
        "annual": ["year", "topic", "hits", "denominator", "share", "small", "low_hits", "incomplete"],
        "cooccurrence": ["topic", "other", "papers"],
        "citations": ["citing", "cited", "kind", "edges"],
    }.items():
        with (folder / (table + ".csv")).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
            writer.writerow(fields)
            writer.writerows([_cell(row[field]) for field in fields] for row in data[table])
    return folder

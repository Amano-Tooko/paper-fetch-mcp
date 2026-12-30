"""Offline report. Only packaged, hash-pinned code runs. Input is always text."""
import base64
import csv
import hashlib
import html
import json
import math
import re
import tempfile
from pathlib import Path


def esc(value):
    return html.escape(str(value if value is not None else "—"), quote=True)


def fmt(n):
    return f"{n:,}" if n is not None else "—"


def _matrix(data, tr, flow=False):
    topics = list(data["topics"])
    table, field = ("citations", "edges") if flow else ("cooccurrence", "papers")
    values = [row[field] for row in data[table]]
    if values[0] is None:
        return '<p class="notice">' + tr(
            "Unavailable. Reference lists or target IDs are missing.",
            "缺少可用的参考文献列表或目标标识，无法统计引用关系。") + "</p>"
    # A log scale keeps small intersections legible next to very large totals.
    peak = math.log1p(max(values) or 1)
    kind = "flow" if flow else "heat"
    axis = tr("Citing ↓", "引用方 ↓") if flow else tr("Topic", "主题")
    headers = "".join(f'<th scope="col">{esc(x)}</th>' for x in topics)
    caption = tr("Citing rows to cited columns", "行主题引用列主题") if flow else tr(
        "Title co-occurrence", "标题关键词共现")
    rows = []
    for i, a in enumerate(topics):
        cells = []
        for j, b in enumerate(topics):
            n = values[i * len(topics) + j]
            shade = math.ceil(math.log1p(n) / peak * 7)
            diag = " diag" if i == j else ""
            hint = a + (" → " if flow else " ∩ ") + b + " · " + fmt(n)
            cells.append(f'<td><button type="button" class="cell c{shade}{diag}" '
                         f'data-row="{i}" data-col="{j}" aria-pressed="false" '
                         f'aria-label="{esc(hint)}" title="{esc(hint)}">{fmt(n)}</button></td>')
        rows.append(f'<tr><th scope="row">{esc(a)}</th>{"".join(cells)}</tr>')
    return (f'<div class="scroll" tabindex="0" aria-label="{caption}"><table id="{kind}" '
            f'aria-label="{caption}"><thead><tr><th>{axis}</th>{headers}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def _years(data, tr):
    count = len(data["topics"])
    records = data["annual"]
    if not records:
        return '<p class="notice">' + tr("Unavailable. No dated works.", "没有带年份的记录。") + '</p>'
    cols = ''.join(f'<th scope="col">{esc(label)}</th>' for label in data["topics"])
    rows = []
    for pos in range(0, len(records), count):
        x = records[pos]
        flags = []
        if x["incomplete"]:
            flags.append(tr("Incomplete", "不完整"))
        if x["small"]:
            flags.append(tr("Small N", "小样本"))
        cells = []
        for item in records[pos:pos + count]:
            mark = "*" if item["low_hits"] else ""
            val = "—" if item["share"] is None else f'{item["hits"]:,}{mark} · {item["share"]:.1%}'
            cells.append(f"<td>{val}</td>")
        rows.append(f'<tr><th scope="row">{x["year"]}<small>{" · ".join(flags)}</small></th>'
                    f'<td>{fmt(x["denominator"])}</td>{"".join(cells)}</tr>')
    return (f'<details><summary>{tr("Annual counts and shares", "查看逐年命中数和占比")}</summary>'
            f'<div class="scroll annual" tabindex="0"><table><thead><tr><th>{tr("Year","年份")}</th>'
            f'<th>{tr("Sample N","样本数")}</th>{cols}</tr></thead><tbody>{"".join(rows)}</tbody>'
            '</table></div></details>')


def _spark(years, tr):
    """A small contextual chart of annual denominators, including empty years."""
    recent = years[-12:]
    if not recent:
        return ""
    scale = max(x["denominator"] for x in recent) or 1
    bars = []
    for item in recent:
        n = item["denominator"]
        h = max(2, round(n / scale * 79)) if n else 0
        hint = str(item["year"]) + " · " + fmt(n)
        if item["incomplete"]:
            hint += tr(" (incomplete)", "（不完整）")
        cls = ' class="partial"' if item["incomplete"] else ""
        bars.append(f'<span{cls} title="{hint}" style="height:{h}px"></span>')
    return (f'<aside class="spark"><div>{tr("Sample size by year","各年样本数")} '
            f'<span>{recent[0]["year"]} – {recent[-1]["year"]}</span></div>'
            f'<div class="sparkbars">{"".join(bars)}</div></aside>')


def _scope(data, tr):
    s = data["scope"]
    if s["source"] == "local":
        if s["expansion_detected"]:
            return tr("Includes citation-expanded records. Counts describe this sample only.",
                      "样本含参考文献或施引文献。计数仅代表这批题录。")
        return tr("Local sample. The source coverage is unknown.", "本地导入的题录，原始检索覆盖范围未知。")
    reason = s.get("stop_reason", "")
    reason_labels = {
        "exhausted": ("All pages read", "已读完检索结果"),
        "limit": ("Record limit reached", "已达记录上限"),
        "page_budget": ("Page budget reached", "本轮页数已用完"),
        "rate_limit": ("Rate limited", "触发限流"),
        "network_error": ("Connection interrupted", "网络中断"),
        "http_error": ("Request failed", "请求未成功"),
        "invalid_response": ("Invalid response", "返回格式异常"),
        "repeated_page": ("Page repeated", "返回重复页"),
        "inconsistent_total": ("Total changed", "总数发生变化"),
        "unknown_total": ("Unknown total", "接口未报告总数"),
        "overlap": ("Page overlap", "各页存在重复记录"),
        "interrupted": ("Interrupted", "检索中断"),
    }
    status = {True: tr("Truncated sample", "部分结果"), False: tr("Complete query", "本次检索已取完"),
              None: tr("Coverage unknown", "覆盖范围未知")}[s["truncated"]]
    progress = tr("Pages", "累计页数") + " " + fmt(s.get("pages_fetched", 1))
    total = tr("Fetched before deduplication", "去重前取回") + " " + fmt(s["input_rows"]) + " / " + fmt(s["available"])
    parts = [status, progress, total]
    if reason and reason != "exhausted":
        parts.append(tr(*reason_labels[reason]) if reason in reason_labels else str(reason))
    return "  ·  ".join(parts)


def render(data):
    s = data["scope"]
    topics = list(data["topics"])
    title = s.get("report_title") or s.get("query") or ""
    locale = s.get("report_language", "auto")
    zh = locale == "zh" or (locale == "auto" and re.search(r"[\u3400-\u9fff]", title + "".join(topics)))

    def tr(en, cn):
        return cn if zh else en

    title = title or tr("Research topics", "研究主题分析")
    lang = tr("en", "zh-CN")
    src = tr("Local file", "本地导入") if s["source"] == "local" else tr("Online search", "在线检索")
    stats = [(s["sample_size"], tr("Unique works", "去重后文献")),
             (len(data["papers"]), tr("Matched titles", "命中主题的文献")),
             (s["internal_edges"], tr("Internal citations", "样本内引用"))]
    metrics = "".join(f'<div><dt>{label}</dt><dd>{fmt(n)}</dd></div>' for n, label in stats)
    trace = [(tr("Search", "检索词"), s["query"] or "—"),
             (tr("Loaded records", "原始题录"), fmt(s["input_rows"])),
             (tr("Duplicates merged", "合并重复项"), fmt(s["duplicates"])),
             (tr("Missing IDs skipped", "无标识跳过"), fmt(s["skipped_no_id"])),
             (tr("Missing year before filtering", "筛选前缺年份"), fmt(s["missing_year"])),
             (tr("Untitled works retained", "保留的无题名文献"), fmt(s["missing_title"])),
             (tr("Reference lists", "有参考文献列表"), fmt(s["reference_lists"])),
             (tr("Works with OpenAlex ID", "有 OpenAlex 标识"), fmt(s["openalex_ids"]))]
    if s.get("input_sha256"):
        trace.append(("SHA-256", s["input_sha256"]))
    if s["source"] == "openalex":
        trace.extend([(tr("Record limit", "记录上限"), fmt(s.get("limit"))),
                      (tr("Page size", "每页记录上限"), fmt(s.get("page_size")))])
    info = "".join(f'<div><dt>{k}</dt><dd>{esc(v)}</dd></div>' for k,v in trace)
    glossary = "".join(f'<li><b>{esc(k)}</b> {esc(" / ".join(v))}</li>' for k,v in data["topics"].items())
    years = data["annual"][::len(topics)]
    period = (f'{s["start_year"]} – {s["end_year"]}' if s["start_year"] else
              f'{years[0]["year"]} – {years[-1]["year"]}' if years else tr("Undated", "缺年份"))
    quality = {"observed": tr("Reference lists present", "已提供参考文献列表"),
               "partial": tr("Partial reference coverage", "参考文献覆盖不全"),
               "unavailable": tr("Unavailable", "不可计算")}[s["citation_status"]]
    labels = [tr("Co-occurrence", "主题共现"), tr("Annual shares", "年度变化"),
              tr("Citations", "引用方向"), tr("Methods", "数据说明")]
    nav = "".join(f'<a href="#s{i}">{label}</a>' for i,label in enumerate(labels,1))
    small = {k:data[k] for k in ("annual", "papers", "cooccurrence", "citations")}
    small["labels"] = topics
    payload = esc(json.dumps(small, ensure_ascii=False, separators=(",", ":")))
    css = Path(__file__).with_name("hotspot.css").read_text(encoding="utf8")
    script = Path(__file__).with_name("hotspot.js").read_text(encoding="utf8")
    code_hash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{code_hash}'; base-uri 'none'; form-action 'none'">
<title>{esc(title)} · Paper Fetch</title><style>{css}</style></head><body>
<header class="top"><div class="rail">
<a class="brand" href="#start"><svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
<path d="M1 7 16 1l15 6-15 6z" fill="#0c6157"/><path d="m1 12 15 6 15-6v5l-15 6-15-6z" fill="#178c7a"/>
<path d="m1 21 15 6 15-6v5l-15 6-15-6z" fill="#69b9a6"/></svg>Paper Fetch</a>
<nav>{nav}</nav><button id="print" class="enhanced">
<svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
<path d="M5 7V2h10v5M5 14H2V7h16v7h-3M5 11h10v7H5z"/></svg>{tr("Print","打印")}</button>
</div></header>
<main class="rail" id="start">
<section class="hero"><div class="intro"><div class="tag">OPENALEX <span>/</span> {src} <span>/</span> {period}</div>
<h1>{esc(title)}</h1><dl class="stats">{metrics}</dl></div>{_spark(years, tr)}</section>
<div class="note"><span>{esc(_scope(data,tr))}</span><time>{esc(s["as_of"])}</time></div>
<section class="panel" id="s1">
<div class="heading"><h2><span>01</span>{tr("Title co-occurrence","哪些主题同时出现在标题里？")}</h2>
<a class="download" href="cooccurrence.csv" download>{tr("Counts","共现")} CSV ↓</a></div>
<p>{tr("Select a count to inspect its papers. Diagonal cells show one topic’s total.","点数字查看对应论文。对角线是单个主题的命中数，其余格是两个主题共同命中的篇数。")}</p>
<div class="split"><div class="graph">{_matrix(data,tr)}
<div class="legend">{tr("Fewer","少")}<i></i>{tr("More","多")} · {tr("Log scale","对数色阶")}</div></div>
<aside id="matches" class="reader enhanced" aria-live="polite"></aside></div>
<details><summary>{tr("Title phrases and synonyms","查看匹配词与同义词")}</summary><ul>{glossary}</ul></details>
</section>
<section class="panel" id="s2"><div class="heading"><h2><span>02</span>{tr("Annual sample shares","各年样本中，这些主题占多少？")}</h2>
<a class="download" href="annual.csv" download>{tr("Years","年度")} CSV ↓</a></div>
<p>{tr("Each share uses all retained records in that year, including untitled works. A gap means no denominator.",
"占比以该年全部入样文献为分母，含无标题文献。空缺表示当年没有样本。")}</p>
<div id="trend" class="enhanced"></div>
<p class="footnote">{tr("Small N means fewer than 30 records. An asterisk marks fewer than 5 hits. Current and partial years are flagged.",
"小样本指当年不足 30 篇。星号表示命中不足 5 篇。当年及已知不完整年份单独标注。")}</p>
{_years(data, tr)}</section>
<section class="panel" id="s3"><div class="heading"><h2><span>03</span>{tr("Who cites whom?","哪个主题的论文引用了另一个主题？")}</h2>
<a class="download" href="citations.csv" download>{tr("Citations","引用")} CSV ↓</a></div>
<p>{tr("Rows cite columns. Diagonal cells count citations within a topic.","从行读到列，行主题的论文引用列主题的论文。对角线是同一主题内的引用。")} {quality} · {fmt(s["reference_lists"])} / {fmt(s["sample_size"])}</p>
<div class="split"><div class="graph">{_matrix(data,tr,True)}
<div class="legend blue">{tr("Fewer","少")}<i></i>{tr("More","多")} · {tr("Log scale","对数色阶")}</div></div>
<aside id="directions" class="reader enhanced" aria-live="polite"></aside></div>
<p class="footnote">{tr("Only distinct directed pairs within this sample count. Papers with multiple topics can contribute to several cells. Missing references can lower counts.",
"仅统计去重后的样本内有向引用，排除指向自身的记录。多标签论文可能计入多格，不能直接相加。缺失参考文献会导致低估。")}</p></section>
<section id="s4" class="panel"><div class="heading"><h2><span>04</span>{tr("Data and scope","数据与统计口径")}</h2></div>
<p>{tr("Records are merged by DOI or OpenAlex ID. Title matching ignores case. Each work counts once per topic. Undated records are excluded from trends. Neither low counts nor changes establish a research gap.",
"以 DOI 或 OpenAlex ID 合并重复项。标题匹配忽略大小写，同篇同主题只计一次。无年份记录不进趋势图。样本中的低频或增幅无法证明研究空白。")}</p>
<dl class="facts">{info}</dl><div class="files"><a href="papers.csv" download>{tr("Matched papers","命中题录")} CSV ↓</a>
<a href="data.json" download>{tr("All data","完整数据")} JSON ↓</a></div></section>
<footer>Paper Fetch <span>OpenAlex · CC0</span></footer>
</main><template id="dataset">{payload}</template><script type="text/javascript">{script}</script></body></html>"""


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

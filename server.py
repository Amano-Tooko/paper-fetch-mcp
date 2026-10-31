# -*- coding: utf-8 -*-
"""mcp-paper —— SCI 论文 PDF 获取（校园网订阅 + OA 路由）。

治什么：AI 调研链路里"拿论文全文"要靠人肉下载再喂。本 MCP 把验证过的通道
固化成工具：先查 Unpaywall（OA 版约覆盖一半），没有 OA 再按出版社走
校园网 IP 直连（2026-10-30 实测：Springer(link.springer.com) 闭源可直下、
无反爬；Wiley/IEEE/Elsevier 有 Cloudflare/PureWall 反爬，SAGE 网络不通，
Nature 本刊无订阅——这四类明确报"需人工浏览器"而不是瞎试）。

通道清单（2026-10-30 实测，出口IP教育网）：
  ✅ Springer   10.1007/*  → link.springer.com/content/pdf/<doi>.pdf 直下
  ✅ OA         任意DOI     → Unpaywall best_oa_location.url_for_pdf
  ⚠️ Wiley/IEEE/Elsevier    → 反爬墙，返回人工指引
  ❌ Nature本刊 10.1038/*  → 校园网无订阅（Buy/Rent页）
注意：Windows curl 的 schannel 吊销检查在校园网下必炸（CRYPT_E_REVOCATION_OFFLINE），
本 server 用 python urllib(OpenSSL)，无此坑——别在文档里推荐裸 curl。
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request
import collections
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("paper")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")
# Unpaywall 要求带邮箱;开源版从环境变量读,未设置时明确报错(不内置默认值)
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
        raise RateLimited(f"{host} 请求过频(>{_RATE_PER_MIN}/分钟):内置限速防机构IP被封,请稍后再试")
    if _REQ_LOG[host] and now - _REQ_LOG[host][-1] < _RATE_MIN_GAP:
        time.sleep(_RATE_MIN_GAP - (now - _REQ_LOG[host][-1]))
    _REQ_LOG[host].append(time.time())

# 出版社路由表：DOI 前缀 → (直链模板 | None, 说明)
_PUBLISHERS = {
    "10.1007": ("https://link.springer.com/content/pdf/{doi}.pdf",
                "Springer直下(校园网订阅)"),
    "10.1038": (None,
                "Nature本刊:校园网无订阅(实测只有Buy/Rent页);Nature子刊OA走Unpaywall"),
    "10.1016": (None, "Elsevier/ScienceDirect:PDF直链带token+CF反爬,需人工浏览器"),
    "10.1109": (None, "IEEE Xplore:PureWall反爬(HTTP 202空body),需人工浏览器"),
    "10.1002": (None, "Wiley:Cloudflare交互挑战,需人工浏览器"),
    "10.1111": (None, "Wiley:Cloudflare交互挑战,需人工浏览器"),
    "10.1155": (None, "Hindawi(Wiley系OA):一般有OA版,走Unpaywall"),
    "10.1177": (None, "SAGE:校园网到其Cloudflare节点443不通,需换网络或人工"),
}


class FetchResult(BaseModel):
    ok: bool = Field(description="True=PDF已落盘并通过%PDF头校验")
    path: Optional[str] = Field(default=None, description="落盘的PDF绝对路径")
    txt_path: Optional[str] = Field(default=None, description="全文文本路径(extract_text成功时);AI可直接读它省token")
    pages: Optional[int] = Field(default=None, description="PDF页数(txt提取成功时)")
    source: Optional[str] = Field(default=None, description="unpaywall-oa / springer-direct / direct-url")
    size_kb: int = Field(default=0, description="文件大小KB")
    title: Optional[str] = Field(default=None, description="Unpaywall返回的标题(拿到时)")
    message: str = Field(default="", description="失败原因或人工指引")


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
            pass
    return None


def _doi_safe(doi: str) -> str:
    return re.sub(r"[^0-9A-Za-z._-]", "_", doi.strip().lower())


@mcp.tool()
def paper_fetch(doi: str, out_dir: str = "", check_only: bool = False,
                extract_text: bool = True) -> FetchResult:
    """按DOI获取论文PDF。优先Unpaywall的OA版(约覆盖一半),无OA再按出版社
    走校园网IP直连(Springer可直下;Wiley/IEEE/Elsevier有反爬墙会返回人工指引)。
    搜索DOI用quest_lit(crossref/arxiv/openalex),本工具只管下载。

    Args:
        doi: 论文DOI,如 10.1007/s40435-026-02147-5
        out_dir: 存放目录,默认 <工作区>/papers/
        check_only: True只查渠道不下载,返回该DOI的可用渠道与指引
        extract_text: 下载后顺手提取全文txt(AI读论文直接给txt_path,省token)
    """
    doi = doi.strip().replace("https://doi.org/", "").strip()
    if not re.match(r"^10\.\d{4,5}/\S+$", doi):
        return FetchResult(ok=False, message=f"不像合法DOI: {doi!r}(应形如 10.xxxx/xxx)")
    if not UNPAYWALL_EMAIL:
        return FetchResult(ok=False, message=(
            "未配置 UNPAYWALL_EMAIL 环境变量(Unpaywall API 要求邮箱参数),"
            "在MCP注册的env里设置后重启"))

    # 1) Unpaywall 查 OA
    oa_url, title = None, None
    try:
        meta = json.loads(_http_get(
            f"https://api.unpaywall.org/v2/{doi}?email={UNPAYWALL_EMAIL}", timeout=30))
        title = meta.get("title")
        best = meta.get("best_oa_location") or {}
        oa_url = best.get("url_for_pdf") or best.get("url")
    except Exception:
        pass

    prefix = "/".join(doi.split("/")[:1])
    tmpl, note = _PUBLISHERS.get(prefix, (None, f"DOI前缀{prefix}未登记直连通道"))

    if check_only:
        return FetchResult(ok=False, title=title, message=(
            f"check_only: OA={'有 ' + oa_url[:70] if oa_url else '无'}; "
            f"直连={note}"))

    # 2) 渠道尝试：OA → 出版社直链
    body, source = None, None
    try:
        for url, src in [(oa_url, "unpaywall-oa"), (tmpl.format(doi=doi) if tmpl else None, "springer-direct")]:
            if not url:
                continue
            body = _try_pdf(url)
            if body:
                source = src
                break
    except RateLimited as e:
        return FetchResult(ok=False, title=title, message=str(e))
    if body is None:
        hint = f"OA无可用版;{note}"
        return FetchResult(ok=False, title=title, message=hint)

    # 3) 落盘
    target_dir = Path(out_dir) if out_dir else Path.cwd() / "papers"
    target_dir.mkdir(parents=True, exist_ok=True)
    out = target_dir / f"{_doi_safe(doi)}.pdf"
    out.write_bytes(body)
    res = FetchResult(ok=True, path=str(out.resolve()), source=source,
                      size_kb=len(body) // 1024, title=title,
                      message=f"已下载自{source}")
    if extract_text:
        r = _pdf_to_text(out)
        if r:
            res.txt_path, res.pages = r
    return res


@mcp.tool()
def paper_fetch_url(url: str, name: str = "", out_dir: str = "",
                    extract_text: bool = True) -> FetchResult:
    """按直链URL下载论文PDF——机构库/大学repository/arxiv等非DOI场景
    (整合自 piml_fingertip/lit 时代的 fetch_one.py)。DOI论文优先用 paper_fetch。

    Args:
        url: PDF直链,如 https://arxiv.org/pdf/2203.12752
        name: 存盘文件名(不含扩展名);默认从URL尾段生成
        out_dir: 存放目录,默认 <工作区>/papers/
        extract_text: 下载后顺手提取全文txt
    """
    if not url.startswith("http"):
        return FetchResult(ok=False, message=f"不像URL: {url!r}")
    try:
        body = _try_pdf(url)
    except RateLimited as e:
        return FetchResult(ok=False, message=str(e))
    if body is None:
        return FetchResult(ok=False, message="下载失败或非PDF(检查链接有效性/是否需登录)")
    target_dir = Path(out_dir) if out_dir else Path.cwd() / "papers"
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = _doi_safe(name) if name else _doi_safe(url.rstrip("/").split("/")[-1])[:80] or "paper"
    out = target_dir / f"{stem}.pdf"
    out.write_bytes(body)
    res = FetchResult(ok=True, path=str(out.resolve()), source="direct-url",
                      size_kb=len(body) // 1024, message="已下载(direct-url)")
    if extract_text:
        r = _pdf_to_text(out)
        if r:
            res.txt_path, res.pages = r
    return res


if __name__ == "__main__":
    mcp.run()

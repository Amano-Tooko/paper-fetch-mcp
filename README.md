# paper-fetch-mcp

<!-- mcp-name: io.github.Amano-Tooko/paper-fetch-mcp -->

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/LICENSE)
[![PyPI](https://img.shields.io/pypi/v/paper-fetch-mcp)](https://pypi.org/project/paper-fetch-mcp/)
![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)
[![GitHub stars](https://img.shields.io/github/stars/Amano-Tooko/paper-fetch-mcp?style=social)](https://github.com/Amano-Tooko/paper-fetch-mcp/stargazers)
[![Paper Fetch MCP on mcprush](https://mcprush.com/badge/paper-fetch-mcp/score.svg)](https://mcprush.com/to/paper-fetch-mcp?ref=badge)

**给 AI agent 的论文全文获取能力**——调研链路里「搜到 DOI → 拿到 PDF → 读全文」一步到位。配合任意 MCP 客户端里已有的文献搜索工具使用（也可用自带的 `paper_search`）。

**English:** An MCP server that fetches full-text paper PDFs for AI agents — Unpaywall OA first, institution-subscription direct download (Springer), with per-publisher paywall intelligence. Not a paywall bypass.

## 工具

| 工具 | 用途 |
|---|---|
| `paper_search(query, limit=5, source="crossref")` | 按关键词搜论文（Crossref 或 OpenAlex）：标题 / DOI / 年份 / 期刊 / 作者 |
| `paper_fetch(doi, out_dir?, check_only?, extract_text?)` | 按 DOI 下载：Unpaywall OA → OpenAlex OA → 出版社直连 → **arXiv 按标题兜底** → 落盘 `papers/` →（默认）提取全文 txt；失败时返回 `page_url`（doi.org 链接，浏览器打开） |
| `paper_fetch_url(url, name?, out_dir?, extract_text?)` | 任意直链下载：机构库 / 大学 repository / arxiv 等非 DOI 场景 |
| `paper_fetch_many(dois, out_dir?, extract_text?)` | 按 DOI 列表批量下载（如 WoS 导出的 DOI 列），逐条走 `paper_fetch`，最多 200 条 |

已经下载过的论文（目标文件存在且是有效 PDF）会直接复用缓存，不重复下载。

## 安装

```bash
pip install paper-fetch-mcp
# 或者不装、直接用 uv:
uvx paper-fetch-mcp
```

（`extract_text` 需要 PyMuPDF：`pip install "paper-fetch-mcp[pdf]"`；不装也能下载，只是不产 txt。）

## 接入 MCP 客户端

通用（Claude Desktop、Codex、Cursor 等 `mcpServers` 风格）：

```json
{
  "mcpServers": {
    "paper": {
      "command": "uvx",
      "args": ["paper-fetch-mcp"],
      "env": { "UNPAYWALL_EMAIL": "you@example.com" }
    }
  }
}
```

装过 pip 的话也可以直接 `"command": "paper-fetch-mcp"`。

DSH（`profiles/<profile>/cordis.patch.yml`）：

```yaml
- id: mcp-paper
  name: "@deepseek-ai/dsh-mcp-client"
  config:
    transport: stdio
    serverName: paper
    command: "paper-fetch-mcp"
    env:
      UNPAYWALL_EMAIL: "you@example.com"
```

**必需的环境变量**：`UNPAYWALL_EMAIL`（Unpaywall API 要求带上邮箱参数，随便填你的常用邮箱）。没设置时会明确报错并提示怎么设。

## 工作原理（三层路由）

1. **OA 优先**：查 [Unpaywall](https://unpaywall.org/)，约一半论文有合法 OA 版，直接下载；
2. **OpenAlex OA 兜底**：Unpaywall 无结果时，按 DOI 查 OpenAlex 的 `best_oa_location.pdf_url`（一次一查，省额度）；
3. **机构订阅直连**：无 OA 时按出版社路由（如 Springer 走 `link.springer.com/content/pdf/<doi>.pdf`）——出版社按**访问者 IP** 放行，你在自己学校/机构的网络里就自动享有该机构的订阅权限；
4. **arXiv 按标题兜底**：以上都失败时，拿标题去 arXiv 搜预印本，命中就下载（Elsevier/IEEE 等订阅墙内文章常能这样拿到）；
5. **墙格局指引**：Wiley（Cloudflare 挑战）/ IEEE Xplore（PureWall）/ Elsevier（token 直链 + CF）等有反爬墙的出版社会返回明确的人工指引（`page_url` 给你浏览器打开），而不是盲目重试。

下载后自动用 PyMuPDF 提取**全文 txt**（按页标注），AI 直接读 txt 省 token。

> **这不是绕过付费墙的工具。** 它发出的请求与浏览器打开链接另存为完全相同（Zotero 浏览器的 "Find Available PDF" 同款机制），下载范围 = 你所在机构已订阅的范围。工具内置**限速**（每出版社域名 6 次/分钟、相邻请求 ≥4 秒）——请合理使用：批量爬取会导致**你的机构整个 IP 段被出版社封禁**，殃及全校。

## 出版社通道格局（2026-10 实测于一所高校，换机构结论可能不同）

| 出版社 | OA 路由 | 订阅直连 | 备注 |
|---|---|---|---|
| Springer（10.1007/*） | ✅ | ✅ 直链无反爬 | 本工具主力场景 |
| arXiv / 机构库 / 大学 repository | ✅ | — | 走 `paper_fetch_url` |
| Nature 本刊（10.1038/*） | 子刊 OA 可 | 多数机构未订主刊 | |
| Wiley（10.1002、10.1111） | OA 版可 | ⛔ Cloudflare 交互挑战 | 需人工浏览器 |
| IEEE（10.1109/*） | OA 版可 | ⛔ PureWall（HTTP 202 空 body） | 需人工浏览器 |
| Elsevier（10.1016/*） | OA 版可 | ⛔ 直链带 token + CF | 需人工浏览器 |
| SAGE（10.1177/*） | OA 版可 | ⛔（部分校园网到其 CF 节点不通） | |

坑位备忘：Windows 的 curl 走 schannel，校园网下证书吊销检查会炸（`CRYPT_E_REVOCATION_OFFLINE`，需 `--ssl-no-revoke`）；Python 的 urllib/OpenSSL 无此问题，本工具不受影响。

## 和类似工具的区别

| | 多源搜索类（如 paper-search-mcp） | Sci-Hub 类 | 本工具 |
|---|---|---|---|
| 定位 | 多来源检索 + OA 下载 | 免费全文 | **按 DOI 拿全文** |
| 覆盖 | arXiv / PubMed / PMC / CORE… | Sci-Hub 镜像 | OA + 机构订阅（Springer）+ arXiv 兜底 |
| Elsevier / IEEE / Wiley 闭源 | 多数拿不到（ScienceDirect 仍在 TODO） | 能，但不合法、不稳定 | 拿不到 → 明确人工指引 + `page_url` |
| 合规 | ✅ | ❌ | ✅ |

我们不比"多源搜索"（头部项目已经很强），只做一件事：**机构订阅感知的全文获取**——
优先 OA，再按校园网 IP 试机构订阅，最后按标题去 arXiv 找预印本；都不行就告诉你卡在哪、给你页面链接。

## 从源码跑 / 开发

```bash
git clone https://github.com/Amano-Tooko/paper-fetch-mcp.git && cd paper-fetch-mcp
uv venv .venv && uv pip install --python .venv "-e .[pdf]"
.venv/Scripts/python -m unittest discover -s tests -v   # 或 .venv/bin/python
python server.py                                        # 兼容的启动方式
```

## 合理使用声明

- 使用者需持有（所在机构的）相应出版社订阅；本工具不含任何绕过付费墙的机制；
- 内置限速是保护你自己——机构 IP 被封影响全校师生；
- 仅供个人学习研究用途，请遵守出版社服务条款与版权法。

## License

MIT

如果这个项目对你有用，点个 star 会让更多人看到它。

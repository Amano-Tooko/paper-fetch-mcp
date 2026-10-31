# paper-fetch-mcp

**English:** An MCP server that fetches full-text paper PDFs for AI agents — Unpaywall OA routing first, institution-subscription direct download (Springer etc.), with per-publisher paywall intelligence. Not a paywall bypass: it makes the same plain HTTP requests a browser does, and only works where your institution already has a subscription.

给AI agent（DSH/Claude/任意MCP客户端）的**论文全文获取**能力：调研链路里"搜到DOI→拿到PDF→读全文"一步到位。配合你客户端里已有的文献搜索工具（crossref/arxiv/openalex）使用。

## 工作原理（三层路由）

1. **OA优先**：查[Unpaywall](https://unpaywall.org/)，约一半论文有合法OA版，直接下载；
2. **机构订阅直连**：无OA时按出版社路由（如Springer走`link.springer.com/content/pdf/<doi>.pdf`）——出版社按**访问者IP**放行，你在自己学校/机构的网络里就自动享有该机构的订阅权限；
3. **墙格局指引**：Wiley（Cloudflare挑战）/IEEE Xplore（PureWall）/Elsevier（token直链+CF）等有反爬墙的出版社会返回明确的人工指引，而不是盲目重试。

下载后自动用PyMuPDF提取**全文txt**（按页标注），AI直接读txt省token。

> **这不是绕过付费墙的工具。** 它发出的请求与浏览器打开链接另存为完全相同（Zotero浏览器的"Find Available PDF"同款机制），下载范围=你所在机构已订阅的范围。工具内置**限速**（每出版社域名6次/分钟、相邻请求≥4秒）——请合理使用：批量爬取会导致**你的机构整个IP段被出版社封禁**，殃及全校。

## 安装

```bash
git clone <本仓库> && cd paper-fetch-mcp
uv venv .venv
uv pip install --python .venv mcp pymupdf
# 无uv的话: python -m venv .venv && .venv/Scripts/pip install mcp pymupdf
```

需要环境变量`UNPAYWALL_EMAIL`（Unpaywall API要求的邮箱参数，随便填你的常用邮箱）。

## 接入MCP客户端

通用（Claude Desktop等`mcpServers`风格）：

```json
{
  "mcpServers": {
    "paper": {
      "command": "<仓库路径>/.venv/Scripts/python.exe",
      "args": ["<仓库路径>/server.py"],
      "env": { "UNPAYWALL_EMAIL": "you@example.com" }
    }
  }
}
```

DSH（`profiles/<profile>/cordis.patch.yml`）：

```yaml
- id: mcp-paper
  name: "@deepseek-ai/dsh-mcp-client"
  config:
    transport: stdio
    serverName: paper
    command: "<仓库路径>/.venv/Scripts/python.exe"
    args: ["<仓库路径>/server.py"]
```

## 工具

| 工具 | 用途 |
|---|---|
| `paper_fetch(doi, out_dir?, check_only?, extract_text?)` | 按DOI下载：Unpaywall→出版社路由→落盘`papers/`→（默认）提取全文txt。`check_only=True`只查渠道 |
| `paper_fetch_url(url, name?, out_dir?, extract_text?)` | 任意直链下载：机构库/大学repository/arxiv pdf等非DOI场景 |

DOI元数据搜索不在本工具职责内——用你客户端已有的crossref/arxiv/openalex检索工具（DSH用户用quest插件`quest_lit`）。

示例：

```
paper_fetch("10.1007/s40435-026-02147-5")
→ ok=True path=.../papers/10.1007_s40435-026-02147-5.pdf
  txt_path=.../papers/10.1007_s40435-026-02147-5.txt pages=15
```

## 出版社通道格局（2026-10实测于一所高校，换机构结论可能不同）

| 出版社 | OA路由 | 订阅直连 | 备注 |
|---|---|---|---|
| Springer（10.1007/*） | ✅ | ✅ 直链无反爬 | 本工具主力场景 |
| arXiv / 机构库 / 大学repository | ✅ | — | 走`paper_fetch_url` |
| Nature本刊（10.1038/*） | 子刊OA可 | 多数机构未订主刊 | |
| Wiley（10.1002、10.1111） | OA版可 | ⛔ Cloudflare交互挑战 | 需人工浏览器 |
| IEEE（10.1109/*） | OA版可 | ⛔ PureWall（HTTP 202空body） | 需人工浏览器 |
| Elsevier（10.1016/*） | OA版可 | ⛔ 直链带token+CF | 需人工浏览器 |
| SAGE（10.1177/*） | OA版可 | ⛔（部分校园网到其CF节点不通） | |

坑位备忘：Windows的curl走schannel，校园网下证书吊销检查会炸（`CRYPT_E_REVOCATION_OFFLINE`，需`--ssl-no-revoke`）；Python的urllib/OpenSSL无此问题，本工具不受影响。

## 合理使用声明

- 使用者需持有（所在机构的）相应出版社订阅；本工具不含任何绕过付费墙的机制；
- 内置限速是保护你自己——机构IP被封影响全校师生；
- 仅供个人学习研究用途，请遵守出版社服务条款与版权法。

## License

MIT

# paper-fetch-mcp 中文说明

[可选的研究热点分析](HOTSPOTS.zh-CN.md) · 仅限本地 0.3.0 候选分支。使用 `paper_hotspots` 请从此工作树安装。

公开检索须显式选择，默认 50 条。匿名页码分页支持总上限 10,000 条，允许分次取回并校验断点。详见[检索与续取](HOTSPOTS.zh-CN.md)。


[English](README.md) · [脱敏模拟证据](evidence.example.json)

通过 MCP stdio 检索论文和获取开放获取（OA）PDF。默认只走 OA，不需要机构账号或邮箱。

## 安装与运行

```sh
python -m pip install -U "paper-fetch-mcp[pdf]>=0.2.0"
python -m paper_fetch_mcp
```

## 从源码运行

在仓库根目录执行 `python -m pip install -e ".[pdf]"`，再执行 `python -m paper_fetch_mcp`。也可用 `paper-fetch-mcp` 或 `python server.py`。客户端配置见英文说明，命令填已安装该包的 Python 绝对路径。仅安装 `python -m pip install -e .` 时可检索和下载，缺少解析器时无法核对 PDF 内容或提取正文。

## 授权与隐私

- 默认不尝试订阅直连。仅当用户明确允许且有合法下载和自动化访问权限时，才将服务端环境变量 `PAPER_FETCH_ALLOW_SUBSCRIPTION` 设为 `true` 或 `1` 并重启。此时允许最后尝试 Springer 的 10.1007 直链及用户提供的已授权链接。工具不判断订阅资格，不代登录或绕过付费墙。
- `UNPAYWALL_EMAIL` 可选。设置后邮箱会传给 Unpaywall 及 Crossref、OpenAlex 检索接口。不设置会跳过 Unpaywall。检索词、DOI 或标题可能发送给相应外部来源。仅使用可信客户端和链接。
- OA 判断依赖来源标记或用户确认，复用许可需另行核对。PDF 请求同域名每分钟最多 6 次，间隔至少 4 秒。

## 工具

| 工具 | 用法 |
| --- | --- |
| `paper_search` | 按关键词查 Crossref 或 OpenAlex，来源失败时切换。默认 5 条，最多 20 条。 |
| `paper_fetch` | 按 DOI 依次尝试 Unpaywall、OpenAlex、经 Europe PMC 查询的 PMC OA、arXiv 相近标题预印本。可传 `expected_title` 独立核对。`check_only=true` 仅查候选，不下载，返回 `ok=false`。 |
| `paper_fetch_url` | 支持标准 arXiv PDF 直链。其他开放链接须确认 OA 后传 `open_access=true`。直接链接无独立身份依据。 |
| `paper_fetch_many` | 按 DOI 去重，最多 200 条，逐条检查结果并遵守来源条款。 |
| `paper_bibtex` | 用传入的 DOI、标题、作者列表、年份、期刊离线生成 BibTeX。预印本传 `preprint=true` 并使用对应版本 DOI。 |
| `paper_zotero` | 将 `PAPER_FETCH_ZOTERO_CSL_JSON` 指向本地 Zotero 导出的 CSL JSON，按标题或 DOI 只读查询。文件需手动更新，不连接实时数据库。 |

## 如何判断下载结果

`ok=true` 只表示本地 PDF 通过文件头和大于 50,000 字节的检查，小文件可能被漏掉。查看 `source`、`attempts`、`page_url` 和来源标注的 `version`（published 正式版、accepted 录用稿、preprint 预印本、unknown 未知）。

`evidence.doi_check` 和 `title_check` 记录来源元数据核对。`pdf_doi_check` 和 `pdf_title_check` 记录 PDF 元数据及首页核对。即使关闭正文导出，也会在解析器可用时核对。`verification` 为 doi_match、title_match、unknown 或 mismatch。明显冲突会拒绝该候选。扫描件或证据不足时可能下载成功但身份未知，引用前请人工核实。

默认保存到 `./papers`，同名 `.paper.json` 记录文件摘要、来源和证据。缓存命中返回 cache，原来源见 origin。旧缓存可能无来源记录，严格隔离时请使用新目录。妥善保管本地证据和全文。详见[测试记录](PAPER-OA-01.md)。

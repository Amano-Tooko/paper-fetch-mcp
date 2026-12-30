# Paper Fetch MCP

[English](README.md) · [热点分析用法](HOTSPOTS.zh-CN.md) · [下载离线示例](https://github.com/Amano-Tooko/paper-fetch-mcp/raw/refs/heads/main/examples/hotspots-demo.zip) · [下载核对示例](evidence.example.json) · [MIT](LICENSE) · [贡献指南](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/CONTRIBUTING.md#zh) · [认领新手任务](https://github.com/Amano-Tooko/paper-fetch-mcp/issues?q=is%3Aissue+is%3Aopen+no%3Aassignee+label%3A%22good+first+issue%22)

通过 MCP 检索文献，在题名热图中点选两组关键词，查看同时命中的论文并导出 DOI 或 OpenAlex ID。选好要读的论文后，可以查找开放全文、提取 PDF 文字，核对来源和版本。

**先试一份报告。** [下载示例压缩包](https://github.com/Amano-Tooko/paper-fetch-mcp/raw/refs/heads/main/examples/hotspots-demo.zip)，解压后打开 `report.html`，点击 Solar 和 Storage 交叉处的数字 2，查看对应的两篇题录。示例中的 8 条记录均为虚构，浏览报告无须安装 Python。

![示例报告中 Solar 与 Storage 同时命中两篇题名](examples/hotspots-preview.png)

`paper_hotspots` 默认离线读取 OpenAlex JSONL。也可以主动选择在线检索，分批取回题录并从检查点续取。报告展示样本内的题名共现、逐年占比和引用方向。标题中的零命中不足以判断研究空白。

## 从 PyPI 安装

```sh
python -m pip install -U "paper-fetch-mcp[pdf]>=0.3.1"
python -m paper_fetch_mcp
```

0.3.1 修复了 Zotero 记录的 DOI 为空时检索中断的问题，保留了包括 `paper_hotspots` 在内的七个工具。升级后请重启 MCP 客户端。默认只尝试开放获取（OA）全文，无须机构账号或邮箱。

## 从源码运行

在仓库根目录执行 `python -m pip install -e ".[pdf]"`，再执行 `python -m paper_fetch_mcp`。也可用 `paper-fetch-mcp` 或 `python server.py`。客户端配置见英文说明，命令填已安装该包的 Python 绝对路径。仅安装 `python -m pip install -e .` 时可检索和下载，缺少解析器时无法核对 PDF 内容或提取正文。

## 授权与隐私

- 默认不尝试订阅直连。仅当用户明确允许且有合法下载和自动化访问权限时，才将服务端环境变量 `PAPER_FETCH_ALLOW_SUBSCRIPTION` 设为 `true` 或 `1` 并重启。此时允许最后尝试 Springer 的 10.1007 直链及用户提供的已授权链接。工具不判断订阅资格，不代登录或绕过付费墙。
- `UNPAYWALL_EMAIL` 可选。设置后邮箱会传给 Unpaywall 及 Crossref、OpenAlex 检索接口。不设置会跳过 Unpaywall。检索词、DOI 或标题可能发送给相应外部来源。仅使用可信客户端和链接。
- OA 判断依赖来源标记或用户确认，复用许可需另行核对。PDF 请求同域名每分钟最多 6 次，间隔至少 4 秒。

## 工具

| 工具 | 用法 |
| --- | --- |
| `paper_hotspots` | 用本地题录或主动选择 OpenAlex 检索，生成可离线交互的 HTML、4 份 CSV 和 JSON。在线默认取 50 条，去重前总上限可设为 10,000 条，实际取回量受页数和配额限制。见[示例和续取方法](HOTSPOTS.zh-CN.md)。 |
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

## 感谢贡献者

- [shipidy](https://github.com/shipidy) 修复了 Zotero 中一条记录的 DOI 为空导致后续题名和 DOI 无法检索的问题 [#4](https://github.com/Amano-Tooko/paper-fetch-mcp/pull/4)。

[全部贡献者](https://github.com/Amano-Tooko/paper-fetch-mcp/graphs/contributors) · [参与贡献](https://github.com/Amano-Tooko/paper-fetch-mcp/blob/main/CONTRIBUTING.md)

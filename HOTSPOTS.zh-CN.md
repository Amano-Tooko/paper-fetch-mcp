# 样本内研究热点分析

[English](HOTSPOTS.md) · [合成题录](examples/topics.jsonl) · [工具参数](examples/hotspots.json)

只需分析题录时，执行 `python -m pip install -U "paper-fetch-mcp>=0.3.0"` 即可。若要运行下面的示例，请下载[仓库](https://github.com/Amano-Tooko/paper-fetch-mcp)，进入仓库根目录。沿用 MCP 依赖，无须绘图库、PDF 扩展、账号或云服务。

## 打开第一份离线报告

在仓库根目录将[示例参数](examples/hotspots.json)传给 MCP 工具，或执行下方命令。若客户端从其他目录启动服务，请使用绝对路径。

```sh
python -c "import json; from paper_fetch_mcp.hotspots import paper_hotspots; print(paper_hotspots(**json.load(open('examples/hotspots.json'))))"
```

用浏览器打开返回的 `report`。HTML 自带样式、题录与交互脚本，图表可离线使用，只有主动点击论文链接才打开外部页面。下载底表时请保留同目录文件。分享前注意 HTML 本身也含命中题名、编号和检索信息。示例仅用虚构 ID，共 8 篇、8 条去重样本内引用。太阳能引用储能 3 次，储能引用太阳能 4 次。

**本地输入**默认使用 `source="local"`，填写 `jsonl_path`，省略 `query`。该模式不联网。输入为 UTF-8 JSONL，每行一个 OpenAlex 对象，需能放入内存。支持字段如下。

| 字段 | 口径 |
| --- | --- |
| id、doi | 至少一个可用。支持 W 数字短 ID、OpenAlex 网址、DOI 及 doi.org 网址。 |
| title | 缺失时用 display_name。 |
| publication_year 或 year | 可同时传 start_year、end_year，包含两端年份，此时排除缺年和区间外记录。 |
| referenced_works 或 refs | 本文引用的 OpenAlex ID 列表。空列表与字段缺失分开处理。 |
| roles | 含 ref 或 citer 时提示引用扩展。其他扩展或截断情况可能无法自动识别。 |

**显式公开查询**仅填写公开关键词，不传本地路径。下面的调用只向 [OpenAlex](https://help.openalex.org/api/authentication/) 发送关键词、年份、字段选择和页大小。同义词在本地处理。

```json
{"source":"openalex","query":"renewable energy","start_year":2021,"end_year":2024,"limit":50,"topics":{"太阳能":["solar","photovoltaics"],"储能":["battery","energy storage"]}}
```

**匿名分页与续取。** `limit` 表示整个检索任务去重前的题录总上限，默认 50，可设 1–10,000。`page_size` 默认 100，可设 1–100，实际不超过总上限。最后一页多出的题录不保留。检索一万条时建议使用 100。[OpenAlex 分页说明](https://help.openalex.org/api/paging/)规定页码乘每页条数不超过 10,000，建议每页最多 100 条。游标翻到第二页需要密钥，因此这里采用匿名页码分页。

- `page_budget` 限制单次调用页数，默认 5，可设 1–100。例如 `limit=10000, page_size=100, page_budget=5` 首次最多取 500 条。进程内请求启动间隔至少 1.05 秒。不发送邮箱或密钥，不自动重试、付费或追引。[匿名网络共享额度](https://help.openalex.org/api/authentication/)可能提前用尽。遇到 429 请稍后再续取。
- 若 `resumable=true`，保持关键词、起止年份、总上限和每页条数相同，将最新返回的 `checkpoint` 路径填入 `resume_from` 再调用。允许调整单次页预算和主题词。每次在 `out_dir` 下新建目录，保留旧快照。检查点和同目录文件须一起保留。每页保存成功才请求下一页。进程意外退出时，使用该次检索最后有效的 `openalex-*/checkpoint.json`。各页为 JSONL，正常返回时还会生成合并的 `snapshot`，可作为本地模式的 `jsonl_path` 离线复算。
- 续取前核对检索格式版本、参数、时效（从首次创建起 24 小时）、各页摘要和已完成的合并文件。校验用于识别意外改动，不能证明文件作者身份。只使用可信检查点。总量变化或整页重复时建议重新检索。总量不变时排序也可能漂移。核对 `scope.available`、`scope.input_rows`、`scope.sample_size` 和累计已接收页数 `scope.pages_fetched`。
- `ok` 只表示有可用报告。另看 `stop_reason` 和 `truncated`。`exhausted` 表示不同 ID 达到接口报告的总数，`unknown_total` 表示覆盖未知。`limit`、`page_budget`、`rate_limit`、`network_error`、`http_error`、`interrupted`、`invalid_response`、`repeated_page`、`overlap` 和 `inconsistent_total` 均表示未完整取回。已接收页可继续分析，空结果不生成报告。公开检索与本地题名匹配范围不同，排序和截断可能影响各年占比。

执行 `python -B tests/net_stdio_smoke.py` 可通过真实 MCP 传输、模拟来源完成两次分页调用及离线重算。显式添加 `--live` 才会实际匿名查询公开关键词，最多两页，每页两条。

## 阅读和分享报告

可选的 `report_title`（最多 160 字符）和 `report_language`（`auto`、`zh` 或 `en`）只在本地使用。默认根据报告标题或检索词以及主题标签中的汉字自动切换界面语言。原始题名保持原文。

- 点击热图数字即可翻看对应论文。超过三篇时，可在当前集合内按标题、年份、DOI 或 OpenAlex ID 过滤。导出编号会保存筛选后所有页的 DOI 或 OpenAlex ID。
- 年度柱图可以切换主题、占比和篇数。默认显示样本末尾最多 12 年，横向滚动查看更早年份。斜纹标记已知不完整的年份。
- 点击有向引用格子可查看正反两个方向的引用计数。右侧条形宽度按这两个计数的较大值缩放。
- 禁用脚本的阅读器仍可查看共现矩阵、引用矩阵和逐年表格。交互筛选和打印按钮需在浏览器开启脚本时使用。底表包括 `papers.csv`、`annual.csv`、`cooccurrence.csv`、`citations.csv` 及 `data.json`。

## 三张图怎样读

- **题名共现热图**支持 2–20 个主题，每个主题 1–30 个字面词组。归一化大小写和空白，ASCII 英文按词边界匹配，中文可连续匹配。复数和异体拼写需自行列出。同一篇同一主题只计一次，不同主题允许重叠。对角线为主题命中篇数。每页三篇，较新的排在前面。题名命中仍需核对正文。
- **年度占比图**分母是该年样本全部论文，包括无题名记录。零分母留空。年度样本不足 30、命中不足 5 均有提示。当前及未来年份自动标为不完整，历史残缺年份用 `incomplete_years` 指定。不筛年份时，缺年记录进入矩阵，不进年度统计。不能据此推断全领域趋势或研究空白。
- **有向引用矩阵**从行读向列，即行主题论文引用列主题论文。论文对有向去重，排除自身及样本外目标。对角线为组内，其余为跨组。多标签论文使同一边进入多个格子，不可直接相加。没有可用引用列表或目标 ID 时显示不可计算，底表为 null。覆盖不全时可能低估，已有列表也可能不完整。

先按规范化 DOI 或 OpenAlex ID 传递合并，再按年份过滤。保留首个可用题名、年份和标识，引用列表取并集。缺少可用标识的记录跳过并计数。本地输入用 SHA-256 标识，不写入原路径。

每次在 `out_dir`（默认 `papers`）下新建目录。`data.json` 含口径、词组、命中题录和三张底表。四份 CSV 使用带 BOM 的 UTF-8，疑似公式的文本加单引号。HTML 对文本转义。没有遥测或上传行为，含敏感题录的报告请妥善保管。

## 复验

执行 `python -B -m unittest discover -s tests -v` 和 `python -B tests/stdio_smoke.py`。后者真实启动 stdio 服务，核对七个入口与合成报告。单测模拟公开查询。已安装 0.3.0 或更高版本且持有指定公开快照时，可运行 `python -B tests/snapshot_check.py JSONL文件路径` 复核该样本。仓库里的示例报告只包含 8 条合成题录。实测快照和对应报告不随仓库分发。

# 样本内研究热点分析

[English](HOTSPOTS.md) · [合成题录](examples/topics.jsonl) · [工具参数](examples/hotspots.json)

`paper_hotspots` 是本地 0.3.0 候选功能，包版本仍为 0.2.0。请在独立环境内从本工作树执行 `python -m pip install .`。沿用 MCP 依赖，无须绘图库、PDF 扩展、账号或云服务。

## 打开第一份离线报告

在仓库根目录将[示例参数](examples/hotspots.json)传给 MCP 工具，或执行下方命令。若客户端从其他目录启动服务，请使用绝对路径。

```sh
python -c "import json; from paper_fetch_mcp.hotspots import paper_hotspots; print(paper_hotspots(**json.load(open('examples/hotspots.json'))))"
```

用浏览器打开返回的 `report`。HTML 内嵌样式，无外部资源或脚本。下载底表时请保留同目录文件。示例仅用虚构 ID，共 8 篇、8 条去重样本内引用。太阳能引用储能 3 次，储能引用太阳能 4 次。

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

只匿名读取服务端默认顺序的第一页，去重前限 1–100 条。不发送邮箱和密钥，不转入付费模式，不自动重试或追引。遇到 429 请稍后重试或改用离线文件。查看 `scope.available`、`scope.truncated`（null 表示未知）、来源、日期和检索条件。公开检索范围与本地题名匹配不同，截断可能影响各年份占比。

## 三张图怎样读

- **题名共现热图**支持 2–20 个主题，每个主题 1–30 个字面词组。归一化大小写和空白，ASCII 英文按词边界匹配，中文可连续匹配。复数和异体拼写需自行列出。同一篇同一主题只计一次，不同主题允许重叠。对角线为主题命中篇数。各主题可展开查看最近三篇题名、年份和 DOI 或 ID。题名命中仍需核对正文。
- **年度占比图**分母是该年样本全部论文，包括无题名记录。零分母留空。年度样本不足 30、命中不足 5 均有提示。当前及未来年份自动标为不完整，历史残缺年份用 `incomplete_years` 指定。不筛年份时，缺年记录进入矩阵，不进年度统计。不能据此推断全领域趋势或研究空白。
- **有向引用矩阵**从行读向列，即行主题论文引用列主题论文。论文对有向去重，排除自身及样本外目标。对角线为组内，其余为跨组。多标签论文使同一边进入多个格子，不可直接相加。没有可用引用列表或目标 ID 时显示不可计算，底表为 null。覆盖不全时可能低估，已有列表也可能不完整。

先按规范化 DOI 或 OpenAlex ID 传递合并，再按年份过滤。保留首个可用题名、年份和标识，引用列表取并集。缺少可用标识的记录跳过并计数。本地输入用 SHA-256 标识，不写入原路径。

每次在 `out_dir`（默认 `papers`）下新建目录。`data.json` 含口径、词组、命中题录和三张底表。四份 CSV 使用带 BOM 的 UTF-8，疑似公式的文本加单引号。HTML 对文本转义。没有遥测或上传行为，含敏感题录的报告请妥善保管。

## 复验

执行 `python -B -m unittest discover -s tests -v` 和 `python -B tests/stdio_smoke.py`。后者真实启动 stdio 服务，核对七个入口与合成报告。单测模拟公开查询。已安装本分支且持有指定公开快照时，可运行 `python -B tests/snapshot_check.py JSONL文件路径` 复核该样本。仓库不分发原始快照和本机生成的报告。

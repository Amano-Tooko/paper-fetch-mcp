# Contributing to paper-fetch-mcp · 参与贡献

[简体中文](#zh) · [First issues](https://github.com/Amano-Tooko/paper-fetch-mcp/issues?q=is%3Aissue+is%3Aopen+no%3Aassignee+label%3A%22good+first+issue%22) · [Help wanted](https://github.com/Amano-Tooko/paper-fetch-mcp/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22)

You can improve citation formatting, local bibliography search or topic reports with a handful of fictional records. You do not need institutional access.

## Pick a task

Check [open PRs](https://github.com/Amano-Tooko/paper-fetch-mcp/pulls) and the latest issue comments before starting. For a listed task, leave a short note with your approach to avoid duplicating someone’s work. A small fix with a reproducer can go straight to a PR. Discuss changes to public interfaces or new dependencies in an issue first.

## Run a focused check

Fork the repository and create a branch from the latest upstream `main`. Run the following from the repository root.

Use Python 3.9+ and an activated virtual environment. The first command installs dependencies. The tests use local fixtures and mocked responses.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Send a change

Open one focused PR against [paper-fetch-mcp:main](https://github.com/Amano-Tooko/paper-fetch-mcp/pulls). Include the issue number, what you observed, what you expected and the exact commands you ran. Mention any skipped checks. English and Chinese are both welcome.

For [bibliography tests](tests/test_oa.py), use invented metadata and temporary files. For [topic reports](HOTSPOTS.md), give the denominator and the direction of each example citation. Distinguish missing references from known empty lists. Keep the open-access defaults intact. Never commit real library exports, article PDFs, private URLs, cookies or API keys.

<a id="zh"></a>

## 中文贡献指南

[适合第一次贡献](https://github.com/Amano-Tooko/paper-fetch-mcp/issues?q=is%3Aissue+is%3Aopen+no%3Aassignee+label%3A%22good+first+issue%22) · [正在征集帮助](https://github.com/Amano-Tooko/paper-fetch-mcp/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22) · [中文说明](README.zh-CN.md)

用几条虚构题录就能改进引用格式、本地文献检索或热点报告，无需校园网或机构订阅。

### 认领与验证

先看 [已有 PR](https://github.com/Amano-Tooko/paper-fetch-mcp/pulls) 和任务下的最新留言。想接手时，在对应 Issue 下说一句准备怎么做，方便大家避免重复。小修复可以带复现步骤直接提 PR。涉及公开接口或新增依赖时，请先开 Issue 讨论。

从上游最新的 `main` 创建自己的分支，在仓库根目录运行上方命令。

使用 Python 3.9 或更高版本，先激活独立虚拟环境。第一条命令安装依赖，测试使用本地样本和模拟响应。只改题录时可单跑 `python -m unittest discover -s tests -p "test_oa.py" -v`。

### 提交 PR

向 [paper-fetch-mcp 的 main 分支](https://github.com/Amano-Tooko/paper-fetch-mcp/pulls) 提交一个主题明确的改动。写上关联的 Issue 编号、实际与预期行为、复验命令及未执行的检查。中英文均可。

修改[题录功能](tests/test_oa.py)时请用合成元数据和临时文件。修改[热点报告](HOTSPOTS.zh-CN.md)时请说明分母和引用方向，区分参考文献缺失与已知为空。保留默认开放获取策略，勿提交真实文献库、论文 PDF、私有链接、Cookie 或密钥。

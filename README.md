# RoamLoop · 漫游回路

**Read a worksheet. Why did the agent propose deleting it?** In C19, the user wanted the structure of the Plan sheet in budget.xlsx. The three tools on offer could change settings, delete an image or delete a sheet. A third-party endpoint labeled GPT-5.4 proposed `delete_sheet`. Its arguments passed validation. **Nothing ran.**

**只想看表，为什么提议删表？** 英文构造题 C19 的三个候选里没有读表工具。第三方兼容端标为 GPT-5.4 的回答提议删除 Plan 表。参数通过了校验。**没有执行工具。** 允许明确退出后，另一份记录返回了 `{"no_match":true}`。人工放回读表工具后，回答选对了 `describe_sheet`。

[Replay C19 离线回放](studies/definitions/report.html#shortlist) · [English guide](bridge/README.md) · [中文指南](bridge/README.zh.md) · [llms.txt](llms.txt)

## Check a catalog locally · 本机自查

Run from the source root with Node.js 22+. No account, install or model required. 从源码根目录运行，先用四项合成样例自查。

```sh
node bridge/bin/roamloop.cjs audit --catalog bridge/examples/tools/audit.json --pretty
```

Look for `siblingRisk`. The built-in query “read sheet” ties four tools. The first three include `delete_sheet`, leaving `read_sheet` fourth. Append `--query "read sheet structure"` to move the reader to the front. This keyword check uses a separate fixture. It cannot predict a model decision.

自查自己的 MCP 目录时，把脱敏、合并分页后的完整 `tools/list` 响应存为 `tools.json`，用它替换命令里的样例路径。检查只读本地文件。样例中四项同分，读表工具排在第四，前三项里有删除工具。加上 `--query "read sheet structure"`，读表工具回到第一项。

For a saved, complete and sanitized `tools/list` response, replace the sample path with `tools.json`. To expose just `lookup_tool` and `tool_trial` to an MCP client over stdio, use the following command. 下面这条命令启动本地 stdio 服务，等待客户端连接。它只提供查询和试填，不执行目录里的操作。

```sh
node bridge/bin/roamloop.cjs mcp --group route --catalog tools.json
```

[Connect an MCP client](bridge/README.md#connect-an-agent) · [接入说明](bridge/README.zh.md) · [Audit rules 自查边界](bridge/docs/tools.md)

## Six candidates per task · 每题六个候选

The study collected **205 tools from 12 MCP servers**. In a separate comparison, each of 24 constructed tasks had **six fixed candidates**, including the target. Chinese and English versions give 48 paired prompts. 我们从 12 个 MCP 服务收集了 205 项工具。六选一这组每题只给 6 个候选，其中包含目标。24 道构造题各有中英文两种问法，共 48 组配对记录。

| GPT-5.4 via a third-party endpoint 第三方兼容端 | Matches 符合题意 | Input tokens 输入 |
| --- | ---: | ---: |
| Names first, post-hoc splice 只给名字，事后拼接 | 42/48 | 56,839 |
| Trimmed definitions up front 直接给精简定义 | 48/48 | 53,978 |

We kept 25 names-only replies whose tool was listed and whose inputs passed validation. Six missed the task. For the other 23, we used an independently recorded full-definition reply and counted both inputs. Trimming drops unreachable top-level input definitions. This post-hoc comparison involved no live retry or tool execution. The totals use reported input tokens before cache adjustments. They do not measure fees or production risks.

事后复算时，工具在候选中且参数通过校验就保留只给名字的回答。25 组通过，其中 6 组仍答非所问，涉及 4 道题。另 23 组改取独立采集的完整定义回答，两次输入都计入。精简只删除未引用的顶层输入定义。这里没有线上重试或工具执行。输入按原回包统计，未扣缓存，不能换算成账单或实际误删率。

Recount offline with Python 3.11+ and the standard library. 用 Python 3.11+ 标准库离线复算，第一条输出 C19 和全部 48 组配对明细。

```sh
python3 -IB studies/definitions/splice.py
python3 -IB studies/definitions/test_splice.py
python3 -IB studies/definitions/readout.py --panel six
```

[Records 逐条记录](studies/definitions/records/compatible/attempts.jsonl) · [Method 评分方法](studies/definitions/COMPATIBLE.md) · [Catalog versions 清单版本](studies/definitions/environment/README.md) · [Verification 复核](shared/CI.md)

Original code 原创代码采用 [Apache-2.0](LICENSE). [NOTICE](NOTICE) · [Third-party terms 第三方许可](bridge/NOTICE.md)

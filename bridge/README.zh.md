# RoamLoop 漫游回路 · 本机工具箱

[English](README.md) · [目录用法](docs/tools.md) · [输入规则](docs/contract.md)

搜“读表”时，前三项里会不会有 `delete_sheet`，却没有 `read_sheet`？用自己保存的 MCP `tools/list` 在本机查。命令只读清单，不联网、不调用清单里的工具，不需要账号、模型密钥或 npm 运行时依赖。

## 一行命令体检自己的清单

用 Node.js 22 或更高版本，在 `bridge/` 或解包后含 `bin` 的目录执行。把完整响应存成 `tools.json`，支持 `tools` 和 `result.tools` 两种结构。先合并分页，去掉凭据和客户信息。

```sh
node bin/roamloop.cjs audit --catalog tools.json --pretty
```

还没有清单时，直接用[合成样例](examples/tools/audit.json)。

```sh
node bin/roamloop.cjs audit --catalog examples/tools/audit.json --pretty
```

| 报告字段 | 这份样例能复核什么 |
|---|---|
| `firstUnused`、`bytesSaved` | 顶层 `$defs/Legacy` 没有被引用，去掉后少 27 个 UTF-8 字节。被引用的 `Sheet` 保留。 |
| `firstWitness` | `{"limit":0}` 原本不通过。只在测试副本中去掉 `/properties/limit/minimum` 就能通过，应保留这条规则。 |
| `siblingRisk` | 搜 `read sheet` 时四项并列。按清单顺序取前三项会保留 `delete_sheet`，截掉第四项 `read_sheet`。 |

在样例命令末尾加 `--query "read sheet structure"`，读工具就回到第一项。这只重放本机关键词排序，无法推断模型选择或真实服务行为。[查看范围和复核步骤](docs/tools.md)。

原创代码采用 [Apache-2.0](LICENSE)。

## 复跑一次描述改动

```sh
node bin/roamloop.cjs call catalog_patch --catalog examples/tools/parcels.json --input examples/tools/change.json --pretty
```

两个查包裹的工具写着同一句介绍。查“最晚什么时候送到”没有匹配项。只改一个工具的说明，四条检查从通过三条变成全部通过。看 `improved`，也看 `regressed`。这里试的是本地关键词排序和输入参数。

## 给 Agent 用

只有源码时，先在 `bridge/` 下运行 `npm pack --ignore-scripts --offline` 生成 `.tgz` 包。把 `tools/list` 的结果存成 `tools.json`，有分页时先合并。在这两个文件所在目录运行下面的命令。

```sh
npm install --global --prefix "$HOME/.local" --offline --ignore-scripts --no-audit --no-fund ./roamloop-local-0.2.0.tgz
export PATH="$HOME/.local/bin:$PATH"
roamloop audit --catalog tools.json > findings.json
roamloop index --catalog tools.json > names.json
roamloop mcp --group route --catalog tools.json
```

最后一行启动 stdio 服务，等待客户端发送消息。可在支持 `mcpServers` 配置的客户端使用 [英文页的示例](README.md#connect-an-agent)，把 `CATALOG_PATH` 换成清单绝对路径。只给助手两种操作。

- `lookup_tool` 用空对象看名字，用 `{"task":"budget sheet"}` 搜候选，用 `{"tool":"describe_sheet"}` 取一项完整输入规则。
- `tool_trial` 核对参数，返回拟调用的 MCP 请求，具体执行由宿主决定。本机关键词检索与报告的 FastMCP 对照是两种实现。

不加组名，`roamloop mcp` 可用 14 项。按场景挑一组就行。直接使用源码时可看 [stdio 接入和注册元数据](docs/registry.md)。

| 组 | 用来做什么 | 直接运行 |
|---|---|---|
| [tools](docs/tools.md) | 查候选、检查输入、复跑改动 | `roamloop call catalog_patch --demo` |
| [work](docs/work.md) | 交接、检查旧要求、核对改过的工作簿 | `roamloop call verify_xlsx_edit --demo` |
| [body](docs/body.md) | 模拟重新安装指针和校准 | `roamloop call body_calibrate --demo` |
| [people](docs/people.md) | 模拟反馈迟到、撤回、继续执行 | `node examples/people/run.cjs` |

工作簿检查另需 Python 3.11+。示例故意把一个公式改坏了，预期检查失败。处理自己的文件时，`--root` 只指向专用输入目录。使用第三方助手时，宿主能看到传给它的内容。导出文件可能包含参数样例。

在解压目录运行 `node --test test/*.test.cjs` 回归。卸载用 `npm uninstall --global --prefix "$HOME/.local" --offline --ignore-scripts roamloop-local`。查看[版本与第三方许可](NOTICE.md)。

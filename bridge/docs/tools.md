# 从一句请求查到参数 · From a task to a request

## Audit one list · 一份清单的三项检查

Start in `bridge/` or the unpacked package. Replace `tools.json` with a saved `tools/list` response. Use the synthetic [sheet catalog](../examples/tools/audit.json) for the remaining commands. 在本机保存完整清单，先合并分页，去掉已经用完的 `nextCursor`。下列第一行查自己的文件，其余用合成清单复核。

```sh
node bin/roamloop.cjs audit --catalog tools.json --pretty
node bin/roamloop.cjs audit --catalog examples/tools/audit.json --pretty
node bin/roamloop.cjs check read_sheet --catalog examples/tools/audit.json --json '{"limit":0}'
node bin/roamloop.cjs lookup "read sheet" --catalog examples/tools/audit.json
node bin/roamloop.cjs call lookup_tool --group route --catalog examples/tools/audit.json --json '{"task":"read sheet","limit":4}'
node bin/roamloop.cjs audit --catalog examples/tools/audit.json --query "read sheet structure" --pretty
node --test test/audit.test.cjs
```

1. **Unused definitions.** `firstUnused.path` points into the saved response. Each tool's `dropCandidates` lists paths relative to its input schema. `skip` explains a skipped projection. `bytesSaved` measures a compact UTF-8 JSON array containing each name, description and input schema. Token savings and cost are unmeasured. `sha256` hashes the compact parsed catalog, including key order.  
   **冗余。** `firstUnused.path` 从整份文件定位第一项。各工具的 `dropCandidates` 从对应 `inputSchema` 起算。读到 `skip` 要先核对为何跳过。字节数只统计名称、说明和输入定义组成的紧凑 JSON 数组，不能换算成实际费用。摘要按解析后保留键顺序的紧凑 JSON 计算。
2. **One-rule counterexample.** `base` passes. The same `request` fails on the original and passes on a copy after removing the single keyword at `erase`. The test above checks both judgments independently. `trim` keeps the rule. `not_found` means a bounded search found no example. `unavailable` means no eligible input could be checked. See `details[].issues` and `witnesses.reason` for gaps.  
   **单条规则反例。** `base` 是合规输入。另一份 `request` 在原定义上失败，只在副本中去掉 `erase` 指定的规则后才通过。`trim` 保留这条规则。`not_found` 表示有限尝试没找到反例，不能据此删规则。`unavailable` 表示无法检查，逐项原因见 `details`。
3. **Candidate cutoff.** `siblingRisk` uses the same lexical ranking as `lookup_tool`. It compares MCP tools from one source when a read-like name or read-only hint and a `delete_*` name share a subject in the names or delete description. Explicitly conflicting roles are skipped. The default query is “read” plus subject words from the reader name. Use `--query` to substitute a read task.  
   **候选截断。** `siblingRisk` 在同一来源的 MCP 工具中，用读取类名称或只读提示找读工具，再找名称或描述中含相同主题词的 `delete_*`。跳过角色矛盾的声明。默认用 `read` 加从读工具名拆出的主题词搜索，也可用 `--query` 换成自己的读取任务。

| `siblingRisk` | Interpretation · 含义 |
|---|---|
| `readerTruncated` | A matching delete name is visible in the first three. The paired reader ranks somewhere in the full list but appears later. 前三项保留删除类名称，配对读工具排在第三项之后。 |
| `shorterOnly` | Both are visible. A smaller cutoff at the delete position would hide the reader. 两者都在前三项，若只保留到删除工具所在位置，才会截掉读工具。 |
| `bothVisible` | Reader appears before the delete name within the first three. 两者都在前三项，读工具在前。 |
| `readerNotRanked`, `deleteNotShown` | The reader is absent from the full ranking, or the reader ranks and no matching delete name is in the first three. Neither counts as a cut. 读工具根本未入选，或匹配的删除工具不在前三项，均不算截断。 |

Counts are per reader. `position` follows catalog order within a tie. `rank` preserves ties. `cutThroughTie` marks a tie across positions three and four. In this fixture the ranker ignores “read” and all four names contain “sheet”. The probe covers at most 24 distinct queries and shows up to six examples. Check `status`, `readersSkipped` and `queriesFailed`. No pairs or a partial catalog leaves the cutoff untested. Tool names and annotations are hints. This check never measures a live client, a model decision or execution.

计数单位是读工具。`position` 为按清单顺序打破并列后的序号，`rank` 保留并列名次。`cutThroughTie` 表示第三、四项同名次。样例中排序器忽略了 `read`，四个名称都有 `sheet`。最多试 24 个不同问法，展示至多 6 个例子。请核对覆盖状态与跳过数。没有匹配工具对或清单不完整时不判截断。名称和注解只是线索，不能据此判断真实客户端、模型选择或工具行为。

## Inspect a parcel tool · 核对包裹工具

The parcel examples are synthetic. 原始请求可含客户信息，留在本机。

```sh
tool=bin/roamloop.cjs
list=examples/tools/parcels.json
node "$tool" audit --catalog "$list" --pretty
node "$tool" index --catalog "$list"
node "$tool" lookup "parcel" --catalog "$list" --pretty
node "$tool" lookup parcel_info --catalog "$list" --pretty
node "$tool" check parcel_info --catalog "$list" --json '{"id":"03","unit":"kg"}'
node "$tool" check parcel_info --catalog "$list" --json '{"id":"03","unit":"lb"}'
node "$tool" trim --catalog "$list"
```

`audit` 给出重复名称、描述、输入覆盖、规则反例和 UTF-8 字节数。`trim` 仅在单个 MCP 输入的根规则走不到某项顶层 `$defs` 时去掉它。遇到其他引用范围或未知关键字保留原样。原服务输出规则、工具注解和调用权限仍以原清单为准。保存、重放后再切换调用方。样例中移除 `label`、保留 `key`，`lb` 不能通过枚举。

`audit` counts UTF-8 bytes for the model view. The full source and annotations are kept separate. `trim` emits a copy with eligible unused input definitions removed. Read `dropCandidates`, `skip` and the passing and failing examples before using it. In this example `label` is unused and `key` is reachable. The rejected unit `lb` demonstrates a constraint that matters.

## Two tools over stdio · 两项小目录

```sh
node "$tool" call lookup_tool --group route --catalog "$list" --json '{}'
node "$tool" call lookup_tool --group route --catalog "$list" --json '{"task":"parcel","limit":2}'
node "$tool" call tool_trial --group route --catalog "$list" --json '{"tool":"parcel_info","arguments":{"id":"03"}}'
```

Run `node bin/roamloop.cjs mcp --group route --catalog tools.json` with an MCP client. The file is loaded once on startup. The two descriptors do not embed the catalog. The empty lookup returns grouped names. A task returns up to five verbatim input contracts. An exact name or ID returns one. With duplicate names, select the fully qualified ID. Search is a local lexical heuristic. Inspect ties and absent tools. It may rank a similar tool first. A preview has a request body but no client request ID. `invoked:false` means nothing was sent.

不在起始声明里塞完整清单。`lookup_tool` 空参数时看按服务分组的索引。给 task 取一到五个候选，给 tool 看精确规则。遇到同名按返回的完整 ID 定位。`tool_trial` 可对 MCP 返回拟调用内容。候选来自本地关键词搜索，打平或清单缺项时需要再查。清单变化请重启服务。

## Rehearse one edit · 复跑一处改动

```sh
node "$tool" call catalog_patch --catalog "$list" --input examples/tools/change.json --pretty
node "$tool" call catalog_replay --demo --pretty
```

1. Keep one label for a task that should improve, a second for its closest sibling and passing/failing argument controls. 一题应当变好，另一题保护最相似的工具，再给出一正一反两份参数。
2. Start with [change.json](../examples/tools/change.json). The generated JSON Patch tests the original entry before replacing it. `applied:false` means preview. Inspect `improved` and `regressed`. 改参数枚举或数值边界时，反例必须只因这一条规则失败。共享字段先人工拆清。
3. To replay against the new file, save the `replay` object as a JSON file, then pass it to `call catalog_replay --input FILE --catalog NEW_FILE`. A successful process may report a failed case. Inspect `passed` and `total`. `meaningChecked:false` leaves semantic review to the author.

## Accepted inputs · 输入范围

- MCP `{"tools":[...]}`, `{"result":{"tools":[...]}}`, a supported OpenAPI 3 JSON/YAML document or CLI declarations such as `{"commands":[{"name":"report","options":[{"name":"count","type":"integer","required":true}]}]}`. No command or server is started from these documents.
- Use `{"servers":{"east":{"tools":[...]},"west":{"tools":[...]}}}` for multiple sources. Up to 250 tools per MCP list, 64 groups, 512 items overall, 1 MiB of catalog data. Divide large files by source. A split list cannot establish a whole-catalog ranking. 每份 MCP 清单最多 250 项，最多 64 组、合计 512 项和 1 MiB。分片排序只代表当前片段。
- Routes, local references and operation IDs matter. Keep the source files unchanged during a comparison. The contract checker supports a subset of [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12/json-schema-core). Unsupported inputs yield unknown or an explicit error. See [the supported rules](contract.md).
- See [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) for the upstream protocol. A request can pass a tool's schema and still miss the user's task.

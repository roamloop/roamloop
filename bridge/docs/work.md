# 工作交接和验收 · Handoff and verification

四份差旅表的合计都是 1,260，只有一份通过检查。冻结公式的副本把 520 元的新报销也算成了 480 元。本页先演示怎样只交接有效要求，再核对偏好和工作簿。

Four travel workbooks total 1,260. Only one passes. A frozen formula pays 480 on a new expense of 520, although the permitted amount is 500. The examples cover carrying forward a request, checking preferences and testing an actual workbook edit.

## 运行 · Run

在包含 `bin` 的目录执行，需要 Node.js 22+。Excel 核对还需能运行 `python3`，建议 3.10+。仅用标准库。安装后可将 `node bin/roamloop.cjs` 换成 `roamloop`。

Run from the directory containing `bin` with Node.js 22+. XLSX verification also needs `python3` on PATH, preferably 3.10+. Only standard libraries are used. After installation, substitute `roamloop` for `node bin/roamloop.cjs`.

```sh
node bin/roamloop.cjs call handoff_pack --input examples/work/handoff.zh.json
node bin/roamloop.cjs call handoff_pack --input examples/work/handoff.en.json
node bin/roamloop.cjs call memory_check --input examples/work/memory.zh.json
node bin/roamloop.cjs call memory_check --input examples/work/memory.en.json
node bin/roamloop.cjs call verify_xlsx_edit --demo --pretty
node bin/roamloop.cjs call verify_xlsx_edit --json '{"demo":"correct","lang":"en"}'
node bin/roamloop.cjs call verify_xlsx_edit --root examples/work --input examples/work/xlsx.json
node bin/roamloop.cjs call verify_xlsx_edit --root examples/work --input examples/work/xlsx.en.json
node --test test/work.test.cjs
```

用 `node bin/roamloop.cjs mcp --group work --root examples/work` 启动这三个工具。工作簿授权目录由启动服务的人通过 `--root` 指定，样表演示可省略该选项。`lang` 默认为 `zh`，可用 `en` 切换报告标题和摘要。输入原文保留原语言。

Run `node bin/roamloop.cjs mcp --group work` for these three tools. The operator may add `--root examples/work` at startup to allow workbook reads in that directory. Bundled demos work without it. Use the same JSON arguments as the CLI. Set `lang` to `en` for English headings or summaries. The default is `zh`. Original wording keeps its language. The following request works after the MCP initialization handshake.

```json
{"jsonrpc":"2.0","id":8,"method":"tools/call","params":{"name":"verify_xlsx_edit","arguments":{"demo":"frozen","amounts":[0,480,520],"lang":"en"}}}
```

## handoff_pack

[中文示例](../examples/work/handoff.zh.json) 会保留 22 磅标题字号和正文限制。对话放在 `transcript` 字符串中，支持带角色标签的纯文本、Markdown 或单段 JSON 对话。按消息顺序编号 `n1`、`n2`。分支不明确时用 `head` 指定结束节点。每次只检查该节点和祖先，较晚的撤回对较早的分支不可见。

[English example](../examples/work/handoff.en.json) keeps the 22 pt title and footer constraint. Supply role-labelled text, Markdown or a single JSON transcript encoded as a string in `transcript`. Use `User:` and `Assistant:` on separate lines. Choose an ambiguous branch with `head`, using the imported position such as `n4`. Only ancestors of that endpoint are evaluated. Rewinding can exclude subsequent withdrawals.

- 在每条仅限本地的消息开头写 `【私密】` 或 `[private]`，复述时也要标记。JSON 消息或节点也可设 `private: true`。用 `【画册】` 或 `[Poster]` 区分不同任务。中文可写「撤回上一条」。
- Prefix each local-only turn and every repeat with `[private]`. JSON messages and nodes also accept `private: true`. Use a scope such as `[Poster]` for concurrent tasks. Put “Withdraw the previous request.” or “Do not share the previous message.” in its own user turn.
- `main` 最多 600 个 Unicode 码点。先查 `next_check` 和 `extra`，完整交接稿见 `markdown`。`decisions` 中的 `by` 指向后续替代项。只有可执行项和限制可保留原文，其他项保留状态与编号。
- Read `next_check` and `extra` before acting. The main brief is capped at 600 Unicode code points. The complete `markdown` includes overflow. In `decisions`, `by` links a superseded clause to its replacement. Only active requests and constraints can retain wording.
- 对话限 65,536 个字符、4,000 条消息、1,200 个分句。中文规则覆盖更广，复杂语义、代词和隐私识别仍需人工检查。
- Limits are 65,536 characters, 4,000 turns and 1,200 clauses. The parser covers more Chinese than English. Review complex phrasing, references and sensitive content locally.

## memory_check

[中文示例](../examples/work/memory.zh.json) 仅封面使用中英双语，同一时间的两个格式要求发生冲突。[英文示例](../examples/work/memory.en.json) 到期后恢复 PDF。传 `events` 和 `query`。也可把 `handoff_pack` 返回对象序列化成字符串，放入 `handoff`，或传它的中文 `markdown`。导入时填写原任务 `query.task`。只导入操作和限制，作为待复核草稿。

The [Chinese example](../examples/work/memory.zh.json) applies bilingual text only to the cover and flags a format conflict. The [English example](../examples/work/memory.en.json) falls back to PDF at expiry. Supply `events` with `query`. To review a handoff, pass the serialized `handoff_pack` JSON result or its Chinese Markdown in `handoff`, plus the originating `query.task`. Imported actions and constraints remain drafts. The example below imports one draft.

```json
{
  "query":{"project":"Guide","task":"cover","at":"2026-01-05T08:00Z"},
  "handoff":"# 交接稿\n\n    下一步　这次，只改标题字号到 22 磅 #05\n",
  "lang":"en"
}
```

| 字段 · Field | 规则 | Behavior |
|---|---|---|
| `query` | 必填具体 `project` 和查询时刻 `at`。可指定记录截止时刻 `known`，默认同 `at`。 | Use a named project and zoned timestamp. Optional `known` sets the recording cutoff separately. |
| `events` | 每条必填唯一 `id`、`key`、`value`、`issued`。含导入最多 250 条。 | One id per event. Use a consistent preference key. The cap includes imports. |
| `project`, `once` | 同任务专用项优先，其次项目，最后全局 `*`。未给任务时排除专用项。 | The task id in `once` must match `query.task`. Within a tier the latest issue wins. Equal-time disagreement is a conflict. |
| `from`, `until`, `recorded` | 从生效时刻起适用，到截止时刻即失效。默认生效、记录时间等于签发时间。 | Start inclusive, end exclusive. Both start and recording default to issue time. Use ISO timestamps with a zone. |
| `supersedes`, `revoked` | 同名同范围的永久替代会停用旧项。临时覆盖到期后应恢复旧值时，省略替代关系。 | A confirmed effective replacement retires its predecessor permanently. Use `revoked` for a dated withdrawal. |
| `source`, `confirmed`, `approved` | 仅 `explicit` 默认确认。建议、推断和导入需人工确认。 | To approve a reviewed event, supply `confirmed: true` and its approval timestamp in `approved`. |
| `private` | 设为 `true` 时隐藏该值。先决出有效项再隐藏，旧值不会顶替它。 | Private or sensitive winning values become `withheld`. Their lower-priority alternatives remain hidden. |

`states` 和 `conflicts` 按输入顺序从 1 编号，新草稿排在最后。`active` 和 `markdown` 只含可用值。每次调用独立，换任务时使用新任务编号，保留原始 `once`。历史查询可能看不到后续撤回。

Read `states` and `conflicts` by 1-based input index. Imported drafts come last. Only eligible values enter `active` and `markdown`. Calls have no persistent ledger. On a new task supply a fresh task id and keep the original `once` unchanged. A historical query may precede a withdrawal.

## verify_xlsx_edit

传 `demo`，或按[文件示例](../examples/work/xlsx.json)提供两个相对文件名和一条数值修改规则。`originalFile` 指原表，`editedFile` 指修改副本。规则由 `address`、`before`、`after` 组成。工作表名无需引号。可用 `amounts` 指定 1 至 8 个非负试算值。工具只读文件，每次试算独立。

Use `demo` or supply `originalFile`, `editedFile` and a rule containing `address`, `before` and `after`. The [file example](../examples/work/xlsx.json) uses relative paths under the explicit root. Use forward slashes and unquoted sheet names. Optional `amounts` takes one to eight nonnegative numbers. Each probe runs separately in memory. Files are never updated.

| 样表 · Demo | 目标值 · Observed | 合计 · Total | 520 元核准 · Paid | 结果 · Outcome |
|---|---:|---:|---:|---|
| [original](../examples/work/original.xlsx) | 450 | 1,230 | 450 | fail · 未修改 / unchanged |
| [correct](../examples/work/correct.xlsx) | 500 | 1,260 | 500 | pass |
| [wrong](../examples/work/wrong.xlsx) | 490 | 1,260 | 490 | fail · 数值错误 / wrong value |
| [frozen](../examples/work/frozen.xlsx) | 500 | 1,260 | 480 | fail · 公式冻结 / frozen formula |
| [misplaced](../examples/work/misplaced.xlsx) | 450 | 1,260 | 450 | fail · 误改 C7 / adjacent cell |

样表规则为 `城市标准!C6` 从 450 改到 500。`--demo` 故意选择冻结副本。看 `outcome`、`issues` 和 `probes`。仅目标正确仍可能失败。`issues`、`notes`、`updates` 和 `unknownCells` 各列前 80 项，超出时 `truncated` 为真。

The bundled rule changes `城市标准!C6` from 450 to 500. The CLI demo intentionally uses the frozen copy. Read `outcome`, `issues` and `probes` together. A correct target may still fail. Each list of issues, notes, update addresses and unknown cells is capped at 80. Check `truncated`.

[普通英文工作簿](../examples/work/xlsx.en.json) 将 `Rates!B2` 从 10 改为 12。工具核对联动格 `Rates!C2`，但差旅试算只适用于自带布局，所以 `probeStatus` 为 `unavailable`，总结果为 `unknown`。复杂公式、手动计算也可能需要在原软件中核对。

The [rates example](../examples/work/xlsx.en.json) changes `Rates!B2` from 10 to 12 and recalculates `Rates!C2`. Travel probes depend on the bundled layout, so `probeStatus` is `unavailable` and the outcome is `unknown`. Check `unknownReasons` for `unsupported_layout`. Complex formulas and manual calculation can also require review in the originating application.

只接受可信、未保护的普通 XLSX 副本。每份最多 8 MiB，展开 16 MiB，512 个部件，30,000 个单元格。宏、外链、嵌入对象不在支持范围内。按绝对坐标比较，不能自动对齐重排的行。模型大小和运行时间也有限制。

Use trusted, unprotected XLSX copies only. Each file is limited to 8 MiB, 16 MiB expanded, 512 entries and 30,000 cells. No macros, external links or embedded objects. Comparison uses absolute coordinates and cannot align reordered rows. Large XML models or long checks may reach resource limits.

**隐私 · Privacy**　先移除无关机密。工具本地处理，调用方仍能看到传入的内容和返回值。报告可能含有效任务、偏好、工作表名及金额，分享前请复核。Remove unrelated sensitive material before use. The client can see inputs and results. Review retained actions, preferences, sheet names and amounts before sharing.

# 首次导出反馈 · First-use review

离线模拟一次导出。A 版在工具栏提供入口，B 版把入口放在更多菜单。全程只用合成数据，工具不会发任务、联网或付款。模拟回执、按钮轨迹、教学示例各自统计，真实需求未知。

Run a synthetic export exercise offline. A puts Export on the toolbar and B puts it in More. The tools never contact anyone, access a network or pay for tasks. Callback counts, click traces and teaching examples stay separate. Real demand remains unknown.

## 先跑一次 · Quick start

在解压目录用 Node.js 22 或更高版本执行。安装后可把 `node bin/roamloop.cjs` 换成 `roamloop`。

Run from the unpacked directory with Node.js 22 or newer. After installation, use `roamloop` in place of `node bin/roamloop.cjs`.

```sh
node examples/people/run.cjs
node bin/roamloop.cjs call human_task --input examples/people/task.json
node bin/roamloop.cjs call first_use --input examples/people/trace.json
```

[完整脚本](../examples/people/run.cjs) 每步重启 CLI，标准输入接收 JSON。先收到 2 号名额的回执，再重送、接收 1 号、到截止时收到 3 号。有效 2 份，重复 1 次，迟到 1 份。恢复两次只产生一个凭据。A22 活动记录在导入、撤回、重放后依次为 2、1、1，真实请求者为 0。

The [walkthrough](../examples/people/run.cjs) starts a new CLI process for every call and sends JSON on stdin. Slot 2 arrives first, followed by a retry, slot 1 and a delivery at the deadline. Expect two accepted, one duplicate and one late. Two resume calls yield one receipt. A22 counts go from 2 to 1 to 1 after import, withdrawal and replay. Requesters stay at zero.

## 两个工具如何接力 · MCP and CLI

MCP 用 `tools/call`，工具名放 `name`，同一份 CLI 输入放 `arguments`。下例展示提交请求的参数。

Use MCP `tools/call` with the tool name and the same arguments as the CLI. For example, send these params to submit a task.

```json
{"name":"human_task","arguments":{"op":"submit","slots":3,"deadline":10}}
```

下面的 `call(name, args)` 返回工具的 JSON 对象。CLI 包装见完整脚本。每一步只传上一份结果的 `state`，两个工具各保留一份。MCP 成功后先读 `result.structuredContent`，旧版无该字段时才解析 `result.content[0].text`。

Below, `call(name, args)` returns the decoded tool result. The walkthrough implements it via CLI. Keep the latest `state` for each tool separately. For a successful MCP call, read `result.structuredContent`. Only parse `result.content[0].text` if a legacy response omits that field.

```js
let t = call('human_task', {op:'submit', slots:3, deadline:10})
const event = {job:t.job, id:'d2', slot:2, choice:'B', completed:false}
t = call('human_task', {op:'callback', state:t.state, to:2, event})
t = call('human_task', {op:'status', state:t.state, to:10})
t = call('human_task', {op:'resume', state:t.state})

let f = call('first_use', {prediction:{A:'none', B:'entry'}})
const {batch} = require('./examples/people/trace.json')
f = call('first_use', {state:f.state, task:t.state, batch})
const id = f.simulation[0].first_miss.session_id
f = call('first_use', {state:f.state, withdraw:[id]})
f = call('first_use', {state:f.state, batch})
```

### human_task

| 操作 | 用法 | Behavior |
|---|---|---|
| `submit` | 默认等回调。可指定 `slots` 1–12、`deadline` 4–120 分钟、`version` 1–999999。 | Starts at minute 0 by default. Use distinct versions for separate jobs. The default job is export-v1. |
| `callback` | 带上 `state` 和 `event`。重试沿用原代号 d1 至 d999999。 | Pass the returned job, delivery ID, slot, choice A/B and boolean completed. Read `callback.kind`. |
| `status` | 不传 `to` 时只读。指定 `to` 推进虚拟时钟。 | Read accepted sessions, exclusions, choices, missing slots and the outbox without consuming results. |
| `resume` | 完成或到期后把本地恢复记录从 pending 变为 sent。重复领取返回同一结果。 | Read `result.receipt` and decision. A silent timeout returns `no_response`. No external notification is sent. |
| `cancel` | 仅等待中可取消。保留已有回执，取消后不会恢复。 | Repeating cancel is safe. New delivery IDs go to the archive. |

`to` 是从任务开始算的整数分钟，0–240，不可倒退。所有操作都能推进时间，到期优先于同分钟交付。名额顺序任意，同一分钟按到达次序处理，预排事件在先。同号同内容为 duplicate，同号异文为 collision，名额已占为 taken。默认 `scenario` 为 custom，也可选 split、silent、partial、reordered、complete。模拟点上限为名额乘 `points`，默认每份 8 点。预排脚本可指定 `seed` 0–99999。最多 400 份交付，含重试及预排事件。

All operations accept `to`, the absolute virtual minute from 0 to 240. Time moves forward only when supplied. Expiry wins a deadline tie. Slots can arrive out of order. At a shared minute, scheduled events come before newly supplied callbacks. Matching retries count as duplicate. Changed content under one ID is a collision. A different ID for an occupied slot is taken. The default custom script waits for callbacks. The other scripts listed above use a seed from 0 to 99999. Each slot defaults to 8 simulated points. The limit of 400 deliveries includes retries and scheduled entries.

任务结束后，旧代号仍按 `duplicate` 或 `collision` 处理。新代号才会记为 `late`、`after_complete` 或 `after_cancelled`。若取消时已到截止分钟，保留上次成功的快照，用 `status` 加相同的 `to` 推进到期，再调用 `resume`。

After a task closes, an existing ID still yields `duplicate` or `collision`. A new ID yields `late`, `after_complete` or `after_cancelled`. If cancellation fails at the deadline, call `status` with the last successful snapshot and the same `to`, then call `resume`.

### first_use

- 新建时可传 `prediction`，默认 A 为 none，B 为 entry。后续仅传 `state` 就能查询。预测一经保存不可改写。只接受 export v1。
- `task` 接收 human_task 的 `state`。有效回执按奇偶名额进入 `callbacks`。回答 A/B 与名额分组是两个字段。回执只有完成标记，没有点击证据。无论是否完成，两个工具都把回执的 `first_obstacle` 记为 `unknown`，不计入预测命中、漏判、点击时间或 A22。旧快照中未完成回执的 `entry` 标签会自动转为 `unknown`。
- `batch` 使用 [B05 格式](../examples/people/trace.json)。仅限 simulation 或 example。会话和虚拟参与者各用 24 位小写十六进制合成代号，不使用姓名、联系方式、真实标识或自由文本。以 a16 后接 12 个零开头的代号留给回执。
- `simulation` 按组返回分母、阶段和首个漏判。重复尝试、故障、丢失均从有效分母剔除。样例 A 在 2.2 秒找到入口，第 6.5 秒未选格式就请求下载。点击下载不能证明文件已保存。
- `known` 统计首个障碍标签已知的有效会话，包括顺利完成的 `none`。`hits` 为预测相符数。`missed_obstacles` 只统计实际有障碍且预测不符的会话。预测有障碍却顺利完成会降低命中率，漏判数不变。
- `withdraw` 按会话或虚拟参与者代号撤回所有关联记录。同一次调用先撤回再导入。仅前次或更早的 `a22.packet.events` 中出现过的会话代号才会进入 `a22.packet.withdrawn`。工具无法确认调用者是否实际导入过这些包。把更新后的整个包导入同一 A22 账本。A22 汇总包括故障和丢失的模拟事件，不计重复尝试、教学示例和回执。

Start a review with optional `prediction` (default A none, B entry). A later call with only `state` queries the review. Predictions stay fixed within that review. Only export v1 is supported.

Pass human_task's state as `task`. Accepted callbacks appear under `callbacks`, grouped by slot parity. A/B choices are answers, separate from assignment. Callbacks include completion status without click evidence. Both tools set `first_obstacle` to `unknown` for every callback and exclude it from prediction scores, click timing and A22. Unfinished callbacks labeled `entry` in older snapshots automatically change to `unknown`.

Supply a native [B05 packet](../examples/people/trace.json) in `batch`. Only simulation and example are supported. Use 24 lowercase hexadecimal synthetic codes for both session and profile. The prefix a16 followed by twelve zeros is reserved for callbacks. Never use actual identifiers, names, contact details or free text.

Read `simulation` for denominators, stage counts and first missed obstacles. Repeat, fault and lost sessions are excluded from the valid denominator. Example A finds Export at 2.2 seconds and requests a download at 6.5 seconds without selecting a format. A click cannot confirm a saved file.

`known` counts valid sessions with a known label, including `none`. `hits` counts exact matches. `missed_obstacles` counts actual obstacles that differed from the prediction. A predicted obstacle followed by a smooth completion lowers the hit rate without increasing missed obstacles.

Use `withdraw` to remove all sessions linked to a session or profile code. Withdrawals apply before imports in the same call. Only session IDs returned in an earlier `a22.packet.events` can appear in `a22.packet.withdrawn`. The tool cannot verify whether the caller imported an earlier packet. Import the updated `a22.packet` into the same A22 ledger. A22 includes simulated fault and lost events. It excludes repeats, teaching examples and callbacks.

## 保存与限制 · Persistence and limits

每个会话代号只对应一个虚拟参与者。勿把已撤回的代号分给其他参与者，撤回会沿新导入的关联关系继续生效。

Keep each session code tied to one synthetic profile. Never reassign a withdrawn code. Withdrawals extend to newly imported links.

按顺序处理同一任务的更新，每次成功后保存最新快照，失败时保留原快照。撤回后，把旧批次当作 `batch` 传给最新 `state`。若用旧快照替换最新快照，或另开复核，工具无法知道其后发生的撤回。没有后台库、跨客户端写锁或自动删除旧副本的功能。校验和用于发现误改，不能证明预测时间或阻止重算。预排脚本会在快照中显示后续事件。

Serialize updates to each task and replace its saved snapshot only after success. Replay an old `batch` against the newest `state`. Restoring an older snapshot or starting over loses subsequent withdrawals. There is no background database, cross-client write lock or deletion of existing copies. The checksum detects accidental edits. It cannot authenticate timing or prevent recalculation. Scripted snapshots contain future scheduled events.

```sh
node --test test/people.test.cjs
```

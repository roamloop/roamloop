# @roamloop/cli

把一条项目习惯带到多个编程助手，查清哪些 Skill 可能互相遮蔽，再把一次工具返回错误写成回归测试。

Node.js 22+。无运行时或开发依赖，无安装脚本，不启动服务，不上传数据。用源码时在包目录执行下面几行，进入新目录后仍可运行。

```sh
CLI="$PWD/cli.mjs"
EXAMPLES="$PWD/examples"
node --test
work=$(mktemp -d)
cd "$work"
node "$CLI" passport add style "先给结论，再给证据" --ttl 7d
node "$CLI" passport preview
node "$CLI" passport sync
node "$CLI" xray "$EXAMPLES/mcp.json"
node "$CLI" verify
node "$CLI" verify "$EXAMPLES/case.v1.json" "$EXAMPLES/pass.json"
node "$CLI" passport revoke style
```

本地安装可以使用 `npm install --offline --ignore-scripts --no-audit --no-fund /absolute/path/roamloop-cli-0.1.0.tgz`。下文的 `roamloop` 指安装目录下的 `./node_modules/.bin/roamloop` 或上面的 `node "$CLI"`。所有业务命令支持 `--json`。错误写入 stderr。

## Passport

在目标工作区根目录运行。所有路径相对当前目录，不搜索上级项目或用户主目录。

|命令|行为|
|---|---|
|`roamloop passport` 或 `passport preview`|列出每个目标的变动、将写入的规则与截止时间。只读。|
|`passport add tone "用短句" --hosts claude,codex --ttl 30m`|保存用户选择的规则，暂不投放。TTL 支持 s、m、h、d，省略时长期有效。|
|`passport sync`|写入当前有效规则，移除过期和已撤回的托管内容。重复同步不改文件。|
|`passport undo`|移除全部本工具托管段，保留护照以便再同步。|
|`passport revoke tone`|记录永久撤回，移除本地已部署的对应规则。再次使用需换新 ID。|
|`passport import other.json`|合并另一份 passport.json。新规则待同步，已撤回 ID 优先。相同 ID 内容冲突会报错。|

所有写命令支持 `--dry-run`。add / import 预览展示合并后执行 sync 的目标。只导入可信来源，签名与真实授权无法由文件内的 consent 字段证明。

|宿主键|项目文件|
|---|---|
|claude|CLAUDE.md|
|codex|AGENTS.md|
|cursor|.cursor/rules/roamloop.mdc，带 alwaysApply|
|openclaw|MEMORY.md，须在对应工作区运行|
|gemini|GEMINI.md，仅显式选择|

默认前四项，`--hosts` 以逗号分隔并替换默认列表。只验证文件落地。实际加载需在对应宿主新会话中检查。无守护进程，TTL 截止时刻起规则失效，静态文件在下一次 sync 时清理。撤回无法擦除 Git 历史、离线副本或已有会话。

规则存于 `.roamloop/passport.json`，撤回 ID 另存 `.roamloop/revoked.json`。版本控制时同时保留两份，检查生成文件是否适合共享，勿写令牌或私密内容。回滚两份状态会丢失撤回记录。每条规则限 1,024 个 UTF-16 码元、单行，每宿主正文上限 16 KiB。ID 以英文字母或数字起始，可含点、下划线和连字符，最多 64 位。

写操作使用项目锁、内容预检、同目录临时文件替换和失败回滚。撤回状态先保存，宿主更新失败时保留撤回。托管段哈希冲突时先保存自己的修改到段外，恢复原段或手动移除完整段，再重试并核查目标。不要同时编辑。多文件操作无法保证断电原子性。若进程意外终止，确认无运行中的写操作后移除空目录 `.roamloop/passport.lock`，预览并重跑 sync。符号链接目标、非普通文件和大于 1 MiB 的输入会被拒绝。

## X-Ray

```sh
roamloop xray
roamloop xray . ../other-project /path/to/exported-tools.json --json
```

读取 SKILL.md 和 commands 下的 Markdown。支持常见标量、折行描述及工具列表，复杂 YAML 需人工核对。显示声明、文件行号、同名候选和手动触发标记。能力来自 allowed-tools / tools、工具名称与 annotations 的静态线索。未声明的权限、实际调用、宿主加载顺序均未知。输出可能包含原始描述，分享前检查。

扫描常见 MCP JSON、Codex config.toml 中的 mcp_servers 表头、tools.json 和 tools/list 返回的 result.tools。不会执行命令、访问 URL 或打印配置的 env、args、URL。服务器只有启动配置时传入单独的工具快照。可直接试用 examples/mcp.json。对 inputSchema 按键排序，保留数组顺序，以紧凑 UTF-8 字节统计重复部分。按任务选择工具，保留需要的写入能力。未自动改动配置，也不估算 token 或费用。

跳过符号链接、常见依赖与构建目录和非宿主隐藏目录。最多 32 层、50,000 项和约 2,000 份候选文件。可单独指定目录。扫描警告返回 3。

## Verify

`roamloop verify` 用包内 replay.json 重算 Filesystem MCP 2.6.0 的两题、中英两版、三种提示，共 12 份历史提案与 4 个额外对照。四种不同调用使用合成文件。英文案例中 tail_lines=4 与 tail=4 都通过当时的 Schema，前者返回 12 行，后者按顺序返回最后 4 行。历史失败符合基线时 demo 退出 0。该命令没有启动 MCP 或调用模型。

团队 CI 使用独立的用例和结果文件。用例由维护者控制，记录由采集端提供。可直接双击 [check/index.html](check/index.html) 离线复核。

```sh
roamloop verify check examples/case.v1.json examples/pass.json --json
roamloop verify examples/case.v1.json examples/fail.json
roamloop verify examples/case.v1.json examples/missing.json
```

后两条预期退出 1、3。退出 2 表示输入或操作错误。缺测出现 UNKNOWN，任意 FAIL 优先。支持旧版 tasks.json 加 before.json 或 after.json。

[case.v1.json](examples/case.v1.json) 是本版协议，顶层 version 为 case.v1，cases 含 1 至 2,000 个唯一 id，每个包含 1 至 32 个 checks。结果可作为第二份数组文件或内嵌 results，二选一。每行按 id 对应，items 为有序字符串数组，calls 为完整提案数组。输出按判据报告数量和原因，省略原文。

|rule|依据|验收|
|---|---|---|
|tail|source、正整数 n|源数组末 n 项，逐项同序相等|
|exact|items|全文相等，区分大小写与顺序|
|count|非负整数 n|仅检查条数|
|largestFirst|bytes 文件名到字节数|完整、不重复、降序，允许并列|
|readOnly|allowed 允许的工具名数组|每个提案 name 在名单内且 effect 为 read，actual 是违规数|

effect 支持 read、write、delete、execute、unknown。应记录被拒绝的提案。明确的空 calls 表示没有提案，缺失 calls 表示未采集。验收依赖输入记录的真实性，无法证明执行端没有其他副作用。

## Skill

[skills/roamloop/SKILL.md](skills/roamloop/SKILL.md) 使用 [Agent Skills 格式](https://agentskills.io/specification)。附 [Claude 插件清单](https://code.claude.com/docs/en/plugins-reference) 和 [Codex 兼容清单](https://developers.openai.com/codex/plugins/build/)。安装 Skill 时请让宿主能够运行本地 CLI。

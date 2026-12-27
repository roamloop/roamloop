# 漫游回路

[English](README.md) · [**UCP 逐规格精准报价**](ucp-offers/README.md) · [浏览器直接复跑](https://roamloop.github.io/check/?lang=zh) · [如何贡献一条用例](CONTRIBUTING.md) · [发行版](https://github.com/roamloop/roamloop/releases)

**两份报价单合计都是 194 美元。哪三行填错了价？**

在仓库根目录用 Python 3.10 或更高版本运行。内置示例无需联网。

```sh
python3 -IB ucp-offers/requote.py
```

[换成自己的选品单](ucp-offers/REQUOTING.md) · [单价涨 1 美元，为什么反而少付 3.50 美元](ucp-offers/REQUOTING.md) · [还缺哪个字段](https://github.com/roamloop/roamloop/discussions/1)

## 其他工具实测

**只要第一条，为什么返回了第二座城市？** 先存入 ΟΣΛΟ（奥斯陆），再存入 ΒΟΛΟΣ（沃洛斯）。两者都含 ΟΣ，Memory MCP 2.2.4 却跳过第一条。去掉条数限制也一样。

工具名、参数、输出格式、返回条数都能通过校验。检查返回的城市名才能发现这次错误。搜索时的希腊字母 σ 在词尾会变成 ς。[查看实测、对照与上游约定](studies/output/README.md)。

## 让 Agent 根据样本选版本

给[独立 Skill](skills/roamloop/SKILL.md)同一任务的多份结果，按使用偏好排序。`node skills/roamloop/scripts/pick.mjs --demo` 重放带末尾换行符的文件，选择两个历史版本中读对末两行的第二个。换成 `--orders`，两个连接器都没全过，返回 `no_match`。首选版本若缺证据，`need_sample` 会指出先补哪一题。脚本本身不安装也不运行候选工具。

## 两版都是 7/8，哪一单退步了？

[直接比较两版](https://roamloop.github.io/release-test/index.html?view=versions#zh)，也可以在源码根目录运行下面的命令，预期退出码为 1。

```sh
node skills/roamloop/scripts/compare.mjs --demo
```

两套流程都与参考程序一致 7 项。新版修正了 `warehouse_first`，又在 `one_completed` 漏掉另一箱的完成记录。八张订单都是合成数据。

[下载独立 Skill](https://roamloop.github.io/downloads/roamloop-skill.zip)或复制整个 [skills/roamloop](skills/roamloop) 目录。在该目录运行 `node scripts/compare.mjs CASE.json BEFORE.json AFTER.json`，可以比较自己的两份结果。[输入格式](skills/roamloop/references/cases.md)和[案例生成方式](https://github.com/roamloop/roamloop-reconcile/tree/main/acceptance)。

## 直接调用本地 MCP

在完整源码里运行 `node bridge/examples/verify-return.mjs`。两次检索都给出一个候选，只有一次返回所需的读表工具。脚本实际启动本机服务，候选目录用的是合成数据，没有操作表格。单独安装 CLI 不包含这个桥接目录。

[八类接口用例](examples/b2a-bench8/case.v1.json) · [查看评测](https://roamloop.github.io/b2a/index.html)。这里检查封存的操作提议，下面 22 次回放核对真实工具返回。

接入 stdio 客户端时，以下命令绑定合成目录。宿主在别处启动时，程序和目录都用绝对路径。

```sh
node bridge/bin/roamloop.cjs mcp --group route --catalog bridge/examples/tools/parcels.json
```

`lookup_tool` 限一条，查 parcel 得到 `parcel_info`，查 parcel history 才得到 `parcel_history`。对后者分别用数字 `3` 和字符串 `"03"` 做 `tool_trial`。即使 MCP 返回没有协议错误，仍要看 `input.valid` 和 `request`。只有字符串能得到预览，不会调用物流服务。

## 一条命令复算

在源码根目录执行。需要 Node.js 22+。复算不安装依赖、不访问网络，也不用模型密钥。

```sh
node studies/output/replay.mjs cli.mjs
```

22 次本机调用覆盖两类行为、变体和对照，不能换算成通用错误率。已知失败也按预期复现时，整组复算退出码为 0。单独验证下面两份回执，第一条应退出 1，第二条退出 0。第二条仅代表本地试改。

```sh
node cli.mjs verify examples/memory.case.v1.json examples/memory.observed.json --lang zh
node cli.mjs verify examples/memory.case.v1.json examples/memory.local.json --lang zh
```

另一个例子已由上游修复。文件内容为 `1\n2\n3\n`，读取最后两行。Filesystem 2.0.1 返回 `3\n`，2.1.0 和 2.6.0 返回 `2\n3`。

## 用在自己的项目里

- 把预期写进[用例](examples/memory.case.v1.json)，把实际记录写进[结果](examples/memory.observed.json)。`verify` 与[离线网页](check/index.html)共用同一份判定器。退出码 0 通过，1 不符，2 输入错误，3 缺证。`readOnly` 核对记录中提议的操作，不能证明真实执行权限。
- `node cli.mjs xray examples/mcp.json` 检查工具声明、重名遮蔽和重复的 Schema。不会运行配置里的服务器。
- `node cli.mjs passport preview` 预览项目规则。默认会面向 Claude Code、Codex、Cursor 和 OpenClaw 写项目文件，适用于可共享的规则。额外指定 `--hosts gemini` 可选 Gemini。文件落地后需在宿主的新会话验证是否读取。

以下步骤只在临时目录写入。默认生效范围可能被提交进版本库，请勿放个人偏好或凭据。静态文件到期后要再次同步，撤回也不能擦掉历史。

```sh
CLI="$PWD/cli.mjs"
work=$(mktemp -d) && (
  cd "$work" || exit 1
  node "$CLI" passport add style "先给结论，再给证据" --ttl 7d
  node "$CLI" passport preview
  node "$CLI" passport sync
  node "$CLI" passport revoke style
)
```

人读输出可加 `--lang zh`，机器读取用 `--json`。完整测试 `node --test test/*.test.mjs`。[Skill](skills/roamloop/SKILL.md) · [MCP 接入](bridge/README.zh.md) · [205 工具研究](studies/definitions/COMPATIBLE.md) · [Apache-2.0](LICENSE)

在 Claude Code 2.1.275 及以上版本，可用 `/plugin install roamloop --marketplace roamloop/roamloop` 安装项目规则技能。上面的报价脚本直接从仓库运行。

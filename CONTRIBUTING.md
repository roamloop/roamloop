# Can you reproduce a wrong result?

Use an invented input. Start with two records and one request. Run a control with the same arguments and a different version, or change just one property of the input.

1. State what the tool promises. Link a public doc or a versioned contract.
2. Record the package version, expected result, returned result and your smallest synthetic input.
3. Run the [two examples](studies/output/README.md). Try a plain assertion before adding a new rule. A size check alone passes on both examples.
4. Attach a case only if you have the right to share all its contents. The checker operates offline. GitHub Issues are public.

An independent rerun on a different client, language or release is useful even when it passes. To report a missing example, [open an issue](https://github.com/roamloop/roamloop/issues/new?template=replay.md). Use the upstream project’s own process for an upstream bug. Avoid publishing the same report twice.

## Local tests

```sh
node --test test/*.test.mjs
node studies/output/replay.mjs cli.mjs
```

Never include access tokens, internal paths, personal account data, customer files, private prompts or real MCP catalogs. The `readOnly` check compares recorded declarations with an allow-list and cannot prove actual effects.

## 中文

先用两条自造数据复现一次。请注明版本、公开约定、预期输出、实际输出，再做一次只改变一个条件的对照。复跑已修复的版本也很有用。公开讨论只用虚构数据，不贴原始配置、路径、客户记录或密钥。

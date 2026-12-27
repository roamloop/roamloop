# RoamLoop on stdio

From the repository root with Node.js 22+, first check a local copy of a complete MCP `tools/list` response. This one-shot command can run before connecting a client.

```sh
node bridge/bin/roamloop.cjs audit --catalog tools.json --pretty
```

For stdio, choose one of the following commands. Each waits for a client on standard input. The first serves 14 local tools. The second serves only `lookup_tool` and `tool_trial` over the saved catalog.

```sh
node bridge/bin/roamloop.cjs mcp
node bridge/bin/roamloop.cjs mcp --group route --catalog tools.json
```

A client can use `node` with the absolute path to `bridge/bin/roamloop.cjs` and `mcp` as the second argument. Use an absolute catalog path in client configuration. Inside `bridge/` or the unpacked package, run `node bin/roamloop.cjs` with the same arguments. See the [client guide](../README.md#connect-an-agent) and [audit example](tools.md).

## Registry metadata

[server.json](../server.json) describes the candidate npm package. The registry name `io.github.roamloop/roamloop` matches `mcpName` in [package.json](../package.json). The repository contains the package in `bridge/`. The package argument `mcp` selects stdio.

Local checks use the [2025-12-11 registry schema](https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json). The package currently has `private: true`. No npm release or registry listing is claimed. Before a future submission, verify package ownership, release identity, the published tarball and namespace access using the [registry quickstart](https://modelcontextprotocol.io/registry/quickstart) and [npm package rules](https://modelcontextprotocol.io/registry/package-types). Repeat the check whenever the package name or version changes.

## 本地接入

在仓库根目录用第一条命令体检本机清单。后两条 stdio 命令任选其一，默认提供 14 项工具，`--group route` 只开查询和试填两项。在 `bridge/` 或解压目录运行时，命令开头改用 `node bin/roamloop.cjs`。包名为 `roamloop-local`，命令名为 `roamloop`。启动 stdio 时模板中的 `mcp` 参数不可省略。当前未发布 npm 包，请从本地源码或随附安装包启动。[中文说明](../README.zh.md)

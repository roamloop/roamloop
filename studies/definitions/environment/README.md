# Reproduce the 205 declarations · 复验 205 条工具定义

Run from the study directory containing `probe.py`. Keep the adjacent project’s `bridge` source in place. The tested host used Apple Silicon macOS (Darwin 25.5), `sandbox-exec`, Homebrew CPython 3.11.15 with pip 26.0.1, Node 26.0.0, npm 11.12.1 and Git. The wheels target CPython 3.11 on macOS arm64. The sandbox must be able to read the runtimes. The Node version appears in `contract.json` and affects the byte comparison.

在含 `probe.py` 的目录执行，保留项目中的 `bridge` 源码。测试使用上列 Apple Silicon 和 Homebrew 环境。锁定的 wheel 仅面向 macOS arm64 的 CPython 3.11。沙箱需能读取运行时。Node 版本写入 `contract.json`，版本不同会导致逐字节比较失败。

```sh
work="$(mktemp -d)"
python3.11 -I -B environment/reproduce.py build "$work/env" --cache "$work/cache" --with-code
python3.11 -I -B environment/reproduce.py check "$work/env" "$work/run"
```

- **Build / 安装** — The first build needs public downloads. npm lifecycle scripts are disabled. pip installs hashed wheels only. Omit `--with-code` to skip the separate FastMCP environment. 首次装配需联网。禁用 npm 安装脚本，Python 仅安装通过哈希验证的 wheel。可去掉 `--with-code` 跳过独立的 FastMCP 环境。
- **Check / 复验** — Each server runs under a network-denying profile with a blank home. Only discovery, initialization and `tools/list` are sent. The same network restriction covers measurements and the optional listing of CodeMode’s two local stub tools. No model, account or API key is needed. 各服务使用空白主目录并禁止联网，只做发现、握手和列举。统计及可选的 CodeMode 本地替身列举也断网进行。无需模型、账户或密钥。
- **Results / 结果** — Use a fresh output directory each time. Expect 12 sources and 205 distinct names. The check verifies every capture digest, byte size, count, package, version, protocol and page count. It compares six files against [records](../records) and places exact matches in `$work/run/records`. Model answers and upstream tool execution are outside this check. 每次复验使用新的输出目录。逐项核对 12 个服务、205 个不同名称及采集元数据，再核对 `sources.json`、`overview.json`、`contract.json`、`routing.json`、`tools.tsv`、`changes.tsv`。这些检查不涵盖模型回答或上游业务执行。
- **Retention / 保存** — Keep private copies of `cache/wheels`, `cache/enc` and `cache/npm/_cacache` before temporary storage expires. Rebuild into a new directory using the same cache and flags plus `--offline`. Missing archives stop the build. 请在临时目录清理前私下保存上述缓存。相同参数加 `--offline` 可离线重建到新目录。上游文件可能下架。Keep local environments, logs and raw `run/capture` files private. 请勿发布运行环境、日志及原始清单。

## Package metadata · 软件包元数据

[package-lock.json](package-lock.json) has 235 npm entries with registry URLs and SHA-512 integrity values. [wheels.tsv](wheels.tsv) lists PyPI file URLs, versions, SHA-256 and license labels from distribution metadata or classifiers. The base and CodeMode environments use 59 and 64 wheels, sharing 29 artifacts. The [o200k_base vocabulary](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken) is checked against the SHA-256 in [reproduce.py](reproduce.py) and [measure.py](../measure.py).

两个锁文件分别列出 235 个 npm 条目与 94 个不同 wheel 的官方来源、版本、哈希及许可证标记。基础环境和可选环境分别用 59、64 个 wheel，共享 29 个归档。分词词表按 SHA-256 核验后缓存。许可证标记仅记录发行包信息。

| Source · 来源 | Package · 软件包 | License · 许可标记 |
| --- | --- | --- |
| context7 | [@upstash/context7-mcp 4.9.20](https://www.npmjs.com/package/@upstash/context7-mcp/v/4.9.20) | MIT |
| devtools | [chrome-devtools-mcp 1.17.0](https://www.npmjs.com/package/chrome-devtools-mcp/v/1.17.0) | BSD-3-Clause |
| everything | [@modelcontextprotocol/server-everything 2.5.1](https://www.npmjs.com/package/@modelcontextprotocol/server-everything/v/2.5.1) | LICENSE¹ |
| excel | [excel-mcp-server 2.6.1](https://pypi.org/project/excel-mcp-server/2.6.1/) | MIT |
| fetch | [mcp-server-fetch 2026.12.25](https://pypi.org/project/mcp-server-fetch/2026.12.25/) | MIT |
| filesystem | [@modelcontextprotocol/server-filesystem 2.6.0](https://www.npmjs.com/package/@modelcontextprotocol/server-filesystem/v/2.6.0) | LICENSE¹ |
| git | [mcp-server-git 2026.12.25](https://pypi.org/project/mcp-server-git/2026.12.25/) | MIT |
| memory | [@modelcontextprotocol/server-memory 2.2.4](https://www.npmjs.com/package/@modelcontextprotocol/server-memory/v/2.2.4) | LICENSE¹ |
| notion | [@notionhq/notion-mcp-server 2.7.0](https://www.npmjs.com/package/@notionhq/notion-mcp-server/v/2.7.0) | MIT |
| playwright | [@playwright/mcp 0.0.88](https://www.npmjs.com/package/@playwright/mcp/v/0.0.88) | Apache-2.0 |
| thinking | [@modelcontextprotocol/server-sequential-thinking 2.2.2](https://www.npmjs.com/package/@modelcontextprotocol/server-sequential-thinking/v/2.2.2) | LICENSE¹ |
| time | [mcp-server-time 2026.12.25](https://pypi.org/project/mcp-server-time/2026.12.25/) | MIT |

¹ Read each installed `LICENSE`. The four npm reference servers describe a transition from MIT to Apache-2.0 by contribution, with CC-BY-4.0 for documentation excluding specifications. The transitive `@modelcontextprotocol/server-legacy` package has the same notice despite an Apache-2.0 label. npm marks it and `node-domexception` as deprecated.

¹ 这四个 npm 参考服务按贡献说明 MIT 到 Apache-2.0 的许可过渡，规范以外的文档另列 CC-BY-4.0。间接依赖 `@modelcontextprotocol/server-legacy` 虽标 Apache-2.0，也附相同过渡说明。它和 `node-domexception` 已被 npm 标记为弃用。

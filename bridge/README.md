# RoamLoop · 漫游回路

[中文](README.zh.md) · [Catalog guide](docs/tools.md) · [Input rules](docs/contract.md)

Can a search for “read sheet” show `delete_sheet` and hide `read_sheet`? Check a saved MCP `tools/list` response locally. The audit reads one file, calls no listed tool and needs no account, model or npm runtime dependency.

## Audit your catalog in one command

Use Node.js 22+ from `bridge/` or the unpacked package. Save the complete response as `tools.json` with either `tools` or `result.tools`. Combine all pages first. Keep customer data and credentials out of the file.

```sh
node bin/roamloop.cjs audit --catalog tools.json --pretty
```

Try the [synthetic catalog](examples/tools/audit.json) without preparing a file.

```sh
node bin/roamloop.cjs audit --catalog examples/tools/audit.json --pretty
```

| Inspect | What the example shows |
|---|---|
| `firstUnused`, `bytesSaved` | Dropping the unreachable `$defs/Legacy` saves 27 UTF-8 bytes. The referenced `Sheet` stays. |
| `firstWitness` | `{"limit":0}` fails. Erasing only `/properties/limit/minimum` in a test copy makes that input pass. Keep the rule. |
| `siblingRisk` | “read sheet” ties all four tools. The first three include `delete_sheet`. The catalog places `read_sheet` fourth. |

Append `--query "read sheet structure"` to the example. The reader moves to first place. These are local keyword results. They say nothing about what a model would choose or a server would do. [Check the limits and replay each observation](docs/tools.md).

Original code is licensed under [Apache-2.0](LICENSE).

## Rehearse a change

```sh
node bin/roamloop.cjs call catalog_patch --catalog examples/tools/parcels.json --input examples/tools/change.json --pretty
```

Two parcel tools share one description. “Track latest delivery time” misses. Edit the description of one tool, run the same four checks, and the fixture goes from 3/4 to 4/4. Inspect `regressed` alongside `improved`. This example measures local keyword ranking and input tests.

## Install from a local archive

To make an archive from source, run `npm pack --ignore-scripts --offline` in `bridge/`. Install from the folder containing the archive and `tools.json`.

```sh
npm install --global --prefix "$HOME/.local" --offline --ignore-scripts --no-audit --no-fund ./roamloop-local-0.2.0.tgz
export PATH="$HOME/.local/bin:$PATH"
roamloop audit --catalog tools.json > findings.json
roamloop index --catalog tools.json > names.json
roamloop lookup "read a worksheet" --catalog tools.json
```

`roamloop trim --catalog tools.json` prints a copy, removing only eligible unreachable top-level `$defs` inside MCP inputs. Keep full definitions available for lookups. Never redirect output into the input path. Inspect local reports before sharing. Some include example arguments.

## Connect an agent

For two tools, start `roamloop mcp --group route --catalog tools.json` over stdio. Give the client an absolute file path to the catalog. A client accepting an `mcpServers` mapping can use:

```json
{"mcpServers":{"roamloop":{"command":"roamloop","args":["mcp","--group","route","--catalog","CATALOG_PATH"]}}}
```

Call `lookup_tool` with `{}` for grouped names, with `{"task":"budget sheet"}` for candidates, or use `{"tool":"describe_sheet"}` for a contract. `tool_trial` checks arguments and can return a proposed MCP request. The host retains control of actual dispatch. This local keyword route is distinct from the FastMCP experiment.

For all 14 operations, start `roamloop mcp`. Limit the surface with `--group`. See [stdio setup and registry metadata](docs/registry.md) for a source checkout.

| Group | Operations | Try |
|---|---|---|
| [tools](docs/tools.md) | catalog_index, lookup_tool, catalog_audit, tool_trial, catalog_patch, catalog_replay | `roamloop call catalog_patch --demo` |
| [work](docs/work.md) | handoff_pack, memory_check, verify_xlsx_edit | `roamloop call verify_xlsx_edit --demo` |
| [body](docs/body.md) | body_capabilities, body_trial, body_calibrate | `roamloop call body_calibrate --demo` |
| [people](docs/people.md) | human_task, first_use | `node examples/people/run.cjs` |

The last two groups use simulations. No device driver or human recruitment is connected. The workbook checker needs Python 3.11+ on PATH. Its fixture deliberately returns a failed check with a correctly edited value. For your own files grant `--root` only to a dedicated input folder. The agent host can still see the inputs and responses you send to it.

## Check the build

```sh
node --test test/*.test.cjs
node bin/roamloop.cjs list
```

To remove the installed CLI, run `npm uninstall --global --prefix "$HOME/.local" --offline --ignore-scripts roamloop-local`. Changes, limits and third-party terms are in [NOTICE.md](NOTICE.md).

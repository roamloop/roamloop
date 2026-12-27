# RoamLoop

[简体中文](README.zh-CN.md) · [**UCP Per-Offer Quotes**](ucp-offers/README.md) · [Try the checker](https://roamloop.github.io/check/?lang=en) · [Bring a case](CONTRIBUTING.md) · [Releases](https://github.com/roamloop/roamloop/releases)

**The quote still adds up to $194. Which three prices are wrong?**

Run this from the checkout with Python 3.10+. No account or network needed.

```sh
python3 -IB ucp-offers/requote.py
```

[Match the price to each item](ucp-offers/REQUOTING.md) · [How a $1 price increase saves $3.50](ucp-offers/REQUOTING.md) · [Bring a field you couldn't resolve](https://github.com/roamloop/roamloop/discussions/1)

## Other tool replays

**One result. The wrong city.** Store ΟΣΛΟ first and ΒΟΛΟΣ second. Both contain the exact letters ΟΣ. Ask Memory MCP 2.2.4 for the first match. It returns ΒΟΛΟΣ. With the limit removed it still skips ΟΣΛΟ.

The method, arguments, output schema and number of results all check out in the first call. A test on the returned name catches the miss. [Inspect the receipts and controls](studies/output/README.md).

## Run the test

From this checkout with Node.js 22 or newer. No install, model key or network needed for the replay.

```sh
node studies/output/replay.mjs cli.mjs
```

The replay exits 0 if both the stored failures and controls agree across all **22 recorded calls**. The calls exercise two behaviors, including variations. They do not measure a global failure rate.

| Compare | Before | After |
|---|---|---|
| Greek search with `limit: 1` | 2.2.4 returns ΒΟΛΟΣ | A **local** final-sigma experiment returns ΟΣΛΟ |
| Last two lines of `1\n2\n3\n` | Filesystem 2.0.1 returns `3\n` | 2.1.0 and 2.6.0 return `2\n3` |

Run one check at a time. The first command intentionally exits **1**. The second exits **0**.

```sh
node cli.mjs verify examples/memory.case.v1.json examples/memory.observed.json --json
node cli.mjs verify examples/memory.case.v1.json examples/memory.local.json --json
```

## Which version can my agent use?

Give the [portable skill](skills/roamloop/SKILL.md) a sample and ordered candidate results. `node skills/roamloop/scripts/pick.mjs --demo` selects the second of two historical Filesystem releases for the trailing-newline case. Use `--orders` to see it decline both connector rules. If a preferred build lacks evidence, `need_sample` gives the next case to try. The skill never installs or calls a candidate.

## Same score, different failure

Both versions agree with a reference on 7 of 8 synthetic orders. Which release misses a completed parcel? [Try it in a browser](https://roamloop.github.io/release-test/index.html?view=versions#en) or run this in the source checkout. It intentionally exits 1.

```sh
node skills/roamloop/scripts/compare.mjs --demo
```

One case regresses (`one_completed`), another improves (`warehouse_first`). [Download the standalone skill](https://roamloop.github.io/downloads/roamloop-skill.zip) or copy [skills/roamloop](skills/roamloop) as one folder. No installation needed. Use `node scripts/compare.mjs CASE.json BEFORE.json AFTER.json` inside it to inspect two saved runs. See [the input format](skills/roamloop/references/cases.md) and [how the orders were generated](https://github.com/roamloop/roamloop-reconcile/tree/main/acceptance).

## Call a local MCP server now

Run `node bridge/examples/verify-return.mjs` from a full source checkout. Both queries return one suggestion from the same small synthetic catalog. A name check catches the first miss. The server never calls any suggested tool. This example needs the bridge directory, which is not in the standalone CLI package.

[Eight-interface fixtures](examples/b2a-bench8/case.v1.json) · [Evaluation](https://roamloop.github.io/b2a/index.html). These are frozen inputs and proposed actions. The 22-call replay above uses actual tool responses.

For a host with a stdio client, set its command to `node`. Use absolute paths for both the program and catalog when the host starts elsewhere.

```sh
node bridge/bin/roamloop.cjs mcp --group route --catalog bridge/examples/tools/parcels.json
```

Ask `lookup_tool` for “parcel” and “parcel history” with `limit: 1`. Only the latter returns `parcel_history` first. Ask `tool_trial` for a preview using numeric ID `3`, then string `"03"`. Inspect `input.valid` and `request` even if MCP reports no transport error. Only the string yields a preview. The local example never invokes a parcel service.

## Check your results

Save only synthetic inputs. Copy a [test](examples/memory.case.v1.json) and [result](examples/memory.observed.json), or start from the [multi-rule example](examples/case.v1.json). The offline [browser checker](check/index.html) and CLI use the same grader. A direct assertion works too. Use this format to exchange a failing test across clients.

- `verify` checks exact items, tail content, order, count and declared read-only proposals. Exit codes are 0 for a match, 1 for a mismatch, 2 for invalid input and 3 for missing evidence.
- `xray` reads selected Skill and MCP declarations locally. It reports overlapping names, duplicate schema bytes and potentially confusing siblings. It cannot see runtime permissions.
- `passport` previews and syncs chosen **project** rules. Treat them as visible to teammates. Expiry applies on the next sync. Revocation removes managed content from the current checkout and cannot erase history.

```sh
node cli.mjs xray examples/mcp.en.json
node cli.mjs passport preview
node cli.mjs --lang en --help
```

To try writing a project rule in a temporary folder, run this in a POSIX shell.

```sh
CLI="$PWD/cli.mjs"
work=$(mktemp -d) && (
  cd "$work" || exit 1
  node "$CLI" passport add style "Lead with the result" --ttl 7d
  node "$CLI" passport preview
  node "$CLI" passport sync
  node "$CLI" passport revoke style
)
```

Default targets are `CLAUDE.md`, `AGENTS.md`, `.cursor/rules/roamloop.mdc` and `MEMORY.md`. Optional `GEMINI.md` needs `--hosts gemini`. A written file does not prove the host loaded it. Start a new session and verify the effect there.

## For agents and maintainers

For the project-rules skill in Claude Code 2.1.275+, use `/plugin install roamloop --marketplace roamloop/roamloop`. The quote examples above run directly from the source checkout.

[Agent Skill](skills/roamloop/SKILL.md) · [MCP bridge](bridge/README.md) · [205-tool catalog study](studies/definitions/COMPATIBLE.md) · [Machine index](llms.txt). The older bridge has a separate binary. From this source tree use `node bridge/bin/roamloop.cjs mcp` for stdio and `node cli.mjs` for the CLI above.

Run `node --test test/*.test.mjs`. Human output accepts `--lang en` or `--lang zh`. Machine output uses `--json`. No telemetry in this CLI. [Apache-2.0](LICENSE).

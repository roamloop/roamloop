# I asked for the first match. I got the second city.

Store **ΟΣΛΟ** (Oslo) first, then **ΒΟΛΟΣ** (Volos). Both names contain the exact letters **ΟΣ**. Ask Memory MCP for the first match. The published 2.2.4 server returns Volos. It also omits Oslo when asked for every match.

```json
{"name":"search_nodes","arguments":{"query":"ΟΣ","limit":1}}
```

The [Memory contract](https://github.com/modelcontextprotocol/servers/blob/v2.9.0/src/memory/README.md#L131-L141) specifies stored order. [Its implementation](https://github.com/modelcontextprotocol/servers/blob/v2.9.0/src/memory/index.ts#L1691-L1711) lowercases each whole string first. The query becomes `ος`, ending in **ς**. Oslo becomes `οσλο`, with **σ** inside. See [Unicode’s final sigma rule](https://www.unicode.org/Public/UCD/latest/ucd/SpecialCasing.txt#L204). Trying either lowercase spelling retrieves just one of the two cities.

## Recheck the evidence offline

Run in this folder with Node.js 22 or newer. No install, account, network, model or real files are needed for replay.

```sh
node replay.mjs
```

Exit 0 means the saved observations reproduced the known failures and controls. The [raw responses](receipts.json) came from local stdio calls on 2026-12-27 UTC with synthetic inputs. This script verifies request names and arguments, compares text to structured content, derives the returned items and checks the example files. It checks recorded Schema flags. Fresh Schema validation requires running the capture below.

| Memory 2.2.4 request | Expected | npm release | Local experiment |
|---|---|---|---|
| `ΟΣ`, limit 1 | ΟΣΛΟ | ΒΟΛΟΣ | ΟΣΛΟ |
| `ΟΣ`, no limit | ΟΣΛΟ, ΒΟΛΟΣ | ΒΟΛΟΣ | ΟΣΛΟ, ΒΟΛΟΣ |
| `ΟΣ`, limit 2 | ΟΣΛΟ, ΒΟΛΟΣ | ΒΟΛΟΣ | ΟΣΛΟ, ΒΟΛΟΣ |

The temporary copy maps **ς** to **σ** on both sides of the search after lowercasing. Only this narrow change was tested. No upstream fix or maintainer acceptance is claimed. The original and local copies both passed the full-name, ASCII type and absent-query controls.

## Use the case in RoamLoop Verify

Set `CLI` to an absolute path to RoamLoop’s `cli.mjs`. These commands work from this folder. The case and result files also work in the offline browser checker.

```sh
node "$CLI" verify memory.case.v1.json memory.observed.json --json  # FAIL, exit 1
node "$CLI" verify memory.case.v1.json memory.local.json --json     # PASS, exit 0
node replay.mjs "$CLI"                                            # parity, exit 0
```

[Rule](memory.case.v1.json) · [Observed](memory.observed.json) · [Local experiment](memory.local.json)

### A second service with a published fix

Use `read_text_file` with `{"path":"notes.txt","tail":2}` on `1\n2\n3\n`. Filesystem 2.0.1 returned `3\n`. Versions 2.1.0 and 2.6.0 returned `2\n3`. All three passed without the final LF. This reproduces [issue #5187](https://github.com/modelcontextprotocol/servers/issues/5187), fixed by [PR #5316](https://github.com/modelcontextprotocol/servers/pull/5316) and documented in the [2.1.0 changelog](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/CHANGELOG.md#210). The 2.6.0 output is identical to 2.1.0 for this fixture.

```sh
node "$CLI" verify filesystem.case.v1.json filesystem.2.0.1.json   # FAIL, exit 1
node "$CLI" verify filesystem.case.v1.json filesystem.2.1.0.json   # PASS, exit 0
```

## What the cheaper checks catch

| Check | Wrong first city | Missing city without limit | Old Filesystem final LF |
|---|---|---|---|
| Tool name, exact arguments, input Schema, no extra keys, output Schema, success, text/structured agreement | Miss | Miss | Miss |
| Count returned names or LF-separated segments | Miss | Catch | Miss |
| Native assertion on expected ordered names or exact tail | Catch | Catch | Catch |
| Verify with the same expected content | Catch | Catch | Catch |

Counting nonempty lines would catch the file case but discard legitimate blank lines. A direct test is sufficient for a single maintainer. Verify carries the same expectation to CLI and browser checks across services. No extra detection over equivalent native assertions was observed. The `readOnly` check verifies recorded calls only. The script supplies the effect from the advertised annotation.

The 22 calls cover **two behaviors**, including variations and controls. Six mismatches reflect five Memory queries and one historical file response. They do not estimate a failure rate. Both services are in the same repository. No external reproduction, adoption or commercial demand has been measured.

## Run the small test against your own build

Use [check-memory.mjs](check-memory.mjs) with a trusted, built Memory server and its installed dependencies. Only a temporary two-line graph is created. The test calls `KnowledgeGraphManager.searchNodes` directly and checks limit 1, no limit and limit 2. A failure on 2.2.4 exits 1. A corrected build exits 0.

```sh
node check-memory.mjs /path/to/server-memory/dist/index.js
```

The optional capture lockfile pins glob 15.0.16 as an explicit override for the two older Filesystem builds. The original runs used glob 13.0.7. After npm marked that dependency deprecated, we repeated the calls with the override in an isolated process. The saved observations matched byte for byte. This checks only the read operations here, not compatibility with other features.

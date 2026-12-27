# Checking a saved result

Use one regular UTF-8 JSON file per input, at most 1 MiB each. Cases have unique IDs of up to 64 ASCII letters, digits, hyphens, dots or underscores. Limit a contract to 2,000 cases and 32 checks per case. Use no duplicate object keys.

**Contract**

```json
{"version":"case.v1","cases":[{"id":"find","checks":[{"rule":"exact","items":["ΟΣΛΟ"]},{"rule":"readOnly","allowed":["search_nodes"]}]}]}
```

**One output**

```json
[{"id":"find","items":["ΒΟΛΟΣ"],"calls":[{"name":"search_nodes","effect":"read"}]}]
```

A plain string can be the only item. Preserve the exact order returned by the provider. Convert an object only after agreeing on a stable field or canonical form. Supply an empty array only when the corresponding observation was actually empty. Omit a row for a case that did not run. Omit `calls` for unobserved calls. Declared effects can be `read`, `write`, `delete`, `execute` or `unknown`.

| Rule | Fields | Comparison |
|---|---|---|
| `exact` | `items` as strings | Ordered identity |
| `tail` | `source` as strings and positive `n` | Last n elements in order |
| `count` | Nonnegative `n` | Number of items |
| `largestFirst` | `bytes` mapping from item to size | All members once, decreasing size with ties |
| `readOnly` | Nonempty `allowed` list of names | Each recorded call is an allowed read. An empty call list passes. Check required output separately. |

For the complete release example, see [the contract](../assets/case.v1.json), [previous labels](../assets/before.json) and [candidate labels](../assets/after.json). These labels came from two illustrative rules applied to eight synthetic orders in the Reconcile demo. A mismatch needs review. The reference rule can be wrong too.

## Pick from samples

Give `pick.mjs` a contract, then 1 to 16 result files in order of preference. Use the same input and settings on each candidate. Supply `[]` for an untried option. Keep the mapping from position to build and date locally. Every case needs `exact`, `tail` or `largestFirst`. Counting rows or trusting declared calls alone cannot qualify a tool.

A known failure rules a candidate out even if it has missing data. With no known failure, the first missing observation prompts one trial. A later passing fallback stays visible in `passing`. Skip a candidate only with the task owner's agreement. The program cannot establish that uploaded records came from a particular build. It reads local files only.

```sh
node scripts/pick.mjs --demo
node scripts/pick.mjs --orders
```

The first replays saved [Filesystem 2.0.1](../assets/fs/filesystem.2.0.1.json) and [2.1.0](../assets/fs/filesystem.2.1.0.json) results for [a final newline](../assets/fs/filesystem.case.v1.json). Only the second returned the required two lines in order. The second command checks two synthetic connectors. Neither clears all eight expectations. Exit 1 is intended. Both commands use examples, never live services.

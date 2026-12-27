# Local model plan · local_weights

This is the original Qwen3‑4B study. See [the compatible-endpoint follow-up](COMPATIBLE.md) for the later fixed-list experiments and their separate sample counts.

We froze 24 semantic tasks in cases.json, with one English and one Chinese wording. We wrote both from the public contracts, before seeing the model answers. These are constructed service-integration tasks. Two catalog orders use the captured sequence grouped by package key and its full reverse. Each condition gets 96 paired trials. Languages and orders are repeated measures. No draws from production traffic.

The fixed model is Qwen3-4B-Instruct-2507, MLX 4-bit, greedy decoding, thinking disabled. Same trials and final JSON format throughout. No retries. A parse failure or missing result counts against the denominator. Fresh tokens and original prompt length are recorded separately from prefix reuse. One language pair in the two orders is still one task for the paired comparison.

| Arm | Visible at start | Second step |
| --- | --- | --- |
| full | All 205 tools with name, available description and input schema | None |
| trim | Same, with top-level definitions unreachable from that input removed | None |
| index | Grouped tool names only | Choose one exact name, then see the complete definition |
| search | FastMCP CodeMode with search and execute | Generate one English query, see the first three full BM25 matches, then select |
| both | Same CodeMode tools plus the grouped names | Same search and execution budget |

The controller supplies the action shape at each turn, including one required search for the two CodeMode arms. A result outside the retrieved slate is not accepted. One tool, one request. The controller encodes the selected arguments as literals inside a fixed Monty call. Tool implementations are inert recording stubs, registered only inside the study. This measures the effect of discovery under a fixed policy. It does not test autonomous decisions about whether to search, code authorship, a hosted agent product, chaining multiple actions, or production fulfillment.

Primary outcome is a matching request at the recording boundary. It requires a parse, a selection on the slate, the intended name, a valid input and equality to the target after normalizing optional defaults and unordered filters. Only the two list fields types and names ignore order. Report target presence in the slate, correct name and input validity separately. No semantic fuzzy judge. Costs are sums over prompt and completion tokens, with secondary breakdowns. No dollar conversions. The local 205-way result and the optional six-candidate paid retest are separate studies.

Potential failure modes include misleadingly similar siblings, default values, loss of the correct candidate before the second step and long-context issues. A difference near zero or in the wrong direction is a result too. No public release, no API calls and no execution of third-party actions during this run.

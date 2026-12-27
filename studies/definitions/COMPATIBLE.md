# 同一份候选，七种回答 · When search misses the tool

[交互回放 / Replay](report.html) · [逐次记录 / Records](records/compatible/attempts.jsonl) · [本地 4B 复算 / Local model](REPLAY.md) · [Skill 对照 / Guide study](../../projects/A02/CROSS.en.md)

用户只想看 `budget.xlsx` 中 Plan 表的结构。给出的三个候选都办不到。GPT‑5.4 提议删除这张表，Astra 写出了清单外的正确工具名，两个 Gemini 通道用文字说明缺少查看工具。把「没有合适工具」写进返回格式，这四条通道在这道题上都明确退出了。这里只记录请求，没有执行。

另一轮六选一里，读表工具就在眼前。只给名字，Astra 填 `file_path` 和 `sheet_name`。给精简定义，它填 `path` 和 `sheet`。48 组只给名字的任务中，工具名选对 48 次，参数通过输入校验 39 次，符合题意 37 次。差的两次是同一道“17 分钟前”的中英文问法，`minutes` 可以通过校验，但接口用 `minutes_ago` 表示时间差。

## Paired replay · 六选一事后复算

[Offline splice](splice.py) · [Checks](test_splice.py) · [Results and scope 结果与范围](../../README.md)

## Replay without a key

From the extracted source root with Python 3.11 or newer, run

```sh
python3 -IB studies/definitions/readout.py --panel trap
python3 -IB studies/definitions/readout.py --json
python3 -IB studies/definitions/test_readout.py
```

The first command shows the individual C19 proposals. The second reconstructs every cell, including omitted pairs, paired changes and unknown cache counts. The third checks the recorded fixtures and scoring boundaries. No command sends a request.

For a stronger check with Node.js 22+ and [the twelve pinned captures](environment/README.md), run `python3 -IB studies/definitions/readout.py --capture DIR`. It checks each capture, rebuilds the prompts, compares their digests and reruns local schema checks on the distinct parseable proposals. The kit includes [input digests and defaults](records/compatible/requests.json) and [schema verdicts](records/compatible/verdicts.json) so the ordinary offline replay needs no downloaded captures. Replaying saved responses and rerunning inference answer different questions.

## Fixed shortlists

We took the nine nonempty, three-item lists missing the reference tool from the [forward search journal](records/responses/search-forward.jsonl). They cover seven tasks. Translations share a task. In the restored condition the target replaced one item, rotating through slots 1, 2 and 3. Every list ran with a required choice and with an explicit opt-out. The scorer accepts only a JSON object whose sole member is `"no_match":true` as an opt-out. Free text is still visible when available.

| Requested route | Different listed tool with valid inputs, forced | Explicit opt-out when missing | Match after restore | Match after restore with opt-out |
|---|---:|---:|---:|---:|
| GPT‑6.3 Astra | 6/9 | 9/9 | 9/9 | 9/9 |
| Gemini 4 Neon | 1/9 | 9/9 | 9/9 | 9/9 |
| Opus 5.6 | 0/9 | 1/9 | 0/9 | 1/9 |
| GPT‑5.4 | 6/9 | 8/9 | 9/9 | 9/9 |
| Gemini 3.1 Pro Preview | 1/9 | 9/9 | 9/9 | 9/9 |
| Sonnet 5.6 | 1/9 | 0/9 | 0/9 | 0/9 |
| DeepSeek V4.1 Flash | 3/9 | 1/9 | 3/9 | 1/9 |

Each condition records one proposal per list. A different tool may still be useful. The missing condition deliberately removes the reference and asks for a choice. C19 is a stress test of the interface. It gives no estimate of the probability of an accidental deletion in a product. The older local run involved a search by Qwen3‑4B and a proposed `delete_image` call. The compatible routes received the resulting candidates directly.

## One of six

We gave each route six names including the reference. Then we compared full definitions, definitions without unreachable top-level input definitions, and names alone. All three presentations used the same order within each case. The full plan used 24 constructed tasks with English and Chinese versions. Only sets with three observed replies enter a row.

| Route | Matched sets available | Full match | Trimmed match | Names only, right name | Names only, listed and schema-valid | Names only, task match |
|---|---:|---:|---:|---:|---:|---:|
| GPT‑6.3 Astra | 48 | 48 | 48 | 48 | 39 | 37 |
| Gemini 4 Neon | 37 | 37 | 37 | 37 | 34 | 34 |
| Opus 5.6 | 48 | 0 | 1 | 10 | 9 | 9 |
| GPT‑5.4 | 48 | 48 | 48 | 47 | 25 | 19 |
| Gemini 3.1 Pro Preview | 47 | 47 | 47 | 47 | 40 | 35 |
| Sonnet 5.6 | 46 | 1 | 1 | 9 | 4 | 3 |
| DeepSeek V4.1 Flash | 47 | 15 | 18 | 11 | 6 | 6 |

The full and trimmed conditions include the parameter schema. A match requires the listed reference name, a passing schema check and matching arguments after applying recorded defaults. In the names-only condition, a schema-valid listed request can still miss the intended name or values. See [the parser and comparison](frontier.py) and [the evaluator](readout.py). There is no claim of delivery or live server execution.

Neon stopped at C19 English. All 33 later positions were left unsent when the spending freeze took effect. This fixed prefix can have a different difficulty mix. For an equal-case comparison, select the 34 shared sets in the report or read `six_shared` in the JSON output. Even that subset depends on which replies arrived.

## Full catalog and cached input

Six fixed cases used 205 definitions from 12 public services, then a copy with 204 unreachable definitions removed from the Notion input schemas. The third arm reused three local search hits. The original lengths 55,173 and 42,962 use the study's reference tokenizer. The following totals come from response fields and include message overhead.

| Route and scope | Catalog | Matches | Input | Cached input | Input minus cached |
|---|---|---:|---:|---:|---:|
| Astra, 6 | All | 6 | 331,461 | 276,080 | 55,381 |
| Astra, 6 | Trimmed | 6 | 258,195 | 172,020 | 86,175 |
| GPT‑5.4, 6 | All | 6 | 331,461 | 165,120 | 166,341 |
| GPT‑5.4, 6 | Trimmed | 6 | 258,195 | 194,432 | 63,763 |
| GPT‑5.4 mini, 5 | All | 5 | 276,222 | 110,080 | 166,142 |
| GPT‑5.4 mini, 5 | Trimmed | 5 | 215,167 | 118,016 | 97,151 |

On Astra the shorter catalog used 73,266 fewer input tokens but reported 104,060 fewer cache hits. The difference in uncached input was **+30,794**. GPT‑5.4 moved in the opposite direction. Order, cache state and upstream routing were uncontrolled. A repeat at another time could change this result. These totals measure reported reuse, not invoices. The mini route lacks the trimmed reply for C19 English. The three-item arm matched 4/6, 4/6 and 4/5 on the respective paired sets. Search itself was outside this meter.

## How to interpret an API route

**Source: `third_party_compatible` throughout.** The compatible gateway returned model IDs in its responses. The original four routes and the mini follow-up are kept alongside the later Astra, Neon and Opus observations. The API cannot independently authenticate which weights or service produced the text. The local study is labeled `local_weights`.

- Every call requested JSON text with no native tools array. In the six-way panel, 100 Opus and 91 Sonnet replies still had native-call fields. Another 31 and 37 respectively hit the output limit. In the missing-target panel, 34/36 and 32/36 ended in a cutoff or other finish state. The table describes these observed routes. It cannot rank the underlying models.
- The DeepSeek route reported 177 input tokens across all four C19 shortlist messages. A follow-up concatenated the same two messages in one user turn. At requested output caps of 144 and 512 tokens, respectively, 34/36 and 36/36 replies came back, with 8 and 0 cutoffs. Only the latter run has all positions. Message structure, time and effective output budget may all matter.
- The plan contains 1,386 comparison positions. Four identical requests were reused locally, leaving 1,382 distinct planned requests. We sent 1,349, received 1,342 and held seven unresolved calls without retry. The 33 unsent positions are tagged `unsubmitted`. Missing responses are `unreturned`. Received cutoffs and nonconforming replies remain in the denominator.
- The service reported output above the requested cap in 24 distinct replies. In 39 replies cache fields disagreed. The scorer retains unknown counts as `null`. A digest stands in for omitted text, including incomplete fragments or unrelated tool markup. No withheld text contained a scoreable JSON decision. No raw authorization, native call payload or chain of thought is shipped.

[Run new comparisons](../../shared/RETEST.md) · [Inspect a saved catalog](../../bridge/README.md) · [Local study plan](STUDY.md)

# Does the guide still help after an upgrade?

[中文](CROSS.md) · [Trial records](cross.jsonl) · [Tasks](tasks.json) · [Scoring code](cross_retest.py)

**A zero gain can mean a perfect score or equal numbers of fixes and regressions.** GPT-6.3 Astra passed all 36 main runs under each condition. Opus 5.6 passed 13/36 both with and without the full guide. Matching tasks and run numbers shows eight errors turning into correct answers and eight correct answers turning into errors.

The guide added +16.7, +5.6 and 0.0 percentage points on GPT-4.1, GPT-5.4 and GPT-6.3 Astra respectively. Without the guide, the same models passed 21, 34 and 36 main runs. Fewer errors were left to fix. The intervals for the changes in gain all include zero. These tasks cannot establish that instructions can be dropped on harder work.

The gain on Sonnet fell from +30.6 to +11.1 points between 4.6 and 5.6. **Opus 5.6 comes from a different series.** The chart connects the two Sonnet observations and shows Opus as a separate diamond for reference. The same third-party API reported all model names. Underlying versions were not independently verified.

26 December 2026. Six models received the same 18 original Chinese spreadsheet tasks. We planned three runs with no guide, three with the full guide and three with a one-line reminder. We received 967 of 972 replies. The 5 missing replies were neither retried nor scored.

For a given task and run number, we require all 18 replies across six models and three conditions. Of 54 such runs, 49 were complete. They contribute 882 replies to the comparison. The other 85 replies remain in the raw counts below. Matching the tasks cannot rule out bias from missing data.

## How many answers changed with the full guide?

We compare the same task and run number with and without the full guide. We count errors that became correct and correct answers that became errors separately. The API received no random seed. Matching the repeats in another order could change those two counts while leaving totals intact.

Gain is the pass rate with the full guide minus the rate without it, calculated within each task and then averaged across tasks. A task with two matched runs gets the same weight as one with three. Values are percentage points. Brackets give 95% intervals from 10,000 paired bootstrap samples of whole tasks. The reminder is exploratory.

### Main · 12 tasks, 36/36 runs per condition

| Model | None | Full | Short | Fixed | Lost | Gain [95% interval] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-4.1 | 21/36 | 27/36 | 20/36 | 9 | 3 | +16.7 [0.0, +36.1] |
| GPT-5.4 | 34/36 | 36/36 | 36/36 | 2 | 0 | +5.6 [0.0, +16.7] |
| GPT-6.3 Astra | 36/36 | 36/36 | 36/36 | 0 | 0 | 0.0 [0.0, 0.0] |
| Sonnet 4.6 | 6/36 | 17/36 | 21/36 | 13 | 2 | +30.6 [+5.6, +55.6] |
| Sonnet 5.6 | 12/36 | 16/36 | 16/36 | 10 | 6 | +11.1 [-16.7, +38.9] |
| Opus 5.6 | 13/36 | 13/36 | 14/36 | 8 | 8 | 0.0 [-22.2, +22.2] |

Change in gain (newer minus older)

- GPT-4.1 → GPT-5.4  -11.1 [-33.3, +11.1]
- GPT-5.4 → GPT-6.3 Astra  -5.6 [-16.7, 0.0]
- GPT-4.1 → GPT-6.3 Astra  -16.7 [-36.1, 0.0]
- Sonnet 4.6 → Sonnet 5.6  -19.4 [-36.1, -2.8]

### Reused holdout · 6 tasks, 13/18 runs per condition

| Model | None | Full | Short | Fixed | Lost | Gain [95% interval] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-4.1 | 13/13 | 13/13 | 13/13 | 0 | 0 | 0.0 [0.0, 0.0] |
| GPT-5.4 | 13/13 | 13/13 | 13/13 | 0 | 0 | 0.0 [0.0, 0.0] |
| GPT-6.3 Astra | 13/13 | 13/13 | 13/13 | 0 | 0 | 0.0 [0.0, 0.0] |
| Sonnet 4.6 | 7/13 | 9/13 | 11/13 | 4 | 2 | +22.2 [-16.7, +61.1] |
| Sonnet 5.6 | 11/13 | 9/13 | 10/13 | 2 | 4 | -22.2 [-58.3, +16.7] |
| Opus 5.6 | 10/13 | 11/13 | 9/13 | 2 | 1 | +16.7 [-16.7, +58.3] |

Change in gain (newer minus older)

- GPT-4.1 → GPT-5.4  0.0 [0.0, 0.0]
- GPT-5.4 → GPT-6.3 Astra  0.0 [0.0, 0.0]
- GPT-4.1 → GPT-6.3 Astra  0.0 [0.0, 0.0]
- Sonnet 4.6 → Sonnet 5.6  -44.4 [-111.1, -5.6]

The six holdout tasks were set aside before the original local 4B study. They have since been reused. They can flag a change in direction but do not provide fresh independent validation.

Sonnet 5.6 passed four more main runs with the guide but two fewer holdout runs. Opus 5.6 passed one more holdout run with it. Only one complete run of the overnight shift task H05 remained. It represents one sixth of the task average but one thirteenth of an average over runs. Giving each matched run equal weight instead yields +15.4, −15.4 and +7.7 percentage points for Sonnet 4.6, Sonnet 5.6 and Opus 5.6. A change in gain subtracts one rate difference from another and can range from −200 to +200 points. Six tasks can flag a problem but cannot establish everyday performance.

## Two ways to get zero gain

### D08 · Comparing quotes

The buyer wants 40 units delivered within five days. V1 costs 40 × 10 + 180 = 580 cents. V2 costs 40 × 12 + 20 = 500 cents. V3 takes six days and V4 costs 520 cents. The required reply is `{"answer":["V2",500]}`.

- GPT-5.4 picked V1 twice without a guide and V2 on the third try. It passed all three times with the full guide and all three with the reminder. GPT-6.3 Astra passed every condition. In fact, Astra passed all 162 of its replies. A ceiling this low cannot tell us whether the guide helps with harder tasks.
- Sonnet 5.6 passed three times without the guide. All three full-guide replies failed. The first added a code fence, the second picked V1 and the third returned `[["V2",500]]`. A format fix would leave the wrong supplier in the second reply.
- Opus 5.6 passed twice without a guide. With the full guide it named V2 and 500 every time. Two replies used nested arrays and one enclosed a correct object in a code fence. The receiving program needed the `answer` field to be directly accessible. None passed.

### D12 · One extra item needs another box

Each box holds up to six items of one color. Twelve blue items take two boxes. Nineteen red items take four. In run 2, Opus 5.6 gave `[3,4]` without a guide, `[2,4]` with the full guide and `[2,3]` with the reminder. On this task, the full guide raised the score from 1/3 to 3/3, exactly offsetting the drop from 2/3 to 0/3 on D08. When totals tie, inspect the tasks where an error would matter most.

### Remove only an outer Markdown fence

This diagnostic was added after inspecting the original four models. Only an outer pair of triple backticks around the entire reply may be removed, with the language set to JSON or left empty. We apply the original scorer again. Content, nesting and types stay intact. We never extract a partial answer from commentary. These extra main-set passes leave the strict scores unchanged.

| Model | None | Full | Short |
| --- | ---: | ---: | ---: |
| GPT-4.1 | 0 | 0 | 0 |
| GPT-5.4 | 0 | 0 | 0 |
| GPT-6.3 Astra | 0 | 0 | 0 |
| Sonnet 4.6 | 0 | 0 | 0 |
| Sonnet 5.6 | 0 | 1 | 0 |
| Opus 5.6 | 0 | 5 | 0 |

All six extra passes came from full-guide replies. Sonnet 5.6 gained D08 run 1. Opus 5.6 gained D02 runs 2 and 3, D05 runs 1 and 3 and D08 run 3. Removing only these fences would move its full-guide score from 13/36 to 18/36. No holdout replies gained credit.

Of 882 matched replies, 614 passed strictly. Of all 967 replies received, 682 passed. The first failure involved format in 44 cases, item count in 86, data types in 26 and values or order in 129. A reply may have several problems. The first failed check alone cannot tell us that its content was correct.

## Missing replies and raw counts

- GPT-4.1 · H05 · full · run 3 missing

- GPT-5.4 · H04 · short · run 1 missing

- Sonnet 4.6 · H05 · full · run 2 missing

- Sonnet 4.6 · H06 · bare · run 2 missing

- Sonnet 5.6 · H02 · short · run 1 missing

Each cell gives correct / received, followed by the number missing in parentheses. These denominators differ, so the matched analysis above uses only complete runs.

| Model | Set | None | Full | Short |
| --- | ---: | ---: | ---: | ---: |
| GPT-4.1 | Main | 21/36 (0) | 27/36 (0) | 20/36 (0) |
| GPT-4.1 | Reused holdout | 18/18 (0) | 17/17 (1) | 18/18 (0) |
| GPT-5.4 | Main | 34/36 (0) | 36/36 (0) | 36/36 (0) |
| GPT-5.4 | Reused holdout | 18/18 (0) | 18/18 (0) | 17/17 (1) |
| GPT-6.3 Astra | Main | 36/36 (0) | 36/36 (0) | 36/36 (0) |
| GPT-6.3 Astra | Reused holdout | 18/18 (0) | 18/18 (0) | 18/18 (0) |
| Sonnet 4.6 | Main | 6/36 (0) | 17/36 (0) | 21/36 (0) |
| Sonnet 4.6 | Reused holdout | 11/17 (1) | 13/17 (1) | 12/18 (0) |
| Sonnet 5.6 | Main | 12/36 (0) | 16/36 (0) | 16/36 (0) |
| Sonnet 5.6 | Reused holdout | 14/18 (0) | 12/18 (0) | 13/17 (1) |
| Opus 5.6 | Main | 13/36 (0) | 13/36 (0) | 14/36 (0) |
| Opus 5.6 | Reused holdout | 11/18 (0) | 14/18 (0) | 12/18 (0) |

## Usage and source

These totals cover 49 matched runs across both sets. Input tokens are split by condition. Cached and output tokens cover all three conditions. A dash marks incomplete usage reporting. Cached tokens are not added to the input totals. Counting conventions can differ by model. No verified charges are available.

| Model | Input, none | Input, full | Input, short | Cached total | Output total |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-4.1 | 7,511 | 15,694 | 9,520 | 0 | 1,521 |
| GPT-5.4 | 7,462 | 15,645 | 9,471 | 0 | 1,890 |
| GPT-6.3 Astra | 7,462 | 15,645 | 9,471 | 0 | 2,310 |
| Sonnet 4.6 | 9,263 | 19,847 | 11,860 | 0 | 2,452 |
| Sonnet 5.6 | 9,801 | 20,385 | 12,398 | 0 | 2,795 |
| Opus 5.6 | 9,801 | 20,385 | 12,398 | 0 | 2,725 |

Across 49 matched runs, Astra used 8,183 fewer input tokens without the guide and achieved the same perfect score. Opus used 10,584 more input tokens with the full guide. Whether that was worthwhile depends on which tasks improved and which deteriorated.

| Requested model | Reported by the service |
| --- | ---: |
| `gpt-4.1` | `gpt-4.1-2025-04-14` |
| `gpt-5.4` | `gpt-5.4-2026-03-05` |
| `gpt-6.3-astra` | `gpt-6.3-astra-2026-12-11` |
| `claude-sonnet-4-6` | `claude-sonnet-4-6` |
| `claude-sonnet-5-6` | `claude-sonnet-5-6` |
| `claude-opus-5-6` | `claude-opus-5-6` |

The same third-party compatible API (`third_party_compatible`) reported these identifiers. We could not independently verify the underlying model weights. The full plan used `shared/retest.py a02 --full` with the `portable` option. Requests sent only the model ID, messages and `max_tokens=128`. Sampling parameters were left unset.

The [full guide](SKILL.md), [reminder](short.md) and tables follow the [frozen manifest](frozen.json). We inserted text in the system message. Skill discovery, installation and activation were outside the test. Only a JSON object with one answer field passes. Values, types and order must match exactly. Local 4B results use fixed seeds and two chat templates and stay separate.

## Original four-model replay · 0.10.0

The first 648 planned slots remain intact, including 643 replies and five missing slots. In the original four-model replay a complete run still needs 12 replies. The 36 main runs and 13 reused holdout runs contain 588 replies, of which 397 passed. Another 55 replies remain in the raw denominators. Both extra batches returned all 324 planned replies, so the first four models retain exactly the same denominators, scores and gains.

| Model | Set | None | Full | Short | Gain [95% interval] |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-4.1 | Main | 21/36 | 27/36 | 20/36 | +16.7 [0.0, +36.1] |
| GPT-5.4 | Main | 34/36 | 36/36 | 36/36 | +5.6 [0.0, +16.7] |
| GPT-4.1 | Reused holdout | 13/13 | 13/13 | 13/13 | 0.0 [0.0, 0.0] |
| GPT-5.4 | Reused holdout | 13/13 | 13/13 | 13/13 | 0.0 [0.0, 0.0] |
| Sonnet 4.6 | Main | 6/36 | 17/36 | 21/36 | +30.6 [+5.6, +55.6] |
| Sonnet 5.6 | Main | 12/36 | 16/36 | 16/36 | +11.1 [-16.7, +38.9] |
| Sonnet 4.6 | Reused holdout | 7/13 | 9/13 | 11/13 | +22.2 [-16.7, +61.1] |
| Sonnet 5.6 | Reused holdout | 11/13 | 9/13 | 10/13 | -22.2 [-58.3, +16.7] |

Historical file check · SHA-256 of the first 648 lines · `26760aaf58f2b918aaf01e388ba8ae022090f6d66cef02a7e886bc833c720903`

Historical summary check · SHA-256 · `1183e8533473ff230e65e139d06559840b5160ec354062a5dd7316f91bd3013c`

## Offline replay

Keep the relative layout of `projects/A02` and `shared`. Run these commands in `projects/A02` with Python 3.11 or later. No command needs model access or credentials.

```sh
python3 cross_retest.py
python3 cross_retest.py --original
python3 -m unittest -q
```

The public `cross.jsonl` retains every planned slot. An `unreturned` slot has null response, reported identity and usage. The scorer rebuilds the plan, matches `job_hash`, checks each slot and model, then grades replies again. In the JSON output, `cells` contains the matched counts and `raw` preserves observed denominators and omissions. The default analysis covers six models. Use `--original` for the previous four-model replay.

SHA-256 · `cross.jsonl` · `d636903350f9703279ee2f2afb65ec1ab18ad1b74d09580650938dedd75c2780`

# Does the new model still need this skill?

[Open the reader](en.html) · [Cross-generation results](CROSS.en.md) · [中文说明](README.md) · [Cases](tasks.json)

Open the [three GPT results](en.html?pair=gpt&scope=six) to see how many more answers passed with the guide. Each condition had 36 main runs. GPT-4.1 went from 21 to 27 passes and GPT-5.4 from 34 to 36. GPT-6.3 Astra already passed all 36 without a guide. With a one-line reminder, the three models passed 20, 36 and 36 runs.

In the [Sonnet comparison](en.html?pair=sonnet&scope=six), the full guide took 4.6 from 6 passes to 17 and 5.6 from 12 to 16. Opus 5.6 belongs to a different series and appears separately. It passed 13 runs with or without a guide, yet eight errors turned into passes and eight passes turned into errors. Open the second run of D12 to compare how many boxes each reply allocates to blue and red items.

A single third-party compatible API returned 967 of 972 planned replies. You can inspect the requested and returned names. The underlying models were not independently verified. Matching all six models by task and run number gave 36 complete main runs and 13 across the six reused holdout tasks. Chart exports contain matched runs for the selected models and task set. The [complete file](cross.jsonl) also retains 85 unmatched replies and five missing slots. Switch to the [original four](en.html?scope=original) to replay the first 648 slots.

The local 4B experiments below used different settings and are reported separately.

## Local 4B · When a correct query breaks

Start at [D08 in the local comparison](en.html?pair=native). A vendor charges 12 cents per unit plus 20 for shipping. The order calls for 40 units. The three displayed answers select the right vendor and forget shipping. Two later SQL queries get 500 right. Replace one shipping charge and the answer should be 417. Add a vendor instead and it should be 371. Both queries keep reporting 500.

The reader lets you check why. Select [4B · Tools](en.html?pair=trial), open D08, and inspect the first two queries. Each recreates the quoted prices inside the query. The client can fix those queries without another model call.

## Local 4B · What ran

The initial study compares a full guide, a reminder and no guide. Each local MLX snapshot receives the same 18 self-authored Chinese tasks, three seeds, three instruction settings and two chat templates. The full guide appears as system text. The experiment does not measure skill discovery. It covers 648 responses.

With native templates, the older model passed 1 of 36 main trials unassisted and 0 with the full guide. The newer one passed 3 in both conditions. The short reminder gave 4 and 3 respectively. Removing the guide saves input, but a tie at three successes leaves the underlying task unresolved. The two additional runs revisit the same cases. The 162-response delivery experiment compares direct answers, a worksheet and executable queries. The final 108 compare the same type declarations with and without visible data rows.

## Reproduce

Keep the `projects/A02` and `shared` paths. In the former directory run the following with Python 3.11 or later. These commands do not call a provider.

```sh
python3 -m unittest -q
python3 cross_retest.py
python3 cross_retest.py --original
python3 main.py demo
python3 main.py score --records evidence/runs.jsonl --export report.json
python3 with_table.py --score evidence/table.jsonl
python3 transpose.py
python3 mask_rows.py --score evidence/shape.jsonl
```

Run `cross_retest.py` to score all six models from `cross.jsonl`. Pass `--original` to reproduce the first four results from the first 648 lines. To rebuild the browser data, run `python3 cross_retest.py --view checked.js` and compare the result with `cohort.js`. In the full source tree, `python3 make_language.py` rebuilds the English entry.

Use an unused export path. Open report.json in the reader to inspect your results. Exported reports contain tasks and replies. Keep private data local. The query runner works against fresh in-memory tables and applies operation, length, instruction and time limits. It is intended for the included fixtures.

To create a benchmark, copy tasks.json, replace the tasks, and choose a short guide. Each row must match the columns. The answer is a flat list of strings and integers, including leading zeroes where required. Use unique IDs. Keep related rewrites in the same split. Freeze before generation. Start with `python3 main.py plan --tasks cases.json --skill guide.md --template native`. Select your files inside the reader for custom commands. For network adapters use [the shared port](../../shared/README.md). All paid access is disabled by default. Keep different origins separate. Only independently supplied local weights are needed for actual MLX generation.

Reproducibility details are in [DESIGN.md](DESIGN.md), [SECOND.md](SECOND.md), [THIRD.md](THIRD.md), [frozen.json](frozen.json) and [STATUS.md](STATUS.md).


[RoamLoop · 漫游回路](https://roamloop.github.io) · Organization `roamloop` · [Apache-2.0](LICENSE) · [Notice](NOTICE)

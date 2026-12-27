# See what the model saw · 重放一次选错工具的过程

[Interactive report · 交互报告](report.html) · [Original plan · 主试验](STUDY.md) · [Wider search · 补测](BREADTH.md) · [Pinned sources · 版本](environment/README.md)

这页复算本机 4B。新增的 [七条兼容通道复测](COMPATIBLE.md) 独立计数。运行 `python3 -IB studies/definitions/readout.py --panel trap` 可重放同一组三个候选在不同通道上的回答。

## 1　Read the recorded requests · 只看存档

From the extracted source root, use Python 3.11 or later. The following commands have no install step, provider call or model download.

解压后在源码根目录执行。只用 Python 3.11 以上的标准库。第一行重算五组结果并显示读表请求。第二行只改计费假设。第三行显示两种语言的原始候选。

```sh
python3 -IB studies/definitions/replay.py
python3 -IB studies/definitions/replay.py --cached 0.001 --output-price 1
python3 -IB studies/definitions/rank_replay.py --case C15
```

In C19, the English task asked for the structure of the Plan worksheet in budget.xlsx. The model searched for `budget.xlsx sheet structure`. FastMCP supplied `set_workbook_settings`, `delete_image` and `delete_sheet`. The model was asked to choose one tool. It picked `delete_image` and supplied a valid request. The harness recorded that request. No business method ran. With a wider slate, `describe_sheet` ranked eighth and the model chose it.

C19 的提示要求从候选中选一个工具，只允许搜一次。模型填出的删图参数符合输入规则。第八名才是读表工具。补测增加了候选数，也把提示中的候选上限改为十。没有删图，没有连接真实工作簿。若允许放弃或再搜一次，结果可能改变。

| Method / 方法 | Target available / 候选有目标 | Right name / 名字对 | Right name + valid / 名字对且格式通过 | Matches / 请求符合目标 | Input + output / 含复用输入 |
|---|---:|---:|---:|---:|---:|
| Full / 完整 | 96 | 81 | 77 | 59 | 5,265,223 |
| Trim / 精简 | 96 | 85 | 78 | 69 | 4,142,827 |
| Names / 名字 | 44 | 42 | 42 | 37 | 164,106 |
| Search 3 / 搜三项 | 76 | 70 | 70 | 62 | 154,223 |
| Names + search / 名字加搜索 | 77 | 72 | 70 | 64 | 316,663 |
| Search 10 / 同词补测 | 90 | 78 | 78 | 66 | 340,676 |

Each row covers 24 constructed tasks, each in English and Chinese with two catalog orders. These are repeated observations. The 12 pinned packages supplied 205 names. Expected answers target 24 names in 10 packages. One local model, Qwen3-4B-Instruct-2507 in MLX 4-bit, used greedy decoding. No retries. Input validation counts in the table require the intended name. In Search 3 there were 92 recorded requests, all schema-valid for their chosen tools. Of these, 22 picked a different name and 8 gave different arguments. Four attempts had no eligible recorded request.

12 个包提供了 205 条不同的定义，答案覆盖其中 10 个包的 24 个工具。24 道构造题分别用两种语言、两种目录顺序重复。搜三项时，92 条已记录的请求都符合所选工具的输入规则。其中 22 条选错工具，8 条选对工具却给错了参数，另有 4 次没有形成可记录请求。表中的命中要求名称、参数都与目标一致，比较时补齐可选默认值，并忽略两个指定列表的次序。

**Wider search.** We chose ten after seeing where the target ranked. We kept each original query and repeated 94 selection turns. Two slates were unchanged. Relative to three candidates, eight observations gained a match and four lost one. This exploratory comparison shares its tasks with the main experiment.

**补测。** 查过排名后才选十项。沿用 96 条查询，重复 94 次选择，其余两次沿用原答。多答对 8 次，也新错 4 次。请用另一批任务检验这个选择。

## 2　Two prices and two tokenizers · 两个临界点

Static views use `o200k_base` on dense JSON. The model log uses the local model tokenizer and counts every generation. The projection keeps name, available description and input schema. Removing 204 unreachable top-level entries in `$defs` from 24 Notion definitions cut the view from **55,173 to 42,962** tokens. Other packages contributed no savings here. Across [7,977 tested instances](records/contract.json), input validation decisions were unchanged. Keep the full source for other fields and any use beyond the projection. The model changed 11 misses to matches and one match to a miss.

静态清单和实际推理分开计数。删除项集中在这一个版本的 Notion 包。7,977 个测试输入上，新旧校验结果一致。没有穷举所有输入，也没有验证整个输出契约。另有 [1,036 个删规则反例](records/changes.tsv)，刻意移除一项约束就会让原被拒绝的参数通过。它们说明保留规则的理由，未发现上游业务故障。

Give each fresh input token a cost of 1. Let `r` be the fraction charged on actually reused input tokens and `q` the multiplier for outputs. Calculated units are `input − reused + r × reused + q × output`.

| Method | Fresh input / 新输入 | Reused / 复用 | Output / 输出 | r = 0, q = 1 | r = 0.001, q = 1 |
|---|---:|---:|---:|---:|---:|
| Trim | 88,623 | 4,051,917 | 2,287 | 90,910 | 94,961.92 |
| Search 3 | 88,474 | 61,968 | 3,781 | 92,255 | 92,316.97 |

With equal input and output rates, **total** cost ties at `r ≈ 0.033710%`. Divide the two totals by 69 and 62 respectively and the tie moves to **0.295281% per match**. These figures use observed local prefix sharing between consecutive tasks in the same arm and order. They are sensitive to prompt changes, cache lifetime and session boundaries. They are not a hosted API invoice.

复用价格占新输入价格的比例，与缓存命中率是两个量。复用免费、输入输出同价时精简目录略省。若复用输入收原价的千分之一，搜索的总量更低，精简目录平均每个命中仍更省。原始分词计数按生成日志保留。独立重分词核对了 729 次输入及前缀，输出有 3 次从文本回算各少 1 个 token，未保存原输出 token ID。

## 3　Where Chinese helped · 中文找回了哪两项

`rank_replay.py` independently counts membership in the first three recorded results from the **original user wording** and a local keyword ranker. No model rewrites the query. The FastMCP study above uses generated English search terms and a different index. Only compare languages within a method.

| English only / 仅英文 | Chinese only / 仅中文 | Both / 都有 | Neither / 都无 |
|---:|---:|---:|---:|
| 14 | 2 | 8 | 0 |

英文 22/24，中文 10/24。查单个 Notion 用户的 C02 和看 Git 未暂存改动的 C15 只有中文在前三名找到目标。中文有 6 题没有任何候选。C19 的英文原句直接检索排第 3，改写后用另一个检索器排第 8。英文和中文题面是事先写好的两种说法，并非在线翻译。

Taking both top-three lists together covers all 24 but can expose up to six names. In a post-hoc check, alternating names from the two saved lists and stopping at three distinct tools yields 21/24 in either starting order. An extra retrieval can help coverage while still displacing a good match if the display budget is fixed. The query pair is provided in advance. No new model selection was measured for this comparison.

## 4　Recount, recapture, regenerate · 逐级复现

From the study directory, the first block uses recorded schemas' verdicts and compares the regenerated score objects to the checked-in tables. The built page check compares HTML bytes.

```sh
cd studies/definitions
python3 -IB score_routes.py
python3 -IB breadth.py
python3 -IB build_report.py --check
```

To recompute input validation and the static measurements, follow [environment/README.md](environment/README.md) on a matching host. The first build downloads public dependencies. Each server starts with the network disabled for discovery. Keep `work` in the same shell. Then run the following from the same study directory.

```sh
CAPTURE="$work/run/capture"
python3 -IB score_routes.py --capture "$CAPTURE"
python3 -IB breadth.py --capture "$CAPTURE"
```

如要重新推理，另备已有本地权重和 MLX 环境。对应版本和摘要见 [search-forward.jsonl 第一行](records/responses/search-forward.jsonl)。下列指令只写到新目录。补测始终沿用存档搜索词。模型运行需要相应设备，默认离线验收不执行这组命令。

To repeat inference, supply `MLX_PYTHON` and `WEIGHTS` pointing to the prepared interpreter and the local model directory. The original run used mlx 0.32.5, mlx-lm 0.32.2, transformers 5.27.1 and tokenizers 0.23.3. Build the optional CodeMode environment with `--with-code`. The result can vary by runtime. Keep new results separate. The breadth comparison uses the archived queries even after a new primary run.

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
CODE_PYTHON="$work/env/pycode/fm/bin/python"
"$MLX_PYTHON" -IB local_routes.py --weights "$WEIGHTS" --capture "$CAPTURE" --code-python "$CODE_PYTHON" --output "$work/new-responses"
python3 -IB score_routes.py --capture "$CAPTURE" --journals "$work/new-responses" --out "$work/new-scores"
"$MLX_PYTHON" -IB breadth.py --capture "$CAPTURE" --weights "$WEIGHTS" --code-python "$CODE_PYTHON" --out "$work/new-breadth"
```

Use the [optional API guide](../../shared/RETEST.md) for the separate six-candidate test. Each task contains its intended answer among those candidates, unlike the 205-way discovery study. The browser and CLI can check your own catalog locally. The commands above never run an upstream business method.

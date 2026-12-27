# 模型升级，还要装这个 Skill 吗？

[打开对比页](index.html) · [跨代报告](CROSS.md) · [English](README.en.md) · [输入表](tasks.json) · [指南](SKILL.md)

打开 [GPT 三点曲线](index.html?pair=gpt&scope=six)，看完整指南还能多答对几次。主测每种条件各 36 次，GPT-4.1 从 21 次到 27 次，GPT-5.4 从 34 次到 36 次，GPT-6.3 Astra 不加指南也全对。换成一句短提醒，三者分别答对 20、36、36 次。

在 [Sonnet 对照页](index.html?pair=sonnet&scope=six)，完整指南让 4.6 从 6 次到 17 次，5.6 从 12 次到 16 次。图中单列的 Opus 5.6 来自另一系列。它加不加指南都答对 13 次，但有 8 次改对，也有 8 次改错。点开 D12 第 2 次，比较三份答卷里蓝、红两色各需要几箱。

同一个第三方兼容接口共返回 967 份答卷，计划 972 份。请求名和返回名可查，底层模型未经独立核实。按同一道题、同一次重复配对，六个模型在主测有 36 组完整对照，在曾经留出的六题里有 13 组。导出当前图表时只保留所选模型和题集的完整对照。[全部记录](cross.jsonl)还保留 85 份未配平的答卷和 5 个缺测位置。可切回[原四模型](index.html?scope=original)，重看最初 648 个位置的结果。

本地 4B 实验使用不同参数，结果分开展示。

## 本地 4B · 为什么换张表就错了

买 40 件，运费 20 分。选对了商家，漏算了运费。换成写查询，两次拿到了正确的 500 分。接着改了报价，最低价变成 417 分，两条查询还在说 500。

在页面选 [4B · 工具](index.html?pair=trial)，打开 D08。看第 1、2 次的查询开头，就知道为什么了。它把四家店的原价抄进了 SQL，替代了会变的表。把下面这条交给同一执行器，原表、改一行、加一家会依次返回 V2 500、V1 417、V5 371。

```sql
SELECT 代号, 单价分 * 40 + 运费分 AS 总价
FROM t WHERE 天数 <= 5 ORDER BY 总价, 代号 LIMIT 1
```

## 本地 4B · 两个版本怎么读

18 道自制中文工作表，12 题主测，6 题首次留出。每题三次。两份本地 4 bit 权重各用自己的聊天模板。这里的 Skill 是一段直接注入的[指南文本](SKILL.md)，没有插件装载、检索或额外程序。

| 主测 | 不加指南 | 完整指南 | 一句提醒 |
|---|---:|---:|---:|
| Qwen3 4B | 1/36 | 0/36 | 4/36 |
| Qwen3 4B Instruct 2507 | 3/36 | 3/36 | 3/36 |

新版前两组同分，单靠节省输入就推荐删除，会把低正确率的问题藏起来。先修任务。两版增益差约 +2.8 个百分点，按题重抽的区间为 0 至 +8.3 个百分点。换成完全相同的输入 token，新版三组全部未过。模型和聊天模板需要一起记。[首次设计](DESIGN.md)与[文件锁定单](frozen.json)保留最初判定规则。

本地另做了两轮。都沿用已见题，三轮共 648 + 162 + 108 条模型输出。这三轮没有使用商业 API。

| 新版，384 token 上限 | 主测 | 另六道 |
|---|---:|---:|
| 直接返回 JSON | 3/36 | 3/18 |
| 先列算式 | 5/36 | 5/18 |
| 交 SQLite 执行 | 5/36 | 0/18 |

[第二轮](SECOND.md)五条过关查询中三条在两张变表上都对。两条失败均来自 D08 的不同试次。把每条 SQL 当成新的独立业务样本会夸大证据。[第三轮](THIRD.md)另测给不给原始数据行。列类型与原表一起给时，主测三表全对 3/36，另六题 6/18。只给类型时分别为 3/36、2/18。不能据此推荐总是隐藏原表。

## 直接使用

网页双击即开，无网络和注册。读自己的题目时，答对、时间、改错与副作用按题显示。原始报告和命令留在本机。分享导出的结果前要看一遍，里面有自带的题目和原答。

完整源码保留 `projects/A02` 和 `shared` 的相对位置。下面命令在 `projects/A02` 内运行。重放内置结果只用 Python 3.11+ 标准库。建议使用干净空目录存储输出。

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

`cross_retest.py` 默认复算六模型，带 `--original` 时只重放前 648 行。

`score` 忽略记录中自报的分数，重新判题。打开网页，按「打开结果」选择生成的 report.json。网页复算配对差与聚合，重抽区间用 Python 版。结果文件只写新文件。`python3 make_view.py` 重建本地记录 data.js。`python3 cross_retest.py --view checked.js` 将第三方记录重算到新文件，内容应与 cohort.js 一致。完整源码可用 `python3 make_language.py` 重建英文入口。SQL 重算只对本项目自制记录运行，使用单次内存库和读权限、大小、指令数量限制。

## 改成自己的问题

复制 tasks.json 为 cases.json。每题标唯一 id、族名 family、题名 name、自然语言 ask、字符串列名 columns、二维表 rows、正确答案 answer。表格与答案只接受文本和整数。编号带零时请写成字符串。split 可用 main 或 holdout。一个业务的所有改写请放在同一组。另存自己的指南为 guide.md。

```sh
python3 main.py plan --tasks cases.json --skill guide.md --template native
python3 main.py fixture --tasks cases.json --skill guide.md --template native --records mock.jsonl
python3 main.py score --tasks cases.json --records mock.jsonl --export mock-report.json
```

fixture 是验算流程用的模拟回复，页面单列。用自己的指南时只比较空白与全文。若需第三栏，附加 `--short reminder.md`。要只跑一个本地版本，填写一个 `--snapshot-new`。同一份任务只改记录位置不会让真实模型变得更好。

### 在 Mac 上调用本地权重

[旧版](https://huggingface.co/mlx-community/Qwen3-4B-4bit)和[新版](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit)的固定版本见锁定单。权重需自备，包中没有模型。使用单文件 MLX 权重，运行时版本见 requirements-local.txt。内置原始实验可用下面命令复跑，目录需替换。

```sh
python3 main.py run --snapshot-old /path/to/old --snapshot-new /path/to/new --max-budget 0 --max-calls 648 --records local.jsonl
python3 main.py score --records local.jsonl --export local-report.json
python3 with_table.py --local-weights /path/to/new --max-budget 0 --max-calls 162 --out query.jsonl
python3 mask_rows.py --local-weights /path/to/new --max-budget 0 --max-calls 108 --out schema.jsonl
```

### 兼容服务

[共享适配器说明](../../shared/README.md)列出 BASE_URL、MODEL、API_KEY、显式代理、本机回环服务、来源和预算。网页上的命令仅预估。每轮单独留原始日志。下面用已存在的结果转换和评分，不发请求。

```sh
python3 api.py --max-calls 0 --max-budget 0
python3 api.py --old old-log.jsonl --new new-log.jsonl --export paired.jsonl
python3 main.py score --records paired.jsonl --export comparison.json
```

一个版本可省略 --old，缺失跨期数据不补零。每轮使用同一组题库和指南。若换了题，给 api.py 及 score 传对应 --tasks，生成和转换时都传同一个 --skill。网络重放不保留裸密钥。实际请求使用 `--live` 与已确认的单次、总金额和次数上限。重启请保留同一份缓存、日志与试次参数。需要本机无外部费用服务时，见适配器的 `--local-free`。

## 进一步复查

[数据及测试状态](STATUS.md) · [相邻工作](docs/sources.md) · [提出新题](CONTRIBUTING.md) · [更新记录](CHANGELOG.md)

首轮的不确定性来自题目数和小模型的低分。练习题可以解释个别错误，无法从这些数值推出某款商业模型的效果，也无法推算真实用户的节省。


[漫游回路 · RoamLoop](https://roamloop.github.io) · 组织 `roamloop` · [Apache-2.0](LICENSE) · [声明](NOTICE)

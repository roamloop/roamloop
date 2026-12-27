# 先试一题，再复测整轮 · Budgeted retests

在源码根目录用 Python 3.11+ 运行。A07 和 public 需要 Node.js。A07 还需 Poppler 的 `pdftotext` 和相邻 A01、A10 源文件。以下命令只预估，无需密钥，不打开账本，不连接模型。

```sh
python3 shared/retest.py a02
python3 shared/retest.py a07 --sample 2
python3 shared/retest.py a07 --schema --full
python3 shared/retest.py public --capture DIR --panel six --estimate
python3 shared/retest.py public --capture DIR --panel trap --full --estimate
python3 shared/retest.py public --capture DIR --panel long --full --estimate
python3 shared/retest.py public --capture DIR --panel relay --full --estimate
```

| 研究 | 默认首题 | `--full` | 读数 |
|---|---:|---:|---|
| A02 指南文本 | 9 条 | 18 题，162 条 | 空白、全文、短句各三次。分主测和留出，`full_minus_bare` 为按题平均通过率差 |
| A07 工具选择 | 8 条 | 40 题，320 条 | 全目录和检索各两种顺序，改说明前后配对。默认简写，`--schema` 另测完整参数表 |
| public · `six` | 6 条 | 24 题，144 条 | 每题固定 6 个候选，中英文各测完整定义、精简定义、仅名称三组。只判定请求，不执行工具 |
| public · `trap` | 4 条 | 7 题，36 条 | 9 份三项清单，分别移除或放回目标，配对强制选择与允许退出 |
| public · `long` | 3 条 | 6 题，18 条 | 完整 205 项、精简 205 项、固定前三项。实际缓存字段以响应为准 |
| public · `relay` | 8 条 | 7 题，72 条 | 同 9 份清单，将两段消息合成一段，输出上限 144 和 512 |

`--sample N` 按固定顺序选前 N 个完整案例。看 `scope`、`cases` 和 `full_cases`，小样本仅用于检查流程。A07 的 `choose` 和 `deliver` 分列选择与最终验收，`refusal` 单列应停止的任务。只使用随附合成题和通过清单校验的公开材料。保持源码与目录原样，勿放入客户数据、私人文件或凭据。

public 的 `DIR` 指向已有的本地采集目录。按 `studies/definitions/records/sources.json` 校验文件大小和 SHA-256，不自动下载。每题从 205 项定义中固定选出含目标的 6 项。整轮每组有 48 条，`strict_json`、`selected`、`task_match` 分别计格式正确、选对名称和参数也符合任务的条数。双语是同题复测，结果不能外推到全目录检索或实际交付。原始采集文件只留本机。远端 `--live` 会把提示里的材料发往所设端点，未获外发许可时只做估算、离线回放或确认无转发的本机测试。

仅需查看本次记录时，运行 `python3 -IB studies/definitions/readout.py` 和 `python3 -IB projects/A02/cross_retest.py`。两条都离线。`--original` 保留四组原始比较。`--panel six` 是公开清单的默认实验，其他三项单独选择。`--estimate`、`--live` 和离线重放互斥。实时预览只做文本目标评分，[发布复算](../studies/definitions/COMPATIBLE.md)另用固定清单核验参数。

## 限额与恢复

1. 先加 `--currency CNY --max-call-cost 0.01` 试算。这里的金额只作算术示例。`planned` 为本批请求数，`max_messages_bytes` 是最长消息数组的 UTF-8 字节数，`decode_ceiling` 是本批生成上限之和。字节不能直接折算为计费 token。未给单次上界时 `gross_ceiling_micros` 为 `null`。
2. 自行核准每次最贵输入、输出、推理、汇率及附加费，填入 `CALL_CAP`。同一账本从建立起的累计上限填入 `TOTAL_CAP`。两者都用整货币单位，最多六位小数。金额字段 `micros` 除以一百万才是整单位。账本限制本机预留，实际收费以服务方为准。无法确认上界时保持离线。
3. 仅在明确授权后，在本机进程环境中设置 `BASE_URL`、`MODEL` 和远端所需的 `API_KEY`。优先用固定快照名。密钥不得写进参数、脚本或报告。下例会在缺少缓存时发出请求。

```sh
python3 shared/retest.py a02 --live --currency CNY --max-budget "$TOTAL_CAP" --max-call-cost "$CALL_CAP" --max-calls 9
python3 shared/retest.py a02 --replay --currency CNY
```

- 扩至整轮时追加 `--full`，按预算调整或去掉可选的 `--max-calls`。程序先查本批全部缓存。缺额超过次数或累计剩余额度就整批停止。实际请求仍逐次原子预留。`new_ceiling_micros` 是执行前预计新增预留上界，`ledger` 是整库状态。保留同一缓存、币种、端点、模型名、生成字段和采样设置，试跑结果自动复用。
- 按需加 `--proxy http://127.0.0.1:7890` 或 `--proxy-env`。代理只用于远端 HTTPS，默认直连。回环服务仅接受独立的 `LOCAL_API_KEY`。确认没有上游费用时才用 `--live --local-free --max-budget 0`。旧字段可选 `--token-field max_tokens`。默认只发文本、模型和长度，`--api-options seeded` 另发采样参数，会形成不同请求。
- 默认使用[共享账本](README.md)和旁边按批次区分的 `*.private.jsonl`。可用 `--cache` 指定固定账本，`--out` 指定该批次独用的日志。两者包含原始回复，只留本机。中断后沿用原命令，已完成记录不会重发。`--replay` 使用同一 `BASE_URL`、`MODEL` 和完整缓存离线重算，无需密钥。遇到待核实的请求，保留预留并先对账，不删库、不换库重试。
- `source` 按目的地区分 `official`、`third_party_compatible`、`local_server`。本地直接加载的 `local_weights` 另行测量。第三方即使返回官方型号名称也保留第三方标签。日志分列 `model_requested`、`model_returned`、`model_body`、`model_header`。已知返回标识时加 `--expected-model ID`。缺失、正文与响应头冲突、多头互相冲突或批内变化时停止计分。别名背后的权重变化可能无法识别。不同租户、快照、来源和采样设置分别报告。
- `usage` 统计本批计分的全部回复，含缓存命中。输入和输出 token 各自只有在记录齐全时才求和，缺失时为 `null`，对应的 `*_rows` 给出有记录的条数。远端实际费用未知，`fee_micros` 留空。仅声明本机免费时记零。不要把同一缓存的多次回放用量相加计费。`status` 中截断和其他未完成回复保留在分母内，按失败计。传输失败或响应字段重复时保留预留并停止，不自动重试。

## English quick guide

Use `--panel six` (144 requests), `trap` (36), `long` (18), or `relay` (72) with `public --capture DIR --full --estimate`. The numbers are full panel sizes for one model before cache reuse. The compatible study records live under `studies/definitions/records/compatible`. In them, `unreturned` means an unresolved request and `unsubmitted` means the run stopped before that position. A missing or conflicting cache count is null. Treat token ceilings as requested limits and reserve for actual provider behavior.

Run the estimates above from the source root. A07 and public use Node.js. A07 also requires Poppler. Each sample keeps all comparisons for a case together. Use `--sample N` for a smoke test and `--full` for every case. A07 compact and `--schema` are separate runs. Use only synthetic tasks or verified captures. The public study needs an existing local capture matching the source manifest. It tests six fixed candidates per case, with 24 cases, two languages and three presentations. No tools run. Remote live mode sends prompt material to the endpoint and requires permission to share it.

Set `BASE_URL`, `MODEL` and remote `API_KEY` privately. New paid requests require `--live`, an explicit cumulative `--max-budget` and an all-in `--max-call-cost` in the same currency. One unit equals 1,000,000 micros. Reservations bound local spending decisions. Actual invoices can differ. Keep the same private cache and settings when extending a sample. Unresolved requests stay reserved. Use `--replay` offline with the same endpoint and model. Pin the reported ID with `--expected-model` when known. Missing, conflicting or changing IDs stop scoring. An endpoint label or reported ID cannot verify the underlying weights. The `usage` totals include cache hits. Incomplete totals remain null. Truncated and unfinished responses count as failures.

```sh
python3 -m unittest discover -s shared -p 'test_retest.py'
python3 -m unittest discover -s shared -p 'test_model_port.py'
python3 -m unittest discover -s shared -p 'test_transport.py'
```

测试只使用临时账本、模拟响应和本机回环服务。The checks use disposable ledgers and loopback fixtures only.

# 一个入口管住模型调用

离线页面在本机运行。`python3 -B -m unittest discover -s shared` 只访问临时数据库和本机回环测试服务。准备依赖见 [CI 说明](CI.md)。在线模型统一经 `model_port.py`。下面的命令从源码根目录执行。

## 先看数量

- `python3 -B shared/retest.py a02` 估算一题，默认 9 次。`python3 -B projects/A02/api.py` 列出同一个新模型上的全量 162 次计划。两者都不访问接口。
- `python3 -IB projects/A02/main.py demo` 从随附的 648 条历史记录重算两版模型、两种模板的结果。见 [A02 试验设计](../projects/A02/DESIGN.md)。
- `python3 -IB studies/definitions/replay.py` 重算 205 项目录上的五组试验和补测，使用单独的本机记录。自备权重复跑见[复现说明](../studies/definitions/REPLAY.md)。
- 需要对比新模型时先核对允许外发的样本与计费规则，再看[复测指引](RETEST.md)。

## 兼容端点

用进程环境变量 `BASE_URL`、`API_KEY`、`MODEL`。例如接口根地址可形如 `https://api.openai.com/v1` 或服务商的自定义 HTTPS API 前缀。根路径会追加 `/chat/completions`，已写完整路径也可。密钥只在真正要发出新请求时读取。不要放到浏览器、仓库、命令行参数、聊天或报告里。所有网页在无密钥时也能使用。

- 同一组输入、模型、地址、采样参数和重复编号命中本地缓存。换模型或换地址分开计。缓存保留回复正文和计量信息，不留请求正文、密钥或完整网关地址。默认保存于本机主目录下 `.cache/task-evidence/responses-v1.sqlite3`。请把它当作私有原始结果管理。批次文件同样只留在本机。
- 默认 `--max-budget 0` 且不开网络。远程付费新调用须启用 `--live`，给出正的 `--max-budget`、`--max-call-cost` 和可用凭据。`experiments.py` 的批量采集和手动付费工作流还须指定正的调用次数上限。`shared/retest.py` 命令行的 `--max-calls` 可选，限制本批未命中缓存的请求数。建议明确填写。金额按 `--currency` 的整货币单位，最多六位小数。预算是同一个缓存数据库从建立起的累计上限。例，预算 1.00，每次保留 0.03，最多 33 笔。重开进程不补额度。只把上限提高到确认的新总额。会命中哪些缓存不影响其他请求的预留。
- 单次预留必须覆盖服务商对本次输入、输出、推理、汇率和附加费用的上限。无法确定上限时保持离线。程序能硬性限制本机预留额。第三方服务如果擅自超价，只能再依靠服务端预付限额约束。实际金额未知留空，预留不会写成实付。不同币种分库，切勿通过换库来续跑。
- 同时启动多进程，提交前先在 SQLite 事务里独占最后一份额度。等待中断、服务端拒绝、超时或本地崩溃都留下待核实记录。同一请求停在该记录，不再发第二次。手动对账后可保留空缺。不要删除或回滚缓存、改变重复编号或给同一批次换路径后重发。无跨机去重保证。离线只读回放可用已有结果。供应商更换计费账号或租户时，单独规划授权与账本，禁止共用缓存。
- 默认只发模型、文本对话和生成上限。若网关只认旧字段，用 `--token-field max_tokens`。明确支持抽样参数时才用 `--api-options seeded`。两种口径分开报告。默认不跟随重定向，不转发浏览器登录状态，不执行工具、附件或第三方代码。
- `official` 只表示直接配置官方 HTTPS 主机与标准路径。`third_party_compatible` 表示兼容服务返回，记录请求名、回复里的模型名和允许读取的响应头。缺失或矛盾时留下原始状态，不作官方版本判断。`local_weights` 用权重校验值标识，不能与远程服务合并。`fixture` 和 `simulation` 用来验算机制，不列入模型结果。

参考 [Chat API](https://developers.openai.com/api/reference/overview)、[生成长度选项](https://developers.openai.com/api/reference/cli/resources/chat/subresources/completions/methods/create)、[服务商预算设置](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform) 和 [SQLite 事务](https://www.sqlite.org/lang_transaction.html)。兼容服务是否遵守用量和模型标识约定由该服务决定。

## 任务结果

`task-evidence.schema.json` 是可供程序检查的 1.0 结构。`evidence.validate` 补充跨字段校验。一次尝试有独立编号、任务和输入族、版本、约束、六段可观察状态、成本依据、耗时和文件路径。`null` 表示未观察，不能当成成功或失败。答对但没调用工具也可有自己的验收证据。曝光、赞助和实际收费在外部账中单列。

## 接入位置

| BASE_URL 示例 | 来源标签 | 备注 |
|---|---|---|
| `https://api.openai.com/v1` | `official` | [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/) |
| `https://api.deepseek.com` | `official` | [DeepSeek](https://api-docs.deepseek.com/)，默认 `/chat/completions`。显式 `/v1` 前缀也保留 |
| `https://generativelanguage.googleapis.com/v1beta/openai` | `official` | [Google 的兼容端](https://ai.google.dev/gemini-api/docs/openai) |
| `https://gateway.example/v1` | `third_party_compatible` | 自配中转或其他尚未列入的服务。不根据返回模型名推测来源 |
| `http://127.0.0.1:11434/v1` | `local_server` | [兼容本机服务](https://docs.ollama.com/openai)。明确的 localhost 固定为 IPv4 回环，也支持 [::1] |

官方端点核对 HTTPS、443、主机和完整对话路径。来源描述的是请求目标，不能证明模型权重身份。已知第三方在响应体或头中返回的标识单列。网络连接使用系统默认可信证书，不跟随跳转。代理是传输选项，不改变接口身份、费用预留和重复请求编号。升级前的既有缓存和待查预留仍会命中，保留历史原标签。

**走代理**时追加 `--proxy http://127.0.0.1:7890`，端口按本地配置替换。另一种写法是 `--proxy-env`，只在显式选择时读取 `HTTPS_PROXY`。两种方式都用 [HTTP CONNECT](https://docs.python.org/3/library/http.client.html#http.client.HTTPConnection.set_tunnel) 连接 HTTPS 目标。代理地址只支持不含账号、密码或路径的 HTTP 入口。TLS 对目标主机校验通过后才发送正文和凭据。代理能看到目标和流量时序。受信任的解密代理还可能读取内容。默认直连，回环地址跳过环境代理。

**用自己运行的模型服务**时仍需 `--live`。回环目标不发送云端 `API_KEY`，可选独立的 `LOCAL_API_KEY`。仅在确认该服务没有转付费用时才加 `--local-free --max-budget 0`。它和直接加载权重是两类证据。如本机端口是转付中转，按远端设置预算和单次上限。服务端是否实际转发无法从回环地址判断。本地声明的零调用费与硬件、时间成本分开。试测计划时不用上述选项。

`python3 -m unittest discover -s shared` 的网络集成测试只在本机绑定临时回环端口。若有 OpenSSL 命令，测试在临时目录生成一次性服务器证书，检查隧道的目标域名、错误证书、无自动重发和凭据隔离。不会安装根证书。

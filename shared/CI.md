# 手动核验和限额复测 · Manual verification and retests

两份 [核验模板](../.github/workflows/verify.yml.example) 与 [复测模板](../.github/workflows/retest.yml.example) 均未启用。只在审核过的独立源码仓库中使用，根目录应直接包含 `shared/`。需要哪一份，就在该仓库的 `.github/workflows/` 中另存为去掉 `.example` 后缀的文件。默认分支上的工作流只响应手动触发，没有定时任务。请勿上传工作区、账本、原始采集、凭据或私有排除词表。

- **核验** 在 GitHub 托管的 Ubuntu 上获取公开依赖，再隔离外网，用本机回环跑单测、打包后的命令行、Python 和 JS 两个 MCP 客户端及隐私检查。模型调用为零。运行器、流量等费用按账户规则计算。
- **复测** 默认预估 A02 首题，调用为零，无需密钥。可改选 A07 简写、完整参数表或公开定义的四类 public 复测。public 的预估也要私有运行器和本地校验通过的采集。先用下列命令在源码根目录自检。
- **付费** 仅在可配置独立审批的私有仓库、受保护的默认分支和专属自托管运行器上使用。先按下文建账、核价、配置环境并核准材料外发。只有明确打开 live、输入 APPROVE 和正数限额、通过审核后才能发请求。账本限制的是累计预留，账单硬上限还需服务商强制控费。发生中断先私下对账，勿重建、回滚或更换账本。

要完整跑下面三条命令，请准备 POSIX 环境、Python 3.11+、Node.js 22+ 和 Poppler 的 `pdftotext`。只做 A02 预估可以省去 Node.js 和 Poppler。

For all three commands use POSIX, Python 3.11+, Node.js 22+ and Poppler (`pdftotext`). The A02 estimate runs without Node.js or Poppler.

```sh
python3 -B -m unittest discover -s shared -p 'test_manual_retest.py'
python3 -EsB shared/manual_retest.py estimate
RETEST_STUDY=a07-schema RETEST_CASES=full python3 -EsB shared/manual_retest.py estimate
```

## Enable one reviewed template at a time

Use the source root containing `shared/`, `bridge/` and the projects for the chosen checks. A reduced source release can run the checks it ships. A study requires its own source files. Keep unrelated files and private state out of Git and review the checkout before enabling the template. Copy the chosen file under `.github/workflows/` to the same name without `.example`. On the default branch, use **Actions → Run workflow**. Neither template schedules work, uploads artifacts, publishes a package or restores a remote Actions cache.

Both templates use [manual dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch), read-only contents access and checkout without persisted credentials. Review updates to the pinned commits against [checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1), [setup-python v7.1.0](https://github.com/actions/setup-python/releases/tag/v7.1.0) and [setup-node v7.2.0](https://github.com/actions/setup-node/releases/tag/v7.2.0).

## Verify without a model

Use an x86-64 GitHub-hosted Ubuntu 24.04 VM. Preparation needs public GitHub, Ubuntu, PyPI and npm downloads. The template uses CPython 3.14 and Node 24 and prints the installed versions of Poppler, OpenSSL, iproute2 and util-linux. The runner image, distro updates and runtime patches can change. The [Python wheel lock](ci_deps/requirements.txt) includes [mcp 2.4.1](https://pypi.org/project/mcp/2.4.1/), Pillow and pypdf. It targets this Linux architecture and Python ABI. The [npm lock](ci_deps/package-lock.json) pins @modelcontextprotocol/sdk 1.32.3 and its dependency tree. Use a disposable venv and a separate npm project outside the checkout. Installation enforces wheel hashes and npm integrity checks and disables npm install scripts.

The check step enters a fresh Linux network namespace with only loopback up, drops privileges, clears the environment and runs the command below. This allows local HTTP and TLS fixtures. If isolation fails, the job stops. The network namespace does not sandbox untrusted code from local files and sockets. Keep this job on a disposable hosted runner. Actions usage and infrastructure can cost money even when model requests are zero.

```sh
python3 -B shared/maintain.py verify --sdk-python "$(command -v python3)" --sdk-node "$NODE_PROJECT"
```

For local use, activate the prepared venv first and set `NODE_PROJECT` to the absolute directory containing the installed `node_modules/`. This command alone does not create the Linux namespace. Check the templates locally with [actionlint](https://github.com/rhysd/actionlint/releases/tag/v1.7.12).

```sh
actionlint .github/workflows/verify.yml.example .github/workflows/retest.yml.example
```

## Estimate a retest

Leave `live` unchecked. Use `cases` for the first N complete cases or `full`. The plan reports request counts, the largest message array in UTF-8 bytes and generation ceilings. Price is unknown. A02 and A07 estimates use a hosted runner without model secrets or ledger access. The public study needs a protected runner even for estimates. Missing study sources or captures stop the job.

| Study | One case | Full | Required material |
| --- | ---: | ---: | --- |
| `a02` | 9 | 162 | Guide text and synthetic tasks |
| `a07` | 8 | 320 | Compact descriptions, A01 and A10 sources |
| `a07-schema` | 8 | 320 | Same cases with full parameter schemas |
| `public` / `six` | 6 | 144 | `studies/definitions` and local captures verified against its manifest |

Select `panel` in the manual template or set `RETEST_PANEL` for the private CLI. `six` is the default and the sole allowed setting for non-public studies. The optional `public` panels are `trap` (4 for one case, 36 total), `long` (3, 18), and `relay` (8, 72). Blank live approval always leaves the job offline or refuses a live request. No workflow is active in the distributed kit.

The default public panel uses six fixed candidates from 205 definitions on each of 24 tasks. Each task has two languages and three presentations. No upstream tools run. Review [study scope, scoring and cache behavior](RETEST.md) before comparing results.

## Provision private runs

1. Use a private repository with a protected default branch. Require review of the workflow, checked-out code and forwarded material. Create a [protected environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) named `reviewed-retest`. Restrict deployments to that branch, require an independent reviewer, prevent self-review and disable bypass. GitHub plan support varies. A YAML environment name alone does not configure approval. If these controls are unavailable, keep live disabled.
2. Restrict the [runner group](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access) named `reviewed-retest` to the reviewed private workflow and branch. Use one isolated self-hosted Linux x64 runner with durable local storage and a current Actions runner supporting Node 24 actions. Install Python 3.11+, Node 22+ and `pdftotext` on that host. Exclude other workloads, forks and pull requests. Limit outbound access to required Actions infrastructure and the approved provider or proxy. See [self-hosted runner risks](https://docs.github.com/en/actions/reference/security/secure-use#hardening-for-self-hosted-runners). Keep debug logging off.
3. For public estimates, set the environment secret `RETEST_CAPTURE_DIR` to a canonical absolute path outside the checkout and runner temp. Use the verified capture directory only. No automatic collection or downloads occur. For live public runs, confirm permission to send each included definition to the selected endpoint.
4. Before any live dispatch, provision the ledger once as the runner account on that host, outside Actions. Set `RETEST_STATE_DIR` privately to a new absolute directory whose parent already exists, outside the checkout and temporary storage. Preserve the whole directory on the same local filesystem. Record the returned identifier as the environment variable `RETEST_LEDGER_ID`.

```sh
umask 077
python3 -EsB shared/manual_retest.py init
```

Store the following in the protected environment only. Keep endpoint and credential values out of dispatch inputs, repository files, command arguments and logs.

| Setting | Meaning |
| --- | --- |
| Secrets `RETEST_STATE_DIR`, `BASE_URL`, `API_KEY` | Provisioned directory, approved remote HTTPS Chat Completions endpoint and a restricted API credential |
| Secrets `MODEL`, `EXPECTED_MODEL` | Exact requested ID and required reported ID. Prefer fixed snapshots. |
| Optional secret `RETEST_PROXY` | HTTP CONNECT proxy root without credentials, path or query. Empty uses a direct connection. |
| Variables `RETEST_LEDGER_ID`, `RETEST_CURRENCY` | Provisioned identifier and one currency per ledger, USD, CNY or EUR |
| Variables `RETEST_TOTAL_CAP`, `RETEST_CALL_CAP` | Approved lifetime reservation limit and conservative all-in upper bound per new call |
| Optional variable `RETEST_TOKEN_FIELD` | Defaults to `max_completion_tokens`. Use `max_tokens` only where required. |

## Authorize and reconcile

A paid run requires a fresh dispatch on that protected default branch, `live` checked, exact `APPROVE`, positive `max_calls` up to 320 and a positive cumulative `budget` at most `RETEST_TOTAL_CAP`. Review the exact commit, cases, destination, pricing, remaining ledger allowance and forwarding rights before approving. Both amounts use whole currency units with up to six decimals. Include all input, output, reasoning, fees and conversion costs. Use a provider-enforced limit for an invoice cap. If a defensible per-request ceiling is unavailable, stay in estimate mode.

Each batch checks all cache misses against both limits. Each new request reserves its ceiling atomically before sending. Completed matching requests are reused across dispatches. The ledger ID, private permissions and a separate process lock protect the persistent store. A missing ledger, changed ID or any unresolved reservation stops the next batch. After interruption, reconcile privately before proceeding. Do not use a fresh path, reset an existing ledger, restore stale state or retry an uncertain charge. A GitHub rerun of a private job is blocked.

Only aggregate scores, usage and reservation totals leave the runner through the adapter. Raw replies and journals stay private. Missing, conflicting or unexpected reported model IDs stop scoring. The destination label distinguishes recognized official endpoints and third-party compatible services. A matching reported ID cannot establish which weights were served. See [the transport and billing notes](README.md).

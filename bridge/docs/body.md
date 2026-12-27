# BodyAPI · 换件后还指得准吗？ / Does the pointer still hit after a remount?

[English](#english) · [MHS 公开资料 / Sources](#mhs)

把指针轴心向右移 4 mm，零位偏 4°。指向 15° 时，旧指令让针尖偏了 **7.41 mm**。只校角度，角差变为 0°，针尖仍偏 **4.00 mm**。把轴心位移也算进去，针尖误差降到 **0.88 mm**，进入 1.5 mm 容差。三个距离均来自新生成的合成图。

**只做本地仿真。** 没有串口、相机、设备发现、硬件指令或持久化校准。模型未验证力、热、动力学、实体精度或安全性。每次从独立初态开始。工具没有 MHS 驱动、认证或设备兼容性声明。

## 运行 / Run

在包含 `bin` 的目录运行，使用 Node.js 22+，无需安装 npm 依赖。所有工具都接受 `{}`。CLI 输出 JSON。MCP 的 `tools/list` 给出参数类型、默认值与范围，`tools/call` 的 `arguments` 与 CLI 的 JSON 相同。请用 `--json` 后的对象或示例中的内容，工具参数不接受路径、设备地址、图片或代码。

From the directory containing `bin`, run the following commands with Node.js 22+. No npm dependencies are needed. Each tool accepts `{}`. CLI results are JSON. In MCP, inspect `tools/list` for field types, defaults and bounds. Pass the same JSON as `arguments` in `tools/call`.

```sh
node bin/roamloop.cjs call body_capabilities --json '{}'
node bin/roamloop.cjs describe body_trial --pretty
node bin/roamloop.cjs describe body_calibrate --pretty
node bin/roamloop.cjs call body_trial --input examples/body/slip.json
node bin/roamloop.cjs call body_trial --input examples/body/overtravel.json
node bin/roamloop.cjs call body_calibrate --input examples/body/remount.json
node bin/roamloop.cjs call body_calibrate --json '{"target_deg":75}'
node bin/roamloop.cjs call body_calibrate --json '{"benchmark":true}'
node --test test/body.test.cjs test/body-edge.test.cjs
```

MCP 初始化后可发出以下请求。After MCP initialization, send this request to run the remount example.

```json
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"body_calibrate","arguments":{"target_deg":15,"x_mm":4,"zero_deg":4}}}
```

## 读懂报告

所有结果都含 `simulation_only: true`、`hardware: null`、`hardware_writes: 0` 和 `mhs_driver: false`。`body_capabilities` 返回本地模型的动作限制和判据。其他两项返回仿真结果。参数不合规时拒绝请求。收到报告说明计算有结果，是否达标要看 `outcome` 和各项读数。

**换件试跑**　`body_trial` 使用 B01。默认 `body: "all"` 依次从参考位试跑三种附件，也可只传 `pointer`、`flap` 或 `spool`。`target_deg` 为附件目标角，范围 ±150°，默认 90°。`zero_deg` 为名义零位，实际重装偏差用 `mount_error_deg`。`auto_calibrate: true` 探测零位、方向和起步空程，不会改变打滑比例。

顺时针为正。指针与翻牌按绝对角校正，纸筒按相对名义零位的转角收放带。理想带长为 `radius_mm × (target_deg − zero_deg) × π / 180`，负值表示放带。试跑按未舍入的角度和带长判定，报告中的读数最多保留六位小数。容差边界上，请直接查看 `external_reached`。

[完全打滑](../examples/body/slip.json) 的三次 `axis_reached` 都为真。指针在 ±2° 内，翻牌正向跨过 60°，纸筒实际收带 0 mm，距离理想的 15.707963 mm 超过 0.5 mm 容差。检查 `trials[].external_reached` 可见最后一项失败。总结果优先显示 `error`、`blocked`、`unknown`、`miss`、`pass` 中最先出现的状态。`simulated_moves` 仅统计目标试跑，校准探测另列。

**重装校准**　`body_calibrate` 固定为 50 mm 指针，轴行程 ±110°。`target_deg` 是纸面目标角（±95°），`x_mm` 是轴心向右偏移（±8 mm），这里的 `zero_deg` 是重装后的实际零位（±12°）。`gain` 取 1 时按已知正向等比模型测一张零位图。取 −1 或 1.25 时测 0°、+30°、−25° 三张并复核。

B01 生成无空程的指针探测记录。B04 用 `fromB01` 核对 0°、+8°、−14° 和终点，得到 `angular_check`。另在同一套偏移参数下渲染合成图，分别测量原指令 `baseline`、只校角度 `angle_only`、校正轴心与角度 `corrected` 的针尖误差。`improvement_mm` 等于旧指令误差减去校正误差，严格大于 0 才算读数变小。该差值不代表统计显著性。`estimated_min_error_mm` 是估计轴心至固定目标的距离与 50 mm 之差的绝对值，忽略行程。像素读数有离散误差。

| 试例 / Example | 可复现的结果 / Observed result |
|---|---|
| `body_trial` · [overtravel](../examples/body/overtravel.json) | 目标 90°，校正需 94°，超出 ±90°，无目标动作。`blocked` · `axis_travel` |
| `body_calibrate` · [remount](../examples/body/remount.json) | 15° · 7.41 → 4.00 → 0.88 mm · `improved` |
| [reversed](../examples/body/reversed.json) | 反装 / reversed · 3 views · −6.50° shaft · 0.88 mm · `improved` |
| [unchanged](../examples/body/unchanged.json) / [worse](../examples/body/worse.json) | 误差相同或变大 / equal or worse · `not_improved` |
| [unreachable](../examples/body/unreachable.json) | 75° · 5.87 → 3.86 mm · 误差缩小仍够不到 / smaller error, still outside tolerance · `unreachable` |
| [borderline](../examples/body/borderline.json) | 24° · 几何下界估计 / estimated floor 1.508 mm · 像素 / pixels 1.497 mm · `unknown` |
| [covered](../examples/body/covered.json) | 针尖被遮挡 / hidden tip · `unknown` · `corrected: null` |

**容差附近的反例**　运行 `node bin/roamloop.cjs call body_calibrate --json '{"x_mm":3.7,"target_deg":-22}'`。图像估计的几何下界为 1.483 mm，校正后读数为 1.485 mm，单次报告给出 `improved`。用已知合成轴心 `[3.7, 0]` 与 `goal_mm` 计算距离，再减去 50 mm 取绝对值，真实几何下界为 1.50043 mm，已超过容差。两项图像估计可能同时偏低。`unknown` 只能提示检测到的矛盾。单次命中只描述像素读数。

**补拍一次有帮助吗？**　单独传 [`{"benchmark":true}`](../examples/body/benchmark.json)，运行 B04 固定对照。两种安装各 7 个目标，每种方法 14 次，共 70 次。每次最多一个目标动作，不重试。评分用合成几何真值。旧指令命中 0/14，单图和第二视角都是 4/14，平均误差分别为 2.8264613 和 2.8265032 mm。其余 10 个目标都超过可达半径容差。假设夹具同时收紧轴心与零位偏差时为 14/14，只收紧轴心偏差时为 0/14。夹具数据来自改变安装条件的假设，不能推断实物效果。

## English

**Local synthetic simulations only.** Each call starts fresh. These tools never access a camera, serial port or device, discover equipment, or persist calibration. The models do not establish real accuracy, force, thermal behaviour, dynamics or safety. No MHS driver, certification or device compatibility is claimed.

`body_capabilities` lists limits and acceptance checks. Every report includes `simulation_only: true`, `hardware: null`, `hardware_writes: 0` and `mhs_driver: false`. Invalid fields are rejected. The tools accept only the declared synthetic parameters. Read `outcome` and the individual measurements to determine success.

**Swap attachments.** `body_trial` runs B01 from home for `pointer`, `flap`, `spool` or the default `all`. The attachment target defaults to 90° and accepts ±150°. Here `zero_deg` is nominal. Use `mount_error_deg` to simulate a remount offset. Setting `auto_calibrate` estimates zero, direction and lost motion. It cannot remove slip. In [slip.json](../examples/body/slip.json) all three shafts reach 90°. The pointer meets its ±2° tolerance and the flap crosses 60° in the positive direction. The 10 mm spool winds 0 mm against an ideal 15.707963 mm, outside the ±0.5 mm tolerance. Compare `trials[].axis_reached` with `external_reached`. Overall priority runs from `error` through `blocked`, `unknown`, `miss` and `pass`. The `simulated_moves` count excludes calibration probes. In [overtravel.json](../examples/body/overtravel.json) a 90° target requires 94° after compensation. The model blocks the trial at its ±90° limit.

Clockwise angles are positive. The pointer and flap use absolute angles. The spool measures travel relative to nominal home. Ideal tape length is `radius_mm × (target_deg − zero_deg) × π / 180`. Negative length means unwinding. B01 scores unrounded angles and lengths, then reports readings to six decimal places. At a tolerance boundary, read `external_reached` directly.

**Check the remount.** `body_calibrate` uses a 50 mm pointer and ±110° shaft travel. Set the dial target `target_deg` within ±95°, pivot shift `x_mm` within ±8 mm and actual home angle `zero_deg` within ±12°. A known gain of +1 uses one synthetic reference. Gains −1 and 1.25 trigger three reference views at 0°, +30° and −25° for fitting and verification.

The tool passes B01's backlash-free angular record to B04's `fromB01`. This checks the probes at 0°, +8°, −14° and the final angle. To measure tip position, B04 renders fresh endpoint images. In [remount.json](../examples/body/remount.json) the pivot shifts 4 mm right with a 4° home offset. At a 15° target, `baseline` misses by 7.41 mm. B01's angular correction hits exactly in degrees, yet `angle_only` still misses by 4.00 mm. Accounting for translation brings `corrected` to 0.88 mm, inside the 1.5 mm tolerance.

`improvement_mm` subtracts corrected error from baseline error. `improved` means a strictly positive reduction in the reading, with no significance test. `estimated_min_error_mm` is the absolute difference between the estimated pivot-to-goal distance and the radius, before travel limits. The table above includes ties, regressions and a 75° target beyond radial reach. Pixel quantization can cause disagreement near tolerance. A reported hit below a geometric floor that exceeds tolerance yields `unknown`. A rejected image provides no correction.

**A near-threshold counterexample.** Run `node bin/roamloop.cjs call body_calibrate --json '{"x_mm":3.7,"target_deg":-22}'`. The estimated floor is 1.483 mm and the corrected reading is 1.485 mm, so the report says `improved`. The exact floor is the absolute difference between the distance from the known synthetic pivot `[3.7, 0]` to `goal_mm` and the 50 mm radius. At 1.50043 mm it exceeds tolerance. Both image estimates can be low. Only detected conflicts trigger the disagreement warning. A single-run hit describes the pixel reading.

**Does another view help?** Pass [`{"benchmark":true}`](../examples/body/benchmark.json) alone to rerun B04's controlled comparison. Five strategies each cover two mounts and seven targets, with one target attempt per case and no retry. Synthetic geometry supplies the scores. The baseline hits 0/14. One reference and a second viewpoint both hit 4/14, with mean errors of 2.8264613 and 2.8265032 mm respectively. Ten targets lie outside radial tolerance. Assuming a fixture reduces both pivot and home-angle offsets yields 14/14. Assuming it reduces only the pivot offset yields 0/14. These are hypothetical mounting changes. No physical fixture was tested.

## MHS

截至 2026-12-26，[MHS 项目页](https://modelhardwarestandard.com/)仍列为申请制研究预览，由 Anthropic、Arm、HHMI Janelia 共同开发。[Anthropic 的 8 月说明](https://www.anthropic.com/news/model-hardware-standard-research-preview)描述标准驱动、读写操作、设备特征与限制，以及 MCP、命令行和 API 入口。[Anthropic 12 月更新](https://www.anthropic.com/news/model-hardware-standard-arm)说明授权代理的网络协作和开源准备工作。[Arm 公告](https://newsroom.arm.com/news/arm-anthropic-model-hardware-standard)解释 Device Connect 对能力描述、网络发现与协调、所有者权限控制的贡献。设备自身仍执行安全限制。

若未来取得可核对的正式规范和授权，先对照能力、单位、限制、状态和错误语义，再分别验证设备发现、身份与权限、设备端联锁和故障处理。本工具只提供本地模拟接口，不能用它证明 MHS 互通或实物安全。

On 26 December 2026 the [MHS project](https://modelhardwarestandard.com/) described a limited research preview jointly developed by Anthropic, Arm and HHMI Janelia. [Anthropic's preview](https://www.anthropic.com/news/model-hardware-standard-research-preview) described standardized drivers, reads and writes, device metadata and access through MCP, CLI and APIs. [Its December update](https://www.anthropic.com/news/model-hardware-standard-arm) covered authorized network coordination and preparations for open source. [Arm's announcement](https://newsroom.arm.com/news/arm-anthropic-model-hardware-standard) identified Device Connect contributions to capability descriptions, discovery, coordination and owner permissions. Devices retain their own safety limits.

Any future adapter would need an authorized specification to map units, states, limits, operations and errors. Discovery, identity, owner authorization, device interlocks and failure handling would need separate verification. The local MCP and CLI simulations establish no MHS interoperability.

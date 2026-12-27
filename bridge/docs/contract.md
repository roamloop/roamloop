# MCP 参数检查 / MCP input checks

[English](#english)

在包含 `src` 的目录运行下面的例子。需要 Node.js 22+，无需安装依赖。也可在浏览器中将 `engine/A09/contract.js` 作为普通脚本加载，使用 `globalThis.A09Contract`。两个入口都只接收已解析的 JSON 数据，不运行工具，不读取外部文档。

Run the example from the directory containing `src` with Node.js 22+. No dependencies are needed. Loading `engine/A09/contract.js` as a classic browser script exposes `globalThis.A09Contract`.

```sh
node --test test/contract.test.cjs
node <<'JS'
const {inspect, check} = require('./src/engine.cjs')('A09', 'contract.js')
const schema = {
  type: 'object', required: ['count'], additionalProperties: false,
  properties: {count: {type: 'integer', exclusiveMinimum: 0}}
}
console.log(inspect(schema).supported)                       // true
console.log(check(schema, {count: 2}).valid)                // true
console.log(check(schema, {count: 0}).errors[0])            // /count
console.log(check({pattern: '^a+$'}, 'aaaa').valid)         // null
JS
```

## 如何读结果

`inspect(schema)` 逐项检查整个定义，包括未用到的分支和 `$defs`。遇到无法解释的规则会返回 `supported: false`，并在 `issues` 给出首个原因。支持一份定义不保证存在合规输入。

`check(schema, value)` 按传入的原始定义检查参数。只在 `valid === true` 时认定输入通过。结果与服务是否上线、授权、费用、返回内容和业务正确性无关。

| valid | 处理方式 / Action |
| --- | --- |
| `true` | 参数满足已检查的规则。The supplied value passes. |
| `false` | 改正 `errors[0]` 指向的参数。Correct the first reported mismatch. |
| `null` | 无法得出结论。核对定义、输入格式和资源限制。Check the schema, data or limits before retrying. |

错误中的 `path` 和 `schemaPath` 分别指向参数和规则，使用 JSON Pointer。根节点记为 `""`。缺少必填字段时，`path` 指向待补的位置。上例中的 0 触发 `exclusiveMinimum`，规则位置为 `/properties/count/exclusiveMinimum`。请勿分享含敏感字段名的诊断。

## 支持范围 / Supported rules

按 JSON Schema 2020-12 子集处理。未声明 `$schema` 时采用同一规则。显式声明只接受根节点的 `https://json-schema.org/draft/2020-12/schema`。下表给出完整的关键字范围。

| 类别 / Group | 关键字 / Keywords |
| --- | --- |
| 通用 / General | 布尔模式 / boolean schemas, `$schema`, `$defs`, `$ref`, `type`, `const`, `enum`, `anyOf`, `oneOf`, `allOf`, `not` |
| 对象 / Objects | `properties`, `required`, `additionalProperties`, `propertyNames`, `minProperties`, `maxProperties` |
| 数组 / Arrays | `items`, `prefixItems`, `minItems`, `maxItems`, `uniqueItems` |
| 数字 / Numbers | `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum` |
| 字符串 / Strings | `minLength`, `maxLength`, `pattern` |
| 注解 / Annotations | `title`, `description`, `$comment`, `default`, `examples`, `deprecated`, `readOnly`, `writeOnly`, `format`, `x-mcp-header` |

- `type` 可为类型名或类型数组。可空字符串写作 `{"type":["string","null"]}`。`nullable` 属于其他方言，遇到它会返回未知。没有 `type` 时不会推断类型。对象规则只检查对象。`oneOf` 要求恰好一个分支通过，`anyOf` 要求至少一个。
- `format` 仅作注解，返回值中标记为 `format: "annotation"`。例如，声明了 `uuid` 的字符串无需证明其语法。不会填入默认值、强制类型转换或修改原定义。
- `$ref` 只允许指向同一份定义中模式位置的 JSON Pointer 片段。引用与同级限制同时生效。外部地址、循环、锚点、找不到的目标和未列出的关键字都会阻止检查。
- 长度按 Unicode 码点计。`pattern` 最长 128 个字符，以 `^` 起始，末尾可加 `$` 要求字符串在此结束。支持 ASCII 字母、数字、空格、`_:=/-`、单个 ASCII 数字 `\d`、纯字面量分组 `(Red|Blue)` 和可选组 `(Re)?`。不会将传入文本编译成正则。字符类、嵌套组、循环量词等返回未知。
- 仅传入解析后的普通 JSON。拒绝非有限数、超出安全整数范围的整数及非 JSON 数据。小数按 JavaScript `Number` 的已解析数值比较。解析过程中丢失的精度无法恢复。

## 限制与实测

下表为模块自身限制。目录导入、命令行和 MCP 入口可能另有限制。超限会返回未知，检查不会自动放宽规则。

| 项目 / Limit | 上限 / Maximum |
| --- | ---: |
| 模式、实例分别计算的 JSON 节点 / JSON nodes per schema or input | 65,536 |
| 每份 JSON 的嵌套层数，根为 0 / Depth, root at 0 | 64 |
| 键、数组索引及字符串的 UTF-16 总长度 / UTF-16 units including keys and array indices | 1,048,576 |
| 单键长度 / Key length | 512 |
| 引用长度 / Reference length | 2,048 |
| 模式位置 / Schema locations | 8,192 |
| 引用展开后的节点与深度 / Expanded nodes and depth | 16,384 / 64 |
| 每次检查的工作量预算，含比较与匹配 / Evaluation budget including comparisons and matching | 1,000,000 |

12 组本地公开工具清单的 205 份输入定义均可检查。每份都有通过和失败的合成样例。共 7,977 例，2,114 例通过，5,863 例失败。24 份定义共去掉 204 个未被引用的顶层定义后重测。两版分别与 Python `jsonschema` 4.26.0 的 `Draft202012Validator` 对照，未发现分歧或未知值。两处字符串模式另用 41 例独立检查，全部符合预期。这些结果仅涵盖本批定义和输入，未调用外部工具。

## English

Both entry points accept parsed, plain JSON. They have no transport and do not invoke tools. `inspect` checks the whole definition, including unused branches and definitions. A supported schema may still be unsatisfiable. `check` evaluates the original rules supplied by the caller. Use `valid === true` for a pass. This says nothing about authorization, availability, cost or business results.

On failure, `errors[0]` reports the first mismatch. Its `path` and `schemaPath` are JSON Pointers into the input and schema. The root is the empty string. Missing required fields point to the intended location. For static issues, see `inspect(schema).issues[0]`. Field names can be sensitive.

The tables above give the complete keyword list and module limits. This subset assumes JSON Schema 2020-12. An explicit dialect must be the exact root URI shown above. Unknown keywords, unsupported dialects and limit overruns produce an unknown result. Importers and transports may impose additional limits.

- Use type unions such as `["string","null"]` for nullable values. The `nullable` extension is unsupported. Types are never inferred. Object rules apply only to objects. `oneOf` requires exactly one passing branch, `anyOf` at least one.
- `format` is an annotation. No UUID, URI or date syntax is asserted. No defaults are inserted and no values are coerced. The module preserves its inputs.
- References accept only local JSON Pointer fragments at schema positions. Sibling rules still apply. Cycles, external targets, anchors and unresolved pointers block evaluation.
- String lengths count Unicode code points. Patterns require `^`, allow a final `$` for an exact end, and have a 128-character cap. The grammar accepts ASCII letters, digits, space, `_:=/-`, one ASCII digit via `\d`, literal groups such as `(Red|Blue)` and optional groups such as `(Re)?`. A finite matcher reads these tokens directly. Nested groups, classes and repetition are unsupported.
- Pass ordinary JSON data only. Non-finite numbers, unsafe integers and non-JSON values are rejected. Fractions use the parsed JavaScript Number value. Parsing may already have rounded it.

### Replaying the study / 复跑对照

The 12 saved lists contained 205 supported schemas. Each had both passing and failing synthetic inputs. We varied required fields, added an extra key, changed types and probed numeric bounds. Of 7,977 distinct inputs counted per schema, 2,114 passed and 5,863 failed. Removing 204 unreachable top-level definitions across 24 tools changed no verdicts. Node and Python agreed before and after projection with zero unknowns. Two patterns received 41 additional independent string probes, all passing. These are finite observations on saved definitions.

从研究源码包中的 `studies/definitions` 目录执行下列命令。把 `capture` 换成存放已保存清单的目录。每份 `*.json` 包含 `tools` 数组，忽略 `*.meta.json`。脚本只输出汇总。工具包内的纯 Node 测试不需要这些资料。

Run this optional comparison in the study source tree from `studies/definitions` with Node.js 22+ and Python 3.10+ containing `jsonschema==4.26.0`. Replace `capture` with the directory of saved `*.json` lists containing a `tools` array. Metadata files ending in `.meta.json` are ignored. The command emits aggregate counts only. The standalone Node tests above need no snapshots or Python.

```sh
python3 -I diff_contract.py --capture capture
```

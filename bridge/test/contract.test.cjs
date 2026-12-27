"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const contract = require("../src/engine.cjs")("A09", "contract.js");
const {inspect, check} = contract;
const dialect = "https://json-schema.org/draft/2020-12/schema";

function examples(schema, valid, invalid) {
  assert.deepEqual(inspect(schema), {supported: true, issues: [], format: "annotation"});
  for (const x of valid)
    assert.deepEqual(check(schema, x), {valid: true, errors: [], format: "annotation"});
  for (const x of invalid) {
    const r = check(schema, x);
    assert.equal(r.valid, false);
    assert.equal(r.errors[0].code, "invalid");
  }
}

function unsupported(schema, code) {
  const inspection = inspect(schema);
  assert.equal(inspection.supported, false);
  assert.equal(inspection.issues[0].code, code);
  const result = check(schema, {});
  assert.equal(result.valid, null);
  assert.equal(result.errors[0].code, code);
  assert.equal(result.errors[0].schemaPath, inspection.issues[0].path);
}

test("nested request, union, array and local reference siblings retain all assertions", () => {
  const schema = {
    $schema: dialect,
    $defs: {id: {type: "string", minLength: 2}},
    type: "object",
    required: ["rows"],
    additionalProperties: false,
    properties: {
      rows: {type: "array", minItems: 1, maxItems: 2, items: {
        type: "object", required: ["key"], additionalProperties: false,
        properties: {
          key: {$ref: "#/$defs/id", maxLength: 3},
          count: {anyOf: [{type: "integer", exclusiveMinimum: 0}, {type: "null"}]}
        }
      }}
    }
  };
  const first = {key: "ab", count: 1}, second = {key: "abc", count: null};
  const original = structuredClone(schema);
  examples(schema, [{rows: [first, second]}, {rows: [{key: "ab"}]}], [
    {}, {rows: []}, {rows: [first, first, first]}, {rows: [{key: "x"}]},
    {rows: [{key: "abcd"}]}, {rows: [{key: "ab", count: 0}]}, {rows: [first], extra: true}
  ]);
  const failure = check(schema, {rows: [first, {key: "x"}]}).errors[0];
  assert.deepEqual(failure, {
    code: "invalid", keyword: "minLength", path: "/rows/1/key", schemaPath: "/$defs/id/minLength"
  });
  assert.deepEqual(schema, original);
});

test("presence, explicit null, omitted type, default and format annotation are distinct", () => {
  const schema = {
    type: "object", required: ["code"],
    properties: {code: {type: ["string", "null"], default: "seed", format: "uuid", "x-mcp-header": "Hint"}}
  };
  const empty = {};
  examples(schema, [{code: null}, {code: "arbitrary text"}], [empty, {code: 0}]);
  assert.deepEqual(empty, {});
  examples({required: ["name"], minLength: 1}, [null, [], "a", {name: false}], [{}, ""]);
  unsupported({type: "string", nullable: true}, "unsupported_keyword");
});

test("number vs integer, inclusive and exclusive bounds, Unicode code points", () => {
  examples({type: "number", exclusiveMinimum: 0, exclusiveMaximum: 2}, [0.2, 1], [0, 2, "1", false]);
  examples({type: "integer", minimum: -1, maximum: 2}, [-1, 0, 2], [2.1, null, -2, 0.5]);
  examples({type: "string", minLength: 1, maxLength: 1}, ["灯", "😀"], ["", "ab", "e\u0301"]);
});

test("oneOf counts matches, anyOf permits overlap, allOf and not compose", () => {
  const alternatives = [{type: "integer"}, {type: "number"}];
  examples({oneOf: alternatives}, [0.5], [1, null]);
  examples({anyOf: alternatives}, [1, -0.1], [null]);
  examples({allOf: [{type: "string"}, {not: {const: "skip"}}]}, ["keep"], ["skip", false]);
  examples({not: false}, [null, 0], []);
  examples(false, [], [true, null, {}]);
  examples(true, ["", null, {}], []);
});

test("object property names, additional property schemas and escaped error pointers", () => {
  const schema = {
    type: "object", minProperties: 1, maxProperties: 2,
    propertyNames: {pattern: "^k"}, properties: {key: {const: "x"}},
    additionalProperties: {type: "boolean"}
  };
  examples(schema, [{key: "x", k2: false}, {k: true}],
    [{}, {x: true}, {key: false}, {k: 1}, {k1: true, k2: true, k3: true}]);
  assert.equal(check(schema, {"a~/": true}).errors[0].path, "/a~0~1");
  assert.equal(check({required: ["a~/"]}, {}).errors[0].path, "/a~0~1");
  assert.equal(check({additionalProperties: false}, {extra: 1}).errors[0].keyword, "additionalProperties");
});

test("structural const and enum ignore object order and preserve value types", () => {
  examples({const: {x: [1, false], y: null}}, [{y: null, x: [1, false]}],
    [{x: [false, 1], y: null}, {x: [1, 0], y: null}]);
  examples({enum: [false, {a: 1, b: 2}, ["z"]]}, [false, {b: 2, a: 1}, ["z"]], [0, "z", 1]);
  examples({enum: []}, [], [null, true]);
  examples({uniqueItems: true}, [[1, true, "1"]], [[{a: 1, b: 2}, {b: 2, a: 1}]]);
  examples({prefixItems: [{type: "boolean"}, {type: "string"}], items: false},
    [[], [false], [true, "a"]], [[0], [false, "a", 0]]);
});

test("references resolve only canonical local schema locations", () => {
  const schema = {$defs: {"a~/ b": {type: "boolean"}}, $ref: "#/%24defs/a~0~1%20b"};
  examples(schema, [true, false], [0, "false"]);
  examples({$defs: {v: false}, $ref: "#/$defs/v"}, [], [true]);
  examples({properties: {x: {type: "integer"}, y: {$ref: "#/properties/x"}}}, [{y: 2}], [{y: "2"}]);
  unsupported({$ref: "https://example.invalid/model"}, "external_ref");
  unsupported({$ref: "file:local.json"}, "external_ref");
  unsupported({$ref: "#/%ZZ"}, "invalid_ref");
  unsupported({$ref: "#/missing"}, "unresolved_ref");
  unsupported({$ref: "#/default", default: true}, "unresolved_ref");
  unsupported({$ref: "#"}, "cyclic_ref");
  unsupported({$defs: {a: {$ref: "#/$defs/b"}, b: {$ref: "#/$defs/a"}}}, "cyclic_ref");
});

test("unknown rules block inspection even inside unused definitions and branches", () => {
  unsupported({$defs: {extra: {unevaluatedProperties: false}}}, "unsupported_keyword");
  unsupported({anyOf: [true, {multipleOf: 2}]}, "unsupported_keyword");
  unsupported({$schema: "https://json-schema.org/draft-07/schema#"}, "unsupported_dialect");
  for (const bad of [null, [], {type: ["integer", "integer"]}, {type: []}, {type: "float"},
    {properties: []}, {format: {}}, {minItems: -1}, {minimum: false}, {exclusiveMinimum: true},
    {required: ["a", "a"]}, {anyOf: []}, {oneOf: false}, {items: []}, {enum: "no"}])
    unsupported(bad, "invalid_schema");
});

test("finite pattern language accepts literal prefixes, grouped alternatives and ASCII digits", () => {
  examples({pattern: "^:"}, [":", ":body\n", 1], ["", " :"]);
  examples({pattern: "^(Re)?Line(Red|Blue|Green)\\d$"},
    ["LineRed0", "ReLineGreen9", "LineBlue2"],
    ["LineBlue22", "lineRed1", "LineBlue\u0662", "LineGreen0\n", "ReLineBlue"]);
  examples({pattern: "^(a|ab)?b$"}, ["b", "ab", "abb"], ["a", "abbb"]);
  for (const source of ["x", "^(a+)+$", "^.*$", "^(?=a)", "^z{4}", "^[]", "^a|b", "^" + "x".repeat(128)])
    unsupported({pattern: source}, "unsupported_pattern");
});

test("prototype names are data, and non-JSON objects and getters are never coerced", () => {
  const schema = JSON.parse('{"properties":{"__proto__":{"const":1},"constructor":{"type":"boolean"}},"additionalProperties":false}');
  examples(schema, [JSON.parse('{"__proto__":1,"constructor":true}')],
    [JSON.parse('{"__proto__":2}'), {toString: 1}]);
  let invoked = false;
  const accessor = {get type() { invoked = true; return "string"; }};
  unsupported(accessor, "non_json");
  for (const x of [accessor, undefined, BigInt(1), new Date(), new Array(3), Symbol(), () => true]) {
    assert.equal(check(true, x).valid, null);
    assert.equal(check(true, x).errors[0].code, "non_json");
  }
  assert.equal(invoked, false);
  for (const x of [NaN, Infinity, 2 ** 53]) assert.equal(check(true, x).errors[0].code, "number_limit");
});

test("structural, expansion and execution budgets return unknown, including under not", () => {
  const cyclic = {};
  cyclic.back = cyclic;
  unsupported(cyclic, "data_limit");
  const defs = {v0: true};
  for (let i = 1; i < 15; i++) {
    const ref = {$ref: "#/$defs/v" + (i - 1)};
    defs["v" + i] = {allOf: [ref, ref]};
  }
  unsupported({$defs: defs, $ref: "#/$defs/v14"}, "expansion_limit");
  assert.equal(check(true, "x".repeat(1048577)).valid, null);
  const expensive = {not: {uniqueItems: true}};
  const result = check(expensive, Array.from({length: 1500}, (_, i) => i));
  assert.equal(result.valid, null);
  assert.equal(result.errors[0].code, "work_limit");
});

test("classic script exposes the same API with dynamic code and I/O unavailable", () => {
  const source = require("../src/engine.cjs").file("A09", "contract.js");
  const blocked = () => { throw Error("Unexpected I/O or dynamic matcher"); };
  const sandbox = {fetch: blocked, RegExp: blocked};
  vm.runInNewContext(fs.readFileSync(source, "utf8"), sandbox,
    {contextCodeGeneration: {strings: false, wasm: false}});
  const browser = sandbox.A09Contract;
  assert.equal(browser.check({pattern: "^a"}, "abc").valid, true);
  assert.equal(browser.check({$ref: "external"}, {}).valid, null);
  assert.equal(browser.inspect({format: "date"}).supported, true);
});

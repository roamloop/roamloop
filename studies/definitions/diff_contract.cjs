"use strict";
// Internal pipe for diff_contract.py. The parent emits aggregate counts only.
const fs = require("node:fs");
const contract = require("../../bridge/engine/A09/contract.js");
const {trim} = require("../../bridge/src/projection.cjs");

const groups = JSON.parse(fs.readFileSync(0, "utf8"));
const results = groups.map(({schema, values}) => {
  const before = JSON.stringify(schema);
  if (!contract.inspect(schema).supported) throw Error("Unsupported original schema");
  const view = trim(schema);
  if (!contract.inspect(view.schema).supported) throw Error("Unsupported projected schema");
  const pairs = values.map(x => [
    contract.check(schema, x).valid,
    contract.check(view.schema, x).valid
  ]);
  if (JSON.stringify(schema) !== before) throw Error("Original schema was modified");
  return {pairs, removed: view.removed.length, skipped: !!view.skip, projected: view.schema};
});
process.stdout.write(JSON.stringify({node: process.version, results}));

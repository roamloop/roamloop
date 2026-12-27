"use strict";
const fs = require("node:fs");
const path = require("node:path");
const packaged = path.join(__dirname, "..", "engine");
const projects = path.join(__dirname,"..","..","projects");
// Called by fixed, reviewed adapters only. Never use a name from a request here.
function file(project, rel) {
  if(!/^[ABC]\d\d$/.test(project)||!/^([a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_.-]+$/.test(rel)||rel.includes(".."))
    throw new Error("Unexpected module path");
  const built = path.join(packaged, project, rel);
  if(fs.existsSync(built)) return built;
  if(fs.existsSync(path.join(packaged,"manifest.json")))throw Error("A bundled module is missing");
  return path.join(projects,project,rel);
}
module.exports=Object.assign((project,rel)=>require(file(project,rel)),{file});

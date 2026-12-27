"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const tools = require("../tools/body.cjs");
const engine = require("../src/engine.cjs");
const axis = engine("B01", "base.js");
const scene = engine("B04", "scene.js");
const { body_capabilities: describe, body_trial: trial, body_calibrate: calibrate } =
  Object.fromEntries(tools.map(t => [t.name, t.invoke]));

test("BodyAPI documents only stateless synthetic procedures", () => {
  const info = describe({});
  assert.equal(info.evidence_kind, "description");
  assert.equal(info.body_calibrate.tolerance_mm, 1.5);
  assert.equal(info.body_trial.effects.spool.tolerance_mm, 0.5);
  for (const tool of tools) {
    assert.equal(tool.inputSchema.type, "object");
    assert.equal(tool.inputSchema.additionalProperties, false);
    const data = tool.invoke({});
    assert.equal(data.simulation_only, true);
    assert.equal(data.mhs_driver, false);
    assert.equal(data.hardware, null);
    assert.equal(data.hardware_writes, 0);
    assert.deepEqual(JSON.parse(JSON.stringify(data)), data);
    assert.doesNotThrow(() => tool.invoke(tool.example));
  }
});

test("invalid requests reject unknown fields, unsafe numbers and type coercion without echo", () => {
  const reject = (invoke, value) => assert.throws(() => invoke(value),
    e => !e.message.includes("sensitive") && !e.message.includes("67890"));
  for (const tool of tools) {
    for (const args of [null, [], true, 0, "sensitive", { sensitive: "sensitive" },
      { port: "sensitive" }, { file: "sensitive" }, JSON.parse('{"__proto__":{"sensitive":1}}')]) {
      reject(tool.invoke, args);
    }
  }
  for (const args of [{ body: "sensitive" }, { target_deg: Infinity }, { ratio: 0 },
    { delay_ms: 1.5 }, { mount_reversed: 1 }, { slip: "1" }, { slip: 1.1 },
    { target_deg: 67890 }, { fault: "sensitive" }, { auto_calibrate: "false" }]) reject(trial, args);
  for (const args of [{ noise: NaN }, { gain: 0.5 }, { target_deg: 96 }, { x_mm: -9 },
    { fault: "sensitive" }, { benchmark: 1 }, { benchmark: true, target_deg: 15 }]) reject(calibrate, args);
});

test("B01 swaps three attachments. Shaft arrival can coincide with zero tape movement", () => {
  const r = trial(require("../examples/body/slip.json"));
  assert.equal(r.passed, 2);
  assert.equal(r.outcome, "miss");
  assert.deepEqual(r.trials.map(t => t.body), ["pointer", "flap", "spool"]);
  for (const t of r.trials) {
    const expected = axis.simulate({ ...r.config, body: t.body });
    assert.deepEqual(t.end, expected.observed.end);
    assert.equal(t.outcome, expected.outcome);
    assert.equal(t.axis_reached, true);
  }
  const spool = r.trials[2];
  assert.equal(spool.external_reached, false);
  assert.equal(spool.expected.ideal_mm, 15.707963);
  assert.equal(spool.end.length_mm, 0);
  assert.equal(trial({}).passed, 3);
});

test("B01 checks a positive flap crossing and the pointer tolerance independently", () => {
  assert.equal(trial({ body: "flap", target_deg: 59 }).outcome, "miss");
  assert.equal(trial({ body: "flap", target_deg: 60 }).outcome, "pass");
  assert.equal(trial({ body: "flap", contact_deg: 30, zero_deg: 30 }).outcome, "miss");
  assert.equal(trial({ body: "pointer", mount_error_deg: -2 }).outcome, "pass");
  assert.equal(trial({ body: "pointer", mount_error_deg: -2.1 }).outcome, "miss");
});

test("B01 probes can correct direction and backlash but cannot stop slip", () => {
  const cfg = { body: "pointer", mount_reversed: true, backlash_deg: 9, mount_error_deg: 4 };
  assert.equal(trial(cfg).outcome, "miss");
  const row = trial({ ...cfg, auto_calibrate: true }).trials[0];
  assert.equal(row.calibration.direction, -1);
  assert.equal(row.calibration.gap_deg, 9);
  assert.deepEqual(row.calibration.samples.map(s => s.role), ["zero", "probe", "extend", "verify"]);
  assert.equal(row.outcome, "pass");
  assert.equal(trial({ ...cfg, body: "spool", auto_calibrate: true, slip: 1 }).outcome, "miss");
});

test("B01 blocks overtravel after conversion without silently clamping a move", () => {
  const cfg = require("../examples/body/overtravel.json");
  assert.equal(trial({ ...cfg, auto_calibrate: false }).trials[0].axis_reached, true);
  for (const request of [cfg, { body: "spool", ratio: 0.5 }]) {
    const [row] = trial(request).trials;
    assert.equal(row.outcome, "blocked");
    assert.equal(row.reason, "axis_travel");
    assert.equal(row.end, null);
    assert.equal(row.simulated_moves, 0);
    assert.equal(row.external_reached, null);
  }
});

test("B01 missing home, timeout, disconnect and malformed readback never report a hit", () => {
  for (const [cfg, outcome, moves] of [
    [{ calibrated: false }, "blocked", 0], [{ fault: "bad_packet" }, "error", 0],
    [{ fault: "timeout" }, "unknown", 1], [{ fault: "disconnect" }, "unknown", 1],
    [{ fault: "timeout", auto_calibrate: true }, "unknown", 0]
  ]) {
    const [row] = trial({ body: "pointer", ...cfg }).trials;
    assert.equal(row.outcome, outcome);
    assert.equal(row.simulated_moves, moves);
    assert.equal(row.end.angle_deg, null);
    assert.equal(row.axis_reached, null);
    assert.equal(row.external_reached, null);
  }
});

test("B04 verifies a B01 angle trace. A fresh synthetic view exposes the translated pivot", () => {
  const cfg = require("../examples/body/remount.json");
  const r = calibrate(cfg);
  const b04 = scene.simulate({ x: cfg.x_mm, zero: cfg.zero_deg, target: cfg.target_deg });
  assert.deepEqual(r.reference_axes_deg, [0]);
  assert.deepEqual(r.angular_check.probes.map(p => p.axis_deg), [0, 8, -14]);
  assert.equal(r.angular_check.hit, true);
  assert.equal(r.angular_check.end_error_deg, 0);
  assert.equal(r.angle_only.hit, false);
  assert.equal(r.angle_only.axis_deg, 11);
  assert.ok(Math.abs(r.angle_only.error_mm - 4) < 0.03);
  assert.equal(r.baseline.error_mm, b04.readings.old.error);
  assert.equal(r.corrected.error_mm, b04.readings.best.error);
  assert.equal(r.corrected.axis_deg, b04.result.best.axis);
  assert.equal(r.corrected.hit, true);
  assert.equal(r.outcome, "improved");
  assert.ok(r.improvement_mm > 6.5);
  assert.deepEqual(r, calibrate(cfg));
});

test("B04 uses three synthetic views for inverted or non-unit gain", () => {
  const cfg = require("../examples/body/reversed.json");
  for (const gain of [-1, 1.25]) {
    const r = calibrate({ ...cfg, gain });
    assert.deepEqual(r.reference_axes_deg, [0, 30, -25]);
    assert.ok(Math.abs(r.fit.gain - gain) < 0.01);
    assert.ok(Math.abs(r.fit.residual_deg) < 0.5);
    assert.equal(Math.sign(r.corrected.axis_deg), Math.sign(gain));
    assert.equal(r.outcome, "improved");
  }
});

test("equal or worse endpoint measurements never count as improvement", () => {
  const tie = calibrate(require("../examples/body/unchanged.json"));
  const worse = calibrate(require("../examples/body/worse.json"));
  assert.equal(tie.improvement_mm, 0);
  assert.ok(worse.improvement_mm < 0);
  for (const r of [tie, worse]) {
    assert.equal(r.outcome, "not_improved");
    assert.equal(r.improved, false);
    assert.equal(r.baseline.hit, true);
    assert.equal(r.corrected.hit, true);
  }
});

test("B04 distinguishes smaller error from an achievable target", () => {
  const r = calibrate(require("../examples/body/unreachable.json"));
  assert.equal(r.improved, true);
  assert.ok(r.estimated_min_error_mm > r.tolerance_mm);
  assert.equal(r.corrected.hit, false);
  assert.equal(r.outcome, "unreachable");
  const edge = calibrate(require("../examples/body/borderline.json"));
  assert.ok(edge.estimated_min_error_mm > edge.tolerance_mm);
  assert.equal(edge.corrected.hit, true);
  assert.equal(edge.reason, "geometry_and_pixels_disagree");
  assert.equal(edge.outcome, "unknown");
});

test("a rejected synthetic chart produces no correction", () => {
  const covered = require("../examples/body/covered.json");
  for (const fault of [covered.fault, "crop", "skew", "lift", "collinear"]) {
    const r = calibrate({ fault });
    assert.equal(r.outcome, "unknown");
    assert.equal(r.reason, "measurement_rejected");
    assert.equal(r.improved, null);
    assert.equal(r.corrected, null);
    assert.equal(r.angular_check, null);
  }
});

test("the controlled B04 run counts all 70 trials and finds no second-view gain", () => {
  const r = calibrate(require("../examples/body/benchmark.json"));
  assert.equal(r.outcome, "complete");
  assert.equal(r.score, "synthetic_geometry");
  const { unchanged, fixture, one_frame, second_view, center_only } = r.methods;
  for (const m of Object.values(r.methods)) {
    assert.equal(m.n, 14);
    assert.equal(m.pass + m.miss + m.unknown, m.n);
  }
  assert.deepEqual([unchanged.pass, one_frame.pass, second_view.pass, fixture.pass, center_only.pass],
    [0, 4, 4, 14, 0]);
  assert.equal(second_view.unreachable, 10);
  assert.ok(second_view.mean_error_mm > one_frame.mean_error_mm);
  assert.deepEqual(r.second_view_vs_one_frame, { extra_hits: 0, more_hits: false, lower_mean_error: false });
});

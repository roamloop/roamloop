"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { body_trial: trial, body_calibrate: calibrate } = Object.fromEntries(
  require("../tools/body.cjs").map(t => [t.name, t.invoke])
);

test("spool scores both directions before rounding millimetres for the report", () => {
  for (const radius_mm of [6, 10, 24]) {
    for (const target_deg of [90, -90]) {
      const ideal = radius_mm * Math.PI / 2;
      for (const loss of [0.4999998, 0.5, 0.5000002]) {
        const [row] = trial({ body: "spool", target_deg, radius_mm, slip: loss / ideal }).trials;
        assert.equal(row.axis_reached, true);
        assert.equal(row.external_reached, loss <= 0.5);
        assert.equal(row.outcome, loss <= 0.5 ? "pass" : "miss");
        assert.equal(row.end.length_mm, Number((Math.sign(target_deg) * (ideal - loss)).toFixed(6)));
      }
    }
  }
});

test("pointer distinguishes unrounded errors that display as the same angle", () => {
  for (const sign of [-1, 1]) {
    for (const offset of [2, 2.0000002]) {
      const [row] = trial({ body: "pointer", mount_error_deg: sign * offset }).trials;
      assert.equal(row.end.angle_deg, 90 + sign * 2);
      assert.equal(row.external_reached, offset <= 2);
    }
  }
});

test("flap at the contact angle retains the fractional gap from the probe", () => {
  const cfg = { body: "flap", target_deg: 60, ratio: 0.625, backlash_deg: 1.2345,
    auto_calibrate: true, travel_deg: 97.2345 };
  const [row] = trial(cfg).trials;
  assert.equal(row.calibration.gap_deg, cfg.backlash_deg);
  assert.equal(row.end.axis_deg, cfg.travel_deg);
  assert.equal(row.end.flipped, true);
  assert.equal(row.outcome, "pass");
  assert.equal(trial({ ...cfg, travel_deg: 97.2344998 }).outcome, "blocked");
});

test("spool uses relative travel while remounted pointer and flap need absolute correction", () => {
  const cfg = { target_deg: 90, mount_error_deg: -4, auto_calibrate: true, travel_deg: 90 };
  const report = trial(cfg);
  assert.deepEqual(report.trials.map(t => t.outcome), ["blocked", "blocked", "pass"]);
  assert.equal(report.passed, 1);
  assert.equal(report.outcome, "blocked");
  const spool = report.trials[2];
  assert.deepEqual(spool, trial({ ...cfg, body: "spool" }).trials[0]);
  assert.equal(spool.end.angle_deg, 86);
  assert.equal(spool.end.length_mm, 15.707963);
});

test("minimum travel caps extended probes and the target fits at maximum lost motion", () => {
  const [row] = trial({ body: "pointer", target_deg: 1.5, ratio: 0.5,
    travel_deg: 15, backlash_deg: 12, speed_dps: 10, delay_ms: 1000,
    mount_reversed: true, auto_calibrate: true }).trials;
  assert.deepEqual(row.calibration.samples.map(s => s.axis_deg), [0, 8, 15, -14]);
  assert.equal(row.end.axis_deg, -15);
  assert.equal(row.end.t_ms, 2500);
  assert.equal(row.outcome, "pass");
});

test("unwinding uses signed turns, increasing layer radius and partial slip", () => {
  const [row] = trial({ body: "spool", zero_deg: 30, target_deg: -120, radius_mm: 24,
    layer_mm: 2, slip: 0.4 }).trials;
  // 150 degrees of travel with 40% slip leaves a quarter turn.
  const expected = -2 * Math.PI * 0.25 * (24 + 0.25);
  assert.ok(Math.abs(row.end.length_mm - expected) < 0.000001);
  assert.equal(row.axis_reached, true);
  assert.equal(row.outcome, "miss");
});

test("readback failure during calibration leaves no result on any attachment", () => {
  const report = trial({ auto_calibrate: true, fault: "disconnect" });
  assert.equal(report.outcome, "unknown");
  for (const row of report.trials) {
    assert.equal(row.simulated_moves, 0);
    assert.equal(row.calibration, null);
    assert.equal(row.axis_reached, null);
    assert.equal(row.external_reached, null);
  }
});

test("near tolerance both pixel estimates can agree while exact geometry misses", () => {
  const cfg = { x_mm: 3.7, target_deg: -22 };
  const r = calibrate(cfg);
  const floor = Math.abs(Math.hypot(r.goal_mm[0] - cfg.x_mm, r.goal_mm[1]) - r.radius_mm);
  assert.ok(floor > r.tolerance_mm);
  assert.ok(r.estimated_min_error_mm < r.tolerance_mm);
  assert.ok(r.corrected.error_mm < r.tolerance_mm);
  assert.equal(r.outcome, "improved");
});

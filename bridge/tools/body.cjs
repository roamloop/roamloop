"use strict";

// The only inputs to these engines are bounded, synthetic parameters.
const engine = require("../src/engine.cjs");
const { validate, guard } = require("../src/validate.cjs");
const axis = engine("B01", "base.js");
const scene = engine("B04", "scene.js");
const gauge = engine("B04", "measure.js");
const benchmark = engine("B04", "bench.js");

const bodies = ["pointer", "flap", "spool"];
const range = (minimum, maximum, value, description, type = "number") =>
  ({ type, minimum, maximum, default: value, description });
const choice = (values, value, description) =>
  ({ type: typeof value, enum: values, default: value, description });
const schema = properties => ({ type: "object", additionalProperties: false, properties });
const empty = schema({});

// Preserve B01's units, bounds and defaults. Paper template and log fields
// have no effect on the trial, so they are not request parameters.
const trialFields = {
  body: choice(["all", ...bodies], "all", "Run one attachment or compare all three from home."),
  auto_calibrate: { type: "boolean", default: axis.defaults.auto_calibrate,
    description: "Probe direction, zero and lost motion before the trial." }
};
for (const [key, [, min, max]] of Object.entries(axis.limits)) {
  if (["mount", "trial", "hole_mm"].includes(key)) continue;
  const label = {
    target_deg: "Attachment target, clockwise positive (degrees).",
    zero_deg: "Nominal attachment angle at home (degrees).",
    ratio: "Attachment degrees per shaft degree.",
    speed_dps: "Constant shaft rate (degrees per second).",
    travel_deg: "Maximum absolute shaft angle after conversion (degrees).",
    backlash_deg: "Lost shaft motion from home (degrees).",
    mount_error_deg: "Simulated zero offset after remounting (degrees).",
    radius_mm: "Spool radius (mm).",
    layer_mm: "Spool radius increase per turn (mm).",
    slip: "Fraction of spool rotation lost. One means complete slip.",
    contact_deg: "Flap trigger angle (degrees), crossed in the positive direction.",
    delay_ms: "Simulated startup delay (ms)."
  }[key];
  trialFields[key] = range(min, max, axis.defaults[key], label, key === "delay_ms" ? "integer" : "number");
}
for (const [key, [, values]] of Object.entries(axis.enums)) {
  trialFields[key] = choice(values.map(([v]) => v), axis.defaults[key], {
    direction: "Nominal sign of the transmission.",
    mount_reversed: "Reverse the attachment relative to the nominal direction.",
    calibrated: "Whether the model has a home reference.",
    fault: "Inject a simulated readback failure."
  }[key]);
}
const trialSchema = schema(trialFields);
const calibrateSchema = schema({
  benchmark: { type: "boolean", default: false,
    description: "Use true alone to compare five strategies on 14 fixed synthetic cases." },
  target_deg: range(-95, 95, scene.defaults.target, "Fixed target on the paper dial (degrees)."),
  x_mm: range(-8, 8, scene.defaults.x, "Pivot displacement to the right (mm)."),
  zero_deg: range(-12, 12, scene.defaults.zero, "Actual home angle of the remounted pointer (degrees)."),
  gain: choice([1, -1, 1.25], scene.defaults.gain, "Signed angle ratio. Only +1 assumes known gain."),
  tilt: range(-0.14, 0.14, scene.defaults.tilt, "Synthetic perspective coefficient."),
  noise: range(0, 30, scene.defaults.noise, "Synthetic colour noise amplitude."),
  fault: choice(["none", "cover", "crop", "skew", "lift", "collinear"], scene.defaults.fault,
    "Inject a defect in the synthetic chart.")
});

function settings(schema, args) {
  validate(schema, args);
  return Object.fromEntries(Object.entries(schema.properties)
    .map(([key, field]) => [key, Object.hasOwn(args, key) ? args[key] : field.default]));
}

function envelope(project_ids, evidence_kind = "simulation") {
  return { schema_version: "1.0", project_ids, evidence_kind, simulation_only: true,
    hardware: null, hardware_writes: 0, mhs_driver: false };
}

function capabilities(args) {
  validate(empty, args);
  return {
    ...envelope(["B01", "B04"], "description"),
    body_trial: {
      starts_at: "home", default_target_deg: axis.defaults.target_deg,
      max_abs_axis_deg: axis.limits.travel_deg[2],
      effects: {
        pointer: { field: "angle_deg", tolerance_deg: 2 },
        flap: { field: "flipped", rule: "start < contact_deg <= end", default_contact_deg: axis.defaults.contact_deg },
        spool: { field: "length_mm", tolerance_mm: 0.5, default_radius_mm: axis.defaults.radius_mm }
      },
      states: ["pass", "miss", "blocked", "unknown", "error"]
    },
    body_calibrate: {
      body: "pointer", radius_mm: gauge.radius, tolerance_mm: gauge.tolerance,
      max_abs_axis_deg: gauge.travel, reference_axes_deg: { known_gain_one: [0], fitted: [0, 30, -25] },
      states: ["improved", "not_improved", "unreachable", "miss", "blocked", "unknown", "complete"],
      fixed_comparison: { benchmark: true }
    },
    limits: ["Synthetic inputs only", "No camera, serial port, discovery, device control or safety validation"]
  };
}

function runAttachment(config, body) {
  let record;
  try {
    record = axis.simulate({ ...config, body });
  } catch (error) {
    // B01 embeds the attempted angle in this error. Never send it back.
    if (!error.message.includes("行程")) throw Error("B01 could not evaluate the simulated trial.");
    return { body, outcome: "blocked", reason: "axis_travel", axis_reached: null,
      external_reached: null, expected: null, end: null, calibration: null, simulated_moves: 0 };
  }
  const { outcome, observed, expected } = record;
  const reason = outcome === "blocked" ? "no_home_reference"
    : ["unknown", "error"].includes(outcome) ? record.config.fault
    : outcome === "miss" ? "attachment_missed" : null;
  return { body, outcome, reason, axis_reached: observed.axis_reached,
    external_reached: observed.external_reached, expected, end: observed.end,
    calibration: observed.calibration, simulated_moves: observed.motion_requests };
}

function trial(args) {
  const config = settings(trialSchema, args);
  const selected = config.body === "all" ? bodies : [config.body];
  const trials = selected.map(body => runAttachment(config, body));
  const outcome = ["error", "blocked", "unknown", "miss", "pass"].find(s => trials.some(t => t.outcome === s));
  return { ...envelope(["B01"]), config, outcome, passed: trials.filter(t => t.outcome === "pass").length, trials };
}

function compareViews() {
  const { config, observed, expected } = benchmark();
  // Omit software timing, which changes on each run, and paths outside the package.
  const methods = {};
  for (const [name, stats] of Object.entries(observed.summary)) {
    const { n, pass, miss, unknown, unreachable, mean_error_mm } = stats;
    methods[name] = { n, pass, miss, unknown, unreachable, mean_error_mm };
  }
  const a = methods.one_frame, b = methods.second_view;
  const complete = Object.values(methods).every(m => m.unknown === 0 && m.n === a.n);
  return {
    ...envelope(["B04"]), mode: "benchmark", outcome: complete ? "complete" : "unknown",
    score: "synthetic_geometry", expected, config, methods,
    second_view_vs_one_frame: {
      extra_hits: complete ? b.pass - a.pass : null,
      more_hits: complete ? b.pass > a.pass : null,
      lower_mean_error: complete ? b.mean_error_mm < a.mean_error_mm : null
    },
    limitation: "Fixture and center_only use assumed changes to the pivot or home angle."
  };
}

function endpoint(axis_deg, reading) {
  return { axis_deg, measured_angle_deg: reading.angle, tip_mm: reading.end,
    error_mm: reading.error, hit: reading.hit };
}

function angularControl(cfg, goal) {
  // B01 sees a signed transmission and a zero offset but no pivot translation.
  const record = axis.simulate({
    body: "pointer", target_deg: cfg.target, mount_error_deg: cfg.zero,
    ratio: Math.abs(cfg.gain), mount_reversed: cfg.gain < 0,
    auto_calibrate: true, travel_deg: gauge.travel
  });
  const check = gauge.fromB01(record);
  // The mm evidence comes exclusively from a new synthetic B04 image.
  const obs = gauge.measure(scene.render({ ...cfg, angle: check.angle, seed: 6 }));
  const error = gauge.dist(obs.end, goal);
  return {
    angular_check: {
      probes: check.probes.map(p => ({ axis_deg: p.axis, angle_deg: p.angle })),
      end_error_deg: check.end_error, hit: check.hit
    },
    angle_only: endpoint(check.axis, { ...obs, error, hit: error <= gauge.tolerance })
  };
}

function calibrate(args) {
  const { benchmark: fixed, ...config } = settings(calibrateSchema, args);
  if (fixed) {
    guard(Object.keys(args).length === 1, "固定对照只传 benchmark / Use benchmark alone for the fixed comparison.");
    return compareViews();
  }
  const base = {
    ...envelope(["B01", "B04"]), mode: "pointer", config,
    tolerance_mm: gauge.tolerance, radius_mm: gauge.radius, max_abs_axis_deg: gauge.travel
  };
  let run, control;
  try {
    run = scene.simulate({
      x: config.x_mm, zero: config.zero_deg, target: config.target_deg, gain: config.gain,
      tilt: config.tilt, noise: config.noise, fault: config.fault
    });
    control = angularControl(run.cfg, run.result.goal);
  } catch (error) {
    if (error.constructor !== Error) throw Error("BodyAPI could not evaluate the simulation.");
    const blocked = error.message.includes("行程");
    return {
      ...base, outcome: blocked ? "blocked" : "unknown",
      reason: blocked ? "axis_travel" : "measurement_rejected",
      baseline: null, angular_check: null, angle_only: null, corrected: null, improved: null
    };
  }
  const { model, readings, result, observations } = run;
  const baseline = endpoint(result.old.axis, readings.old);
  const corrected = endpoint(result.best.axis, readings.best);
  const floor = Math.abs(gauge.dist(model.center, result.goal) - gauge.radius);
  const outside = floor > gauge.tolerance;
  const improved = baseline.error_mm > corrected.error_mm;
  const conflict = outside && [baseline, control.angle_only, corrected].some(r => r.hit);
  const outcome = conflict ? "unknown" : outside ? "unreachable"
    : !improved ? "not_improved" : corrected.hit ? "improved" : "miss";
  return {
    ...base, outcome, reason: conflict ? "geometry_and_pixels_disagree" : null,
    reference_axes_deg: observations.map(o => o.axis),
    fit: { pivot_mm: model.center, zero_deg: model.zero, gain: model.gain, residual_deg: model.residual },
    goal_mm: result.goal, estimated_min_error_mm: floor,
    baseline, ...control, corrected,
    improvement_mm: baseline.error_mm - corrected.error_mm, improved
  };
}

module.exports = [
  {
    name: "body_capabilities",
    description: "Describe the local BodyAPI simulations, attachment checks and limits. No devices or MHS driver.",
    inputSchema: empty, example: {}, invoke: capabilities
  },
  {
    name: "body_trial",
    description: "Simulate one shaft with a pointer, flap or spool. Compare shaft arrival with each attachment's effect. No hardware.",
    inputSchema: trialSchema, example: { body: "all", target_deg: 90, slip: 1 }, invoke: trial
  },
  {
    name: "body_calibrate",
    description: "Compare a remounted pointer's baseline, angle correction and pixel correction in simulation. Set benchmark alone for fixed comparisons. No hardware.",
    inputSchema: calibrateSchema, example: { target_deg: 15, x_mm: 4, zero_deg: 4 }, invoke: calibrate
  }
];

"use strict";

// Roda com `node --test "tests/ui/*.test.js"`, sem instalar nada.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

// Os arquivos da tela são scripts comuns, que dividem o mesmo escopo global.
const ui = join(__dirname, "..", "..", "ui");
const source = ["compare.js", "lap-motion.js", "gl.js", "car-models.js", "scenery.js"]
  .map((name) => readFileSync(join(ui, name), "utf8").replace('"use strict";', "")).join("\n");
const { buildMotion, buildLine, poseAt, timeAtStation, gapTo, closeLap, compareLaps, sectorSplits, carShapeFor, CAR_SHAPES, buildScenery, trackSections, clearanceFinder, KERB, KERB_WIDTH } = vm.runInThisContext(
  `(() => { ${source}\nreturn { buildMotion, buildLine, poseAt, timeAtStation, gapTo, closeLap, compareLaps, sectorSplits, carShapeFor, CAR_SHAPES, buildScenery, trackSections, clearanceFinder, KERB, KERB_WIDTH }; })()`);

const RADIUS = 100, SAMPLES = 400, LENGTH = 2 * Math.PI * RADIUS;

// Volta num círculo, para a esquerda, com a velocidade variando ao longo dela.
function circleLap(speedAt) {
  const angles = Array.from({ length: SAMPLES }, (_, i) => (2 * Math.PI * i) / SAMPLES);
  const v = angles.map(speedAt), ds = LENGTH / SAMPLES;
  const time = [0];
  v.forEach((speed, i) => time.push(time[i] + (2 * ds) / (speed + v[(i + 1) % SAMPLES])));
  return {
    x: angles.map((a) => RADIUS * Math.cos(a)), y: angles.map((a) => RADIUS * Math.sin(a)), v,
    s: angles.map((a) => RADIUS * a), station: angles.map((a) => RADIUS * a),
    time: time.slice(0, -1), lap_time: time[SAMPLES], length: LENGTH,
  };
}

const closeTo = (actual, expected, tolerance, label) =>
  assert.ok(Math.abs(actual - expected) <= tolerance, `${label}: ${actual} != ${expected}`);

test("the car moves at the speed the lap says", () => {
  const motion = buildMotion(circleLap((a) => 40 + 15 * Math.sin(a)), LENGTH);
  const dt = 1 / 60;
  for (let t = 0; t < motion.lapTime; t += dt) {
    const a = poseAt(motion, t), b = poseAt(motion, t + dt);
    closeTo(Math.hypot(b.x - a.x, b.y - a.y) / dt, 0.5 * (a.v + b.v), 0.01 * a.v, `speed at ${t.toFixed(2)} s`);
    closeTo(Math.hypot(a.x, a.y), RADIUS, 0.01, "distance to the centre");
  }
});

test("accelerations point the right way", () => {
  const motion = buildMotion(circleLap((a) => 40 + 15 * Math.sin(a)), LENGTH);
  const speedingUp = poseAt(motion, timeAtStation(motion, 0.01 * LENGTH));
  const slowingDown = poseAt(motion, timeAtStation(motion, 0.5 * LENGTH));
  assert.ok(speedingUp.along > 1 && slowingDown.along < -1);
  // Curva para a esquerda: aceleração lateral positiva, v² / raio.
  closeTo(speedingUp.lateral, speedingUp.v ** 2 / RADIUS, 0.05, "lateral");
  const heading = speedingUp.station / RADIUS + Math.PI / 2;
  closeTo(speedingUp.heading, heading, 1e-3, "heading");
});

test("the lap starts over without a jump", () => {
  const motion = buildMotion(circleLap((a) => 40 + 15 * Math.sin(a)), LENGTH);
  const end = poseAt(motion, motion.lapTime - 1e-6), start = poseAt(motion, motion.lapTime);
  closeTo(end.x, start.x, 1e-3, "x");
  closeTo(end.y, start.y, 1e-3, "y");
  assert.equal(start.time, 0);
});

test("finds the time of a place on the track and back", () => {
  const motion = buildMotion(circleLap((a) => 40 + 15 * Math.sin(a)), LENGTH);
  for (const station of [0, 12.3, 0.4 * LENGTH, LENGTH - 0.1]) {
    closeTo(poseAt(motion, timeAtStation(motion, station)).station, station, 0.05, "station");
  }
});

test("the gap to the ghost matches the comparison chart", () => {
  const lap = circleLap((a) => 42 + 15 * Math.sin(a)), other = circleLap((a) => 40 + 12 * Math.sin(a + 0.4));
  const { station, delta } = compareLaps(lap, other, LENGTH);
  const motion = buildMotion(lap, LENGTH), ghost = buildMotion(other, LENGTH);
  const gapAt = (i, offset) => gapTo(motion, timeAtStation(motion, station[i]), ghost, offset);
  assert.ok(Math.abs(delta[300]) > 0.1);
  for (const i of [10, 150, 300, 390]) closeTo(gapAt(i, 0), delta[i], 1e-3, "since the start");

  // Juntos num ponto do meio da volta: dali em diante conta só o que muda depois dele.
  const meet = 120, offset = timeAtStation(ghost, station[meet]) - timeAtStation(motion, station[meet]);
  closeTo(gapAt(meet, offset), 0, 1e-6, "at the meeting point");
  for (const i of [150, 300, 390]) closeTo(gapAt(i, offset), delta[i] - delta[meet], 1e-3, "since the meeting point");
});

test("kerbs are drawn where the engine says", () => {
  const { x, y } = circleLap(() => 40), n = x.length, half = Array(n).fill(0).map((_, i) => (i < n / 2 ? 1 : 0));
  const track = { length: LENGTH, x, y, w_right: Array(n).fill(5), w_left: Array(n).fill(5), kerb_right: half, kerb_left: Array(n).fill(0) };
  const red = KERB[0].join(), sides = { drawn: 0, elsewhere: 0 };
  const { data } = buildScenery(track).ground;
  for (let i = 0; i < data.length; i += 10) {
    if (data.slice(i + 6, i + 9).join() !== red) continue;
    const radius = Math.hypot(data[i], data[i + 1]), angle = (Math.atan2(data[i + 1], data[i]) + 2 * Math.PI) % (2 * Math.PI);
    // Volta para a esquerda: a direita é o lado de fora do círculo.
    const outside = radius > RADIUS + 4.99 && radius < RADIUS + 5 + KERB_WIDTH + 0.01;
    const firstHalf = angle < Math.PI + 0.05 || angle > 2 * Math.PI - 0.05;
    outside && firstHalf ? sides.drawn++ : sides.elsewhere++;
  }
  assert.ok(sides.drawn > 100);
  assert.equal(sides.elsewhere, 0);
});

test("the reference line is dashed", () => {
  const motion = buildMotion(circleLap(() => 40), LENGTH);
  const solid = buildLine(motion, LENGTH).data.length, dashed = buildLine(motion, LENGTH, { dashed: true }).data.length;
  assert.equal(dashed, solid / 2);
});

test("every seeded vehicle gets its own kind of car", () => {
  const seed = readFileSync(join(ui, "..", "app", "seed.py"), "utf8");
  const names = [...seed.matchAll(/^\s+name="([^"]+)",$/gm)].map((match) => match[1]);
  assert.equal(names.length, 13);
  const shapes = names.map((name) => carShapeFor({ name, mass: 1500, cl_a: 0.3 }));
  assert.equal(new Set(shapes).size, names.length);
});

test("an unknown name falls back to the parameters", () => {
  const shapeOf = (name) => carShapeFor({ name, mass: 1500, cl_a: 0.3 });
  assert.equal(carShapeFor({ name: "Meu carro", mass: 160, cl_a: 0 }), shapeOf("Kart"));
  assert.equal(carShapeFor({ name: "Meu carro", mass: 750, cl_a: 3.5 }), shapeOf("Fórmula"));
  assert.equal(carShapeFor({ name: "Meu carro", mass: 1300, cl_a: 1.2 }), shapeOf("GT"));
  assert.equal(carShapeFor({ name: "Meu carro", mass: 1400, cl_a: 0 }), CAR_SHAPES.at(-1));
});

test("car meshes are complete", () => {
  for (const shape of CAR_SHAPES) {
    const { body, brakes, wheels, width } = shape.build();
    // A largura declarada é a do desenho, medida nas rodas.
    const tyre = (wheel) => Math.max(...wheel.mesh.data.filter((_, i) => i % 10 === 1));
    const drawn = 2 * Math.max(...wheels.map((wheel) => Math.abs(wheel.y) + tyre(wheel)));
    if (wheels.length === 4) closeTo(width, drawn, 0.06, "width");
    for (const mesh of [body, brakes, ...wheels.map((wheel) => wheel.mesh)]) {
      assert.ok(mesh.data.length > 0 && mesh.data.length % 30 === 0);
      assert.ok(mesh.data.every(Number.isFinite));
    }
  }
});

test("trees and rails stay off the track, even where two stretches run close", () => {
  // Duas retas a 30 m uma da outra, ligadas por meias-voltas.
  const straight = 600, turn = 15, length = 2 * straight + 2 * Math.PI * turn, n = 400;
  const points = Array.from({ length: n }, (_, i) => {
    const s = (i / n) * length;
    if (s < straight) return [s, 0];
    if (s < straight + Math.PI * turn) { const a = (s - straight) / turn; return [straight + turn * Math.sin(a), turn - turn * Math.cos(a)]; }
    if (s < 2 * straight + Math.PI * turn) return [straight - (s - straight - Math.PI * turn), 2 * turn];
    const a = (s - 2 * straight - Math.PI * turn) / turn;
    return [-turn * Math.sin(a), turn + turn * Math.cos(a)];
  });
  const track = { length, x: points.map((p) => p[0]), y: points.map((p) => p[1]), w_right: Array(n).fill(5), w_left: Array(n).fill(5), kerb_right: Array(n).fill(1), kerb_left: Array(n).fill(0) };
  const clearance = clearanceFinder(trackSections(track));
  const { objects } = buildScenery(track);
  let checked = 0;
  for (let i = 0; i < objects.data.length; i += 10) {
    const [x, y, z] = objects.data.slice(i, i + 3);
    if (z > 1 || Math.hypot(x, y) < 14) continue; // copas altas e o pórtico da largada
    assert.ok(clearance([x, y]) > 6, `object at ${x.toFixed(1)}, ${y.toFixed(1)}`);
    checked++;
  }
  assert.ok(checked > 1000);
});

test("sectors add up to the lap time and the gap on screen", () => {
  const hundredths = (values) => values.reduce((sum, value) => sum + Math.round(value * 100), 0);
  // Começando no início do mapa, pouco depois dele e no fim da volta.
  const layouts = [[0, 0.3, 0.72], [0.02, 0.4, 0.7], [0.95, 0.38, 0.73]].map((starts) => starts.map((f) => f * LENGTH));
  for (let k = 0; k < 51; k++) {
    const lap = circleLap((a) => 40 + 0.13 * k + 15 * Math.sin(a));
    const reference = circleLap((a) => 39 + 0.07 * k + 17 * Math.sin(a + 0.2));
    const closed = closeLap(lap, LENGTH), comparison = compareLaps(lap, reference, LENGTH);
    const starts = layouts[k % layouts.length];
    const times = sectorSplits(closed.station, closed.time, starts);
    const deltas = sectorSplits(comparison.station, comparison.delta, starts);
    assert.equal(hundredths(times), Math.round(lap.lap_time * 100));
    assert.equal(hundredths(deltas), Math.round((lap.lap_time - reference.lap_time) * 100));

    const motion = buildMotion(lap, LENGTH), other = buildMotion(reference, LENGTH);
    starts.forEach((start, i) => {
      const end = starts[(i + 1) % 3];
      const spent = (m) => timeAtStation(m, end) - timeAtStation(m, start) + (end < start ? m.lapTime : 0);
      closeTo(times[i], spent(motion), 0.0151, `time in sector ${i + 1}`);
      closeTo(deltas[i], spent(motion) - spent(other), 0.0151, `gap in sector ${i + 1}`);
    });
  }
});

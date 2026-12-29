"use strict";

// Roda com `node --test "tests/ui/*.test.js"`, sem instalar nada.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const source = readFileSync(join(__dirname, "..", "..", "ui", "strategy.js"), "utf8");
const { stintLaps, wornLaps, strategyCost, planRace, wearRanges, mistimedStop } = vm.runInThisContext(
  `(() => { ${source}\nreturn { stintLaps, wornLaps, strategyCost, planRace, wearRanges, mistimedStop }; })()`);

const RACE = { laps: 53, wear: 0.06, pitLoss: 23, minStops: 1 };

test("the race is split into even stints without losing laps", () => {
  assert.deepEqual([...stintLaps(53, 2)], [18, 18, 17]);
  assert.deepEqual([...stintLaps(10, 0)], [10]);
  // Nenhuma outra divisão gasta menos pneu.
  const best = wornLaps(stintLaps(20, 2));
  for (let a = 1; a < 19; a++) for (let b = 1; a + b < 20; b++) assert.ok(wornLaps([a, b, 20 - a - b]) >= best);
});

test("the cost adds up the stops and the tire of every lap", () => {
  // Trechos de 3 e 2 voltas: o pneu tem 0, 1 e 2 voltas, e depois 0 e 1.
  assert.equal(strategyCost([3, 2], 0.5, 20), 20 + 0.5 * (0 + 1 + 2 + 0 + 1));
});

test("strategies are compared from the mandatory stops on", () => {
  const plans = planRace(RACE);
  assert.deepEqual([...plans].map((plan) => plan.stops), [1, 2, 3, 4]);
  assert.equal(Math.min(...plans.map((plan) => plan.gap)), 0);
  assert.equal(planRace({ ...RACE, wear: 0, minStops: 0 })[0].gap, 0); // sem desgaste, não vale a pena parar
  assert.deepEqual([...planRace({ ...RACE, laps: 3 })].map((plan) => plan.stops), [1, 2]); // não há mais voltas
  assert.equal(planRace({ ...RACE, laps: 3, minStops: 3 }).length, 0);
  // A mais rápida está sempre na lista, mesmo longe das obrigatórias, e com uma parada a menos ao lado.
  const many = [...planRace({ ...RACE, laps: 133, wear: 0.1 })];
  assert.deepEqual(many.map((plan) => plan.best), [false, true, false, false]);
  assert.equal(many[0].stops, 4);
});

test("the wear ranges agree with the comparison", () => {
  for (const laps of [5, 44, 53, 71]) {
    for (const minStops of [0, 1, 2]) {
      const race = { ...RACE, laps, minStops }, ranges = wearRanges(race, 0.2);
      assert.equal(ranges[0].from, 0);
      assert.equal(ranges.at(-1).to, 0.2);
      ranges.forEach((range, i) => {
        if (i > 0) assert.equal(range.from, ranges[i - 1].to);
        // No meio e logo depois de cada borda.
        for (const part of [0.001, 0.5, 0.999]) {
          const wear = range.from + part * (range.to - range.from);
          assert.equal(planRace({ ...race, wear }).find((plan) => plan.best).stops, range.stops);
        }
      });
    }
  }
});

test("a mistimed stop costs more the higher the wear", () => {
  const plan = planRace(RACE)[0]; // trechos de 27 e 26 voltas
  const cost = mistimedStop(plan, 0.06, 5);
  assert.ok(Math.abs(cost - (strategyCost([32, 21], 0.06, 23) - plan.cost)) < 1e-9);
  assert.ok(cost > 1 && mistimedStop(plan, 0.12, 5) > cost);
  assert.equal(mistimedStop({ stints: [53] }, 0.06, 5), null);
  assert.equal(mistimedStop({ stints: [6, 5, 5] }, 0.06, 5), null);
});

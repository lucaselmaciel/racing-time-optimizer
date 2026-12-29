"use strict";

// Estratégia de corrida: quantas paradas compensam para um desgaste de pneu. A cada volta, o pneu fica
// `wear` segundos mais lento. A conta é a mesma de `race_cost`, em validation/race.py.

// Voltas de cada trecho, os mais iguais possível: é a divisão que menos gasta pneu.
function stintLaps(laps, stops) {
  const stints = stops + 1;
  return Array.from({ length: stints }, (_, i) => Math.floor(laps / stints) + (i < laps % stints ? 1 : 0));
}

// Soma das voltas que o pneu já tinha em cada volta dos trechos: a primeira é com pneu novo.
const wornLaps = (stints) => stints.reduce((sum, laps) => sum + (laps * (laps - 1)) / 2, 0);

// Tempo perdido com paradas e desgaste (s).
const strategyCost = (stints, wear, pitLoss) => (stints.length - 1) * pitLoss + wear * wornLaps(stints);

// As estratégias em volta da mais rápida, com ao menos `minStops` paradas: {stops, stints, cost, gap, best};
// `gap` é a diferença para ela. Vazia se não cabem tantas paradas.
function planRace({ laps, wear, pitLoss, minStops }, count = 4) {
  if (minStops >= laps) return [];
  const plan = (stops) => {
    const stints = stintLaps(laps, stops);
    return { stops, stints, cost: strategyCost(stints, wear, pitLoss) };
  };
  // Cada parada a mais poupa menos pneu que a anterior: quando uma não compensa, as seguintes também não.
  let best = plan(minStops);
  while (best.stops + 1 < laps && plan(best.stops + 1).cost < best.cost) best = plan(best.stops + 1);
  const first = Math.max(minStops, best.stops - 1), plans = [];
  for (let stops = first; stops < Math.min(first + count, laps); stops++) {
    const { stints, cost } = plan(stops);
    plans.push({ stops, stints, cost, gap: cost - best.cost, best: stops === best.stops });
  }
  return plans;
}

// De que desgaste a que desgaste cada número de paradas é o mais rápido: [{stops, from, to}].
function wearRanges({ laps, pitLoss, minStops }, maxWear) {
  const ranges = [];
  let from = 0;
  for (let stops = minStops; from < maxWear; stops++) {
    // Uma parada a mais compensa quando o pneu que ela poupa vale o tempo dela.
    const spared = wornLaps(stintLaps(laps, stops)) - wornLaps(stintLaps(laps, stops + 1));
    const to = spared > 0 && stops + 1 < laps ? Math.min(pitLoss / spared, maxWear) : maxWear;
    if (to > from) {
      ranges.push({ stops, from, to });
      from = to;
    }
  }
  return ranges;
}

// Quanto custa fazer a primeira parada `late` voltas depois da hora (s); null se ela passaria da seguinte.
function mistimedStop({ stints }, wear, late) {
  if (stints.length < 2 || stints[1] <= late) return null;
  const moved = [stints[0] + late, stints[1] - late, ...stints.slice(2)];
  return wear * (wornLaps(moved) - wornLaps(stints));
}

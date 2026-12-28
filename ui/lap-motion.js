"use strict";

// A volta como movimento: onde o carro está em cada instante. Funções puras, sem DOM.

// Curva suave por quatro valores vizinhos (Catmull-Rom), entre `b` e `c`.
function smoothBetween(a, b, c, d, f) {
  return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)));
}

function smoothSlope(a, b, c, d, f) {
  return 0.5 * (c - a + f * (2 * (2 * a - 5 * b + 4 * c - d) + 3 * f * (3 * (b - c) + d - a)));
}

// Junta à volta as acelerações em cada amostra: `along` (para a frente) e `lateral`
// (para a esquerda), em m/s².
function buildMotion(lap, trackLength) {
  const n = lap.x.length;
  const next = (i) => (i + 1) % n, prev = (i) => (i + n - 1) % n;
  const segmentLength = lap.s.map((s, i) => (i + 1 < n ? lap.s[i + 1] : lap.length) - s);
  const segmentAccel = segmentLength.map((ds, i) => (lap.v[next(i)] ** 2 - lap.v[i] ** 2) / (2 * ds));
  const kappa = lap.x.map((x, i) => {
    const inX = x - lap.x[prev(i)], inY = lap.y[i] - lap.y[prev(i)];
    const outX = lap.x[next(i)] - x, outY = lap.y[next(i)] - lap.y[i];
    const angle = Math.atan2(inX * outY - inY * outX, inX * outX + inY * outY);
    return (2 * angle) / (segmentLength[prev(i)] + segmentLength[i]);
  });
  const along = segmentAccel.map((a, i) => 0.5 * (a + segmentAccel[prev(i)]));
  const lateral = kappa.map((k, i) => lap.v[i] ** 2 * k);
  return {
    x: lap.x, y: lap.y, v: lap.v, kappa, along, lateral,
    strongest: Math.max(...along.map((a, i) => Math.hypot(a, lateral[i]))),
    // Com o fim da volta repetido no final, para cobrir o último trecho.
    time: [...lap.time, lap.lap_time],
    station: [...lap.station, trackLength],
    lapTime: lap.lap_time,
  };
}

// Último índice com values[i] <= target; `values` em ordem crescente.
function lastAtMost(values, target) {
  let low = 0, high = values.length - 1;
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (values[middle] <= target) low = middle;
    else high = middle;
  }
  return low;
}

function timeAtStation(motion, station) {
  const i = lastAtMost(motion.station, station);
  const f = (station - motion.station[i]) / (motion.station[i + 1] - motion.station[i]);
  return motion.time[i] + Math.min(Math.max(f, 0), 1) * (motion.time[i + 1] - motion.time[i]);
}

// Diferença de tempo para outra volta no mesmo ponto da pista, com o mesmo sinal de
// `compareLaps`: negativo é estar na frente. `offset` é quanto o relógio da outra está
// adiantado, para as duas passarem juntas por um ponto escolhido.
function gapTo(motion, clock, other, offset) {
  return clock + offset - timeAtStation(other, poseAt(motion, clock).station);
}

// Posição, direção e acelerações do carro no instante `time` (s); a volta recomeça no fim.
function poseAt(motion, time) {
  const n = motion.x.length;
  const clock = ((time % motion.lapTime) + motion.lapTime) % motion.lapTime;
  const i = lastAtMost(motion.time, clock), j = (i + 1) % n;
  const before = (i + n - 1) % n, after = (i + 2) % n;

  // Aceleração constante no trecho: a fração do caminho não é a fração do tempo.
  const u = (clock - motion.time[i]) / (motion.time[i + 1] - motion.time[i]);
  const v0 = motion.v[i], v1 = motion.v[j];
  const f = (2 * v0 * u + (v1 - v0) * u * u) / (v0 + v1);
  const mix = (values) => values[i] + f * (values[j] - values[i]);
  const along = (curve, values) => curve(values[before], values[i], values[j], values[after], f);
  return {
    time: clock,
    x: along(smoothBetween, motion.x),
    y: along(smoothBetween, motion.y),
    heading: Math.atan2(along(smoothSlope, motion.y), along(smoothSlope, motion.x)),
    v: v0 + u * (v1 - v0),
    kappa: mix(motion.kappa),
    along: mix(motion.along),
    lateral: mix(motion.lateral),
    station: motion.station[i] + f * (motion.station[i + 1] - motion.station[i]),
  };
}

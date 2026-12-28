"use strict";

// Comparação de duas voltas na mesma pista. Funções puras, sem DOM.

// Repete a largada no fim, para a volta cobrir a pista inteira.
function closeLap(lap, trackLength) {
  return {
    station: [...lap.station, trackLength],
    time: [...lap.time, lap.lap_time],
    v: [...lap.v, lap.v[0]],
    x: [...lap.x, lap.x[0]],
    y: [...lap.y, lap.y[0]],
  };
}

// Interpolação linear de ys(xs) em cada alvo; xs e targets em ordem crescente.
function resample(xs, ys, targets) {
  let k = 0;
  return targets.map((target) => {
    while (k < xs.length - 2 && xs[k + 1] < target) k++;
    const frac = (target - xs[k]) / (xs[k + 1] - xs[k]);
    return ys[k] + Math.min(Math.max(frac, 0), 1) * (ys[k + 1] - ys[k]);
  });
}

// As linhas têm comprimentos diferentes, então a comparação é por `station`, a posição
// na linha central: as duas voltas são medidas no mesmo ponto da pista.
// delta < 0: a volta atual está na frente.
function compareLaps(current, reference, trackLength) {
  const now = closeLap(current, trackLength);
  const ref = closeLap(reference, trackLength);
  const at = (values) => resample(ref.station, values, now.station);
  const referenceTime = at(ref.time);
  return {
    station: now.station,
    v: now.v,
    delta: now.time.map((t, i) => t - referenceTime[i]),
    referenceV: at(ref.v),
    referenceX: at(ref.x),
    referenceY: at(ref.y),
  };
}

// Quanto de `accumulated` (tempo ou diferença, em s) cabe a cada setor; `starts` é onde eles
// começam. Um setor pode começar no fim da volta e passar pelo início dela. O arredondamento
// é no acumulado: assim a soma dos setores, em centésimos, é igual ao total que a tela mostra.
function sectorSplits(station, accumulated, starts) {
  const hundredths = (value) => Math.round(value * 100);
  const at = starts.map((start) => hundredths(resample(station, accumulated, [start])[0]));
  const total = hundredths(accumulated[accumulated.length - 1]);
  return starts.map((start, i) => {
    const next = (i + 1) % starts.length;
    return (at[next] - at[i] + (starts[next] <= start ? total : 0)) / 100;
  });
}

// Quanto da diferença nasce em cada curva: [{station, delta}], com station no ponto mais
// lento. Uma curva vai de um pico de velocidade ao seguinte, para incluir a reta que
// depende da saída dela. Vale a menor das duas velocidades em cada ponto, para contar
// também a curva em que só uma das voltas freia. Quedas menores que `minDrop` (m/s) não
// contam.
function cornerDeltas({ station, delta, v: current, referenceV }, minDrop = 5) {
  const v = current.map((speed, i) => Math.min(speed, referenceV[i]));
  const corners = [];
  const close = (from, to, slowest) =>
    corners.push({ station: station[slowest], delta: delta[to] - delta[from] });
  let start = 0, high = 0, low = null, rising = false;
  for (let i = 1; i < v.length; i++) {
    if (low === null) {
      if (v[i] > v[high]) high = i;
      else if (v[i] < v[high] - minDrop) low = i;
    } else if (!rising) {
      if (v[i] < v[low]) low = i;
      else if (v[i] > v[low] + minDrop) { rising = true; high = i; }
    } else if (v[i] > v[high]) {
      high = i;
    } else if (v[i] < v[high] - minDrop) {
      close(start, high, low);
      start = high; low = i; rising = false;
    }
  }
  if (low !== null) close(start, v.length - 1, low);
  return corners;
}

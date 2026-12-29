"use strict";

// Os gráficos da volta, de velocidade e de diferença, e a faixa dos setores acima deles.

const speedCanvas = document.getElementById("speed-canvas");
const deltaCanvas = document.getElementById("delta-canvas");

const tooltip = document.getElementById("chart-tooltip");
const sectorButtons = [...document.querySelectorAll("#sectors button")];

// Moldura comum: os valores e o eixo x em posição na pista, para os dois gráficos ficarem
// alinhados. Devolve as escalas X(station) e Y(valor).
function drawChartFrame(ctx, w, h, values) {
  const { left, right, bottom } = CHART_PAD;
  const Y = drawValueAxis(ctx, w, h, values);
  const X = (station) => left + (station / state.track.length) * (w - left - right);
  for (let g = 0; g <= 4; g++) {
    const station = (state.track.length / 4) * g;
    ctx.textAlign = g === 4 ? "right" : "center";
    ctx.fillText((station / 1000).toFixed(1) + " km", X(station), h - 6);
  }
  // Divisas dos setores, na continuação das que estão na faixa acima do gráfico.
  ctx.strokeStyle = COLOR_BASELINE;
  for (const start of state.track.sector_starts.filter((start) => start > 0)) {
    ctx.beginPath();
    ctx.moveTo(X(start), 0);
    ctx.lineTo(X(start), h - bottom);
    ctx.stroke();
  }
  return { X, Y };
}

function drawSpeedChart() {
  const { ctx, w, h } = setupCanvas(speedCanvas);
  ctx.clearRect(0, 0, w, h);
  const lap = state.lap, cmp = state.comparison;
  if (!lap) {
    ctx.fillStyle = COLOR_MUTED;
    ctx.font = "12px system-ui, sans-serif";
    ctx.fillText("Defina ao menos 3 pontos de controle para calcular.", 12, h / 2);
    return;
  }

  const kmh = (v) => v * 3.6;
  // Teto do eixo: um pouco acima da velocidade máxima, em 4 faixas de valor redondo.
  const fastest = kmh(Math.max(...lap.v, ...(cmp ? cmp.referenceV : [])));
  const step = Math.max(Math.ceil((fastest * 1.1) / 40) * 10, 10);
  const max = 4 * step;
  const { X, Y } = drawChartFrame(ctx, w, h, { min: 0, max, step, format: String });

  const xs = lap.station.map(X);
  if (cmp) {
    strokeSeries(ctx, cmp.station.map(X), cmp.referenceV.map((v) => Y(kmh(v))), COLOR_REFERENCE);
  } else {
    strokeSeries(ctx, xs, lap.v_grip.map((v) => Y(Math.min(kmh(v), max))), COLOR_GRIP, [4, 4]);
  }
  strokeSeries(ctx, xs, lap.v.map((v) => Y(kmh(v))), COLOR_V);

  const i = state.chartHover;
  if (i !== null) {
    drawCrosshair(ctx, xs[i], h);
    if (cmp) drawDot(ctx, xs[i], Y(kmh(cmp.referenceV[i])), COLOR_REFERENCE);
    drawDot(ctx, xs[i], Y(kmh(lap.v[i])), COLOR_V);
  }
}

function drawDeltaChart() {
  const cmp = state.comparison;
  if (!cmp) return;
  const { ctx, w, h } = setupCanvas(deltaCanvas);
  ctx.clearRect(0, 0, w, h);

  const lowest = Math.min(0, ...cmp.delta), highest = Math.max(0, ...cmp.delta);
  const span = Math.max(highest - lowest, 0.02);
  const step = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50].find((s) => span / s <= 4) || 100;
  const min = Math.floor(lowest / step) * step;
  const max = Math.max(Math.ceil(highest / step) * step, min + step);
  const digits = step < 0.1 ? 2 : step < 1 ? 1 : 0;
  const { X, Y } = drawChartFrame(ctx, w, h, { min, max, step, format: (s) => formatDelta(s, digits) });

  const xs = cmp.station.map(X), ys = cmp.delta.map(Y), zero = Y(0);
  // A área até o zero leva a cor de quem está na frente: acima, a referência; abaixo, a atual.
  for (const [color, y0, y1] of [[COLOR_REFERENCE, 0, zero], [COLOR_V, zero, h]]) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, y0, w, y1 - y0);
    ctx.clip();
    ctx.beginPath();
    ctx.moveTo(xs[0], zero);
    xs.forEach((x, i) => ctx.lineTo(x, ys[i]));
    ctx.lineTo(xs[xs.length - 1], zero);
    ctx.globalAlpha = 0.25;
    ctx.fillStyle = color;
    ctx.fill();
    ctx.restore();
  }
  strokeSeries(ctx, xs, ys, COLOR_TEXT);

  const i = state.chartHover;
  if (i !== null) {
    drawCrosshair(ctx, xs[i], h);
    drawDot(ctx, xs[i], ys[i], COLOR_TEXT);
  }
}

// ---------- Setores ----------
// Onde cada setor aparece no eixo do gráfico. Quando o setor 1 começa no fim da volta, só a
// parte dele que vem depois do início do mapa entra na faixa.
function sectorSpans({ sector_starts: [first, second, third], length }) {
  const wraps = first > second;
  return [[wraps ? 0 : first, second], [second, third], [third, wraps ? first : length]];
}

// Faixa acima do gráfico: tempo de cada setor e a diferença para a referência.
function showSectors() {
  const { track, lap, comparison: cmp } = state;
  $("sectors").hidden = !track;
  if (!track) return;
  const spans = sectorSpans(track), official = track.official_sectors;
  const widths = [spans[0][0], ...spans.map(([start, end]) => end - start), track.length - spans[2][1]];
  $("sectors").style.margin = `0 ${CHART_PAD.right}px 0 ${CHART_PAD.left}px`;
  $("sectors").style.gridTemplateColumns = widths.map((width) => `minmax(0, ${width}fr)`).join(" ");
  // O rótulo da ponta só aparece inteiro quando ela é larga, como na Cidade do México.
  $("sector-rest").hidden = widths[4] < 0.03 * track.length;
  $("sectors").title = (official
    ? `Setores oficiais da F1, com o tempo da pole de ${official.season}. A posição das divisas tem erro de uns 10 m.`
    : "Os setores dividem a pista em três partes parecidas, sem cortar curvas. Não são os oficiais."
  ) + " Clique para levar o carro até o começo do setor.";
  const closed = lap && closeLap(lap, track.length);
  const times = closed && sectorSplits(closed.station, closed.time, track.sector_starts);
  const deltas = cmp && sectorSplits(cmp.station, cmp.delta, track.sector_starts);
  sectorButtons.forEach((button, i) => {
    const [, time, delta, pole] = button.children;
    button.disabled = !lap || !driveView;
    time.textContent = times ? formatSectorTime(times[i]) : "—";
    delta.hidden = !deltas;
    if (deltas) showDelta(delta, deltas[i]);
    pole.hidden = !official;
    // Com chuva, o tempo da pole continua sendo o da pista seca.
    if (official) pole.textContent = `pole ${state.surface === "dry" ? official.season : "seca"}: ${formatSectorTime(official.pole[i])}`;
  });
}

// ---------- Eventos: gráficos ----------
function setChartHover(index) {
  state.chartHover = index;
  if (index === null) tooltip.hidden = true;
  drawTrack();
  drawSpeedChart();
  drawDeltaChart();
}

// Posição do mouse no eixo do gráfico, de 0 a 1 dentro da área da volta.
function chartFraction(e) {
  const rect = e.currentTarget.getBoundingClientRect();
  return (e.clientX - rect.left - CHART_PAD.left) / (rect.width - CHART_PAD.left - CHART_PAD.right);
}

function onChartMove(e) {
  const lap = state.lap, cmp = state.comparison;
  if (!lap) return;
  const frac = chartFraction(e);
  if (frac < 0 || frac > 1) { setChartHover(null); return; }
  const target = frac * state.track.length;
  let i = lap.station.findIndex((station) => station >= target);
  if (i < 0) i = lap.station.length - 1;
  else if (i > 0 && target - lap.station[i - 1] < lap.station[i] - target) i--;

  const speed = (v) => `<b>${(v * 3.6).toFixed(0)} km/h</b>`;
  tooltip.innerHTML = `<b>${(lap.station[i] / 1000).toFixed(2)} km</b><br>` + (cmp
    ? `<i class="swatch swatch-v"></i> ${speed(lap.v[i])} atual<br>` +
      `<i class="swatch swatch-reference"></i> ${speed(cmp.referenceV[i])} ${escapeHtml(referenceName())}<br>` +
      `<b>${formatDelta(cmp.delta[i], 2)} s</b> até aqui`
    : `<i class="swatch swatch-v"></i> ${speed(lap.v[i])} velocidade<br>` +
      `<i class="swatch swatch-grip"></i> ${speed(Math.min(lap.v_grip[i], 999 / 3.6))} limite de grip`);
  tooltip.hidden = false;
  placeTooltip(tooltip, e);
  setChartHover(i);
}

for (const canvas of [speedCanvas, deltaCanvas]) {
  canvas.addEventListener("pointerdown", onChartMove);
  canvas.addEventListener("pointermove", onChartMove);
  canvas.addEventListener("pointerleave", () => setChartHover(null));
  canvas.addEventListener("click", (e) => {
    const frac = chartFraction(e);
    if (driveView && state.lap && frac >= 0 && frac <= 1) driveView.seek(frac * state.track.length);
  });
}

sectorButtons.forEach((button, i) => {
  button.addEventListener("click", () => driveView.seek(sectorSpans(state.track)[i][0]));
});

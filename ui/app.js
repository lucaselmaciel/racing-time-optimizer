"use strict";

// ---------- Estado ----------
const state = {
  tracks: [],
  track: null,        // detalhe da pista (arrays densos)
  surface: "dry",     // condição do asfalto: "dry", "damp" ou "wet"
  race: null,         // {laps, wear, pitLoss, minStops}: o que a estratégia de corrida usa
  vehicles: [],
  vehicle: null,      // cópia editável dos parâmetros
  wingBase: null,     // {cl_a, cd_a} do carro antes de uma asa ideal ser aplicada
  wing: null,         // {key, laps}: resultado de /api/wing e o pedido a que ele responde
  wingHover: null,    // índice da asa sob o mouse
  trajectories: [],
  trajectoryId: null,
  suggestedName: null, // nome proposto pela última otimização
  suggestedVehicle: null, // nome proposto para o carro que recebeu a asa ideal
  controlPoints: [],  // [{s, alpha}]
  lap: null,          // resposta de /api/laptime
  previousPoints: null, // pontos de antes da última otimização
  optimizedLine: null, // `lineKey` do que saiu da última otimização
  // A volta comparada: {value, lap} e mais o que a define. Um traçado traz `controlPoints` e
  // `key`, o veículo e a condição da pista com que foi calculada; outro carro traz `vehicle`; a
  // pole já vem com `lap`; o próprio carro na pista seca é só o `value`, "dry", e a `key`.
  reference: null,
  carLaps: new Map(), // melhor volta de cada carro já comparado, por pista, condição dela e parâmetros
  comparison: null,   // resultado de compareLaps, refeito a cada render
  done: [],           // passos que dá para desfazer: {name, before}, ver `takeSnapshot`
  undone: [],         // passos desfeitos, para refazer
  drag: null,         // índice do ponto arrastado
  hoverPoint: null,   // índice do ponto sob o mouse
  picked: null,       // o ponto escolhido com um toque; vale enquanto estiver em `controlPoints`
  chartHover: null,   // índice do sample sob o mouse nos gráficos
};

const SURFACES = { dry: "seca", damp: "úmida", wet: "molhada" };
// Nos nomes sugeridos, para o traçado e o carro da chuva não substituírem os do seco.
const rainSuffix = () => (state.surface === "dry" ? "" : ` (${SURFACES[state.surface]})`);

// Rampa sequencial (azul, escuro→claro = lento→rápido) para colorir o traçado.
const SPEED_RAMP = ["#104281", "#184f95", "#1c5cab", "#256abf", "#2a78d6",
                    "#3987e5", "#5598e7", "#6da7ec", "#86b6ef", "#9ec5f4"];
const COLOR_V = "#3987e5";
const COLOR_GRIP = "#d95926";
const COLOR_REFERENCE = "#c98500";
// O fantasma da pole é sempre um Fórmula 1, com a largura do regulamento.
const POLE_CAR = { name: "Fórmula 1", width: 2.0 };
const COLOR_KERB = "#8c3a34";
const COLOR_SURFACE = "#1a1a19";
const COLOR_GRID = "#2c2c2a";
const COLOR_BASELINE = "#383835";
const COLOR_MUTED = "#898781";
const COLOR_TEXT = "#c3c2b7";

// ---------- API ----------
// Campo da API → campo do formulário, quando a unidade muda.
const FORM_PARAM = { power: "power_kw", v_max: "v_max_kmh" };

// O nome de um parâmetro da API no formulário.
function paramLabel(field) {
  const input = document.querySelector(`[data-param="${FORM_PARAM[field] || field}"]`);
  return input ? input.parentElement.querySelector("label").textContent : field;
}

// O detalhe de um erro 422 de validação é uma lista de {loc, type, msg, ctx}.
function errorMessage(detail) {
  if (!Array.isArray(detail)) return detail;
  return detail.map(({ loc, type, msg, ctx }) => {
    const label = paramLabel(loc[loc.length - 1]);
    if (type === "greater_than") return `${label}: deve ser maior que ${ctx.gt}`;
    if (type === "greater_than_equal") return `${label}: não pode ser menor que ${ctx.ge}`;
    if (type === "less_than_equal") return `${label}: não pode ser maior que ${ctx.le}`;
    return `${label}: ${msg}`;
  }).join("; ");
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(errorMessage(body.detail) || `${res.status} ${res.statusText}`);
  }
  return res.status === 204 ? null : res.json();
}

const postJSON = (path, body, method = "POST") =>
  api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ---------- Canvas / transformação ----------
const trackCanvas = document.getElementById("track-canvas");
const speedCanvas = document.getElementById("speed-canvas");
const deltaCanvas = document.getElementById("delta-canvas");
const wingCanvas = document.getElementById("wing-canvas");
const tooltip = document.getElementById("chart-tooltip");
const sectorButtons = [...document.querySelectorAll("#sectors button")];
let view = { scale: 1, ox: 0, oy: 0, fitScale: 1 };
let pan = null; // {startX, startY, ox, oy} durante arrasto com botão direito

function setupCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w: rect.width, h: rect.height };
}

function fitView() {
  const t = state.track;
  if (!t) return;
  const rect = trackCanvas.getBoundingClientRect();
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (let i = 0; i < t.x.length; i++) {
    const w = Math.max(t.w_left[i], t.w_right[i]);
    minX = Math.min(minX, t.x[i] - w); maxX = Math.max(maxX, t.x[i] + w);
    minY = Math.min(minY, t.y[i] - w); maxY = Math.max(maxY, t.y[i] + w);
  }
  // Os botões ficam à direita ou, no celular, em cima: a pista não pode passar por baixo deles.
  const pad = 20, controls = document.querySelector(".zoom-controls");
  const inRow = controls.offsetWidth > controls.offsetHeight;
  const top = inRow ? pad + controls.offsetHeight : pad, right = inRow ? pad : pad + controls.offsetWidth;
  const width = rect.width - pad - right, height = rect.height - top - pad;
  const scale = Math.min(width / (maxX - minX), height / (maxY - minY));
  view = {
    scale,
    fitScale: scale,
    width: trackCanvas.clientWidth, // o tamanho do mapa que foi enquadrado
    height: trackCanvas.clientHeight,
    ox: pad + (width - scale * (maxX - minX)) / 2 - scale * minX,
    // eixo y invertido (tela cresce para baixo)
    oy: rect.height - pad - (height - scale * (maxY - minY)) / 2 + scale * minY,
  };
}

const toScreen = (x, y) => [view.ox + view.scale * x, view.oy - view.scale * y];
const toWorld = (sx, sy) => [(sx - view.ox) / view.scale, (view.oy - sy) / view.scale];

const clampScale = (scale) => Math.min(Math.max(scale, view.fitScale * 0.5), view.fitScale * 200);

// Zoom mantendo o ponto sob o cursor (sx, sy) fixo na tela.
function zoomAt(sx, sy, factor) {
  const newScale = clampScale(view.scale * factor);
  const [wx, wy] = toWorld(sx, sy);
  view.scale = newScale;
  view.ox = sx - newScale * wx;
  view.oy = sy + newScale * wy;
  render();
}

function canvasCenter() {
  const rect = trackCanvas.getBoundingClientRect();
  return [rect.width / 2, rect.height / 2];
}

// ---------- Geometria auxiliar ----------
function trackIndexAtS(s) {
  const t = state.track;
  const n = t.x.length;
  const step = t.length / n;
  return ((Math.round(s / step) % n) + n) % n;
}

// O carro fica inteiro na pista, mais o que ele usa de zebra: a mesma conta de `car_bounds`.
function clampToTrack(i, alpha) {
  const t = state.track, { width, kerb_use: kerbUse } = state.vehicle || { width: 0, kerb_use: 0 };
  const beyond = Math.min(kerbUse, width), room = (edge, kerb) => Math.max(edge + beyond * kerb - width / 2, 0.1);
  return Math.max(-room(t.w_left[i], t.kerb_left[i]), Math.min(room(t.w_right[i], t.kerb_right[i]), alpha));
}

// O ponto guarda a posição escolhida, mas aparece onde o carro atual consegue passar.
function controlPointXY(cp) {
  const t = state.track;
  const i = trackIndexAtS(cp.s);
  const alpha = clampToTrack(i, cp.alpha);
  return [t.x[i] + alpha * t.normal_x[i], t.y[i] + alpha * t.normal_y[i]];
}

// Ponto do mouse (mundo) → (s, alpha) mais próximo, com clamp na largura.
function nearestOnTrack(wx, wy) {
  const t = state.track;
  let best = 0, bestD = Infinity;
  for (let i = 0; i < t.x.length; i++) {
    const d = (t.x[i] - wx) ** 2 + (t.y[i] - wy) ** 2;
    if (d < bestD) { bestD = d; best = i; }
  }
  const dx = wx - t.x[best], dy = wy - t.y[best];
  const alpha = clampToTrack(best, dx * t.normal_x[best] + dy * t.normal_y[best]);
  return { s: t.s[best], alpha, dist: Math.sqrt(bestD) };
}

// O ponto de controle mais próximo, a menos de `reach` px.
function hitControlPoint(sx, sy, reach = 10) {
  let best = null, bestD = reach ** 2;
  for (let i = 0; i < state.controlPoints.length; i++) {
    const [px, py] = toScreen(...controlPointXY(state.controlPoints[i]));
    const d = (px - sx) ** 2 + (py - sy) ** 2;
    if (d < bestD) { bestD = d; best = i; }
  }
  return best;
}

// ---------- Desfazer e refazer ----------
const MAX_STEPS = 100;

// O que um passo muda, para poder voltar: sempre os pontos; `line`, qual traçado eles são;
// `wing`, a asa do carro. Os pontos nunca mudam no lugar, só são trocados: basta copiar a lista.
function takeSnapshot({ line = false, wing = false } = {}) {
  const snapshot = { points: [...state.controlPoints] };
  if (line) {
    snapshot.line = {
      id: state.trajectoryId, name: $("trajectory-name").value, previousPoints: state.previousPoints,
      comparesPrevious: Boolean(state.reference) && state.reference.value === "previous",
    };
  }
  if (wing) {
    const { id, cl_a, cd_a } = state.vehicle;
    snapshot.wing = { vehicleId: id, cl_a, cd_a, base: state.wingBase, name: $("vehicle-name").value };
  }
  return snapshot;
}

function restoreSnapshot({ points, line, wing }) {
  state.controlPoints = [...points];
  state.hoverPoint = null;
  if (line) {
    // Um traçado renomeado aparece com o nome de agora; um excluído não volta à lista.
    const saved = state.trajectories.find((t) => t.id === line.id);
    const input = $("trajectory-name"), typed = input.value.trim();
    const isTyped = typed && typed !== state.suggestedName && !state.trajectories.some((t) => t.name === typed);
    if (!isTyped) input.value = saved ? saved.name : line.name;
    state.trajectoryId = saved ? saved.id : null;
    $("trajectory-select").value = saved ? String(saved.id) : "";
    state.previousPoints = line.previousPoints;
    // Outra comparação, escolhida pela pessoa, continua.
    if (!state.reference || state.reference.value === "previous") selectReference(line.comparesPrevious ? "previous" : "");
    fillReferenceOptions();
  }
  // Se o carro já é outro, a asa que está nele não tem a ver com este passo.
  if (wing && wing.vehicleId === state.vehicle.id) {
    Object.assign(state.vehicle, { cl_a: wing.cl_a, cd_a: wing.cd_a });
    state.wingBase = wing.base;
    vehicleToForm();
    if ([state.suggestedVehicle, ""].includes($("vehicle-name").value.trim())) $("vehicle-name").value = wing.name;
  }
}

function remember(name, before) {
  state.done.push({ name, before });
  if (state.done.length > MAX_STEPS) state.done.shift();
  state.undone = [];
  showHistory();
}

// Os passos são da linha que está na tela: outra pista ou outro traçado começa do zero.
function forgetHistory() {
  state.done = [];
  state.undone = [];
  showHistory();
}

const historyIsBusy = () => state.drag !== null || $("optimize").disabled;

// Passa o último passo de uma lista para a outra, guardando no lugar dele o estado de agora.
async function travel(from, to, verb) {
  if (from.length === 0 || historyIsBusy()) return;
  const { name, before } = from.pop();
  to.push({ name, before: takeSnapshot({ line: Boolean(before.line), wing: Boolean(before.wing) }) });
  restoreSnapshot(before);
  render();
  await recompute();
  setStatus(`${verb}: ${name}`);
}

const undo = () => travel(state.done, state.undone, "desfeito");
const redo = () => travel(state.undone, state.done, "refeito");

function showHistory() {
  for (const [id, steps, verb, keys] of [["undo", state.done, "Desfazer", "Ctrl+Z"], ["redo", state.undone, "Refazer", "Ctrl+Y"]]) {
    const last = steps[steps.length - 1];
    $(id).disabled = !last || $("optimize").disabled;
    $(id).title = `${verb}${last ? `: ${last.name}` : ""} (${keys})`;
  }
}

// ---------- Render: pista ----------
function drawTrack() {
  const { ctx, w, h } = setupCanvas(trackCanvas);
  ctx.clearRect(0, 0, w, h);
  const t = state.track;
  if (!t) return;

  const n = t.x.length;
  // Asfalto: polígono borda direita + borda esquerda invertida.
  ctx.beginPath();
  for (let i = 0; i <= n; i++) {
    const j = i % n;
    const [px, py] = toScreen(t.x[j] + t.w_right[j] * t.normal_x[j], t.y[j] + t.w_right[j] * t.normal_y[j]);
    i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
  }
  for (let i = n; i >= 0; i--) {
    const j = i % n;
    const [px, py] = toScreen(t.x[j] - t.w_left[j] * t.normal_x[j], t.y[j] - t.w_left[j] * t.normal_y[j]);
    ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.fillStyle = "#242423";
  ctx.fill("evenodd");
  ctx.strokeStyle = COLOR_BASELINE;
  ctx.lineWidth = 1;
  ctx.stroke();

  // Zebras, em escala: aparecem ao aproximar o mapa.
  ctx.beginPath();
  for (const [side, edge, kerb] of [[1, t.w_right, t.kerb_right], [-1, t.w_left, t.kerb_left]]) {
    const at = (j, width) => {
      const offset = side * (edge[j] + width * kerb[j]);
      return toScreen(t.x[j] + offset * t.normal_x[j], t.y[j] + offset * t.normal_y[j]);
    };
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      if (kerb[i] + kerb[j] === 0) continue;
      ctx.moveTo(...at(i, 0));
      ctx.lineTo(...at(j, 0));
      ctx.lineTo(...at(j, KERB_WIDTH));
      ctx.lineTo(...at(i, KERB_WIDTH));
      ctx.closePath();
    }
  }
  ctx.fillStyle = COLOR_KERB;
  ctx.fill();

  // Center line tracejada.
  ctx.beginPath();
  ctx.setLineDash([6, 6]);
  for (let i = 0; i <= n; i++) {
    const j = i % n;
    const [px, py] = toScreen(t.x[j], t.y[j]);
    i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
  }
  ctx.strokeStyle = COLOR_GRID;
  ctx.stroke();
  ctx.setLineDash([]);

  // Traçado de referência da comparação.
  const reference = state.comparison && state.reference.lap;
  if (reference) {
    ctx.beginPath();
    ctx.setLineDash([4, 5]);
    for (let i = 0; i <= reference.x.length; i++) {
      const j = i % reference.x.length;
      const [px, py] = toScreen(reference.x[j], reference.y[j]);
      i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
    }
    ctx.strokeStyle = COLOR_REFERENCE;
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Traçado colorido pela velocidade.
  if (state.lap) {
    const lap = state.lap;
    const vMin = Math.min(...lap.v), vMax = Math.max(...lap.v);
    const m = lap.x.length;
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    for (let i = 0; i < m; i++) {
      const j = (i + 1) % m;
      const frac = vMax > vMin ? (lap.v[i] - vMin) / (vMax - vMin) : 0.5;
      const idx = Math.min(SPEED_RAMP.length - 1, Math.floor(frac * SPEED_RAMP.length));
      ctx.beginPath();
      const [ax, ay] = toScreen(lap.x[i], lap.y[i]);
      const [bx, by] = toScreen(lap.x[j], lap.y[j]);
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
      ctx.strokeStyle = SPEED_RAMP[idx];
      ctx.stroke();
    }
  }

  // Pontos de controle.
  state.controlPoints.forEach((cp, i) => {
    const [x, y] = controlPointXY(cp);
    const [px, py] = toScreen(x, y);
    const active = i === state.drag || i === state.hoverPoint, picked = cp === state.picked;
    ctx.beginPath();
    ctx.arc(px, py, picked ? 9 : active ? 7 : 5, 0, 2 * Math.PI);
    ctx.fillStyle = picked ? COLOR_V : active ? "#ffffff" : "#e8e8e6";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = picked ? "#ffffff" : COLOR_V;
    ctx.stroke();
  });

  // Ponto da pista sob o mouse nos gráficos.
  if (state.lap && state.chartHover !== null) {
    const i = state.chartHover, cmp = state.comparison;
    if (cmp) drawDot(ctx, ...toScreen(cmp.referenceX[i], cmp.referenceY[i]), COLOR_REFERENCE);
    drawDot(ctx, ...toScreen(state.lap.x[i], state.lap.y[i]), "#ffffff");
  }

  // Início do mapa, onde a volta começa, e o começo de cada setor.
  ctx.strokeStyle = COLOR_MUTED;
  ctx.fillStyle = COLOR_TEXT;
  ctx.lineWidth = 2;
  ctx.font = "600 11px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  // `beyond` em pixels: o traço passa da borda, para aparecer também com a pista inteira na tela.
  const across = (i, offset, beyond) => {
    const [x, y] = toScreen(t.x[i] + offset * t.normal_x[i], t.y[i] + offset * t.normal_y[i]);
    return [x + beyond * t.normal_x[i], y - beyond * t.normal_y[i]];
  };
  const strokeAcross = (i, beyond) => {
    ctx.beginPath();
    ctx.moveTo(...across(i, -t.w_left[i], -beyond));
    ctx.lineTo(...across(i, t.w_right[i], beyond));
    ctx.stroke();
  };
  strokeAcross(0, 0);
  t.sector_starts.forEach((start, sector) => {
    const i = trackIndexAtS(start);
    strokeAcross(i, 6);
    // O rótulo fica à direita, a não ser que ali passe outro trecho da pista.
    const label = (side) => across(i, side > 0 ? t.w_right[i] : -t.w_left[i], 17 * side);
    const room = (side) => {
      const [x, y] = toWorld(...label(side));
      return nearestOnTrack(x, y).dist / Math.hypot(x - t.x[i], y - t.y[i]);
    };
    ctx.fillText(`S${sector + 1}`, ...label(room(-1) > 1.2 * room(1) ? -1 : 1));
  });
}

// ---------- Render: gráficos ----------
const CHART_PAD = { left: 44, right: 10, top: 8, bottom: 22 };

// Grade horizontal com rótulos. Devolve a escala Y(valor).
function drawValueAxis(ctx, w, h, { min, max, step, format }) {
  const { left, right, top, bottom } = CHART_PAD;
  const Y = (value) => top + ((max - value) / (max - min)) * (h - top - bottom);

  ctx.font = "11px system-ui, sans-serif";
  ctx.lineWidth = 1;
  ctx.textAlign = "right";
  for (let k = Math.round(min / step); k <= Math.round(max / step); k++) {
    const y = Y(k * step);
    ctx.strokeStyle = k === 0 ? COLOR_BASELINE : COLOR_GRID;
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(w - right, y);
    ctx.stroke();
    ctx.fillStyle = COLOR_MUTED;
    ctx.fillText(format(k * step), left - 6, y + 4);
  }
  return Y;
}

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

function strokeSeries(ctx, xs, ys, color, dash = []) {
  ctx.beginPath();
  ctx.setLineDash(dash);
  xs.forEach((x, i) => (i === 0 ? ctx.moveTo(x, ys[i]) : ctx.lineTo(x, ys[i])));
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  ctx.stroke();
  ctx.setLineDash([]);
}

function drawCrosshair(ctx, x, h) {
  ctx.strokeStyle = COLOR_MUTED;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(x, CHART_PAD.top);
  ctx.lineTo(x, h - CHART_PAD.bottom);
  ctx.stroke();
}

// Marcador com anel na cor do fundo, para não sumir sobre outra linha.
function drawDot(ctx, x, y, color) {
  ctx.beginPath();
  ctx.arc(x, y, 5, 0, 2 * Math.PI);
  ctx.fillStyle = color;
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = COLOR_SURFACE;
  ctx.stroke();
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

// Diz em texto o que o gráfico mostra: em que curva a volta atual mais ganha e mais perde.
function comparisonSummary() {
  const corners = cornerDeltas(state.comparison);
  if (corners.length < 2) return "";
  const best = corners.reduce((a, b) => (b.delta < a.delta ? b : a));
  const worst = corners.reduce((a, b) => (b.delta > a.delta ? b : a));
  const place = (c) => `curva do km ${(c.station / 1000).toFixed(1)} (${formatDelta(c.delta, 2)} s)`;
  const parts = [];
  if (best.delta <= -0.005) parts.push(`ganha mais na ${place(best)}`);
  if (worst.delta >= 0.005) parts.push(`perde mais na ${place(worst)}`);
  return parts.length ? `A volta atual ${parts.join(" e ")}.` : "";
}

// Entre dois carros, a diferença não nasce em curvas isoladas: o que os separa é a velocidade.
function carsSummary({ v, referenceV }) {
  const speeds = (pick) => `${(pick(...v) * 3.6).toFixed(0)} km/h, contra ${(pick(...referenceV) * 3.6).toFixed(0)}`;
  const facts = `Velocidade máxima: ${speeds(Math.max)}. Na curva mais lenta: ${speeds(Math.min)}.`;
  if (state.optimizedLine === lineKey()) return facts;
  const whose = isDryLap() ? "Na pista seca, o carro usa o melhor traçado para ela" : `${referenceName()} usa o melhor traçado para ele`;
  return `${facts} ${whose}: se o atual ainda não estiver otimizado, otimize também, para uma comparação justa.`;
}

// O traçado atual com este carro nesta pista: qualquer mudança dá outra chave.
const lineKey = () => carKey(state.track.id, state.vehicle) + JSON.stringify(state.controlPoints);

// Identifica uma resposta por pista, condição dela e parâmetros: salvar ou renomear o carro não a muda.
function carKey(trackId, { id, name, original, base_cl_a, base_cd_a, ...params }, surface = state.surface) {
  return JSON.stringify([trackId, surface, params]);
}

// ---------- O que mais melhora a volta ----------
// Parâmetro da API → nome, unidade e fator para a unidade da tela.
const GAIN_LABELS = {
  mass: ["Massa", "kg"],
  power: ["Potência", "kW", 1e-3],
  a_accel_max: ["Aceleração máxima", "m/s²"],
  a_brake_max: ["Frenagem máxima", "m/s²"],
  a_brake_cap: ["Teto de freada", "m/s²"],
  a_lat_max: ["Grip lateral", "m/s²"],
  cd_a: ["Arrasto (Cd·A)", "m²"],
  cl_a: ["Downforce (Cl·A)", "m²"],
  crr: ["Rolamento (Crr)", ""],
  v_max: ["Velocidade máxima", "km/h", 3.6],
};
const SMALL_GAIN = 0.02; // abaixo disso (s), o parâmetro vai para a nota, e não para a lista

let gainsRequest = 0;

async function updateGains() {
  const request = ++gainsRequest;
  let gains = [];
  if (state.lap) {
    try {
      gains = await postJSON("/api/gains", {
        track_id: state.track.id, surface: state.surface, vehicle: state.vehicle, control_points: state.controlPoints,
      });
    } catch (err) {
      setStatus(err.message, true);
    }
  }
  // Uma resposta atrasada não vale: a volta já é outra.
  if (request === gainsRequest) showGains(gains);
}

function showGains(gains) {
  $("gains").hidden = gains.length === 0;
  const matters = gains.filter((gain) => Math.abs(gain.lap_delta) >= SMALL_GAIN);
  const best = Math.max(0, ...matters.map((gain) => -gain.lap_delta));
  $("gains-list").replaceChildren(...matters.map(({ field, step, lap_delta: delta }) => {
    const [name, unit, factor = 1] = GAIN_LABELS[field];
    const amount = Number(Math.abs(step * factor).toPrecision(3));
    const row = document.createElement("li");
    row.innerHTML = `<span>${name} <small>${step < 0 ? "−" : "+"}${amount} ${unit}</small></span>` +
      `<span class="bar" style="width: ${Math.max(0, (-100 * delta) / best)}%"></span><b></b>`;
    showDelta(row.lastElementChild, delta);
    return row;
  }));
  const rest = gains.filter((gain) => !matters.includes(gain)).map(({ field }) => {
    const [name] = GAIN_LABELS[field];
    return name[0].toLowerCase() + name.slice(1);
  });
  $("gains-note").textContent = rest.length ? `Mudam a volta em menos de ${SMALL_GAIN} s: ${rest.join(", ")}.` : "";
}

// ---------- Asa ideal ----------
// As asas são contadas a partir da que o carro tinha, e não da que foi posta aqui: senão, a
// ideal seria outra a cada clique.
const wingRequest = () => ({ track_id: state.track.id, surface: state.surface, vehicle: { ...state.vehicle, ...state.wingBase } });


const fastestWing = () => state.wing.laps.reduce((a, b) => (b.lap_time < a.lap_time ? b : a));

// A asa que está no carro: a de base, ou uma da curva.
function currentWing() {
  const gap = (lap) => Math.abs(lap.cl_a - state.vehicle.cl_a);
  return state.wing.laps.reduce((a, b) => (gap(b) < gap(a) ? b : a));
}

async function testWings() {
  const request = wingRequest(), key = carKey(request.track_id, request.vehicle);
  $("test-wings").disabled = true;
  $("test-wings").textContent = "Testando…";
  try {
    state.wing = { key, laps: await postJSON("/api/wing", request) };
    const same = key === carKey(state.track.id, wingRequest().vehicle);
    setStatus(same ? "asas testadas" : "o carro ou a pista mudou durante o teste das asas: teste de novo", !same);
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    $("test-wings").disabled = false;
    $("test-wings").textContent = "Testar asas";
    showWing();
  }
}

function wingSummary(best, current) {
  const gain = current.lap_time - best.lap_time;
  if (gain < SMALL_GAIN) return "A asa do carro já é a ideal para esta pista.";
  const { laps } = state.wing, change = 100 * (best.cl_a / current.cl_a - 1);
  const size = `${Math.abs(change).toFixed(0)}% ${change > 0 ? "mais" : "menos"} downforce`;
  const numbers = `Cl·A ${best.cl_a.toFixed(2)} e Cd·A ${best.cd_a.toFixed(2)} m²`;
  // Na ponta da curva, a ideal pode estar além do que foi testado.
  if (best === laps[0] || best === laps[laps.length - 1]) {
    return `A ${change > 0 ? "maior" : "menor"} asa testada foi a mais rápida, por ${gain.toFixed(2)} s: ${size} (${numbers}).`;
  }
  return `A ideal tem ${size} (${numbers}) e vale ${gain.toFixed(2)} s na volta.`;
}

// O resultado só vale para a pista e o carro do teste: qualquer outra mudança o esconde.
function showWing() {
  $("wing").hidden = !state.track || !state.vehicle || !(state.vehicle.cl_a > 0);
  const valid = Boolean(state.wing) && !$("wing").hidden && state.wing.key === carKey(state.track.id, wingRequest().vehicle);
  $("wing-result").hidden = !valid;
  $("wing-intro").hidden = valid;
  if (!valid) return;
  const best = fastestWing(), current = currentWing();
  $("wing-summary").textContent = wingSummary(best, current);
  $("use-wing").hidden = current.lap_time - best.lap_time < SMALL_GAIN;
  drawWingChart(best, current);
}

function drawWingChart(best, current) {
  const { ctx, w, h } = setupCanvas(wingCanvas);
  ctx.clearRect(0, 0, w, h);
  const { laps } = state.wing;
  const slowest = Math.max(...laps.map((lap) => lap.lap_time)), fastest = best.lap_time;
  const step = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10].find((s) => (slowest - fastest) / s <= 3) || 20;
  // Uma faixa livre embaixo da curva, para o rótulo da ideal.
  const min = Math.floor(fastest / step - 0.35) * step, max = Math.ceil(slowest / step) * step;
  const Y = drawValueAxis(ctx, w, h, { min, max, step, format: (t) => formatLapTime(t).slice(0, step < 0.1 ? undefined : -1) });
  const first = laps[0].cl_a, last = laps[laps.length - 1].cl_a;
  const X = (clA) => CHART_PAD.left + ((clA - first) / (last - first)) * (w - CHART_PAD.left - CHART_PAD.right);

  const tick = [0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5].find((s) => (last - first) / s <= 8) || 1;
  // Centrado no ponto, mas sem sair do gráfico.
  const label = (name, x, y) => {
    const room = ctx.measureText(name).width / 2;
    ctx.fillText(name, Math.min(Math.max(x, CHART_PAD.left + room), w - room), y);
  };
  ctx.textAlign = "center";
  for (let k = Math.ceil(first / tick); k * tick <= last; k++) {
    label((k * tick).toFixed(tick < 0.01 ? 3 : tick < 0.1 ? 2 : 1), X(k * tick), h - 6);
  }
  strokeSeries(ctx, laps.map((lap) => X(lap.cl_a)), laps.map((lap) => Y(lap.lap_time)), COLOR_V);

  const mark = (lap, color, name, dy) => {
    const x = X(lap.cl_a), y = Y(lap.lap_time);
    drawDot(ctx, x, y, color);
    ctx.fillStyle = COLOR_TEXT;
    label(name, x, y + dy);
  };
  ctx.font = "600 12px system-ui, sans-serif";
  if (state.wingHover !== null) drawCrosshair(ctx, X(laps[state.wingHover].cl_a), h);
  if (current !== best) mark(current, "#ffffff", "no carro", -12);
  mark(best, COLOR_V, current === best ? "ideal, no carro" : "ideal", 20);
}

function onWingMove(e) {
  const rect = wingCanvas.getBoundingClientRect(), { laps } = state.wing;
  const frac = (e.clientX - rect.left - CHART_PAD.left) / (rect.width - CHART_PAD.left - CHART_PAD.right);
  const inside = frac >= 0 && frac <= 1;
  state.wingHover = inside ? Math.round(frac * (laps.length - 1)) : null;
  $("wing-tooltip").hidden = !inside;
  if (inside) {
    const lap = laps[state.wingHover], gap = lap.lap_time - currentWing().lap_time;
    $("wing-tooltip").innerHTML = `<b>${formatLapTime(lap.lap_time)}</b> (${formatDelta(gap, 2)} s)<br>` +
      `downforce <b>${lap.cl_a.toFixed(2)}</b> m² · arrasto <b>${lap.cd_a.toFixed(2)}</b> m²`;
    placeTooltip($("wing-tooltip"), e);
  }
  showWing();
}

// ---------- Estratégia de corrida ----------
const RACE_INPUTS = { laps: "race-laps", pitLoss: "race-pit", minStops: "race-stops", wear: "race-wear" };

const usualRace = ({ race }) => ({ laps: race.laps, wear: race.typical_wear, pitLoss: race.pit_loss, minStops: 1 });

// Põe os valores na tela e no estado; o que não serve para o campo fica de fora.
function pickRace(values) {
  for (const [key, id] of Object.entries(RACE_INPUTS)) {
    const input = $(id), before = input.value;
    input.value = String(values[key]);
    if (input.value !== "" && input.checkValidity()) state.race = { ...state.race, [key]: Number(input.value) };
    else input.value = before;
  }
}

function formatRaceTime(seconds) {
  const whole = Math.round(seconds), pad = (value) => String(value).padStart(2, "0");
  return `${Math.floor(whole / 3600)}:${pad(Math.floor(whole / 60) % 60)}:${pad(whole % 60)}`;
}

const stopsText = (count) => (count === 0 ? "sem parar" : `${count} ${count === 1 ? "parada" : "paradas"}`);

function strategySummary(plans, ranges) {
  const { wear } = state.race, best = plans.find((plan) => plan.best);
  const others = plans.filter((plan) => plan !== best);
  const parts = [best.stops === 0 ? "Não parar é o mais rápido" : `O mais rápido é fazer ${stopsText(best.stops)}`];
  if (others.length) parts[0] += `, por ${Math.min(...others.map((plan) => plan.gap)).toFixed(1)} s`;
  const late = mistimedStop(best, wear, 5);
  if (late !== null) parts.push(`Parar 5 voltas depois da hora custa ${late.toFixed(1)} s`);
  const next = ranges.find((range) => range.stops > best.stops);
  if (next) parts.push(`Parar mais uma vez compensa com um desgaste acima de ${next.from.toFixed(3)} s por volta`);
  return `${parts.join(". ")}.`;
}

function showStrategy() {
  $("strategy").hidden = !state.lap || !state.race;
  if ($("strategy").hidden) return;
  const { race, track, lap } = state, slider = $("race-wear"), maxWear = Number(slider.max);
  $("race-wear-value").textContent = `${race.wear.toFixed(3)} s por volta (${(20 * race.wear).toFixed(1)} s depois de 20 voltas)`;
  const plans = planRace(race), ranges = wearRanges(race, maxWear), place = (wear) => `${(100 * wear) / maxWear}%`;
  const measured = Object.entries(track.race.wear);
  const label = (stops, width) => (width > 72 ? stopsText(stops) : width > 16 ? stops : "");
  $("wear-ranges").innerHTML = ranges.map(({ stops, from, to }) =>
    `<span class="${race.wear >= from && (race.wear < to || to === maxWear) ? "chosen" : ""}" style="left: ${place(from)}; width: ${place(to - from)}">` +
    `${label(stops, ((to - from) / maxWear) * $("wear-ranges").clientWidth)}</span>`).join("") +
    measured.map(([, wear]) => `<b style="left: ${place(Math.min(wear, maxWear))}"></b>`).join("");
  $("wear-measured").innerHTML = measured.length
    ? `Medido em corridas secas de F1, s por volta: ${measured.map(([season, wear]) => `<button data-wear="${wear}">${season}: ${wear.toFixed(3)}</button>`).join(" ")}`
    : "Nesta pista não foi medido: o valor inicial é a média de outras, em corridas secas de F1.";
  if (plans.length === 0) {
    $("strategy-summary").textContent = "Não cabem tantas paradas em tão poucas voltas.";
    $("strategy-rows").innerHTML = "";
    return;
  }
  $("strategy-summary").textContent = strategySummary(plans, ranges);
  $("strategy-rows").innerHTML = plans.map(({ stops, stints, cost, gap, best }) => {
    let lapNumber = 0;
    const when = stints.slice(0, -1).map((laps) => (lapNumber += laps)).join(", ");
    return `<tr class="${best ? "best" : ""}"><td>${stops}</td><td>${when || "—"}</td>` +
      `<td>${formatRaceTime(race.laps * lap.lap_time + cost)}</td><td>${best ? "—" : `+${gap.toFixed(1)} s`}</td></tr>`;
  }).join("");
}

// ---------- Tempos nesta pista ----------
// O último cálculo da tabela: {trackId, surface, running, failed: chave do carro → erro}.
let ranking = null;

const savedLap = (vehicle) => state.carLaps.get(carKey(state.track.id, vehicle));

async function computeRanking() {
  const { track, surface } = state;
  const job = { trackId: track.id, surface, running: true, failed: new Map() };
  ranking = job;
  showRanking();
  // Um por vez, para a página continuar respondendo. Para se a pista ou a condição dela mudar, e
  // inclui um carro salvo no meio do caminho.
  while (ranking === job && state.track.id === track.id && state.surface === surface) {
    const next = state.vehicles.find((vehicle) => !savedLap(vehicle) && !job.failed.has(carKey(track.id, vehicle)));
    if (!next) break;
    try {
      await bestLap(track, next);
    } catch (err) {
      job.failed.set(carKey(track.id, next, surface), err.message);
    }
    showRanking();
  }
  job.running = false;
  showRanking();
}

function rankingRow({ vehicle, lap }, position, leader) {
  const { id, name } = vehicle, value = `car-${id}`;
  const compared = state.reference && state.reference.value === value;
  const tags = [id === state.vehicle.id && "no painel", compared && "em comparação"].filter(Boolean).join(", ");
  const error = ranking.failed.get(carKey(state.track.id, vehicle));
  const cells = lap
    ? [position, formatLapTime(lap.lap_time), position === 1 ? "—" : `${formatDelta(lap.lap_time - leader, 2)} s`,
      `${(Math.max(...lap.v) * 3.6).toFixed(0)} km/h`]
    : ["", error ? "erro" : ranking.running ? "…" : "—", "", ""];
  const [place, ...numbers] = cells;
  return `<tr data-car="${value}" class="${lap ? "" : "missing"}${compared ? " compared" : ""}"${error ? ` title="${escapeHtml(error)}"` : ""}>` +
    `<td>${place}</td><td><button${lap ? "" : " disabled"}>${escapeHtml(name)}</button>${tags && `<small>${tags}</small>`}</td>` +
    `${numbers.map((text) => `<td>${text}</td>`).join("")}</tr>`;
}

function showRanking() {
  $("ranking").hidden = !state.track || !state.vehicle;
  if ($("ranking").hidden) return;
  const shown = Boolean(ranking) && ranking.trackId === state.track.id && ranking.surface === state.surface;
  $("ranking-result").hidden = !shown;
  $("ranking-intro").hidden = shown;
  const laps = state.vehicles.map((vehicle) => ({ vehicle, lap: savedLap(vehicle) }));
  const done = laps.filter(({ lap }) => lap).sort((a, b) => a.lap.lap_time - b.lap.lap_time);
  const button = $("compute-ranking"), running = shown && ranking.running;
  button.disabled = running;
  button.textContent = running
    ? `Calculando ${Math.min(done.length + ranking.failed.size + 1, laps.length)} de ${laps.length}…` : "Calcular tempos";
  // Completa, a tabela só precisa do botão de novo se um carro for salvo ou alterado.
  button.hidden = shown && !running && done.length === laps.length;
  if (!shown) return;
  const rows = [...done, ...laps.filter(({ lap }) => !lap)]
    .map((entry, i) => rankingRow(entry, i + 1, done.length ? done[0].lap.lap_time : 0)).join("");
  // Só troca as linhas quando mudam: a página é redesenhada a cada movimento de um ponto.
  if (rows === showRanking.rows) return;
  showRanking.rows = rows;
  const focused = document.activeElement.closest("#ranking-rows tr");
  $("ranking-rows").innerHTML = rows;
  if (focused) $("ranking-rows").querySelector(`[data-car="${focused.dataset.car}"] button`)?.focus();
}

// ---------- O que não está salvo ----------
const PARAMS = [...Object.keys(GAIN_LABELS), "width", "kerb_use"];

const savedVehicle = () => state.vehicles.find((vehicle) => vehicle.id === state.vehicle.id);
const savedLine = () => state.trajectories.find((line) => line.id === state.trajectoryId);

// Os parâmetros do painel que diferem do veículo salvo. O formulário converte unidades: uma
// diferença na última casa não é mudança.
function vehicleEdits() {
  const saved = savedVehicle(), now = state.vehicle;
  if (!saved) return {}; // acabou de ser excluído, e outro já vai entrar no lugar
  const same = (a, b) => a === b || (a !== null && b !== null && Math.abs(a - b) <= 1e-9 * Math.abs(a));
  return Object.fromEntries(PARAMS.filter((field) => !same(saved[field], now[field])).map((field) => [field, now[field]]));
}

function lineIsEdited() {
  const saved = savedLine();
  return Boolean(saved) && JSON.stringify(saved.control_points) !== JSON.stringify(state.controlPoints);
}

function showUnsaved() {
  $("line-unsaved").hidden = !lineIsEdited();
  const edits = state.vehicle ? Object.keys(vehicleEdits()) : [];
  $("vehicle-unsaved").hidden = edits.length === 0;
  // Sem a unidade: "Massa (kg)" → "massa".
  const names = edits.map((field) => paramLabel(field).replace(/ \(.*\)$/, ""));
  $("vehicle-unsaved").firstElementChild.textContent = `Não salvo: ${names.join(", ")}.`;
}

// ---------- Lembrar a tela ----------
// O navegador guarda o que está na tela, para a página voltar igual. Pista e veículo vão pelo
// nome, que é único: os ids mudam se o banco for refeito. Do veículo vão só as mudanças, para
// uma correção no carro salvo não ficar escondida atrás de uma cópia antiga.
const SCREEN_KEY = "racing-line-screen";
const SCREEN_VERSION = 1; // aumente ao mudar o formato: o que está guardado é ignorado
let screenIsReady = false; // enquanto uma pista carrega, a tela mistura duas
let screenTimer = null;

function saveScreen() {
  if (!screenIsReady || !state.vehicle || !savedVehicle()) return;
  const { reference } = state;
  const screen = {
    version: SCREEN_VERSION,
    track: state.track.name,
    surface: state.surface,
    race: state.race,
    vehicle: {
      name: savedVehicle().name, edits: vehicleEdits(), wingBase: state.wingBase,
      typed: $("vehicle-name").value, suggested: state.suggestedVehicle,
    },
    line: {
      id: state.trajectoryId, points: savedLine() && !lineIsEdited() ? null : state.controlPoints,
      typed: $("trajectory-name").value, suggested: state.suggestedName,
      previousPoints: state.previousPoints, optimized: state.optimizedLine === lineKey(),
    },
    reference: reference && { value: reference.value, car: reference.vehicle ? reference.vehicle.name : null },
    camera: driveView && driveView.camera,
  };
  try {
    localStorage.setItem(SCREEN_KEY, JSON.stringify(screen));
  } catch {
    // Sem espaço ou com o armazenamento bloqueado, a página só não lembra.
  }
}

function saveScreenSoon() {
  clearTimeout(screenTimer);
  screenTimer = setTimeout(saveScreen, 500);
}

function readScreen() {
  try {
    const screen = JSON.parse(localStorage.getItem(SCREEN_KEY));
    return screen && screen.version === SCREEN_VERSION ? screen : null;
  } catch {
    return null;
  }
}

// Um conteúdo estragado não pode impedir a página de abrir, nem agora nem na próxima vez.
function tryToRestore(step) {
  try {
    step();
  } catch {
    localStorage.removeItem(SCREEN_KEY);
  }
}

function restoreVehicle({ name, edits, wingBase, typed, suggested }) {
  const saved = state.vehicles.find((vehicle) => vehicle.name === name);
  if (!saved) return;
  pickVehicle(saved);
  Object.assign(state.vehicle, edits);
  if ("cl_a" in edits || "cd_a" in edits) state.wingBase = wingBase;
  vehicleToForm();
  $("vehicle-name").value = typed;
  state.suggestedVehicle = suggested;
}

// Depois de a pista carregar. Se o traçado foi excluído, fica o que a pista abriria.
function restoreLine({ line, reference, race }) {
  if (race) pickRace(race);
  const saved = state.trajectories.find((trajectory) => trajectory.id === line.id);
  if (line.id !== null && !saved) return;
  state.trajectoryId = line.id;
  state.controlPoints = (line.points || saved.control_points).map((point) => ({ ...point }));
  $("trajectory-select").value = saved ? String(saved.id) : "";
  $("trajectory-name").value = line.typed;
  state.suggestedName = line.suggested;
  state.previousPoints = line.previousPoints;
  if (line.optimized) state.optimizedLine = lineKey();
  if (reference) {
    const car = state.vehicles.find((vehicle) => vehicle.name === reference.car);
    selectReference(reference.car ? (car ? `car-${car.id}` : "") : reference.value);
  }
  fillReferenceOptions();
}

window.addEventListener("pagehide", saveScreen);

// ---------- Comparação ----------
const lapRequests = new Map(); // voltas de `bestLap` a caminho

// A volta de um carro no melhor traçado para ele. A comparação e a tabela de tempos podem pedir
// a mesma, até ao mesmo tempo: ela é calculada uma vez só.
async function bestLap(track, vehicle, surface = state.surface) {
  const key = carKey(track.id, vehicle, surface);
  if (state.carLaps.has(key)) return state.carLaps.get(key);
  if (!lapRequests.has(key)) {
    lapRequests.set(key, postJSON("/api/optimize", { track_id: track.id, surface, vehicle })
      .then(({ lap }) => { state.carLaps.set(key, lap); return lap; })
      .finally(() => lapRequests.delete(key)));
  }
  return lapRequests.get(key);
}

// Calcula a volta de referência que falta. A de um traçado e a da pista seca usam o veículo
// atual, e são refeitas quando ele muda; a de outro carro usa o melhor traçado para ele.
async function updateReference() {
  const ref = state.reference;
  if (!ref || ref.value === "pole" || !state.track || !state.vehicle) return;
  if (ref.vehicle) {
    if (ref.lap) return;
    setStatus(`otimizando o traçado de "${ref.vehicle.name}" para comparar…`);
    ref.lap = await bestLap(state.track, ref.vehicle);
    return;
  }
  const key = carKey(state.track.id, state.vehicle);
  if (ref.key === key) return;
  ref.lap = ref.value === "dry" ? await bestLap(state.track, state.vehicle, "dry") : await postJSON("/api/laptime", {
    track_id: state.track.id,
    surface: state.surface,
    vehicle: state.vehicle,
    control_points: ref.controlPoints,
  });
  ref.key = key;
}

// `value`: "" (sem comparação), "pole" (volta real), "dry" (o mesmo carro na pista seca), "previous"
// (linha antes de otimizar), "car-" e o id de um veículo, ou o id de um traçado.
function selectReference(value) {
  if (value === "pole") {
    const lap = state.track.pole_lap;
    state.reference = lap && { value, lap };
    return;
  }
  if (value === "dry") {
    state.reference = state.surface === "dry" ? null : { value, lap: null, key: null };
    return;
  }
  if (value.startsWith("car-")) {
    const vehicle = state.vehicles.find((v) => `car-${v.id}` === value);
    state.reference = vehicle
      ? { value, vehicle, lap: state.carLaps.get(carKey(state.track.id, vehicle)) || null }
      : null;
    return;
  }
  let controlPoints = null;
  if (value === "previous") {
    controlPoints = state.previousPoints;
  } else if (value !== "") {
    const saved = state.trajectories.find((t) => String(t.id) === value);
    controlPoints = saved ? saved.control_points : null;
  }
  state.reference = controlPoints ? { value, controlPoints, lap: null, key: null } : null;
}

function optionGroup(label, options) {
  const group = document.createElement("optgroup");
  group.label = label;
  group.append(...options.map(([name, value]) => new Option(name, String(value))));
  return group;
}

function fillReferenceOptions() {
  const sel = $("reference-select");
  const value = state.reference ? state.reference.value : "";
  sel.innerHTML = "";
  sel.add(new Option("— sem comparação —", ""));
  const { pole_lap: pole, official_sectors: official } = state.track;
  if (pole) sel.add(new Option(`pole de ${pole.season} (volta real)`, "pole"));
  else if (official) {
    // Só há telemetria nas pistas com setores oficiais, e cada pessoa baixa a sua.
    sel.add(new Option(`pole de ${official.season} — baixe com "make poles"`, "pole"));
    sel.options[1].disabled = true;
  }
  if (state.surface !== "dry") sel.add(new Option("este carro na pista seca", "dry"));
  if (state.previousPoints) sel.add(new Option("linha antes de otimizar", "previous"));
  sel.append(
    optionGroup("Traçados salvos, com o veículo atual", state.trajectories.map((t) => [t.name, t.id])),
    optionGroup("Outro veículo, no melhor traçado dele", state.vehicles.map((v) => [v.name, `car-${v.id}`])),
  );
  // Os pontos ou o carro salvos podem ter mudado, e a referência pode ter sido excluída.
  selectReference(value);
  sel.value = state.reference ? value : "";
}

const isPole = () => Boolean(state.reference) && state.reference.value === "pole";
const isDryLap = () => Boolean(state.reference) && state.reference.value === "dry";

function referenceName() {
  if (isPole()) return `pole de ${state.reference.lap.season}${state.surface === "dry" ? "" : " (seca)"}`;
  if (isDryLap()) return "pista seca";
  const vehicle = state.reference && state.reference.vehicle;
  if (!vehicle) return "referência";
  // O próprio carro, comparado com as mudanças que estão no painel.
  return vehicle.id === state.vehicle.id ? `${vehicle.name} (salvo)` : vehicle.name;
}

// ---------- Recalcular ----------
let computing = false, pendingCompute = false, computation = null;

// Termina quando a volta na tela é a dos dados atuais, mesmo que outro cálculo já estivesse em
// andamento: quem espera pode então mostrar a própria mensagem, e ela não é apagada.
async function recompute() {
  if (!state.track || !state.vehicle) return;
  if (state.controlPoints.length < 3) {
    state.lap = null;
    render();
    updateGains();
    return;
  }
  if (computing) pendingCompute = true;
  else computation = computeLap();
  await computation;
}

async function computeLap() {
  computing = true;
  let failed = false;
  const { track, surface } = state;
  try {
    const t0 = performance.now();
    const [lap] = await Promise.all([
      postJSON("/api/laptime", {
        track_id: track.id,
        surface,
        vehicle: state.vehicle,
        control_points: state.controlPoints,
      }),
      updateReference(),
    ]);
    // Se a pista ou a condição dela mudou enquanto isso, a volta é da anterior.
    if (state.track === track && state.surface === surface) state.lap = lap;
    setStatus(`recalculado em ${(performance.now() - t0).toFixed(0)} ms`);
  } catch (err) {
    failed = true;
    setStatus(err.message, true);
  } finally {
    computing = false;
    render();
    if (pendingCompute) { pendingCompute = false; await recompute(); }
    // Arrastando um ponto, a volta muda sem parar: a análise espera ele ser solto.
    else if (!failed && state.drag === null) updateGains();
  }
}

// ---------- UI ----------
const $ = (id) => document.getElementById(id);

function setStatus(msg, isError = false) {
  $("status").textContent = msg;
  $("status").className = "status" + (isError ? " error" : "");
}

function formatLapTime(t) {
  const min = Math.floor(t / 60);
  const sec = (t - 60 * min).toFixed(2).padStart(5, "0");
  return `${min}:${sec}`;
}

// Um setor só passa de um minuto com carros lentos em pistas longas.
function formatSectorTime(t) {
  return t < 60 ? t.toFixed(2) : formatLapTime(t);
}

// Para o nome que a pessoa deu a um veículo poder entrar num innerHTML.
function escapeHtml(text) {
  return text.replace(/[&<>"]/g, (char) => `&#${char.charCodeAt(0)};`);
}

// Diferença com sinal: "−0.42", "+0.10", "0".
function formatDelta(seconds, digits) {
  const text = Math.abs(seconds).toFixed(digits);
  if (Number(text) === 0) return "0";
  return (seconds < 0 ? "−" : "+") + text;
}

// Diferença em segundos, com a cor de quem está na frente.
function showDelta(element, seconds) {
  const text = formatDelta(seconds, 2);
  element.textContent = `${text} s`;
  element.className = text === "0" ? "" : seconds < 0 ? "ahead" : "behind";
}

function render() {
  const referenceLap = state.reference && state.reference.lap;
  state.comparison = state.lap && referenceLap ? compareLaps(state.lap, referenceLap, state.track.length) : null;
  const cmp = state.comparison;
  $("delta-block").hidden = $("legend-reference").hidden = !cmp;
  $("legend-grip").hidden = Boolean(cmp);
  $("legend-current").textContent = cmp ? "atual" : "velocidade";
  $("delta-summary").textContent = !cmp ? "" : state.reference.vehicle || isDryLap() ? carsSummary(cmp) : comparisonSummary();
  $("lap-delta").textContent = cmp ? `${formatDelta(state.lap.lap_time - referenceLap.lap_time, 2)} s vs ${referenceName()}` : "";
  document.querySelectorAll(".reference-name").forEach((element) => { element.textContent = referenceName(); });
  drawTrack();
  $("picked-point").hidden = pickedIndex() < 0;
  $("touch-hint").hidden = pickedIndex() >= 0;
  showHistory();
  showUnsaved();
  saveScreenSoon();
  showSectors();
  drawSpeedChart();
  drawDeltaChart();
  showWing();
  showStrategy();
  showRanking();
  updateDriveView();
  $("stat-points").textContent = String(state.controlPoints.length);
  $("stat-altitude").textContent = state.track ? `${state.track.altitude.toFixed(0)} m` : "—";
  $("stat-air").textContent = state.track ? `${formatDelta(100 * (state.track.air_ratio - 1), 0)}%` : "—";
  showGrip();
  // Renomear e excluir só valem para um traçado salvo.
  $("rename-trajectory").disabled = $("delete-trajectory").disabled = state.trajectoryId === null;
  if (state.lap) {
    $("lap-time").textContent = formatLapTime(state.lap.lap_time);
    $("stat-length").textContent = (state.lap.length / 1000).toFixed(3) + " km";
    const vAvg = state.lap.length / state.lap.lap_time;
    $("stat-vavg").textContent = (vAvg * 3.6).toFixed(1) + " km/h";
    $("stat-vmax").textContent = (Math.max(...state.lap.v) * 3.6).toFixed(1) + " km/h";
  } else {
    $("lap-time").textContent = "—";
    $("stat-length").textContent = "—";
    $("stat-vavg").textContent = "—";
    $("stat-vmax").textContent = "—";
  }
}

function fillVehicleOptions() {
  const groups = [["Meus veículos", false], ["Originais", true]].map(([label, original]) =>
    optionGroup(label, state.vehicles.filter((v) => v.original === original).map(({ name, id }) => [name, id])));
  $("vehicle-select").replaceChildren(...groups.filter((group) => group.children.length > 0));
}

function pickVehicle(vehicle) {
  state.vehicle = { ...vehicle };
  // Um carro salvo com a asa ideal guarda também a asa de que ela partiu.
  state.wingBase = { cl_a: vehicle.base_cl_a ?? vehicle.cl_a, cd_a: vehicle.base_cd_a ?? vehicle.cd_a };
  vehicleToForm();
  $("vehicle-select").value = String(vehicle.id);
  // Um original é salvo com outro nome: o campo começa vazio.
  $("vehicle-name").value = vehicle.original ? "" : vehicle.name;
  $("rename-vehicle").disabled = $("delete-vehicle").disabled = vehicle.original;
}

// Veículo: linhas do formulário ↔ objeto (com conversões kW / km/h).
function vehicleToForm() {
  const v = state.vehicle;
  const set = (p, val) => { document.querySelector(`[data-param="${p}"]`).value = val; };
  set("mass", v.mass);
  set("power_kw", Number((v.power / 1000).toFixed(3)));
  set("a_accel_max", v.a_accel_max);
  set("a_brake_max", v.a_brake_max);
  set("a_brake_cap", v.a_brake_cap ?? "");
  set("a_lat_max", v.a_lat_max);
  set("cd_a", v.cd_a);
  set("cl_a", v.cl_a);
  set("crr", v.crr);
  set("v_max_kmh", Number((v.v_max * 3.6).toFixed(3)));
  set("width", v.width);
  set("kerb_use", v.kerb_use);
}

function formToVehicle() {
  const get = (p) => parseFloat(document.querySelector(`[data-param="${p}"]`).value) || 0;
  const { cl_a: clA, cd_a: cdA } = state.vehicle || {};
  state.vehicle = {
    ...state.vehicle,
    mass: get("mass"),
    power: get("power_kw") * 1000,
    a_accel_max: get("a_accel_max"),
    a_brake_max: get("a_brake_max"),
    // Vazio é "sem teto", e não zero.
    a_brake_cap: document.querySelector('[data-param="a_brake_cap"]').value === "" ? null : get("a_brake_cap"),
    a_lat_max: get("a_lat_max"),
    cd_a: get("cd_a"),
    cl_a: get("cl_a"),
    crr: get("crr"),
    v_max: get("v_max_kmh") / 3.6,
    width: get("width"),
    kerb_use: get("kerb_use"),
  };
  // Um arrasto ou um downforce digitado é outra asa de partida.
  const { cl_a, cd_a } = state.vehicle;
  if (cl_a !== clA || cd_a !== cdA) state.wingBase = { cl_a, cd_a };
}

// ---------- Visão do carro ----------
let driveView = null;

function startDriveView() {
  try {
    driveView = new DriveView($("drive-canvas"), showCar);
    updateDriveControls();
  } catch (err) {
    // Sem WebGL 2 o resto da página continua funcionando.
    $("drive-message").textContent = `Não dá para mostrar o carro na pista: ${err.message}.`;
    $("drive-restart").disabled = $("drive-play").disabled = $("drive-camera").disabled = true;
  }
}

function updateDriveView() {
  if (!driveView || !state.track) return;
  driveView.setTrack(state.track);
  driveView.setWetness({ dry: 0, damp: 0.5, wet: 1 }[state.surface]);
  if (state.vehicle) driveView.setVehicle(state.vehicle);
  driveView.setLap(state.lap);
  driveView.setReference(state.comparison ? state.reference.lap : null, isPole() ? POLE_CAR : (state.reference && state.reference.vehicle) || state.vehicle);
  $("ghost-hint").hidden = !state.comparison;
  $("pole-hint").hidden = !state.comparison || !isPole();
  updateDriveControls();
  // Mesmo pausado: a seta precisa acompanhar o zoom do mapa.
  driveView.requestFrame();
}

// A aderência da pista e, com chuva, quanto a água tira dela.
function showGrip() {
  const { track, surface } = state;
  if (!track) return;
  const change = (grip) => `${formatDelta(100 * (grip - 1), 0)}%`, left = track.surface_grip[surface];
  $("stat-grip").textContent = track.grip === null && surface === "dry" ? "não medida" : change((track.grip || 1) * left);
  $("surface-note").hidden = surface === "dry";
  $("surface-note").textContent = `${change(left)} de grip, medido em voltas de F1 com esse pneu. Para os outros carros, é uma suposição.`;
}

function updateDriveControls() {
  $("drive-play").textContent = driveView.playing ? "❚❚ Pausar" : "▶ Andar";
  $("drive-camera").textContent = `Câmera: ${CAMERAS[driveView.camera]}`;
}

function moveMarker(marker, pose) {
  const [x, y] = toScreen(pose.x, pose.y);
  marker.style.transform = `translate(${x}px, ${y}px) rotate(${-pose.heading}rad)`;
}

// O fantasma: seta no mapa, velocidade dele e a diferença desde o ponto em que estavam juntos.
function showGhost(ghost) {
  $("ghost-marker").toggleAttribute("hidden", !ghost);
  $("drive-gap").hidden = $("drive-ghost-speed").hidden = !ghost;
  if (!ghost) return;
  moveMarker($("ghost-marker"), ghost.pose);
  showDelta($("drive-gap-value"), ghost.gap);
  $("drive-gap-since").textContent = `desde ${ghost.together === 0 ? "a largada" : `o km ${(ghost.together / 1000).toFixed(1)}`}`;
  $("drive-ghost-speed").textContent = `${referenceName()} ${(ghost.pose.v * 3.6).toFixed(0)} km/h`;
}

// A cada quadro: painel do carro, setas no mapa e cursor no gráfico de velocidade.
function showCar(pose, ghost) {
  showGhost(ghost);
  for (const id of ["drive-hud", "car-marker", "car-cursor"]) $(id).toggleAttribute("hidden", !pose);
  // Com pontos suficientes a volta só está sendo calculada: não é hora de pedir pontos.
  $("drive-message").hidden = Boolean(pose) || state.controlPoints.length >= 3;
  if (!pose) return;

  $("drive-time").textContent = formatLapTime(pose.time);
  $("drive-speed").textContent = (pose.v * 3.6).toFixed(0);
  const g = Math.hypot(pose.along, pose.lateral) / GRAVITY;
  $("drive-g").textContent = `${g.toFixed(1)} g`;
  // O anel de fora vale 5 g para os carros com muito downforce e 2 g para os outros.
  const ring = (driveView.driver.motion.strongest > 2.2 * GRAVITY ? 5 : 2) * GRAVITY;
  const reach = 30 / Math.max(ring, g * GRAVITY);
  $("g-dot").setAttribute("cx", (pose.lateral * reach).toFixed(1));
  $("g-dot").setAttribute("cy", (pose.along * reach).toFixed(1));

  moveMarker($("car-marker"), pose);
  const plotWidth = speedCanvas.clientWidth - CHART_PAD.left - CHART_PAD.right;
  const cursor = $("car-cursor").style;
  cursor.height = `${speedCanvas.clientHeight - CHART_PAD.top - CHART_PAD.bottom}px`;
  cursor.transform = `translate(${speedCanvas.offsetLeft + CHART_PAD.left + (pose.station / state.track.length) * plotWidth}px, ${speedCanvas.offsetTop + CHART_PAD.top}px)`;
}

// ---------- Carregamento ----------
// `restore`: põe na tela o que havia nesta pista, em vez do primeiro traçado dela.
async function loadTrack(trackId, restore = null) {
  screenIsReady = false;
  // A pole, um carro e a pista seca valem em qualquer pista; um traçado, só na dele.
  const kept = isPole() || isDryLap() || (state.reference && state.reference.vehicle) ? state.reference.value : null;
  state.track = await api(`/api/tracks/${trackId}`);
  pickRace(usualRace(state.track));
  // A volta da pista anterior não vale nesta, nem a análise dela.
  state.lap = null;
  updateGains();
  state.previousPoints = null;
  state.reference = null;
  forgetHistory();
  if (kept) selectReference(kept);
  fitView();
  await loadTrajectories();
  if (restore) restore();
  screenIsReady = true;
  recompute();
}

async function loadTrajectories() {
  state.trajectories = await api(`/api/trajectories?track_id=${state.track.id}`);
  const sel = $("trajectory-select");
  sel.innerHTML = "";
  const optNew = new Option("— novo traçado —", "");
  sel.add(optNew);
  state.trajectories.forEach((tr) => sel.add(new Option(tr.name, String(tr.id))));
  fillReferenceOptions();
  if (state.trajectories.length > 0) {
    const first = state.trajectories[0];
    sel.value = String(first.id);
    state.trajectoryId = first.id;
    state.controlPoints = first.control_points.map((cp) => ({ ...cp }));
    $("trajectory-name").value = first.name;
  } else {
    state.trajectoryId = null;
    state.controlPoints = [];
    $("trajectory-name").value = "";
  }
}

const firstVehicle = () => state.vehicles.find((vehicle) => vehicle.original) || state.vehicles[0];

function pickSurface(surface) {
  const known = [...$("surface-select").options].some((option) => option.value === surface);
  state.surface = $("surface-select").value = known ? surface : "dry";
}

async function init() {
  try {
    [state.tracks, state.vehicles] = await Promise.all([api("/api/tracks"), api("/api/vehicles")]);
    const trackSel = $("track-select");
    state.tracks.forEach((t) => trackSel.add(new Option(`${t.name} (${(t.length / 1000).toFixed(1)} km)`, String(t.id))));
    fillVehicleOptions();
    const screen = readScreen();
    if (state.vehicles.length > 0) pickVehicle(firstVehicle());
    if (screen && state.vehicles.length > 0) tryToRestore(() => restoreVehicle(screen.vehicle));
    if (state.tracks.length > 0) {
      const remembered = screen && state.tracks.find((track) => track.name === screen.track);
      const { id } = remembered || state.tracks[0];
      trackSel.value = String(id);
      if (remembered) pickSurface(screen.surface);
      await loadTrack(id, remembered && (() => tryToRestore(() => restoreLine(screen))));
      // A câmera do fantasma só existe depois que ele entra na pista.
      await computation;
      if (screen && driveView) { driveView.setCamera(screen.camera); updateDriveControls(); }
    } else {
      setStatus("nenhuma pista no banco — rode: python -m app.seed", true);
    }
  } catch (err) {
    setStatus("falha ao carregar dados: " + err.message, true);
  }
  render();
}

// ---------- Eventos: canvas da pista ----------
let dragThrottle = 0;
// O passo que o arraste vai virar, se mudar alguma coisa: {name, before}. `grab` é a distância do
// dedo ao centro do ponto, para ele não pular para baixo do dedo.
let dragStart = null;

function mapPosition(e) {
  const rect = trackCanvas.getBoundingClientRect();
  return [e.clientX - rect.left, e.clientY - rect.top];
}

// Cria um ponto se o lugar for razoavelmente perto da pista: três larguras dela ou `reach` px.
function addPoint(sx, sy, reach = 0) {
  const near = nearestOnTrack(...toWorld(sx, sy));
  const widest = Math.max(...state.track.w_left, ...state.track.w_right);
  if (near.dist >= Math.max(3 * widest, reach / view.scale)) return false;
  state.controlPoints.push({ s: near.s, alpha: near.alpha });
  return true;
}

function removePoint(index) {
  remember("remover ponto", takeSnapshot());
  state.controlPoints.splice(index, 1);
  recompute();
}

function startDrag(index, name, before, grab = [0, 0]) {
  dragStart = { name, before, grab };
  state.drag = index;
}

function moveDrag(sx, sy) {
  const { grab } = dragStart, near = nearestOnTrack(...toWorld(sx + grab[0], sy + grab[1]));
  const point = { s: near.s, alpha: near.alpha };
  if (state.picked === state.controlPoints[state.drag]) state.picked = point;
  state.controlPoints[state.drag] = point;
  render();
  const now = performance.now();
  if (now - dragThrottle > 50) {
    dragThrottle = now;
    recompute();
  }
}

const dragChanged = () => state.controlPoints.some((point, i) => point !== dragStart.before.points[i]);

function endDrag() {
  state.drag = null;
  if (dragChanged()) remember(dragStart.name, dragStart.before);
  recompute();
}

// Larga o ponto onde ele estava antes do arraste.
function cancelDrag() {
  const { points } = dragStart.before, changed = dragChanged();
  if (state.picked === state.controlPoints[state.drag]) state.picked = points[state.drag];
  state.controlPoints = [...points];
  state.drag = null;
  if (changed) recompute();
}

// O dedo e a caneta usam os gestos mais abaixo.
trackCanvas.addEventListener("pointerdown", (e) => {
  if (!state.track) return;
  const [sx, sy] = mapPosition(e);
  if (e.pointerType !== "mouse") { touchDown(e.pointerId, sx, sy); return; }
  // Botão direito ou do meio: pan da visualização.
  if (e.button === 1 || e.button === 2) {
    pan = { startX: sx, startY: sy, ox: view.ox, oy: view.oy };
    trackCanvas.style.cursor = "grabbing";
    return;
  }
  if (e.button !== 0) return;
  state.picked = null;
  const before = takeSnapshot(), hit = hitControlPoint(sx, sy);
  if (hit !== null) {
    startDrag(hit, "mover ponto", before);
  } else if (addPoint(sx, sy)) {
    startDrag(state.controlPoints.length - 1, "criar ponto", before);
    recompute();
  }
  render();
});

trackCanvas.addEventListener("pointermove", (e) => {
  if (!state.track) return;
  const [sx, sy] = mapPosition(e);
  if (e.pointerType !== "mouse") { touchMove(e.pointerId, sx, sy); return; }
  if (pan !== null) {
    view.ox = pan.ox + (sx - pan.startX);
    view.oy = pan.oy + (sy - pan.startY);
    render();
    return;
  }
  if (state.drag !== null) {
    moveDrag(sx, sy);
  } else {
    const prev = state.hoverPoint;
    state.hoverPoint = hitControlPoint(sx, sy);
    trackCanvas.style.cursor = state.hoverPoint !== null ? "grab" : "crosshair";
    if (prev !== state.hoverPoint) render();
  }
});

window.addEventListener("pointerup", (e) => {
  if (e.pointerType !== "mouse") { touchUp(e.pointerId, false); return; }
  if (pan !== null) {
    pan = null;
    trackCanvas.style.cursor = "crosshair";
  }
  if (state.drag !== null) endDrag();
});

window.addEventListener("pointercancel", (e) => touchUp(e.pointerId, true));

// ---------- Eventos: gestos no mapa ----------
// Um dedo que desliza rola a página, mesmo por cima dos pontos: num celular eles cobrem boa parte
// do mapa, e rolar mudaria o traçado sem querer. Para mover um ponto, segure-o um instante, ou toque
// nele antes: o ponto escolhido (`state.picked`) já sai com o dedo.
const FINGER = 22;     // raio do toque (px)
const HOLD_TIME = 200; // tempo para pegar um ponto (ms)
const SLOP = 8;        // o que o dedo treme parado (px)
const fingers = new Map(); // dedos no mapa: id → [x, y]
// O que os dedos estão fazendo, null sem dedo no mapa. `kind`: "touch", ainda não se sabe; "drag",
// arrastando um ponto; "pinch", dois dedos; "over", nada que o mapa precise acompanhar.
let gesture = null;

const distance = ([ax, ay], [bx, by]) => Math.hypot(ax - bx, ay - by);
const pickedIndex = () => state.controlPoints.indexOf(state.picked);

function pointOnScreen(index) {
  return toScreen(...controlPointXY(state.controlPoints[index]));
}

function grabPoint(index) {
  const [px, py] = pointOnScreen(index), [sx, sy] = gesture.start;
  state.picked = state.controlPoints[index];
  startDrag(index, "mover ponto", takeSnapshot(), [px - sx, py - sy]);
  gesture.kind = "drag";
  render();
}

function touchDown(id, sx, sy) {
  fingers.set(id, [sx, sy]);
  if (fingers.size === 1) {
    gesture = { kind: "touch", start: [sx, sy], moved: false };
    const picked = pickedIndex(), hit = hitControlPoint(sx, sy, FINGER);
    // Com outros pontos por perto, o escolhido tem preferência.
    if (picked >= 0 && distance(pointOnScreen(picked), [sx, sy]) < FINGER) grabPoint(picked);
    else if (hit !== null) gesture.timer = setTimeout(() => { gesture.held = true; grabPoint(hit); }, HOLD_TIME);
  } else if (fingers.size === 2) {
    clearTimeout(gesture.timer);
    if (state.drag !== null) cancelDrag();
    const [a, b] = [...fingers.values()];
    const center = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    gesture = { kind: "pinch", apart: Math.max(distance(a, b), 1), scale: view.scale, world: toWorld(...center) };
  }
}

function touchMove(id, sx, sy) {
  if (!fingers.has(id)) return;
  fingers.set(id, [sx, sy]);
  if (gesture.kind === "pinch") {
    // O lugar que estava entre os dedos continua entre eles.
    const [a, b] = [...fingers.values()];
    view.scale = clampScale((gesture.scale * distance(a, b)) / gesture.apart);
    view.ox = (a[0] + b[0]) / 2 - view.scale * gesture.world[0];
    view.oy = (a[1] + b[1]) / 2 + view.scale * gesture.world[1];
    render();
    return;
  }
  gesture.moved ||= distance(gesture.start, [sx, sy]) > SLOP;
  if (!gesture.moved) return;
  if (gesture.kind === "drag") moveDrag(sx, sy);
  else {
    clearTimeout(gesture.timer);
    gesture.kind = "over";
  }
}

function touchUp(id, cancelled) {
  if (!fingers.has(id)) return;
  const [sx, sy] = fingers.get(id);
  fingers.delete(id);
  clearTimeout(gesture.timer);
  const { kind, moved, held } = gesture;
  // Depois da pinça, o dedo que sobra não faz mais nada.
  gesture = fingers.size > 0 ? { kind: "over", start: [sx, sy], moved: true } : null;
  if (kind === "drag" && moved && !cancelled) { endDrag(); return; }
  if (state.drag !== null) cancelDrag();
  // Segurar e soltar sem arrastar deixa o ponto escolhido: não é um toque.
  if ((kind === "touch" || kind === "drag") && !moved && !held && !cancelled) tapMap(sx, sy);
}

// Toque: escolhe o ponto, ou larga o que já estava escolhido; fora dos pontos, cria um.
function tapMap(sx, sy) {
  const hit = hitControlPoint(sx, sy, FINGER);
  if (hit !== null) {
    state.picked = state.controlPoints[hit] === state.picked ? null : state.controlPoints[hit];
  } else {
    const before = takeSnapshot();
    state.picked = null;
    if (addPoint(sx, sy, FINGER)) {
      state.picked = state.controlPoints[state.controlPoints.length - 1];
      remember("criar ponto", before);
      recompute();
    }
  }
  render();
}

// O navegador rola a página, a não ser que o gesto seja do mapa.
for (const type of ["touchstart", "touchmove"]) {
  trackCanvas.addEventListener(type, (e) => {
    if (gesture && (gesture.kind === "drag" || gesture.kind === "pinch")) e.preventDefault();
  }, { passive: false });
}
// Sem isto, dois toques seguidos também valeriam como o duplo clique, que remove o ponto.
trackCanvas.addEventListener("touchend", (e) => { if (e.cancelable) e.preventDefault(); });

$("remove-point").addEventListener("click", () => removePoint(pickedIndex()));

// ---------- Eventos: mouse e botões do mapa ----------
trackCanvas.addEventListener("contextmenu", (e) => e.preventDefault());
// O botão do meio move a visão, e não a rolagem automática do navegador.
trackCanvas.addEventListener("mousedown", (e) => { if (e.button === 1) e.preventDefault(); });

trackCanvas.addEventListener("wheel", (e) => {
  if (!state.track) return;
  e.preventDefault();
  const rect = trackCanvas.getBoundingClientRect();
  const factor = Math.pow(1.0015, -e.deltaY);
  zoomAt(e.clientX - rect.left, e.clientY - rect.top, factor);
}, { passive: false });

$("zoom-in").addEventListener("click", () => zoomAt(...canvasCenter(), 1.5));
$("zoom-out").addEventListener("click", () => zoomAt(...canvasCenter(), 1 / 1.5));
$("zoom-reset").addEventListener("click", () => { fitView(); render(); });

trackCanvas.addEventListener("dblclick", (e) => {
  const hit = hitControlPoint(...mapPosition(e));
  if (hit !== null) removePoint(hit);
});

$("undo").addEventListener("click", undo);
$("redo").addEventListener("click", redo);

window.addEventListener("keydown", (e) => {
  // Num campo de texto, Ctrl+Z é do próprio campo.
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.target.matches("input")) return;
  const key = e.key.toLowerCase();
  if (key !== "z" && key !== "y") return;
  e.preventDefault();
  if (key === "y" || e.shiftKey) redo();
  else undo();
});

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

// Ao lado do mouse; perto da borda direita, do outro lado dele. O dedo cobriria: fica acima dele.
function placeTooltip(element, e) {
  const panel = element.closest(".chart-panel").getBoundingClientRect();
  const x = e.clientX - panel.left, y = e.clientY - panel.top, room = panel.width - x;
  const left = room < element.offsetWidth + 24 ? x - element.offsetWidth - 12 : x + 16;
  element.style.left = Math.max(left, 4) + "px";
  element.style.top = (e.pointerType === "mouse" ? y + 12 : y - element.offsetHeight - 28) + "px";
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

wingCanvas.addEventListener("pointerdown", onWingMove);
wingCanvas.addEventListener("pointermove", onWingMove);
wingCanvas.addEventListener("pointerleave", () => {
  state.wingHover = null;
  $("wing-tooltip").hidden = true;
  showWing();
});

sectorButtons.forEach((button, i) => {
  button.addEventListener("click", () => driveView.seek(sectorSpans(state.track)[i][0]));
});

// ---------- Eventos: visão do carro ----------
$("drive-restart").addEventListener("click", () => driveView.seek(0));
$("drive-play").addEventListener("click", () => { driveView.toggle(); updateDriveControls(); });
$("drive-camera").addEventListener("click", () => { driveView.nextCamera(); updateDriveControls(); });

// ---------- Eventos: sidebar ----------
$("track-select").addEventListener("change", (e) => loadTrack(parseInt(e.target.value)).then(render));

$("surface-select").addEventListener("change", async (e) => {
  pickSurface(e.target.value);
  if (!state.track) return;
  // A opção "na pista seca" só existe com chuva, e a volta de outro carro é a desta condição.
  fillReferenceOptions();
  await recompute();
  if (state.lap && state.optimizedLine !== lineKey()) {
    setStatus(`pista ${SURFACES[state.surface]}: o melhor traçado é outro, otimize de novo`);
  }
});

$("vehicle-select").addEventListener("change", (e) => {
  const v = state.vehicles.find((v) => v.id === parseInt(e.target.value));
  if (v) {
    pickVehicle(v);
    recompute();
  }
});

$("vehicle-params").addEventListener("input", () => {
  formToVehicle();
  recompute();
});

$("reference-select").addEventListener("change", (e) => {
  selectReference(e.target.value);
  recompute();
});

for (const [key, id] of Object.entries(RACE_INPUTS)) {
  $(id).addEventListener("input", (e) => {
    // Um campo vazio ou fora dos limites, no meio da digitação, deixa o último valor bom.
    if (e.target.value === "" || !e.target.checkValidity()) return;
    state.race = { ...state.race, [key]: Number(e.target.value) };
    showStrategy();
    saveScreenSoon();
  });
}

$("wear-measured").addEventListener("click", (e) => {
  if (!e.target.dataset.wear) return;
  pickRace({ ...state.race, wear: e.target.dataset.wear });
  showStrategy();
  saveScreenSoon();
});

$("compute-ranking").addEventListener("click", computeRanking);

$("ranking-rows").addEventListener("click", (e) => {
  const row = e.target.closest("tr:not(.missing)");
  if (!row) return;
  selectReference(row.dataset.car);
  $("reference-select").value = row.dataset.car;
  recompute();
});

$("trajectory-select").addEventListener("change", (e) => {
  const id = e.target.value ? parseInt(e.target.value) : null;
  state.trajectoryId = id;
  if (id === null) {
    state.controlPoints = [];
    $("trajectory-name").value = "";
  } else {
    const tr = state.trajectories.find((t) => t.id === id);
    state.controlPoints = tr.control_points.map((cp) => ({ ...cp }));
    $("trajectory-name").value = tr.name;
  }
  forgetHistory();
  recompute();
});

// Solta o traçado carregado: os pontos atuais passam a ser um traçado novo, com
// `name` como sugestão. Um nome digitado pelo usuário é mantido.
function startNewTrajectory(name) {
  const input = $("trajectory-name");
  const current = input.value.trim();
  const isSaved = state.trajectories.some((t) => t.name === current);
  if (!current || isSaved || current === state.suggestedName) input.value = name;
  state.suggestedName = name;
  state.trajectoryId = null;
  $("trajectory-select").value = "";
}

// `done` e `against`: o que dizer no fim, e com o que a volta nova é comparada. `remembered`:
// quem chamou já guardou o passo, por ter mudado mais que o traçado.
async function optimizeLine(done, against, remembered = false) {
  if (!state.track || !state.vehicle) return;
  const btn = $("optimize");
  btn.disabled = true;
  showHistory();
  setStatus("otimizando traçado para este veículo…");
  try {
    const before = state.lap ? { controlPoints: state.controlPoints, lapTime: state.lap.lap_time } : null;
    const key = carKey(state.track.id, state.vehicle);
    const res = await postJSON("/api/optimize", {
      track_id: state.track.id,
      surface: state.surface,
      vehicle: state.vehicle,
    });
    // Um traçado calculado para outra pista, outro carro ou outra condição não vale para o que está na tela.
    if (key !== carKey(state.track.id, state.vehicle)) {
      setStatus("a pista ou o carro mudou durante a otimização: otimize de novo", true);
      return;
    }
    if (!remembered) remember("otimizar traçado", takeSnapshot({ line: true }));
    if (before) {
      // Compara com a linha de antes, a não ser que já haja um traçado salvo escolhido.
      state.previousPoints = before.controlPoints;
      if (!state.reference || state.reference.value === "previous") selectReference("previous");
      fillReferenceOptions();
    }
    state.controlPoints = res.control_points.map((cp) => ({ ...cp }));
    state.lap = res.lap;
    state.optimizedLine = lineKey();
    startNewTrajectory(`${state.track.name} — ${state.vehicle.name}${rainSuffix()}`);
    await updateReference();
    if (before) {
      setStatus(`${done}: ${formatLapTime(res.lap.lap_time)} (${formatDelta(res.lap.lap_time - before.lapTime, 2)} s vs ${against})`);
    } else {
      setStatus(`${done}: ${formatLapTime(res.lap.lap_time)}`);
    }
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    btn.disabled = false;
    render();
    updateGains();
  }
}

$("optimize").addEventListener("click", () => optimizeLine("traçado otimizado", "linha anterior"));

$("test-wings").addEventListener("click", testWings);

$("use-wing").addEventListener("click", () => {
  const { cl_a, cd_a } = fastestWing();
  remember("usar a asa ideal", takeSnapshot({ line: true, wing: true }));
  Object.assign(state.vehicle, { cl_a, cd_a });
  vehicleToForm();
  // Um original com a asa desta pista é outro carro: já sugere o nome, se nenhum foi digitado.
  const input = $("vehicle-name");
  if (state.vehicle.original && [state.suggestedVehicle, ""].includes(input.value.trim())) {
    input.value = state.suggestedVehicle = `${state.vehicle.name} — ${state.track.name}${rainSuffix()}`;
  }
  optimizeLine("asa ideal no carro", "asa e linha anteriores", true);
});

// Recarrega a lista e volta para o traçado `id`, mantendo os pontos que estão na tela.
async function reloadKeeping(id, name) {
  const points = state.controlPoints;
  await loadTrajectories();
  state.trajectoryId = id;
  state.controlPoints = points;
  $("trajectory-select").value = String(id);
  $("trajectory-name").value = name;
  await recompute();
}

$("save-trajectory").addEventListener("click", async () => {
  if (!state.track || state.controlPoints.length < 3) {
    setStatus("defina ao menos 3 pontos antes de salvar", true);
    return;
  }
  const name = $("trajectory-name").value.trim() || "sem nome";
  const payload = { name, track_id: state.track.id, control_points: state.controlPoints };
  // O nome decide: nome novo cria outro traçado; nome já usado substitui, com confirmação.
  const sameName = state.trajectories.filter((t) => t.name === name);
  const existing = sameName.find((t) => t.id === state.trajectoryId) || sameName[0];
  if (existing && !confirm(`Já existe um traçado "${name}" nesta pista. Substituir?`)) return;
  try {
    const saved = existing
      ? await postJSON(`/api/trajectories/${existing.id}`, payload, "PUT")
      : await postJSON("/api/trajectories", payload);
    await reloadKeeping(saved.id, name);
    setStatus(`traçado "${name}" salvo`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("rename-trajectory").addEventListener("click", async () => {
  const selected = state.trajectories.find((t) => t.id === state.trajectoryId);
  if (!selected) return;
  const name = $("trajectory-name").value.trim();
  if (!name || name === selected.name) {
    setStatus("digite o novo nome no campo e clique em Renomear", true);
    $("trajectory-name").focus();
    return;
  }
  if (state.trajectories.some((t) => t.name === name)) {
    setStatus(`já existe um traçado "${name}" nesta pista`, true);
    return;
  }
  try {
    // Só o nome muda: vão os pontos salvos, e não os que estão em edição na tela.
    await postJSON(`/api/trajectories/${selected.id}`, {
      name, track_id: selected.track_id, control_points: selected.control_points,
    }, "PUT");
    await reloadKeeping(selected.id, name);
    setStatus(`traçado "${selected.name}" renomeado para "${name}"`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("discard-line").addEventListener("click", () => {
  remember("descartar mudanças", takeSnapshot());
  state.controlPoints = savedLine().control_points.map((point) => ({ ...point }));
  recompute();
});

$("discard-vehicle").addEventListener("click", () => {
  pickVehicle(savedVehicle());
  recompute();
});

$("delete-trajectory").addEventListener("click", async () => {
  const selected = state.trajectories.find((t) => t.id === state.trajectoryId);
  if (!selected) return;
  if (!confirm(`Excluir o traçado "${selected.name}"? Não dá para desfazer.`)) return;
  try {
    await api(`/api/trajectories/${selected.id}`, { method: "DELETE" });
    await loadTrajectories();
    forgetHistory();
    await recompute();
    setStatus(`traçado "${selected.name}" excluído`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

// O carro salvo, renomeado ou excluído também pode ser a referência.
async function reloadVehicles() {
  state.vehicles = await api("/api/vehicles");
  fillVehicleOptions();
  if (state.track) fillReferenceOptions();
}

$("save-vehicle").addEventListener("click", async () => {
  if (!state.vehicle) return;
  const name = $("vehicle-name").value.trim();
  const existing = state.vehicles.find((vehicle) => vehicle.name === name);
  if (!name || (existing && existing.original)) {
    setStatus(name ? `"${name}" é um veículo original e não muda: digite outro nome` : "digite um nome para salvar o veículo", true);
    $("vehicle-name").focus();
    return;
  }
  if (existing && !confirm(`Já existe um veículo "${name}". Substituir?`)) return;
  const { cl_a: base_cl_a, cd_a: base_cd_a } = state.wingBase;
  const payload = { ...state.vehicle, name, base_cl_a, base_cd_a };
  try {
    const saved = existing
      ? await postJSON(`/api/vehicles/${existing.id}`, payload, "PUT")
      : await postJSON("/api/vehicles", payload);
    await reloadVehicles();
    pickVehicle(saved);
    await recompute();
    setStatus(`veículo "${name}" salvo`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("rename-vehicle").addEventListener("click", async () => {
  const selected = state.vehicles.find((vehicle) => vehicle.id === state.vehicle.id);
  const name = $("vehicle-name").value.trim();
  if (!name || name === selected.name) {
    setStatus("digite o novo nome no campo e clique em Renomear", true);
    $("vehicle-name").focus();
    return;
  }
  if (state.vehicles.some((vehicle) => vehicle.name === name)) {
    setStatus(`já existe um veículo "${name}"`, true);
    return;
  }
  try {
    // Só o nome muda: vão os parâmetros salvos, e os que estão em edição continuam na tela.
    await postJSON(`/api/vehicles/${selected.id}`, { ...selected, name }, "PUT");
    await reloadVehicles();
    $("vehicle-select").value = String(selected.id);
    state.vehicle.name = name;
    await recompute();
    setStatus(`veículo "${selected.name}" renomeado para "${name}"`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("delete-vehicle").addEventListener("click", async () => {
  const { id, name } = state.vehicles.find((vehicle) => vehicle.id === state.vehicle.id);
  if (!confirm(`Excluir o veículo "${name}"? Não dá para desfazer.`)) return;
  try {
    await api(`/api/vehicles/${id}`, { method: "DELETE" });
    await reloadVehicles();
    pickVehicle(firstVehicle());
    await recompute();
    setStatus(`veículo "${name}" excluído`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

// No celular, a janela também muda de tamanho quando a barra de endereço some ou o teclado aparece.
// O mapa continua igual nesses casos, e a aproximação não pode se perder.
window.addEventListener("resize", () => {
  if (view.width !== trackCanvas.clientWidth || view.height !== trackCanvas.clientHeight) fitView();
  render();
});

startDriveView();
init();

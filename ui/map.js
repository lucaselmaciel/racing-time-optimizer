"use strict";

// O mapa: enquadramento, conversão entre tela e pista, e desenho.

const trackCanvas = document.getElementById("track-canvas");

let view = { scale: 1, ox: 0, oy: 0, fitScale: 1 };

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

// ---------- Desenho ----------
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

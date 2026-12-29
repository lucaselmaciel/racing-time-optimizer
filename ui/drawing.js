"use strict";

// O que o mapa e os gráficos usam para desenhar: cores, eixos, linhas e a caixa que segue o mouse.

// Rampa sequencial (azul, escuro→claro = lento→rápido) para colorir o traçado.
const SPEED_RAMP = ["#104281", "#184f95", "#1c5cab", "#256abf", "#2a78d6",
                    "#3987e5", "#5598e7", "#6da7ec", "#86b6ef", "#9ec5f4"];
const COLOR_V = "#3987e5";
const COLOR_GRIP = "#d95926";
const COLOR_REFERENCE = "#c98500";
const COLOR_KERB = "#8c3a34";
const COLOR_SURFACE = "#1a1a19";
const COLOR_GRID = "#2c2c2a";
const COLOR_BASELINE = "#383835";
const COLOR_MUTED = "#898781";
const COLOR_TEXT = "#c3c2b7";

function setupCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w: rect.width, h: rect.height };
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

// ---------- Gráficos ----------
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

// Ao lado do mouse; perto da borda direita, do outro lado dele. O dedo cobriria: fica acima dele.
function placeTooltip(element, e) {
  const panel = element.closest(".chart-panel").getBoundingClientRect();
  const x = e.clientX - panel.left, y = e.clientY - panel.top, room = panel.width - x;
  const left = room < element.offsetWidth + 24 ? x - element.offsetWidth - 12 : x + 16;
  element.style.left = Math.max(left, 4) + "px";
  element.style.top = (e.pointerType === "mouse" ? y + 12 : y - element.offsetHeight - 28) + "px";
}

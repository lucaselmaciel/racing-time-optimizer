"use strict";

// Asa ideal: o teste das asas nesta pista, com o gráfico dele.

const wingCanvas = document.getElementById("wing-canvas");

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

wingCanvas.addEventListener("pointerdown", onWingMove);
wingCanvas.addEventListener("pointermove", onWingMove);
wingCanvas.addEventListener("pointerleave", () => {
  state.wingHover = null;
  $("wing-tooltip").hidden = true;
  showWing();
});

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

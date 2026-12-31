"use strict";

// "Comparar com": a volta de referência e o que a comparação diz em texto. As contas são de compare.js.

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
    setStatusIfStale(`otimizando o traçado de "${ref.vehicle.name}" para comparar…`);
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

// ---------- Textos da comparação ----------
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

$("reference-select").addEventListener("change", (e) => {
  selectReference(e.target.value);
  recompute();
});

"use strict";

// Tempos nesta pista: a volta de cada carro salvo, no melhor traçado dele.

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

$("compute-ranking").addEventListener("click", computeRanking);

$("ranking-rows").addEventListener("click", (e) => {
  const row = e.target.closest("tr:not(.missing)");
  if (!row) return;
  selectReference(row.dataset.car);
  $("reference-select").value = row.dataset.car;
  recompute();
});

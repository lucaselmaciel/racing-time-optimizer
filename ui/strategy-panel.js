"use strict";

// Painel da estratégia de corrida. As contas são de strategy.js.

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

for (const [key, id] of Object.entries(RACE_INPUTS)) {
  $(id).addEventListener("input", (e) => {
    // Um campo vazio ou fora dos limites, no meio da digitação, deixa o último valor bom.
    if (e.target.value === "" || !e.target.checkValidity()) return;
    state.race = { ...state.race, [key]: Number(e.target.value) };
    showStrategy();
    saveScreenSoon();
  });
}

// O navegador leva o controle para baixo do dedo já no primeiro toque. Se o gesto é de rolar a página,
// ele o cancela, mas não devolve o valor.
let wearBefore = null;
$("race-wear").addEventListener("pointerdown", () => { wearBefore = state.race.wear; });
$("race-wear").addEventListener("pointercancel", () => {
  pickRace({ ...state.race, wear: wearBefore });
  showStrategy();
  saveScreenSoon();
});

$("wear-measured").addEventListener("click", (e) => {
  if (!e.target.dataset.wear) return;
  pickRace({ ...state.race, wear: e.target.dataset.wear });
  showStrategy();
  saveScreenSoon();
});

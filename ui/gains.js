"use strict";

// O que mais melhora a volta: o ganho com uma mudança em cada parâmetro do carro.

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

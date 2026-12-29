"use strict";

// Painel do veículo: escolher, editar, salvar, renomear e excluir.

function fillVehicleOptions() {
  const groups = [["Meus veículos", false], ["Originais", true]].map(([label, original]) =>
    optionGroup(label, state.vehicles.filter((v) => v.original === original).map(({ name, id }) => [name, id])));
  $("vehicle-select").replaceChildren(...groups.filter((group) => group.children.length > 0));
}

const firstVehicle = () => state.vehicles.find((vehicle) => vehicle.original) || state.vehicles[0];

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

// O carro salvo, renomeado ou excluído também pode ser a referência.
async function reloadVehicles() {
  state.vehicles = await api("/api/vehicles");
  fillVehicleOptions();
  if (state.track) fillReferenceOptions();
}

// ---------- Eventos ----------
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

$("discard-vehicle").addEventListener("click", () => {
  pickVehicle(savedVehicle());
  recompute();
});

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

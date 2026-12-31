"use strict";

// Desfazer e refazer.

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
  setStatusIfStale(`${verb}: ${name}`);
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

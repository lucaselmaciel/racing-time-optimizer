"use strict";

// O que está na tela e não foi salvo: o aviso, e a cópia no navegador para a página voltar igual.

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
      id: state.trajectoryId, trackLength: state.track.length, points: savedLine() && !lineIsEdited() ? null : state.controlPoints,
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
  // Se o mapa da pista mudou desde então, os pontos guardados cairiam em outro lugar.
  if (line.trackLength && Math.abs(line.trackLength - state.track.length) > 1) return;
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

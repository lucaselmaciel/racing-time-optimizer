"use strict";

// Junta as partes: recalcula a volta, redesenha a página e carrega as pistas. É o último a carregar:
// os outros arquivos da página chamam `recompute` e `render`, daqui, mas só depois que ela abre.

// ---------- Recalcular ----------
let computing = false, pendingCompute = false, computation = null;

// Termina quando a volta na tela é a dos dados atuais, mesmo que outro cálculo já estivesse em
// andamento: quem espera pode então mostrar a própria mensagem, e ela não é apagada.
async function recompute() {
  statusIsStale = true;
  await updateLap();
}

async function updateLap() {
  if (!state.track || !state.vehicle) return;
  if (state.controlPoints.length < 3) {
    setLap(null);
    render();
    updateGains();
    return;
  }
  if (computing) pendingCompute = true;
  else computation = computeLap();
  await computation;
}

async function computeLap() {
  computing = true;
  let failed = false;
  const { track, surface } = state, changes = lapChanges;
  try {
    const t0 = performance.now();
    const [lap] = await Promise.all([
      postJSON("/api/laptime", {
        track_id: track.id,
        surface,
        vehicle: state.vehicle,
        control_points: state.controlPoints,
      }),
      updateReference(),
    ]);
    // Se enquanto isso a pista mudou, o traçado foi otimizado ou ficou sem pontos, a tela já tem algo mais novo.
    // Um ponto que continua andando não conta: esta ainda é a volta mais nova.
    if (changes === lapChanges && state.surface === surface) setLap(lap);
    setStatusIfStale(`recalculado em ${(performance.now() - t0).toFixed(0)} ms`);
  } catch (err) {
    failed = true;
    // Com outro cálculo à espera, os dados já mudaram: é ele que diz se os de agora têm erro.
    if (!pendingCompute) setStatus(err.message, true);
  } finally {
    computing = false;
    render();
    if (pendingCompute) { pendingCompute = false; await updateLap(); }
    // Arrastando um ponto, a volta muda sem parar: a análise espera ele ser solto.
    else if (!failed && state.drag === null) updateGains();
  }
}

// ---------- Mostrar na página ----------
function render() {
  const referenceLap = state.reference && state.reference.lap;
  state.comparison = state.lap && referenceLap ? compareLaps(state.lap, referenceLap, state.track.length) : null;
  const cmp = state.comparison;
  $("delta-block").hidden = $("legend-reference").hidden = !cmp;
  $("legend-grip").hidden = Boolean(cmp);
  $("legend-current").textContent = cmp ? "atual" : "velocidade";
  $("delta-summary").textContent = !cmp ? "" : state.reference.vehicle || isDryLap() ? carsSummary(cmp) : comparisonSummary();
  $("lap-delta").textContent = cmp ? `${formatDelta(state.lap.lap_time - referenceLap.lap_time, 2)} s vs ${referenceName()}` : "";
  document.querySelectorAll(".reference-name").forEach((element) => { element.textContent = referenceName(); });
  drawTrack();
  $("picked-point").hidden = pickedIndex() < 0;
  $("touch-hint").hidden = pickedIndex() >= 0;
  showHistory();
  showUnsaved();
  saveScreenSoon();
  showSectors();
  drawSpeedChart();
  drawDeltaChart();
  showWing();
  showStrategy();
  showRanking();
  updateDriveView();
  $("stat-points").textContent = String(state.controlPoints.length);
  $("stat-altitude").textContent = state.track ? `${state.track.altitude.toFixed(0)} m` : "—";
  $("stat-air").textContent = state.track ? `${formatDelta(100 * (state.track.air_ratio - 1), 0)}%` : "—";
  showGrip();
  // Renomear e excluir só valem para um traçado salvo.
  $("rename-trajectory").disabled = $("delete-trajectory").disabled = state.trajectoryId === null;
  if (state.lap) {
    $("lap-time").textContent = formatLapTime(state.lap.lap_time);
    $("stat-length").textContent = (state.lap.length / 1000).toFixed(3) + " km";
    const vAvg = state.lap.length / state.lap.lap_time;
    $("stat-vavg").textContent = (vAvg * 3.6).toFixed(1) + " km/h";
    $("stat-vmax").textContent = (Math.max(...state.lap.v) * 3.6).toFixed(1) + " km/h";
  } else {
    $("lap-time").textContent = "—";
    $("stat-length").textContent = "—";
    $("stat-vavg").textContent = "—";
    $("stat-vmax").textContent = "—";
  }
}

// A aderência da pista e, com chuva, quanto a água tira dela.
function showGrip() {
  const { track, surface } = state;
  if (!track) return;
  const change = (grip) => `${formatDelta(100 * (grip - 1), 0)}%`, left = track.surface_grip[surface];
  $("stat-grip").textContent = track.grip === null && surface === "dry" ? "não medida" : change((track.grip || 1) * left);
  $("surface-note").hidden = surface === "dry";
  $("surface-note").textContent = `${change(left)} de grip, medido em voltas de F1 com esse pneu. Para os outros carros, é uma suposição.`;
}

// ---------- Carregamento ----------
let trackRequest = 0;

// `restore`: põe na tela o que havia nesta pista, em vez do primeiro traçado dela.
async function loadTrack(trackId, restore = null) {
  const request = ++trackRequest;
  screenIsReady = false;
  // A pole, um carro e a pista seca valem em qualquer pista; um traçado, só na dele.
  const kept = isPole() || isDryLap() || (state.reference && state.reference.vehicle) ? state.reference.value : null;
  const track = await api(`/api/tracks/${trackId}`);
  if (request !== trackRequest) return; // outra pista foi escolhida enquanto esta vinha
  state.track = track;
  pickRace(usualRace(state.track));
  // A volta da pista anterior não vale nesta, nem a análise dela.
  setLap(null);
  updateGains();
  state.previousPoints = null;
  state.reference = null;
  forgetHistory();
  if (kept) selectReference(kept);
  fitView();
  await loadTrajectories();
  if (request !== trackRequest) return;
  if (restore) restore();
  screenIsReady = true;
  recompute();
}

function pickSurface(surface) {
  const known = [...$("surface-select").options].some((option) => option.value === surface);
  state.surface = $("surface-select").value = known ? surface : "dry";
}

async function init() {
  try {
    [state.tracks, state.vehicles] = await Promise.all([api("/api/tracks"), api("/api/vehicles")]);
    const trackSel = $("track-select");
    state.tracks.forEach((t) => trackSel.add(new Option(`${t.name} (${(t.length / 1000).toFixed(1)} km)`, String(t.id))));
    fillVehicleOptions();
    const screen = readScreen();
    if (state.vehicles.length > 0) pickVehicle(firstVehicle());
    if (screen && state.vehicles.length > 0) tryToRestore(() => restoreVehicle(screen.vehicle));
    if (state.tracks.length > 0) {
      const remembered = screen && state.tracks.find((track) => track.name === screen.track);
      const { id } = remembered || state.tracks[0];
      trackSel.value = String(id);
      if (remembered) pickSurface(screen.surface);
      await loadTrack(id, remembered && (() => tryToRestore(() => restoreLine(screen))));
      // A câmera do fantasma só existe depois que ele entra na pista.
      await computation;
      if (screen && driveView) { driveView.setCamera(screen.camera); updateDriveControls(); }
    } else {
      setStatus("nenhuma pista no banco — rode: python -m app.seed", true);
    }
  } catch (err) {
    setStatus("falha ao carregar dados: " + err.message, true);
  }
  render();
}

// ---------- Eventos ----------
$("track-select").addEventListener("change", (e) => loadTrack(parseInt(e.target.value)).then(render));

$("surface-select").addEventListener("change", async (e) => {
  pickSurface(e.target.value);
  if (!state.track) return;
  // A opção "na pista seca" só existe com chuva, e a volta de outro carro é a desta condição.
  fillReferenceOptions();
  await recompute();
  if (state.lap && state.optimizedLine !== lineKey()) {
    setStatusIfStale(`pista ${SURFACES[state.surface]}: o melhor traçado é outro, otimize de novo`);
  }
});

// No celular, a janela também muda de tamanho quando a barra de endereço some ou o teclado aparece.
// O mapa continua igual nesses casos, e a aproximação não pode se perder.
window.addEventListener("resize", () => {
  if (view.width !== trackCanvas.clientWidth || view.height !== trackCanvas.clientHeight) fitView();
  render();
});

startDriveView();
init();

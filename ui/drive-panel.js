"use strict";

// Painel da visão do carro: liga drive-view.js à página, com as setas no mapa e o cursor no gráfico.

// O fantasma da pole é sempre um Fórmula 1, com a largura do regulamento.
const POLE_CAR = { name: "Fórmula 1", width: 2.0 };

let driveView = null;

function startDriveView() {
  try {
    driveView = new DriveView($("drive-canvas"), showCar);
    updateDriveControls();
  } catch (err) {
    // Sem WebGL 2 o resto da página continua funcionando.
    $("drive-message").textContent = `Não dá para mostrar o carro na pista: ${err.message}.`;
    $("drive-restart").disabled = $("drive-play").disabled = $("drive-camera").disabled = true;
  }
}

function updateDriveView() {
  if (!driveView || !state.track) return;
  driveView.setTrack(state.track);
  driveView.setWetness({ dry: 0, damp: 0.5, wet: 1 }[state.surface]);
  if (state.vehicle) driveView.setVehicle(state.vehicle);
  driveView.setLap(state.lap);
  driveView.setReference(state.comparison ? state.reference.lap : null, isPole() ? POLE_CAR : (state.reference && state.reference.vehicle) || state.vehicle);
  $("ghost-hint").hidden = !state.comparison;
  $("pole-hint").hidden = !state.comparison || !isPole();
  updateDriveControls();
  // Mesmo pausado: a seta precisa acompanhar o zoom do mapa.
  driveView.requestFrame();
}

function updateDriveControls() {
  $("drive-play").textContent = driveView.playing ? "❚❚ Pausar" : "▶ Andar";
  $("drive-camera").textContent = `Câmera: ${CAMERAS[driveView.camera]}`;
}

function moveMarker(marker, pose) {
  const [x, y] = toScreen(pose.x, pose.y);
  marker.style.transform = `translate(${x}px, ${y}px) rotate(${-pose.heading}rad)`;
}

// O fantasma: seta no mapa, velocidade dele e a diferença desde o ponto em que estavam juntos.
function showGhost(ghost) {
  $("ghost-marker").toggleAttribute("hidden", !ghost);
  $("drive-gap").hidden = $("drive-ghost-speed").hidden = !ghost;
  if (!ghost) return;
  moveMarker($("ghost-marker"), ghost.pose);
  showDelta($("drive-gap-value"), ghost.gap);
  $("drive-gap-since").textContent = `desde ${ghost.together === 0 ? "a largada" : `o km ${(ghost.together / 1000).toFixed(1)}`}`;
  $("drive-ghost-speed").textContent = `${referenceName()} ${(ghost.pose.v * 3.6).toFixed(0)} km/h`;
}

// A cada quadro: painel do carro, setas no mapa e cursor no gráfico de velocidade.
function showCar(pose, ghost) {
  showGhost(ghost);
  for (const id of ["drive-hud", "car-marker", "car-cursor"]) $(id).toggleAttribute("hidden", !pose);
  // Com pontos suficientes a volta só está sendo calculada: não é hora de pedir pontos.
  $("drive-message").hidden = Boolean(pose) || state.controlPoints.length >= 3;
  if (!pose) return;

  $("drive-time").textContent = formatLapTime(pose.time);
  $("drive-speed").textContent = (pose.v * 3.6).toFixed(0);
  const g = Math.hypot(pose.along, pose.lateral) / GRAVITY;
  $("drive-g").textContent = `${g.toFixed(1)} g`;
  // O anel de fora vale 5 g para os carros com muito downforce e 2 g para os outros.
  const ring = (driveView.driver.motion.strongest > 2.2 * GRAVITY ? 5 : 2) * GRAVITY;
  const reach = 30 / Math.max(ring, g * GRAVITY);
  $("g-dot").setAttribute("cx", (pose.lateral * reach).toFixed(1));
  $("g-dot").setAttribute("cy", (pose.along * reach).toFixed(1));

  moveMarker($("car-marker"), pose);
  const plotWidth = speedCanvas.clientWidth - CHART_PAD.left - CHART_PAD.right;
  const cursor = $("car-cursor").style;
  cursor.height = `${speedCanvas.clientHeight - CHART_PAD.top - CHART_PAD.bottom}px`;
  cursor.transform = `translate(${speedCanvas.offsetLeft + CHART_PAD.left + (pose.station / state.track.length) * plotWidth}px, ${speedCanvas.offsetTop + CHART_PAD.top}px)`;
}

$("drive-restart").addEventListener("click", () => driveView.seek(0));
$("drive-play").addEventListener("click", () => { driveView.toggle(); updateDriveControls(); });
$("drive-camera").addEventListener("click", () => { driveView.nextCamera(); updateDriveControls(); });

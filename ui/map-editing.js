"use strict";

// Os pontos de controle e a aproximação do mapa, com o mouse, o dedo e os botões.

let pan = null; // {startX, startY, ox, oy} durante arrasto com botão direito

let dragThrottle = 0;
// O passo que o arraste vai virar, se mudar alguma coisa: {name, before}. `grab` é a distância do
// dedo ao centro do ponto, para ele não pular para baixo do dedo.
let dragStart = null;

function mapPosition(e) {
  const rect = trackCanvas.getBoundingClientRect();
  return [e.clientX - rect.left, e.clientY - rect.top];
}

// Cria um ponto se o lugar for razoavelmente perto da pista: três larguras dela ou `reach` px.
function addPoint(sx, sy, reach = 0) {
  const near = nearestOnTrack(...toWorld(sx, sy));
  const widest = Math.max(...state.track.w_left, ...state.track.w_right);
  if (near.dist >= Math.max(3 * widest, reach / view.scale)) return false;
  state.controlPoints.push({ s: near.s, alpha: near.alpha });
  return true;
}

function removePoint(index) {
  remember("remover ponto", takeSnapshot());
  state.controlPoints.splice(index, 1);
  recompute();
}

function startDrag(index, name, before, grab = [0, 0]) {
  dragStart = { name, before, grab };
  state.drag = index;
}

function moveDrag(sx, sy) {
  const { grab } = dragStart, near = nearestOnTrack(...toWorld(sx + grab[0], sy + grab[1]));
  const point = { s: near.s, alpha: near.alpha };
  if (state.picked === state.controlPoints[state.drag]) state.picked = point;
  state.controlPoints[state.drag] = point;
  render();
  const now = performance.now();
  if (now - dragThrottle > 50) {
    dragThrottle = now;
    recompute();
  }
}

const dragChanged = () => state.controlPoints.some((point, i) => point !== dragStart.before.points[i]);

function endDrag() {
  state.drag = null;
  if (dragChanged()) remember(dragStart.name, dragStart.before);
  recompute();
}

// Larga o ponto onde ele estava antes do arraste.
function cancelDrag() {
  const { points } = dragStart.before, changed = dragChanged();
  if (state.picked === state.controlPoints[state.drag]) state.picked = points[state.drag];
  state.controlPoints = [...points];
  state.drag = null;
  if (changed) recompute();
}

// O dedo e a caneta usam os gestos mais abaixo.
trackCanvas.addEventListener("pointerdown", (e) => {
  if (!state.track) return;
  const [sx, sy] = mapPosition(e);
  if (e.pointerType !== "mouse") { touchDown(e.pointerId, sx, sy); return; }
  // Botão direito ou do meio: pan da visualização.
  if (e.button === 1 || e.button === 2) {
    pan = { startX: sx, startY: sy, ox: view.ox, oy: view.oy };
    trackCanvas.style.cursor = "grabbing";
    return;
  }
  if (e.button !== 0) return;
  state.picked = null;
  const before = takeSnapshot(), hit = hitControlPoint(sx, sy);
  if (hit !== null) {
    startDrag(hit, "mover ponto", before);
  } else if (addPoint(sx, sy)) {
    startDrag(state.controlPoints.length - 1, "criar ponto", before);
    recompute();
  }
  render();
});

trackCanvas.addEventListener("pointermove", (e) => {
  if (!state.track) return;
  const [sx, sy] = mapPosition(e);
  if (e.pointerType !== "mouse") { touchMove(e.pointerId, sx, sy); return; }
  if (pan !== null) {
    view.ox = pan.ox + (sx - pan.startX);
    view.oy = pan.oy + (sy - pan.startY);
    render();
    return;
  }
  if (state.drag !== null) {
    moveDrag(sx, sy);
  } else {
    const prev = state.hoverPoint;
    state.hoverPoint = hitControlPoint(sx, sy);
    trackCanvas.style.cursor = state.hoverPoint !== null ? "grab" : "crosshair";
    if (prev !== state.hoverPoint) render();
  }
});

window.addEventListener("pointerup", (e) => {
  if (e.pointerType !== "mouse") { touchUp(e.pointerId, false); return; }
  if (pan !== null) {
    pan = null;
    trackCanvas.style.cursor = "crosshair";
  }
  if (state.drag !== null) endDrag();
});

window.addEventListener("pointercancel", (e) => touchUp(e.pointerId, true));

// ---------- Eventos: gestos no mapa ----------
// Um dedo que desliza rola a página, mesmo por cima dos pontos: num celular eles cobrem boa parte
// do mapa, e rolar mudaria o traçado sem querer. Para mover um ponto, segure-o um instante, ou toque
// nele antes: o ponto escolhido (`state.picked`) já sai com o dedo.
const FINGER = 22;     // raio do toque (px)
const HOLD_TIME = 200; // tempo para pegar um ponto (ms)
const SLOP = 8;        // o que o dedo treme parado (px)
const fingers = new Map(); // dedos no mapa: id → [x, y]
// O que os dedos estão fazendo, null sem dedo no mapa. `kind`: "touch", ainda não se sabe; "drag",
// arrastando um ponto; "pinch", dois dedos; "over", nada que o mapa precise acompanhar.
let gesture = null;

const distance = ([ax, ay], [bx, by]) => Math.hypot(ax - bx, ay - by);
const pickedIndex = () => state.controlPoints.indexOf(state.picked);

function pointOnScreen(index) {
  return toScreen(...controlPointXY(state.controlPoints[index]));
}

function grabPoint(index) {
  const [px, py] = pointOnScreen(index), [sx, sy] = gesture.start;
  state.picked = state.controlPoints[index];
  startDrag(index, "mover ponto", takeSnapshot(), [px - sx, py - sy]);
  gesture.kind = "drag";
  render();
}

function touchDown(id, sx, sy) {
  fingers.set(id, [sx, sy]);
  if (fingers.size === 1) {
    gesture = { kind: "touch", start: [sx, sy], moved: false };
    const picked = pickedIndex(), hit = hitControlPoint(sx, sy, FINGER);
    // Com outros pontos por perto, o escolhido tem preferência.
    if (picked >= 0 && distance(pointOnScreen(picked), [sx, sy]) < FINGER) grabPoint(picked);
    else if (hit !== null) gesture.timer = setTimeout(() => { gesture.held = true; grabPoint(hit); }, HOLD_TIME);
  } else if (fingers.size === 2) {
    clearTimeout(gesture.timer);
    if (state.drag !== null) cancelDrag();
    const [a, b] = [...fingers.values()];
    const center = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    gesture = { kind: "pinch", apart: Math.max(distance(a, b), 1), scale: view.scale, world: toWorld(...center) };
  }
}

function touchMove(id, sx, sy) {
  if (!fingers.has(id)) return;
  fingers.set(id, [sx, sy]);
  if (gesture.kind === "pinch") {
    // O lugar que estava entre os dedos continua entre eles.
    const [a, b] = [...fingers.values()];
    view.scale = clampScale((gesture.scale * distance(a, b)) / gesture.apart);
    view.ox = (a[0] + b[0]) / 2 - view.scale * gesture.world[0];
    view.oy = (a[1] + b[1]) / 2 + view.scale * gesture.world[1];
    render();
    return;
  }
  gesture.moved ||= distance(gesture.start, [sx, sy]) > SLOP;
  if (!gesture.moved) return;
  if (gesture.kind === "drag") moveDrag(sx, sy);
  else {
    clearTimeout(gesture.timer);
    gesture.kind = "over";
  }
}

function touchUp(id, cancelled) {
  if (!fingers.has(id)) return;
  const [sx, sy] = fingers.get(id);
  fingers.delete(id);
  clearTimeout(gesture.timer);
  const { kind, moved, held } = gesture;
  // Depois da pinça, o dedo que sobra não faz mais nada.
  gesture = fingers.size > 0 ? { kind: "over", start: [sx, sy], moved: true } : null;
  if (kind === "drag" && moved && !cancelled) { endDrag(); return; }
  if (state.drag !== null) cancelDrag();
  // Segurar e soltar sem arrastar deixa o ponto escolhido: não é um toque.
  if ((kind === "touch" || kind === "drag") && !moved && !held && !cancelled) tapMap(sx, sy);
}

// Toque: escolhe o ponto, ou larga o que já estava escolhido; fora dos pontos, cria um.
function tapMap(sx, sy) {
  const hit = hitControlPoint(sx, sy, FINGER);
  if (hit !== null) {
    state.picked = state.controlPoints[hit] === state.picked ? null : state.controlPoints[hit];
  } else {
    const before = takeSnapshot();
    state.picked = null;
    if (addPoint(sx, sy, FINGER)) {
      state.picked = state.controlPoints[state.controlPoints.length - 1];
      remember("criar ponto", before);
      recompute();
    }
  }
  render();
}

// O navegador rola a página, a não ser que o gesto seja do mapa.
for (const type of ["touchstart", "touchmove"]) {
  trackCanvas.addEventListener(type, (e) => {
    if (gesture && (gesture.kind === "drag" || gesture.kind === "pinch")) e.preventDefault();
  }, { passive: false });
}
// Sem isto, dois toques seguidos também valeriam como o duplo clique, que remove o ponto.
trackCanvas.addEventListener("touchend", (e) => { if (e.cancelable) e.preventDefault(); });

$("remove-point").addEventListener("click", () => removePoint(pickedIndex()));

// ---------- Eventos: mouse e botões do mapa ----------
trackCanvas.addEventListener("contextmenu", (e) => e.preventDefault());
// O botão do meio move a visão, e não a rolagem automática do navegador.
trackCanvas.addEventListener("mousedown", (e) => { if (e.button === 1) e.preventDefault(); });

trackCanvas.addEventListener("wheel", (e) => {
  if (!state.track) return;
  e.preventDefault();
  const rect = trackCanvas.getBoundingClientRect();
  const factor = Math.pow(1.0015, -e.deltaY);
  zoomAt(e.clientX - rect.left, e.clientY - rect.top, factor);
}, { passive: false });

$("zoom-in").addEventListener("click", () => zoomAt(...canvasCenter(), 1.5));
$("zoom-out").addEventListener("click", () => zoomAt(...canvasCenter(), 1 / 1.5));
$("zoom-reset").addEventListener("click", () => { fitView(); render(); });

trackCanvas.addEventListener("dblclick", (e) => {
  const hit = hitControlPoint(...mapPosition(e));
  if (hit !== null) removePoint(hit);
});

"use strict";

// Painel do traçado: escolher, otimizar, salvar, renomear e excluir.

async function loadTrajectories() {
  const { track } = state, trajectories = await api(`/api/trajectories?track_id=${track.id}`);
  if (state.track !== track) return; // os traçados são da pista anterior
  state.trajectories = trajectories;
  const sel = $("trajectory-select");
  sel.innerHTML = "";
  const optNew = new Option("— novo traçado —", "");
  sel.add(optNew);
  state.trajectories.forEach((tr) => sel.add(new Option(tr.name, String(tr.id))));
  fillReferenceOptions();
  if (state.trajectories.length > 0) {
    const first = state.trajectories[0];
    sel.value = String(first.id);
    state.trajectoryId = first.id;
    state.controlPoints = first.control_points.map((cp) => ({ ...cp }));
    $("trajectory-name").value = first.name;
  } else {
    state.trajectoryId = null;
    state.controlPoints = [];
    $("trajectory-name").value = "";
  }
}

// Solta o traçado carregado: os pontos atuais passam a ser um traçado novo, com
// `name` como sugestão. Um nome digitado pelo usuário é mantido.
function startNewTrajectory(name) {
  const input = $("trajectory-name");
  const current = input.value.trim();
  const isSaved = state.trajectories.some((t) => t.name === current);
  if (!current || isSaved || current === state.suggestedName) input.value = name;
  state.suggestedName = name;
  state.trajectoryId = null;
  $("trajectory-select").value = "";
}

// `done` e `against`: o que dizer no fim, e com o que a volta nova é comparada. `remembered`:
// quem chamou já guardou o passo, por ter mudado mais que o traçado.
async function optimizeLine(done, against, remembered = false) {
  if (!state.track || !state.vehicle) return;
  const btn = $("optimize");
  btn.disabled = true;
  showHistory();
  setStatus("otimizando traçado para este veículo…");
  try {
    await computation; // a volta de antes precisa ser a deste carro
    const before = state.lap ? { controlPoints: state.controlPoints, lapTime: state.lap.lap_time } : null;
    const key = carKey(state.track.id, state.vehicle);
    const res = await postJSON("/api/optimize", {
      track_id: state.track.id,
      surface: state.surface,
      vehicle: state.vehicle,
    });
    // Um traçado calculado para outra pista, outro carro ou outra condição não vale para o que está na tela.
    if (key !== carKey(state.track.id, state.vehicle)) {
      setStatus("a pista ou o carro mudou durante a otimização: otimize de novo", true);
      return;
    }
    if (!remembered) remember("otimizar traçado", takeSnapshot({ line: true }));
    if (before) {
      // Compara com a linha de antes, a não ser que já haja um traçado salvo escolhido.
      state.previousPoints = before.controlPoints;
      if (!state.reference || state.reference.value === "previous") selectReference("previous");
      fillReferenceOptions();
    }
    state.controlPoints = res.control_points.map((cp) => ({ ...cp }));
    setLap(res.lap);
    state.optimizedLine = lineKey();
    startNewTrajectory(`${state.track.name} — ${state.vehicle.name}${rainSuffix()}`);
    await updateReference();
    if (before) {
      setStatus(`${done}: ${formatLapTime(res.lap.lap_time)} (${formatDelta(res.lap.lap_time - before.lapTime, 2)} s vs ${against})`);
    } else {
      setStatus(`${done}: ${formatLapTime(res.lap.lap_time)}`);
    }
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    btn.disabled = false;
    render();
    updateGains();
  }
}

// Recarrega a lista e volta para o traçado `id`, mantendo os pontos que estão na tela.
async function reloadKeeping(id, name) {
  const points = state.controlPoints;
  await loadTrajectories();
  state.trajectoryId = id;
  state.controlPoints = points;
  $("trajectory-select").value = String(id);
  $("trajectory-name").value = name;
  await recompute();
}

// ---------- Eventos ----------
$("trajectory-select").addEventListener("change", (e) => {
  const id = e.target.value ? parseInt(e.target.value) : null;
  state.trajectoryId = id;
  if (id === null) {
    state.controlPoints = [];
    $("trajectory-name").value = "";
  } else {
    const tr = state.trajectories.find((t) => t.id === id);
    state.controlPoints = tr.control_points.map((cp) => ({ ...cp }));
    $("trajectory-name").value = tr.name;
  }
  forgetHistory();
  recompute();
});

$("optimize").addEventListener("click", () => optimizeLine("traçado otimizado", "linha anterior"));

$("save-trajectory").addEventListener("click", async () => {
  if (!state.track || state.controlPoints.length < 3) {
    setStatus("defina ao menos 3 pontos antes de salvar", true);
    return;
  }
  const name = $("trajectory-name").value.trim() || "sem nome";
  const payload = { name, track_id: state.track.id, control_points: state.controlPoints };
  // O nome decide: nome novo cria outro traçado; nome já usado substitui, com confirmação.
  const sameName = state.trajectories.filter((t) => t.name === name);
  const existing = sameName.find((t) => t.id === state.trajectoryId) || sameName[0];
  if (existing && !confirm(`Já existe um traçado "${name}" nesta pista. Substituir?`)) return;
  try {
    const saved = existing
      ? await postJSON(`/api/trajectories/${existing.id}`, payload, "PUT")
      : await postJSON("/api/trajectories", payload);
    await reloadKeeping(saved.id, name);
    setStatus(`traçado "${name}" salvo`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("rename-trajectory").addEventListener("click", async () => {
  const selected = state.trajectories.find((t) => t.id === state.trajectoryId);
  if (!selected) return;
  const name = $("trajectory-name").value.trim();
  if (!name || name === selected.name) {
    setStatus("digite o novo nome no campo e clique em Renomear", true);
    $("trajectory-name").focus();
    return;
  }
  if (state.trajectories.some((t) => t.name === name)) {
    setStatus(`já existe um traçado "${name}" nesta pista`, true);
    return;
  }
  try {
    // Só o nome muda: vão os pontos salvos, e não os que estão em edição na tela.
    await postJSON(`/api/trajectories/${selected.id}`, {
      name, track_id: selected.track_id, control_points: selected.control_points,
    }, "PUT");
    await reloadKeeping(selected.id, name);
    setStatus(`traçado "${selected.name}" renomeado para "${name}"`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

$("discard-line").addEventListener("click", () => {
  remember("descartar mudanças", takeSnapshot());
  state.controlPoints = savedLine().control_points.map((point) => ({ ...point }));
  recompute();
});

$("delete-trajectory").addEventListener("click", async () => {
  const selected = state.trajectories.find((t) => t.id === state.trajectoryId);
  if (!selected) return;
  if (!confirm(`Excluir o traçado "${selected.name}"? Não dá para desfazer.`)) return;
  try {
    await api(`/api/trajectories/${selected.id}`, { method: "DELETE" });
    await loadTrajectories();
    forgetHistory();
    await recompute();
    setStatus(`traçado "${selected.name}" excluído`);
  } catch (err) {
    setStatus(err.message, true);
  }
});

"use strict";

// O que está na tela: pista, carro, traçado, volta e comparação. Todos os arquivos da página leem
// e mudam este mesmo objeto; `render`, em app.js, mostra o que mudou.

const state = {
  tracks: [],
  track: null,        // detalhe da pista (arrays densos)
  surface: "dry",     // condição do asfalto: "dry", "damp" ou "wet"
  race: null,         // {laps, wear, pitLoss, minStops}: o que a estratégia de corrida usa
  vehicles: [],
  vehicle: null,      // cópia editável dos parâmetros
  wingBase: null,     // {cl_a, cd_a} do carro antes de uma asa ideal ser aplicada
  wing: null,         // {key, laps}: resultado de /api/wing e o pedido a que ele responde
  wingHover: null,    // índice da asa sob o mouse
  trajectories: [],
  trajectoryId: null,
  suggestedName: null, // nome proposto pela última otimização
  suggestedVehicle: null, // nome proposto para o carro que recebeu a asa ideal
  controlPoints: [],  // [{s, alpha}]
  lap: null,          // resposta de /api/laptime ou da otimização; só muda por `setLap`
  previousPoints: null, // pontos de antes da última otimização
  optimizedLine: null, // `lineKey` do que saiu da última otimização
  // A volta comparada: {value, lap} e mais o que a define. Um traçado traz `controlPoints` e
  // `key`, o veículo e a condição da pista com que foi calculada; outro carro traz `vehicle`; a
  // pole já vem com `lap`; o próprio carro na pista seca é só o `value`, "dry", e a `key`.
  reference: null,
  carLaps: new Map(), // melhor volta de cada carro já comparado, por pista, condição dela e parâmetros
  comparison: null,   // resultado de compareLaps, refeito a cada render
  done: [],           // passos que dá para desfazer: {name, before}, ver `takeSnapshot`
  undone: [],         // passos desfeitos, para refazer
  drag: null,         // índice do ponto arrastado
  hoverPoint: null,   // índice do ponto sob o mouse
  picked: null,       // o ponto escolhido com um toque; vale enquanto estiver em `controlPoints`
  chartHover: null,   // índice do sample sob o mouse nos gráficos
};

// Quantas vezes a volta na tela já mudou. Um cálculo que começou antes da última mudança chegou tarde.
let lapChanges = 0;

function setLap(lap) {
  state.lap = lap;
  lapChanges += 1;
}

const SURFACES = { dry: "seca", damp: "úmida", wet: "molhada" };
// Nos nomes sugeridos, para o traçado e o carro da chuva não substituírem os do seco.
const rainSuffix = () => (state.surface === "dry" ? "" : ` (${SURFACES[state.surface]})`);

// O traçado atual com este carro nesta pista: qualquer mudança dá outra chave.
const lineKey = () => carKey(state.track.id, state.vehicle) + JSON.stringify(state.controlPoints);

// Identifica uma resposta por pista, condição dela e parâmetros: salvar ou renomear o carro não a muda.
function carKey(trackId, { id, name, original, base_cl_a, base_cd_a, ...params }, surface = state.surface) {
  return JSON.stringify([trackId, surface, params]);
}

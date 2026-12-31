"use strict";

// O que todos os arquivos da página usam: pedidos ao servidor, mensagens e textos.

const $ = (id) => document.getElementById(id);

// A mensagem na tela é de antes da última mudança no carro, na pista ou no traçado? `recompute` diz que sim.
let statusIsStale = true;

function setStatus(msg, isError = false) {
  statusIsStale = false;
  writeStatus(msg, isError);
}

// Para o que acontece por causa de uma mudança, como o cálculo da volta: não apaga uma mensagem mostrada depois dela.
function setStatusIfStale(msg) {
  if (statusIsStale) writeStatus(msg);
}

function writeStatus(msg, isError = false) {
  $("status").textContent = msg;
  $("status").className = "status" + (isError ? " error" : "");
}

// ---------- Pedidos ao servidor ----------
// Campo da API → campo do formulário, quando a unidade muda.
const FORM_PARAM = { power: "power_kw", v_max: "v_max_kmh" };

// O nome de um parâmetro da API no formulário.
function paramLabel(field) {
  const input = document.querySelector(`[data-param="${FORM_PARAM[field] || field}"]`);
  return input ? input.parentElement.querySelector("label").textContent : field;
}

// O detalhe de um erro 422 de validação é uma lista de {loc, type, msg, ctx}.
function errorMessage(detail) {
  if (!Array.isArray(detail)) return detail;
  return detail.map(({ loc, type, msg, ctx }) => {
    const label = paramLabel(loc[loc.length - 1]);
    if (type === "greater_than") return `${label}: deve ser maior que ${ctx.gt}`;
    if (type === "greater_than_equal") return `${label}: não pode ser menor que ${ctx.ge}`;
    if (type === "less_than_equal") return `${label}: não pode ser maior que ${ctx.le}`;
    return `${label}: ${msg}`;
  }).join("; ");
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(errorMessage(body.detail) || `${res.status} ${res.statusText}`);
  }
  return res.status === 204 ? null : res.json();
}

const postJSON = (path, body, method = "POST") =>
  api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ---------- Textos ----------
function formatLapTime(t) {
  const min = Math.floor(t / 60);
  const sec = (t - 60 * min).toFixed(2).padStart(5, "0");
  return `${min}:${sec}`;
}

// Um setor só passa de um minuto com carros lentos em pistas longas.
function formatSectorTime(t) {
  return t < 60 ? t.toFixed(2) : formatLapTime(t);
}

// Para o nome que a pessoa deu a um veículo poder entrar num innerHTML.
function escapeHtml(text) {
  return text.replace(/[&<>"]/g, (char) => `&#${char.charCodeAt(0)};`);
}

// Diferença com sinal: "−0.42", "+0.10", "0".
function formatDelta(seconds, digits) {
  const text = Math.abs(seconds).toFixed(digits);
  if (Number(text) === 0) return "0";
  return (seconds < 0 ? "−" : "+") + text;
}

// Diferença em segundos, com a cor de quem está na frente.
function showDelta(element, seconds) {
  const text = formatDelta(seconds, 2);
  element.textContent = `${text} s`;
  element.className = text === "0" ? "" : seconds < 0 ? "ahead" : "behind";
}

function optionGroup(label, options) {
  const group = document.createElement("optgroup");
  group.label = label;
  group.append(...options.map(([name, value]) => new Option(name, String(value))));
  return group;
}

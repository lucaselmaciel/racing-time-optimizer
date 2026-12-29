"use strict";

// Os arquivos da tela juntos, como o index.html os carrega.
const assert = require("node:assert/strict");
const { readFileSync, readdirSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const ui = join(__dirname, "..", "..", "ui");
const loaded = [...readFileSync(join(ui, "index.html"), "utf8").matchAll(/<script src="([^"]+)">/g)].map(([, name]) => name);

test("the page loads every script once", () => {
  assert.deepEqual([...loaded].sort(), readdirSync(ui).filter((name) => name.endsWith(".js")).sort());
});

// O escopo é o mesmo para todos: uma função repetida trocaria a do outro arquivo sem erro nenhum.
// Dentro de um bloco, o JavaScript recusa qualquer nome repetido.
test("no name is declared in two scripts", () => {
  const source = loaded.map((name) => readFileSync(join(ui, name), "utf8")).join("\n");
  assert.doesNotThrow(() => new vm.Script(`"use strict"; {\n${source}\n}`));
});

"use strict";

// Modelos dos veículos, montados com poucas peças. Medidas em metros, no sistema do carro:
// x para a frente, y para a esquerda, z para cima, origem no chão entre os eixos.

const CARBON = rgb("#17181a"), TYRE = rgb("#131313"), GLASS = rgb("#10161c");
const METAL = rgb("#8d9196"), WHITE = rgb("#f2f2f0"), LAMP = rgb("#fff6dc"), TAIL = rgb("#7a0f12");
const PAINT = -0.9, SATIN = -0.35, MATTE = 0; // acabamentos: ver `finish` em gl.js

class CarBuilder extends MeshBuilder {
  // Caixa com centro em `at` e tamanho `size`; `tilt` inclina em torno do eixo lateral (rad).
  box(at, size, color, finish = SATIN, tilt = 0) {
    const [hx, hy, hz] = size.map((v) => v / 2);
    const c = Math.cos(tilt), s = Math.sin(tilt);
    const p = (x, y, z) => [at[0] + x * hx * c + z * hz * s, at[1] + y * hy, at[2] - x * hx * s + z * hz * c];
    this.quad(p(1, -1, -1), p(1, 1, -1), p(1, 1, 1), p(1, -1, 1), color, finish);
    this.quad(p(-1, 1, -1), p(-1, -1, -1), p(-1, -1, 1), p(-1, 1, 1), color, finish);
    this.quad(p(1, 1, -1), p(-1, 1, -1), p(-1, 1, 1), p(1, 1, 1), color, finish);
    this.quad(p(-1, -1, -1), p(1, -1, -1), p(1, -1, 1), p(-1, -1, 1), color, finish);
    this.quad(p(-1, -1, 1), p(1, -1, 1), p(1, 1, 1), p(-1, 1, 1), color, finish);
    this.quad(p(-1, 1, -1), p(1, 1, -1), p(1, -1, -1), p(-1, -1, -1), color, finish);
  }

  // Casco: seções transversais [x, meia largura, z de baixo, z de cima, y do centro] ligadas por
  // uma superfície lisa. `power` 2 dá seções ovais; quanto maior, mais quadradas.
  hull(sections, color, { finish = PAINT, power = 4, y = 0 } = {}) {
    const steps = 6, around = 28;
    const rows = [];
    for (let k = 0; k < sections.length - 1; k++) {
      const [a, b, c, d] = [sections[Math.max(k - 1, 0)], sections[k], sections[k + 1], sections[Math.min(k + 2, sections.length - 1)]];
      for (let step = 0; step < steps + (k === sections.length - 2 ? 1 : 0); step++) {
        rows.push(b.map((_, i) => smoothBetween(a[i], b[i], c[i], d[i], step / steps)));
      }
    }
    const bend = (value) => Math.sign(value) * Math.abs(value) ** (2 / power);
    const grid = rows.map(([x, half, bottom, top, shift = 0]) => Array.from({ length: around }, (_, j) => {
      const angle = (2 * Math.PI * j) / around;
      return [x, y + shift + Math.max(half, 0.005) * bend(Math.cos(angle)),
        0.5 * (bottom + top) + 0.5 * Math.max(top - bottom, 0.01) * bend(Math.sin(angle))];
    }));
    const at = (i, j) => grid[Math.min(Math.max(i, 0), grid.length - 1)][(j + around) % around];
    // As seções podem ir da traseira para a frente ou o contrário.
    const facing = sections[0][0] > sections[sections.length - 1][0] ? 1 : -1;
    const normal = (i, j) => {
      const n = cross3(sub3(at(i + 1, j), at(i - 1, j)), sub3(at(i, j + 1), at(i, j - 1)));
      return unit3(n.map((v) => v * facing));
    };
    for (let i = 0; i < grid.length - 1; i++) {
      for (let j = 0; j < around; j++) {
        this.quad(at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1), color, finish,
          [normal(i, j), normal(i + 1, j), normal(i + 1, j + 1), normal(i, j + 1)]);
      }
    }
    for (const [i, side] of [[0, facing], [grid.length - 1, -facing]]) {
      const n = [side, 0, 0];
      for (let j = 1; j < around - 1; j++) {
        for (const p of [at(i, 0), at(i, j), at(i, j + 1)]) this.vertex(p, n, color, finish);
      }
    }
  }

  // Tubo que passa pelos pontos.
  tube(points, radius, color, finish = SATIN) {
    const around = 8;
    for (let k = 0; k < points.length - 1; k++) {
      const axis = unit3(sub3(points[k + 1], points[k]));
      const side = unit3(cross3(axis, Math.abs(axis[2]) > 0.9 ? [1, 0, 0] : [0, 0, 1]));
      const other = cross3(axis, side);
      const spoke = (j) => side.map((v, i) => Math.cos((2 * Math.PI * j) / around) * v + Math.sin((2 * Math.PI * j) / around) * other[i]);
      const at = (p, n) => p.map((v, i) => v + radius * n[i]);
      for (let j = 0; j < around; j++) {
        const a = spoke(j), b = spoke(j + 1);
        this.quad(at(points[k], a), at(points[k + 1], a), at(points[k + 1], b), at(points[k], b), color, finish, [a, a, b, b]);
      }
    }
  }

  // Bola achatada: capacete, ombros.
  ball(at, size, color, finish = PAINT) {
    const point = (u, w) => [Math.cos(w) * Math.cos(u), Math.cos(w) * Math.sin(u), Math.sin(w)];
    const place = (n) => n.map((v, i) => at[i] + size[i] * v);
    for (let i = 0; i < 16; i++) {
      for (let j = 0; j < 8; j++) {
        const [u0, u1] = [i, i + 1].map((k) => (2 * Math.PI * k) / 16);
        const [w0, w1] = [j, j + 1].map((k) => Math.PI * (k / 8 - 0.5));
        const n = [point(u0, w0), point(u1, w0), point(u1, w1), point(u0, w1)];
        this.quad(...n.map(place), color, finish, n);
      }
    }
  }

  // Roda em pé, com centro na origem e eixo em y.
  wheel(radius, width, rimColor, band) {
    const around = 28, half = width / 2;
    const ring = (r, y, k) => [r * Math.cos((2 * Math.PI * k) / around), y, r * Math.sin((2 * Math.PI * k) / around)];
    const rim = 0.66 * radius;
    for (let k = 0; k < around; k++) {
      const n0 = unit3(ring(1, 0, k)), n1 = unit3(ring(1, 0, k + 1));
      this.quad(ring(radius, half, k + 1), ring(radius, half, k), ring(radius, -half, k), ring(radius, -half, k + 1), TYRE, MATTE, [n1, n0, n0, n1]);
      for (const side of [1, -1]) {
        const face = (r0, r1, y, color, finish) => {
          const corners = [ring(r0, y, k), ring(r1, y, k), ring(r1, y, k + 1), ring(r0, y, k + 1)];
          if (side > 0) corners.reverse();
          this.quad(...corners, color, finish, Array(4).fill([0, side, 0]));
        };
        face(rim, radius, side * half, TYRE, MATTE);
        if (band) face(0.80 * radius, 0.88 * radius, side * (half + 0.004), band, MATTE);
        face(0, rim, side * (half - 0.03), CARBON, MATTE);
      }
    }
    for (let spoke = 0; spoke < 7; spoke++) {
      const angle = (2 * Math.PI * spoke) / 7, c = Math.cos(angle), s = Math.sin(angle);
      const at = (r, t, y) => [r * c - t * s, y, r * s + t * c];
      for (const side of [1, -1]) {
        const y = side * (half - 0.012), corners = [at(0.05, -0.022, y), at(rim, -0.03, y), at(rim, 0.03, y), at(0.05, 0.022, y)];
        if (side > 0) corners.reverse();
        this.quad(...corners, rimColor, SATIN);
      }
    }
  }
}

const mirrored = (draw) => { draw(1); draw(-1); };

// Cada modelo devolve as malhas (`body`, `brakes` e as rodas), a largura desenhada, as câmeras e
// como o corpo se mexe. `lean`: a moto inclina para dentro da curva; os carros rolam um pouco para fora.
function finishModel(body, brakes, wheels, options) {
  return { body, brakes, wheels, lean: false, chase: { back: 6.4, up: 2.15 }, ...options };
}

function wheelSet({ front, rear, frontRadius, rearRadius, frontWidth, rearWidth, frontTrack, rearTrack, rim, band }) {
  const build = (radius, width) => { const w = new CarBuilder(); w.wheel(radius, width, rim, band); return w; };
  const frontMesh = build(frontRadius, frontWidth), rearMesh = build(rearRadius, rearWidth);
  return [1, -1].flatMap((side) => [
    { mesh: frontMesh, x: front, y: side * frontTrack, radius: frontRadius, steers: true },
    { mesh: rearMesh, x: rear, y: side * rearTrack, radius: rearRadius, steers: false },
  ]);
}

// Monoposto: rodas descobertas, asas e, nos atuais, halo.
function formulaModel({ paint, accent, scale = 1, halo = true, band = null }) {
  const car = new CarBuilder(), brakes = new CarBuilder();
  const k = (list) => list.map((row) => row.map((v) => v * scale));
  const main = rgb(paint), second = rgb(accent);
  const hull = (rows, color, options) => car.hull(k(rows), color, options && options.y ? { ...options, y: options.y * scale } : options);
  const box = (at, size, color, finish, tilt) => car.box(at.map((v) => v * scale), size.map((v) => v * scale), color, finish, tilt);
  const tube = (points, radius, color) => car.tube(k(points), radius * scale, color);

  hull([[2.62, 0.07, 0.17, 0.25], [2.2, 0.12, 0.15, 0.33], [1.5, 0.19, 0.12, 0.49], [0.85, 0.27, 0.08, 0.61],
    [0.3, 0.33, 0.07, 0.65], [-0.25, 0.33, 0.07, 0.66], [-0.9, 0.28, 0.07, 0.62], [-1.6, 0.18, 0.1, 0.48], [-2.1, 0.09, 0.2, 0.36]], main);
  hull([[-0.2, 0.09, 0.6, 0.97], [-0.38, 0.125, 0.55, 1.0], [-0.9, 0.1, 0.5, 0.88], [-1.5, 0.05, 0.4, 0.66], [-1.95, 0.025, 0.32, 0.46]], second);
  hull([[0.55, 0.19, 0.6, 0.66], [0.1, 0.24, 0.58, 0.675], [-0.18, 0.2, 0.58, 0.68]], CARBON, { finish: MATTE });
  hull([[1.15, 0.3, 0.03, 0.07], [0.5, 0.72, 0.03, 0.08], [-1.2, 0.74, 0.03, 0.08], [-1.85, 0.5, 0.05, 0.14]], CARBON, { finish: SATIN, power: 8 });
  mirrored((side) => {
    hull([[0.42, 0.15, 0.2, 0.52], [0.05, 0.24, 0.1, 0.57], [-0.6, 0.24, 0.08, 0.5], [-1.15, 0.13, 0.08, 0.36], [-1.6, 0.04, 0.08, 0.22]], main, { y: side * 0.5 });
    box([0.45, side * 0.5, 0.36], [0.03, 0.22, 0.24], CARBON, MATTE);
    box([0.52, side * 0.5, 0.71], [0.06, 0.17, 0.065], main, PAINT);
    tube([[0.5, side * 0.42, 0.7], [0.45, side * 0.28, 0.62]], 0.012, CARBON);
    // Asa dianteira, em três lâminas que terminam na placa lateral.
    box([2.52, side * 0.5, 0.11], [0.3, 0.86, 0.025], main, PAINT, -0.06);
    box([2.33, side * 0.55, 0.17], [0.2, 0.76, 0.02], second, PAINT, -0.3);
    box([2.19, side * 0.6, 0.24], [0.15, 0.66, 0.02], second, PAINT, -0.5);
    box([2.38, side * 0.94, 0.19], [0.5, 0.025, 0.24], main, PAINT);
    // Suspensão.
    for (const z of [0.24, 0.44]) {
      tube([[1.35, side * 0.2, z], [1.72, side * 0.72, z]], 0.018, CARBON);
      tube([[2.0, side * 0.15, z], [1.74, side * 0.72, z]], 0.018, CARBON);
      tube([[-1.2, side * 0.2, z], [-1.6, side * 0.66, z]], 0.02, CARBON);
      tube([[-1.85, side * 0.14, z], [-1.64, side * 0.66, z]], 0.02, CARBON);
    }
    box([-2.12, side * 0.55, 0.72], [0.52, 0.025, 0.52], main, PAINT);
  });
  box([-2.06, 0, 0.88], [0.32, 1.08, 0.03], CARBON, SATIN, -0.12);
  box([-2.25, 0, 0.97], [0.16, 1.08, 0.025], second, PAINT, -0.6);
  box([-2.1, 0, 0.42], [0.2, 0.9, 0.025], CARBON, SATIN, -0.2);
  box([-2.0, 0, 0.62], [0.16, 0.04, 0.5], CARBON);
  if (halo) {
    tube([[0.62, 0, 0.62], [0.5, 0, 0.86]], 0.026, CARBON);
    const arc = Array.from({ length: 13 }, (_, i) => {
      const angle = Math.PI * (i / 12 - 0.5);
      return [-0.22 + 0.74 * Math.cos(angle), 0.32 * Math.sin(angle), 0.87 - 0.1 * (1 - Math.cos(angle))];
    });
    tube(arc, 0.034, CARBON);
  }
  car.ball([0.02, 0, 0.76].map((v) => v * scale), [0.16, 0.13, 0.145].map((v) => v * scale), second);
  car.ball([0.07, 0, 0.77].map((v) => v * scale), [0.13, 0.115, 0.05].map((v) => v * scale), GLASS);
  brakes.box([-2.2, 0, 0.32].map((v) => v * scale), [0.03, 0.09, 0.16].map((v) => v * scale), TAIL, MATTE);
  return finishModel(car, brakes, wheelSet({
    front: 1.73 * scale, rear: -1.62 * scale, frontRadius: 0.35 * scale, rearRadius: 0.355 * scale,
    frontWidth: 0.3 * scale, rearWidth: 0.4 * scale, frontTrack: 0.8 * scale, rearTrack: 0.76 * scale,
    rim: METAL, band: band && rgb(band),
  }), {
    width: 1.92 * scale, chase: { back: 6.6, up: 2.0 },
    // A câmera da TV, em cima da tomada de ar.
    onboard: { eye: [-0.42 * scale, 0, 1.2 * scale], drop: 0.1 }, roll: 0.012, pitch: 0.004,
  });
}

// Carro fechado de duas ou quatro portas. `cabin`: base do para-brisa, começo e fim do teto e
// base do vidro traseiro, em x.
function closedCarModel({ paint, accent, length, width, height, hood, deck, cabin, wheelbase, radius, wing, stripe = true, rim = "#8d9196" }) {
  const car = new CarBuilder(), brakes = new CarBuilder();
  const main = rgb(paint), second = rgb(accent);
  const front = 0.5 * length, half = 0.5 * width, low = 0.12;
  const axle = 0.5 * wheelbase, wheelWidth = 0.27;
  car.hull([[front, 0.72 * half, low + 0.1, hood - 0.24], [front - 0.12, 0.9 * half, low, hood - 0.12], [front - 0.6, 0.99 * half, low, hood - 0.02],
    [axle - 0.45, half, low, hood + 0.03], [0, 0.97 * half, low, 0.5 * (hood + deck) + 0.05], [-axle + 0.2, half, low, deck + 0.02],
    [-front + 0.35, 0.97 * half, low, deck], [-front + 0.08, 0.9 * half, low + 0.06, deck - 0.03], [-front, 0.8 * half, low + 0.14, deck - 0.12]], main, { power: 5 });

  const [screen, roofFront, roofRear, rear] = cabin;
  const base = Math.min(hood, deck) - 0.1;
  car.hull([[screen, 0.8 * half, base, hood + 0.02], [0.5 * (screen + roofFront), 0.8 * half, base, 0.5 * (hood + height) + 0.05],
    [roofFront, 0.76 * half, base, height - 0.02], [0.5 * (roofFront + roofRear), 0.76 * half, base, height],
    [roofRear, 0.74 * half, base, height - 0.04], [0.5 * (roofRear + rear), 0.76 * half, base, 0.5 * (deck + height) + 0.02], [rear, 0.74 * half, base, deck + 0.01]], GLASS, { power: 3.4 });
  car.hull([[roofFront + 0.12, 0.56 * half, height - 0.09, height - 0.03], [roofFront - 0.05, 0.64 * half, height - 0.1, height + 0.008],
    [0.5 * (roofFront + roofRear), 0.66 * half, height - 0.1, height + 0.022], [roofRear, 0.62 * half, height - 0.12, height - 0.02], [roofRear - 0.12, 0.54 * half, height - 0.14, height - 0.06]], main, { power: 5 });
  // Colunas dianteiras e traseiras, na cor do carro.
  mirrored((side) => {
    car.tube([[screen - 0.02, side * 0.77 * half, hood + 0.02], [0.5 * (screen + roofFront) - 0.02, side * 0.74 * half, 0.5 * (hood + height) + 0.03], [roofFront, side * 0.62 * half, height - 0.03]], 0.035, main, PAINT);
    car.tube([[rear + 0.05, side * 0.74 * half, deck + 0.01], [roofRear, side * 0.62 * half, height - 0.05]], 0.05, main, PAINT);
    // Caixa de roda: um disco escuro na lateral, com a roda por cima.
    for (const x of [axle, -axle]) {
      const arch = Array.from({ length: 21 }, (_, i) => {
        const angle = Math.PI * (i / 20) * 1.16 - 0.08 * Math.PI;
        return [x + 1.13 * radius * Math.cos(angle), side * (half + 0.004), radius + 1.13 * radius * Math.sin(angle)];
      });
      for (let i = 0; i < arch.length - 1; i++) {
        for (const p of [[x, side * (half + 0.004), radius], arch[i], arch[i + 1]]) car.vertex(p, [0, side, 0], CARBON, MATTE);
      }
    }
    car.box([front - 0.1, side * 0.6 * half, hood - 0.19], [0.16, 0.3 * half, 0.07], LAMP, PAINT, 0.75);
    car.box([screen - 0.22, side * (half + 0.06), hood + 0.13], [0.13, 0.2, 0.12], main, PAINT);
    car.box([0, side * (half - 0.02), low + 0.03], [wheelbase - 2.4 * radius, 0.07, 0.09], CARBON);
    brakes.box([-front + 0.01, side * 0.58 * half, deck - 0.15], [0.05, 0.42 * half, 0.075], TAIL, MATTE);
  });
  car.box([front - 0.05, 0, low + 0.14], [0.12, 1.05 * half, 0.16], CARBON, MATTE);
  car.box([front - 0.06, 0, low - 0.02], [0.34, 1.86 * half, 0.03], CARBON);
  car.box([-front + 0.1, 0, low + 0.06], [0.22, 1.5 * half, 0.16], CARBON, MATTE);
  if (stripe) {
    // Faixa central no capô e no teto.
    for (const y of [0.17, -0.17]) {
      const strip = (x0, z0, x1, z1) => car.quad([x1, y - 0.07, z1], [x0, y - 0.07, z0], [x0, y + 0.07, z0], [x1, y + 0.07, z1], second, PAINT);
      strip(axle - 0.45, hood + 0.036, screen, hood + 0.036);
      strip(roofFront - 0.05, height + 0.014, 0.5 * (roofFront + roofRear), height + 0.027);
      strip(0.5 * (roofFront + roofRear), height + 0.027, roofRear, height - 0.012);
    }
  }
  if (wing) {
    const { x, z, span, chord } = wing;
    car.box([x, 0, z], [chord, 2 * span, 0.03], CARBON, SATIN, -0.16);
    mirrored((side) => {
      car.box([x, side * span, z - 0.03], [chord + 0.08, 0.02, 0.2], second, PAINT);
      if (z - deck > 0.15) car.box([x + 0.05, side * 0.45 * half, 0.5 * (z + deck)], [0.14, 0.02, z - deck], CARBON);
    });
  }
  return finishModel(car, brakes, wheelSet({
    front: axle, rear: -axle, frontRadius: radius, rearRadius: radius, frontWidth: wheelWidth, rearWidth: wheelWidth,
    frontTrack: half - 0.5 * wheelWidth + 0.025, rearTrack: half - 0.5 * wheelWidth + 0.025, rim: rgb(rim),
  }), {
    width: width + 0.05, chase: { back: 6.2, up: 2.0 + 0.25 * height },
    onboard: { eye: [screen + 0.25, 0, height + 0.02], drop: 0.12 }, roll: 0.03, pitch: 0.012,
  });
}

// Protótipo de resistência: cabine em bolha, para-lamas altos, barbatana e asa traseira.
function prototypeModel({ paint, accent }) {
  const car = new CarBuilder(), brakes = new CarBuilder();
  const main = rgb(paint), second = rgb(accent);
  car.hull([[2.45, 0.5, 0.1, 0.28], [2.2, 0.72, 0.07, 0.4], [1.4, 0.8, 0.07, 0.5], [0.6, 0.86, 0.07, 0.52], [-0.6, 0.9, 0.07, 0.6], [-1.5, 0.82, 0.07, 0.62], [-2.2, 0.7, 0.12, 0.5]], main, { power: 5 });
  car.hull([[1.15, 0.36, 0.4, 0.52], [0.75, 0.48, 0.4, 0.8], [0.25, 0.52, 0.4, 1.02], [-0.3, 0.46, 0.4, 1.02], [-0.9, 0.34, 0.4, 0.88], [-1.7, 0.16, 0.4, 0.62]], GLASS, { power: 2.6 });
  car.hull([[0.32, 0.34, 0.9, 0.99], [0.0, 0.4, 0.88, 1.055], [-0.5, 0.36, 0.7, 1.02], [-1.1, 0.24, 0.5, 0.84], [-1.8, 0.1, 0.4, 0.6]], second, { power: 2.8 });
  mirrored((side) => {
    car.hull([[2.42, 0.12, 0.12, 0.34], [2.0, 0.2, 0.08, 0.68], [1.45, 0.21, 0.08, 0.77], [0.9, 0.18, 0.08, 0.62], [0.3, 0.12, 0.08, 0.42]], main, { y: side * 0.78 });
    car.hull([[-0.5, 0.12, 0.08, 0.5], [-1.0, 0.2, 0.08, 0.74], [-1.5, 0.21, 0.08, 0.8], [-2.1, 0.18, 0.1, 0.68], [-2.42, 0.12, 0.2, 0.5]], main, { y: side * 0.78 });
    car.box([2.2, side * 0.78, 0.5], [0.2, 0.2, 0.09], LAMP, PAINT, 0.8);
    for (const x of [1.45, -1.5]) {
      for (let i = 0; i < 24; i++) {
        const ring = (j) => [x + 0.395 * Math.cos((2 * Math.PI * j) / 24), side * 0.995, 0.345 + 0.395 * Math.sin((2 * Math.PI * j) / 24)];
        for (const p of [[x, side * 0.995, 0.345], ring(i), ring(i + 1)]) car.vertex(p.map((v, a) => (a === 2 ? Math.max(v, 0.05) : v)), [0, side, 0], CARBON, MATTE);
      }
    }
    car.box([-2.28, side * 0.9, 0.82], [0.42, 0.025, 0.42], second, PAINT);
    brakes.box([-2.4, side * 0.78, 0.5], [0.04, 0.2, 0.16], TAIL, MATTE);
  });
  car.box([-1.55, 0, 0.86], [1.2, 0.02, 0.42], main, PAINT, 0.12);
  car.box([-2.28, 0, 0.96], [0.34, 1.8, 0.03], CARBON, SATIN, -0.15);
  car.box([2.42, 0, 0.09], [0.3, 1.8, 0.03], CARBON);
  car.box([-2.2, 0, 0.2], [0.35, 1.5, 0.16], CARBON, MATTE);
  return finishModel(car, brakes, wheelSet({
    front: 1.45, rear: -1.5, frontRadius: 0.345, rearRadius: 0.345, frontWidth: 0.3, rearWidth: 0.33,
    frontTrack: 0.87, rearTrack: 0.855, rim: METAL,
  }), { width: 2.04, chase: { back: 6.5, up: 2.1 }, onboard: { eye: [0.1, 0, 1.24], drop: 0.12 }, roll: 0.014, pitch: 0.005 });
}

// Piloto sentado, para kart e moto: tronco, capacete, braços e pernas.
function addRider(car, { hip, chest, head, hands, knees, feet, suit, helmet }) {
  car.tube([hip, chest], 0.17, suit, MATTE);
  car.ball(chest, [0.17, 0.21, 0.17], suit, MATTE);
  car.ball(hip, [0.18, 0.18, 0.16], suit, MATTE);
  car.ball(head, [0.16, 0.13, 0.15], helmet);
  car.ball([head[0] + 0.05, head[1], head[2] + 0.01], [0.13, 0.115, 0.055], GLASS);
  mirrored((side) => {
    const at = ([x, y, z]) => [x, side * y, z];
    const shoulder = [chest[0], side * 0.19, chest[2] + 0.02], hand = at(hands), knee = at(knees);
    const elbow = [0.5 * (shoulder[0] + hand[0]) - 0.02, side * (hands[1] + 0.1), 0.5 * (shoulder[2] + hand[2]) - 0.06];
    car.tube([shoulder, elbow, hand], 0.052, suit, MATTE);
    car.tube([[hip[0], side * 0.1, hip[2]], knee, at(feet)], 0.075, suit, MATTE);
    car.ball(knee, [0.08, 0.08, 0.08], suit, MATTE);
    car.ball(hand, [0.055, 0.05, 0.05], CARBON, MATTE);
  });
}

function kartModel({ paint, accent }) {
  const car = new CarBuilder(), brakes = new CarBuilder();
  const main = rgb(paint), second = rgb(accent);
  car.box([0.1, 0, 0.07], [1.25, 0.6, 0.025], METAL);
  car.hull([[0.98, 0.42, 0.06, 0.18], [0.86, 0.5, 0.05, 0.24], [0.74, 0.48, 0.07, 0.22]], main, { power: 5 });
  car.hull([[0.8, 0.09, 0.16, 0.32], [0.62, 0.13, 0.2, 0.5], [0.52, 0.12, 0.25, 0.56]], main, { power: 5 });
  car.tube([[0.52, 0, 0.22], [0.34, 0, 0.48]], 0.014, METAL);
  const steering = Array.from({ length: 17 }, (_, i) => {
    const angle = (2 * Math.PI * i) / 16;
    return [0.33 + 0.07 * Math.sin(angle), 0.15 * Math.cos(angle), 0.49 + 0.13 * Math.sin(angle)];
  });
  car.tube(steering, 0.014, CARBON);
  mirrored((side) => {
    car.hull([[0.42, 0.06, 0.05, 0.17], [0.2, 0.09, 0.05, 0.23], [-0.3, 0.09, 0.05, 0.23], [-0.45, 0.06, 0.05, 0.18]], main, { y: side * 0.58, power: 5 });
    car.tube([[0.6, side * 0.28, 0.09], [0.55, side * 0.46, 0.12]], 0.018, METAL);
  });
  car.tube([[-0.52, -0.56, 0.14], [-0.52, 0.56, 0.14]], 0.02, METAL);
  car.hull([[-0.72, 0.6, 0.09, 0.2], [-0.8, 0.62, 0.08, 0.22]], CARBON, { finish: SATIN, power: 5 });
  car.hull([[0.05, 0.16, 0.09, 0.16], [-0.2, 0.19, 0.09, 0.22], [-0.36, 0.19, 0.12, 0.56], [-0.42, 0.16, 0.2, 0.6]], CARBON, { finish: SATIN });
  car.box([-0.3, -0.34, 0.26], [0.28, 0.2, 0.24], METAL);
  addRider(car, {
    hip: [-0.16, 0, 0.26], chest: [-0.24, 0, 0.62], head: [-0.2, 0, 0.92], hands: [0.32, 0.14, 0.5],
    knees: [0.34, 0.24, 0.4], feet: [0.7, 0.17, 0.16], suit: second, helmet: main,
  });
  brakes.box([-0.83, 0, 0.16], [0.02, 0.18, 0.05], TAIL, MATTE);
  return finishModel(car, brakes, wheelSet({
    front: 0.55, rear: -0.52, frontRadius: 0.13, rearRadius: 0.14, frontWidth: 0.13, rearWidth: 0.21,
    frontTrack: 0.52, rearTrack: 0.58, rim: METAL,
  }), { width: 1.37, chase: { back: 3.7, up: 1.45 }, onboard: { eye: [0.02, 0, 0.98], drop: 0.32 }, roll: 0.01, pitch: 0.004 });
}

function motorcycleModel({ paint, accent }) {
  const bike = new CarBuilder(), brakes = new CarBuilder();
  const main = rgb(paint), second = rgb(accent);
  bike.hull([[0.86, 0.07, 0.62, 0.82], [0.7, 0.17, 0.4, 0.95], [0.4, 0.21, 0.2, 0.92], [0.05, 0.19, 0.16, 0.86], [-0.3, 0.14, 0.2, 0.78]], main, { power: 2.6 });
  bike.hull([[0.72, 0.1, 0.86, 0.97], [0.55, 0.14, 0.85, 1.1], [0.4, 0.13, 0.85, 1.08]], GLASS, { power: 2.4 });
  bike.hull([[0.3, 0.14, 0.75, 0.97], [0.05, 0.16, 0.72, 0.99], [-0.2, 0.11, 0.7, 0.86]], second, { power: 2.8 });
  bike.hull([[-0.2, 0.12, 0.72, 0.84], [-0.55, 0.12, 0.8, 0.98], [-0.95, 0.05, 0.94, 1.04]], main, { power: 2.8 });
  mirrored((side) => {
    bike.tube([[0.52, side * 0.1, 0.92], [0.71, side * 0.09, 0.32]], 0.028, METAL);
    bike.tube([[-0.15, side * 0.11, 0.42], [-0.71, side * 0.1, 0.32]], 0.035, CARBON);
    bike.box([0.78, side * 0.2, 0.62], [0.12, 0.13, 0.012], second, PAINT, -0.2);
    bike.tube([[0.44, side * 0.1, 0.92], [0.42, side * 0.3, 0.9]], 0.016, CARBON);
  });
  bike.tube([[-0.2, -0.13, 0.34], [-0.55, -0.16, 0.5], [-0.9, -0.16, 0.62]], 0.045, METAL);
  addRider(bike, {
    hip: [-0.42, 0, 0.98], chest: [0.02, 0, 1.2], head: [0.28, 0, 1.33], hands: [0.42, 0.28, 0.92],
    knees: [0.06, 0.26, 0.72], feet: [-0.42, 0.19, 0.42], suit: second, helmet: main,
  });
  brakes.box([-0.97, 0, 0.99], [0.03, 0.07, 0.05], TAIL, MATTE);
  const wheels = wheelSet({
    front: 0.71, rear: -0.71, frontRadius: 0.32, rearRadius: 0.325, frontWidth: 0.12, rearWidth: 0.19, frontTrack: 0, rearTrack: 0, rim: rgb("#c9a227"),
  }).slice(0, 2);
  return finishModel(bike, brakes, wheels, {
    lean: true, width: 0.7, chase: { back: 4.6, up: 1.75 }, onboard: { eye: [0.46, 0, 1.2], drop: 0.26 }, roll: 0, pitch: 0.01,
  });
}

// O banco não guarda a categoria do veículo: o formato sai do nome e, se ele não disser nada,
// dos parâmetros. A primeira regra que servir vale.
const CAR_SHAPES = [
  { name: /moto/i, fits: () => false, build: () => motorcycleModel({ paint: "#c8102e", accent: "#1d1f24" }) },
  { name: /kart/i, fits: (v) => v.mass < 320, build: () => kartModel({ paint: "#e8b10e", accent: "#1f3f8f" }) },
  { name: /f[óo]rmula 1|\bf1\b/i, fits: () => false, build: () => formulaModel({ paint: "#c4161c", accent: "#f2f2f0", band: "#d8b400" }) },
  { name: /f[óo]rmula e\b/i, fits: () => false, build: () => formulaModel({ paint: "#12a5b8", accent: "#e9eef0", scale: 0.95 }) },
  { name: /f[óo]rmula 4|\bf4\b/i, fits: () => false, build: () => formulaModel({ paint: "#2f9e44", accent: "#f2f2f0", scale: 0.86 }) },
  { name: /indy/i, fits: () => false, build: () => formulaModel({ paint: "#f07a13", accent: "#14233f" }) },
  { name: /f[óo]rmula/i, fits: (v) => v.cl_a / v.mass > 0.0032, build: () => formulaModel({ paint: "#1c4fb8", accent: "#f0c419" }) },
  { name: /lmp|prot[óo]tipo|hypercar/i, fits: (v) => v.cl_a > 2, build: () => prototypeModel({ paint: "#e9ebee", accent: "#c4161c" }) },
  {
    name: /\bgt\d?\b/i, fits: (v) => v.cl_a > 0.8,
    build: () => closedCarModel({
      paint: "#e0670e", accent: "#17181a", length: 4.6, width: 2.0, height: 1.22, hood: 0.78, deck: 0.88, cabin: [0.75, 0.05, -0.65, -1.6],
      wheelbase: 2.65, radius: 0.35, wing: { x: -2.1, z: 1.24, span: 0.92, chord: 0.36 },
    }),
  },
  {
    name: /stock/i, fits: () => false,
    build: () => closedCarModel({
      paint: "#1c4fb8", accent: "#f0c419", length: 4.7, width: 1.95, height: 1.32, hood: 0.86, deck: 0.96, cabin: [0.85, 0.2, -0.85, -1.55],
      wheelbase: 2.75, radius: 0.34, wing: { x: -2.12, z: 1.2, span: 0.85, chord: 0.3 },
    }),
  },
  {
    name: /tcr|turismo/i, fits: () => false,
    build: () => closedCarModel({
      paint: "#e9ebee", accent: "#c4161c", length: 4.3, width: 1.95, height: 1.4, hood: 0.9, deck: 1.0, cabin: [0.95, 0.35, -1.35, -1.95],
      wheelbase: 2.65, radius: 0.33, wing: { x: -1.95, z: 1.42, span: 0.78, chord: 0.3 },
    }),
  },
  {
    name: /hatch/i, fits: () => false,
    build: () => closedCarModel({
      paint: "#1f7a4d", accent: "#17181a", length: 4.2, width: 1.82, height: 1.45, hood: 0.92, deck: 1.0, cabin: [0.95, 0.35, -1.35, -1.98],
      wheelbase: 2.6, radius: 0.32, wing: null, stripe: false,
    }),
  },
  {
    name: /./, fits: () => true,
    build: () => closedCarModel({
      paint: "#8f1421", accent: "#17181a", length: 4.5, width: 1.92, height: 1.27, hood: 0.8, deck: 0.92, cabin: [0.8, 0.1, -0.65, -1.7],
      wheelbase: 2.6, radius: 0.345, wing: null, stripe: false,
    }),
  },
];

function carShapeFor(vehicle) {
  const byName = CAR_SHAPES.slice(0, -1).find((shape) => shape.name.test(vehicle.name || ""));
  return byName || CAR_SHAPES.find((shape) => shape.fits(vehicle));
}

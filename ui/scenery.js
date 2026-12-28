"use strict";

// Cenário da visão do carro, montado a partir da pista: asfalto, zebras, grama e árvores.

const GRASS = rgb("#4f7a35"), MOWN = [rgb("#5b8a3c"), rgb("#527f36")], ASPHALT = rgb("#4d4e52");
const KERB = [rgb("#c32026"), rgb("#ececea")], PAINTED = rgb("#e9e9e6");
const RAIL = rgb("#a9adb1"), TRUNK = rgb("#5b4632"), LEAVES = [rgb("#3f6e33"), rgb("#4d7f38"), rgb("#356037")];
const TRACK_STEP = 1.6; // distância entre as seções do asfalto (m)
const UP = [0, 0, 1];

// Bordas e direção da pista a cada `TRACK_STEP` metros, com as curvas alisadas.
function trackSections(track) {
  const n = track.x.length, count = Math.round(track.length / TRACK_STEP);
  const sections = [];
  for (let k = 0; k < count; k++) {
    const u = (k / count) * n, i = Math.floor(u), f = u - i;
    const four = [(i + n - 1) % n, i % n, (i + 1) % n, (i + 2) % n];
    const at = (values, curve = smoothBetween) => curve(...four.map((j) => values[j]), f);
    const heading = Math.atan2(at(track.y, smoothSlope), at(track.x, smoothSlope));
    sections.push({
      station: (k / count) * track.length, x: at(track.x), y: at(track.y),
      right: [Math.sin(heading), -Math.cos(heading)], heading, wRight: at(track.w_right), wLeft: at(track.w_left),
    });
  }
  sections.forEach((section, k) => {
    const a = sections[(k + count - 6) % count].heading, b = sections[(k + 6) % count].heading;
    section.kappa = Math.atan2(Math.sin(b - a), Math.cos(b - a)) / (12 * TRACK_STEP);
  });
  return sections;
}

// Ponto a `offset` metros da linha central; positivo é a direita, como `alpha`.
const beside = (section, offset, z = 0) => [section.x + offset * section.right[0], section.y + offset * section.right[1], z];

// Distância até a borda mais próxima da pista inteira, e não só do trecho ao lado.
function clearanceFinder(sections) {
  const cell = 40, grid = new Map();
  const key = (i, j) => i * 100003 + j;
  sections.forEach((section, k) => {
    if (k % 3) return;
    const id = key(Math.floor(section.x / cell), Math.floor(section.y / cell));
    if (!grid.has(id)) grid.set(id, []);
    grid.get(id).push(section);
  });
  return ([x, y]) => {
    const ci = Math.floor(x / cell), cj = Math.floor(y / cell);
    let closest = 2 * cell;
    for (let i = ci - 2; i <= ci + 2; i++) {
      for (let j = cj - 2; j <= cj + 2; j++) {
        for (const s of grid.get(key(i, j)) || []) {
          closest = Math.min(closest, Math.hypot(s.x - x, s.y - y) - Math.max(s.wLeft, s.wRight));
        }
      }
    }
    return closest;
  };
}

// Sorteio repetível: a mesma pista tem sempre as mesmas árvores.
function seededRandom(seed) {
  return () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  };
}

function buildScenery(track) {
  const sections = trackSections(track);
  const count = sections.length, at = (k) => sections[((k % count) + count) % count];
  const ground = new MeshBuilder(), objects = new MeshBuilder();
  const flat = Array(4).fill(UP);
  // Faixa no chão entre dois offsets, do trecho k ao seguinte.
  const strip = (k, from, to, color, finish) => {
    const a = at(k), b = at(k + 1);
    ground.quad(beside(a, to(a)), beside(b, to(b)), beside(b, from(b)), beside(a, from(a)), color, finish, flat);
  };

  const xs = track.x, ys = track.y, far = 3500;
  const [x0, x1] = [Math.min(...xs) - far, Math.max(...xs) + far], [y0, y1] = [Math.min(...ys) - far, Math.max(...ys) + far];
  ground.quad([x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0], GRASS, 0.5, flat);
  // Grama aparada em faixas alternadas: passam rápido e mostram a velocidade.
  for (let k = 0; k < count; k++) {
    const shade = MOWN[Math.floor(at(k).station / 9) % 2];
    strip(k, (s) => -s.wLeft - 7, (s) => s.wRight + 7, shade, 0.45);
  }
  for (let k = 0; k < count; k++) strip(k, (s) => -s.wLeft, (s) => s.wRight, ASPHALT, 0.22);

  // Zebra por dentro de cada curva e por fora na saída dela.
  const kerbWidth = 1.1;
  for (let k = 0; k < count; k++) {
    const here = at(k).kappa, before = at(k - 26).kappa;
    const color = KERB[Math.floor(at(k).station / 1.9) % 2];
    const right = here < -0.005 || before > 0.008, left = here > 0.005 || before < -0.008;
    if (right) strip(k, (s) => s.wRight, (s) => s.wRight + kerbWidth, color, 0.1);
    if (left) strip(k, (s) => -s.wLeft - kerbWidth, (s) => -s.wLeft, color, 0.1);
  }
  for (let k = 0; k < count; k++) {
    strip(k, (s) => s.wRight - 0.28, (s) => s.wRight - 0.1, PAINTED, 0.12);
    strip(k, (s) => -s.wLeft + 0.1, (s) => -s.wLeft + 0.28, PAINTED, 0.12);
  }

  // Largada quadriculada e o pórtico por cima dela.
  const start = at(0), forward = [-start.right[1], start.right[0]];
  const width = start.wLeft + start.wRight, squares = Math.round(width / 0.8);
  const onStart = (offset, ahead, z = 0) => {
    const p = beside(start, offset, z);
    return [p[0] + ahead * forward[0], p[1] + ahead * forward[1], z];
  };
  for (let i = 0; i < squares; i++) {
    for (let j = 0; j < 3; j++) {
      const [o0, o1] = [i, i + 1].map((v) => -start.wLeft + (v * width) / squares);
      ground.quad(onStart(o1, 0.8 * j), onStart(o1, 0.8 * (j + 1)), onStart(o0, 0.8 * (j + 1)), onStart(o0, 0.8 * j),
        (i + j) % 2 ? PAINTED : rgb("#1c1c1e"), 0.1, flat);
    }
  }
  const block = (o0, o1, a0, a1, z0, z1, color) => {
    const p = (o, a, z) => onStart(o, a, z);
    objects.quad(p(o0, a0, z0), p(o1, a0, z0), p(o1, a0, z1), p(o0, a0, z1), color);
    objects.quad(p(o1, a1, z0), p(o0, a1, z0), p(o0, a1, z1), p(o1, a1, z1), color);
    objects.quad(p(o0, a1, z0), p(o0, a0, z0), p(o0, a0, z1), p(o0, a1, z1), color);
    objects.quad(p(o1, a0, z0), p(o1, a1, z0), p(o1, a1, z1), p(o1, a0, z1), color);
    objects.quad(p(o0, a0, z1), p(o1, a0, z1), p(o1, a1, z1), p(o0, a1, z1), color);
    objects.quad(p(o0, a1, z0), p(o1, a1, z0), p(o1, a0, z0), p(o0, a0, z0), color);
  };
  const [leftPost, rightPost] = [-start.wLeft - 2.2, start.wRight + 2.2];
  block(leftPost - 0.4, leftPost, 1, 1.5, 0, 6.6, rgb("#2a2d31"));
  block(rightPost, rightPost + 0.4, 1, 1.5, 0, 6.6, rgb("#2a2d31"));
  block(leftPost, rightPost, 1, 1.5, 5.4, 6.6, rgb("#2a78d6"));

  // Guard-rail a 9 m da borda, menos onde ele cairia em cima de outro trecho da pista.
  const clearance = clearanceFinder(sections);
  const railGap = 9, every = 3;
  for (const side of [1, -1]) {
    const edge = (s) => side * ((side > 0 ? s.wRight : s.wLeft) + railGap);
    for (let k = 0; k < count; k += every) {
      const a = at(k), b = at(Math.min(k + every, count));
      if (Math.min(clearance(beside(a, edge(a))), clearance(beside(b, edge(b)))) < railGap - 1.5) continue;
      const wall = (z0, z1, color) => {
        const corners = [beside(a, edge(a), z0), beside(b, edge(b), z0), beside(b, edge(b), z1), beside(a, edge(a), z1)];
        const normal = [-side * a.right[0], -side * a.right[1], 0.25];
        objects.quad(...corners, color, 0, Array(4).fill(unit3(normal)));
      };
      wall(0.42, 0.85, RAIL);
      wall(0.0, 0.42, rgb("#5d6266"));
    }
  }

  // Árvores espalhadas dos dois lados, sempre longe do asfalto.
  const random = seededRandom(Math.round(track.length));
  const shadowTone = rgb("#3b5c2a");
  for (let tries = 0; tries < Math.min(track.length / 3.2, 2400); tries++) {
    const section = at(Math.floor(random() * count)), side = random() < 0.5 ? 1 : -1;
    const spot = beside(section, side * ((side > 0 ? section.wRight : section.wLeft) + 15 + 75 * random() ** 1.6));
    const height = 5 + 6 * random(), radius = height * (0.2 + 0.1 * random()), leaf = LEAVES[Math.floor(3 * random())];
    if (clearance(spot) < 13) continue;
    const ring = (r, z, j) => [spot[0] + r * Math.cos((Math.PI * j) / 4), spot[1] + r * Math.sin((Math.PI * j) / 4), z];
    for (let j = 0; j < 8; j++) {
      const out = (up) => unit3([Math.cos((Math.PI * (j + 0.5)) / 4), Math.sin((Math.PI * (j + 0.5)) / 4), up]);
      if (j % 2 === 0) objects.quad(ring(0.22, 0, j), ring(0.22, 0, j + 2), ring(0.18, 0.3 * height, j + 2), ring(0.18, 0.3 * height, j), TRUNK, 0, Array(4).fill(out(0)));
      const profile = [[0.55, 0.2], [1, 0.42], [0.72, 0.72], [0.02, 1]];
      for (let level = 0; level < 3; level++) {
        const [r0, h0] = profile[level], [r1, h1] = profile[level + 1];
        objects.quad(ring(r0 * radius, h0 * height, j), ring(r0 * radius, h0 * height, j + 1), ring(r1 * radius, h1 * height, j + 1), ring(r1 * radius, h1 * height, j),
          leaf, 0.25, Array(4).fill(out([-0.7, 0.25, 0.9][level])));
      }
      const shift = [-(SUN[0] / SUN[2]) * 0.45 * height, -(SUN[1] / SUN[2]) * 0.45 * height];
      const cast = (p) => [p[0] + shift[0], p[1] + shift[1], 0];
      for (const p of [cast(ring(0, 0, 0)), cast(ring(1.1 * radius, 0, j)), cast(ring(1.1 * radius, 0, j + 1))]) ground.vertex(p, UP, shadowTone, 0.3);
    }
  }
  return { ground, objects };
}

// Cores da linha, como nos jogos: verde acelera, amarelo mantém, vermelho freia.
const LINE_BRAKE = [0.93, 0.20, 0.16], LINE_HOLD = [0.96, 0.80, 0.20], LINE_ACCELERATE = [0.24, 0.80, 0.42];

function lineColor(along) {
  const level = Math.min(Math.max(along < 0 ? along / 4 : along / 2, -1), 1);
  const target = level < 0 ? LINE_BRAKE : LINE_ACCELERATE;
  return LINE_HOLD.map((c, i) => c + Math.abs(level) * (target[i] - c));
}

// O traçado pintado no asfalto. `colorAt` recebe a aceleração em cada ponto.
function buildLine(motion, trackLength, { half = 0.16, colorAt = lineColor, dashed = false } = {}) {
  const line = new MeshBuilder();
  const steps = Math.min(Math.max(Math.round(trackLength / motion.x.length / 2.5), 1), 8), n = motion.x.length;
  const row = (i, f) => {
    const four = [(i + n - 1) % n, i, (i + 1) % n, (i + 2) % n];
    const at = (values, curve) => curve(...four.map((j) => values[j]), f);
    const slope = unit3([at(motion.x, smoothSlope), at(motion.y, smoothSlope), 0]);
    const [x, y] = [at(motion.x, smoothBetween), at(motion.y, smoothBetween)];
    return {
      right: [x + half * slope[1], y - half * slope[0], 0], left: [x - half * slope[1], y + half * slope[0], 0],
      color: colorAt(motion.along[i] + f * (motion.along[(i + 1) % n] - motion.along[i])),
    };
  };
  for (let i = 0; i < n; i++) {
    for (let step = 0; step < steps; step++) {
      if (dashed && (i * steps + step) % 4 > 1) continue;
      const a = row(i, step / steps), b = row(i, (step + 1) / steps);
      const corners = [[a.right, a.color], [b.right, b.color], [b.left, b.color], [a.right, a.color], [b.left, b.color], [a.left, a.color]];
      for (const [p, color] of corners) line.vertex(p, UP, color, 0);
    }
  }
  return line;
}

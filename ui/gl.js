"use strict";

// Desenho 3D mínimo em WebGL 2: matrizes, malhas e os programas de vídeo da visão do carro.
// Mundo em metros: x e y como no mapa, z para cima.

// ---------- Vetores e matrizes 4x4 (por colunas) ----------
const sub3 = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
function unit3(a) {
  const length = Math.hypot(a[0], a[1], a[2]) || 1;
  return [a[0] / length, a[1] / length, a[2] / length];
}

function multiply(a, b) {
  const out = new Array(16).fill(0);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      for (let k = 0; k < 4; k++) out[4 * col + row] += a[4 * k + row] * b[4 * col + k];
    }
  }
  return out;
}

const translation = (x, y, z) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];

const widen = (factor) => [1, 0, 0, 0, 0, factor, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

// Giro de `angle` em torno de um eixo, no sentido da mão direita.
function rotation(axis, angle) {
  const c = Math.cos(angle), s = Math.sin(angle);
  if (axis === "x") return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1];
  if (axis === "y") return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
  return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
}

function perspective(fovY, aspect, near, far) {
  const f = 1 / Math.tan(fovY / 2);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0];
}

// `up` é o lado de cima da câmera, que inclina junto com a moto na visão a bordo.
function cameraBasis(eye, target, up) {
  const forward = unit3(sub3(target, eye));
  const right = unit3(cross3(forward, up));
  return { eye, forward, right, up: cross3(right, forward) };
}

function viewMatrix({ eye, forward, right, up }) {
  return [
    right[0], up[0], -forward[0], 0,
    right[1], up[1], -forward[1], 0,
    right[2], up[2], -forward[2], 0,
    -dot3(right, eye), -dot3(up, eye), dot3(forward, eye), 1,
  ];
}

// Achata um objeto no chão, na direção contrária à do sol.
const flattenToGround = (sun, height) =>
  [1, 0, 0, 0, 0, 1, 0, 0, -sun[0] / sun[2], -sun[1] / sun[2], 0, 0, 0, 0, height, 1];

// ---------- Malhas ----------
// "#rrggbb" → [r, g, b] de 0 a 1.
const rgb = (hex) => [1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16) / 255);

// Triângulos soltos: 10 números por vértice (posição, normal, cor e acabamento).
// Acabamento: positivo é a força da textura (grama, asfalto); negativo, o brilho (pintura, vidro).
class MeshBuilder {
  constructor() { this.data = []; }

  vertex(p, n, color, finish) {
    this.data.push(p[0], p[1], p[2], n[0], n[1], n[2], color[0], color[1], color[2], finish);
  }

  // Quadrilátero a-b-c-d no sentido anti-horário visto de fora. Sem `normals`, face plana.
  quad(a, b, c, d, color, finish = 0, normals = null) {
    const flat = normals ? null : unit3(cross3(sub3(c, a), sub3(d, b)));
    const [na, nb, nc, nd] = normals || [flat, flat, flat, flat];
    this.vertex(a, na, color, finish); this.vertex(b, nb, color, finish); this.vertex(c, nc, color, finish);
    this.vertex(a, na, color, finish); this.vertex(c, nc, color, finish); this.vertex(d, nd, color, finish);
  }
}

const VERTEX_SHADER = `#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec3 color;
layout(location = 3) in float finish;
uniform mat4 viewProjection, model;
out vec3 vWorld, vNormal, vColor;
out float vFinish;
void main() {
  vec4 world = model * vec4(position, 1.0);
  vWorld = world.xyz;
  vNormal = mat3(model) * normal;
  vColor = color;
  vFinish = finish;
  gl_Position = viewProjection * world;
}`;

// `wetness`: de 0, seco com sol, a 1, molhado com o céu fechado.
const SKY_FUNCTION = `
uniform float wetness;
vec3 skyColor(vec3 direction) {
  float height = pow(min(max(direction.z, 0.0) * 1.9, 1.0), 0.7);
  vec3 clear = mix(vec3(0.76, 0.82, 0.87), vec3(0.28, 0.47, 0.72), height);
  vec3 overcast = mix(vec3(0.66, 0.69, 0.72), vec3(0.42, 0.45, 0.49), height);
  return mix(clear, overcast, wetness);
}`;

const FRAGMENT_SHADER = `#version 300 es
precision highp float;
in vec3 vWorld, vNormal, vColor;
in float vFinish;
uniform vec3 eye, sun;
uniform vec4 tint; // rgb misturado por cima da cor, na proporção de a
uniform float opacity;
out vec4 outColor;
${SKY_FUNCTION}
float hash(vec2 p) {
  vec3 q = fract(p.xyx * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
  vec2 cell = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(cell), hash(cell + vec2(1, 0)), f.x),
             mix(hash(cell + vec2(0, 1)), hash(cell + vec2(1, 1)), f.x), f.y);
}
void main() {
  vec3 color = vColor;
  vec3 toEye = eye - vWorld;
  float distance = length(toEye);
  toEye /= distance;
  if (vFinish > 0.0) {
    // Textura do chão: sem ela não há sensação de velocidade. Some ao longe, para não cintilar.
    // Cada camada gira em relação à outra, para a grade do ruído não aparecer.
    vec2 turned = mat2(0.8, 0.6, -0.6, 0.8) * vWorld.xy;
    float grain = noise(vWorld.xy * 11.0) * exp(-distance / 14.0)
      + 0.5 * (noise(turned * 4.3) + noise(vWorld.yx * 2.9)) * exp(-distance / 60.0) + 0.8 * noise(turned * 0.13);
    float average = 0.5 * (exp(-distance / 14.0) + exp(-distance / 60.0) + 0.8);
    color *= 1.0 + vFinish * (grain - average);
  }
  vec3 normal = normalize(vNormal);
  float direct = max(dot(normal, sun), 0.0) * (1.0 - 0.8 * wetness);
  color *= mix(vec3(0.42, 0.42, 0.46), vec3(0.62, 0.68, 0.78), 0.5 + 0.5 * normal.z) + vec3(0.62, 0.57, 0.48) * direct;
  if (vFinish > 0.0 && wetness > 0.0) {
    color *= 1.0 - 0.3 * wetness;
    // O piso liso, asfalto e pintura, espelha o céu; a grama, mais áspera, só escurece.
    if (vFinish < 0.3) {
      float puddles = 0.45 + 0.55 * smoothstep(0.35, 0.75, noise(vWorld.xy * 0.22));
      float grazing = 0.05 + 0.95 * pow(1.0 - max(dot(normal, toEye), 0.0), 4.0);
      color = mix(color, skyColor(reflect(-toEye, normal)), 0.75 * wetness * puddles * grazing);
    }
  }
  if (vFinish < 0.0) {
    float gloss = -vFinish;
    float fresnel = 0.06 + 0.94 * pow(1.0 - max(dot(normal, toEye), 0.0), 5.0);
    vec3 bounce = reflect(-toEye, normal);
    vec3 mirrored = bounce.z > 0.0 ? skyColor(bounce) : vec3(0.22, 0.25, 0.20);
    color = mix(color, mirrored, gloss * fresnel);
    color += gloss * pow(max(dot(normal, normalize(sun + toEye)), 0.0), 90.0) * vec3(0.9, 0.86, 0.75);
  }
  color = mix(color, tint.rgb, tint.a);
  color = mix(skyColor(vec3(0.0)), color, exp(-distance / 1100.0));
  outColor = vec4(color, opacity);
}`;

// Céu com um contorno de morros, que mostra o quanto o carro gira.
const SKY_VERTEX_SHADER = `#version 300 es
uniform vec3 forward, right, up;
out vec3 vDirection;
void main() {
  vec2 corner = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
  vDirection = forward + corner.x * right + corner.y * up;
  gl_Position = vec4(corner, 1.0, 1.0);
}`;

const SKY_FRAGMENT_SHADER = `#version 300 es
precision highp float;
in vec3 vDirection;
out vec4 outColor;
${SKY_FUNCTION}
void main() {
  vec3 direction = normalize(vDirection);
  float angle = atan(direction.y, direction.x);
  float far = 0.050 + 0.018 * sin(angle * 5.0 + 1.0) + 0.012 * sin(angle * 13.0) + 0.004 * sin(angle * 37.0);
  float near = 0.024 + 0.010 * sin(angle * 7.0 + 4.0) + 0.006 * sin(angle * 19.0 + 2.0);
  vec3 color = skyColor(direction);
  color = mix(color, mix(vec3(0.60, 0.68, 0.76), vec3(0.55, 0.58, 0.60), wetness), smoothstep(0.002, -0.002, direction.z - far));
  color = mix(color, mix(vec3(0.50, 0.60, 0.60), vec3(0.44, 0.48, 0.48), wetness), smoothstep(0.002, -0.002, direction.z - near));
  outColor = vec4(color, 1.0);
}`;

const SUN = unit3([0.45, 0.35, 0.95]);

class Renderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.gl = canvas.getContext("webgl2", { antialias: true, stencil: true });
    if (!this.gl) throw new Error("este navegador não tem WebGL 2");
    this.main = this.program(VERTEX_SHADER, FRAGMENT_SHADER);
    this.sky = this.program(SKY_VERTEX_SHADER, SKY_FRAGMENT_SHADER);
    this.emptyArray = this.gl.createVertexArray();
    this.wetness = 0;
  }

  program(vertexSource, fragmentSource) {
    const { gl } = this;
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vertexSource], [gl.FRAGMENT_SHADER, fragmentSource]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    const uniforms = {};
    for (let i = 0; i < gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i++) {
      const { name } = gl.getActiveUniform(program, i);
      uniforms[name] = gl.getUniformLocation(program, name);
    }
    return { program, uniforms };
  }

  mesh(builder) {
    const { gl } = this;
    const mesh = { array: gl.createVertexArray(), buffer: gl.createBuffer(), count: 0 };
    gl.bindVertexArray(mesh.array);
    gl.bindBuffer(gl.ARRAY_BUFFER, mesh.buffer);
    [3, 3, 3, 1].forEach((size, i) => {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, size, gl.FLOAT, false, 40, 12 * i);
    });
    this.fill(mesh, builder);
    return mesh;
  }

  fill(mesh, builder) {
    const { gl } = this;
    gl.bindBuffer(gl.ARRAY_BUFFER, mesh.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(builder.data), gl.STATIC_DRAW);
    mesh.count = builder.data.length / 10;
  }

  release(mesh) {
    if (!mesh) return;
    this.gl.deleteBuffer(mesh.buffer);
    this.gl.deleteVertexArray(mesh.array);
  }

  // Começa um quadro: ajusta o tamanho, limpa a tela e pinta o céu.
  begin(camera, fovY) {
    const { gl, canvas } = this;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(Math.round(canvas.clientWidth * ratio), 1);
    const height = Math.max(Math.round(canvas.clientHeight * ratio), 1);
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
    gl.viewport(0, 0, width, height);
    gl.depthMask(true);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);

    const tall = Math.tan(fovY / 2), wide = (tall * width) / height;
    gl.disable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    gl.useProgram(this.sky.program);
    gl.uniform1f(this.sky.uniforms.wetness, this.wetness);
    gl.uniform3fv(this.sky.uniforms.forward, camera.forward);
    gl.uniform3fv(this.sky.uniforms.right, camera.right.map((c) => c * wide));
    gl.uniform3fv(this.sky.uniforms.up, camera.up.map((c) => c * tall));
    gl.bindVertexArray(this.emptyArray);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.useProgram(this.main.program);
    const projection = perspective(fovY, width / height, 0.1, 4000);
    gl.uniformMatrix4fv(this.main.uniforms.viewProjection, false, multiply(projection, viewMatrix(camera)));
    gl.uniform1f(this.main.uniforms.wetness, this.wetness);
    gl.uniform3fv(this.main.uniforms.eye, camera.eye);
    gl.uniform3fv(this.main.uniforms.sun, SUN);
  }

  // `layer` "ground": pintado por cima do que já está no chão. "shadow": escurece o chão
  // uma vez só, mesmo onde as peças se sobrepõem. "solid": objeto com profundidade.
  draw(mesh, model, { layer = "solid", tint = [0, 0, 0, 0], opacity = 1 } = {}) {
    const { gl } = this;
    if (!mesh || mesh.count === 0) return;
    const solid = layer === "solid", shadow = layer === "shadow";
    solid ? gl.enable(gl.DEPTH_TEST) : gl.disable(gl.DEPTH_TEST);
    opacity < 1 ? gl.enable(gl.BLEND) : gl.disable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    shadow ? gl.enable(gl.STENCIL_TEST) : gl.disable(gl.STENCIL_TEST);
    gl.stencilFunc(gl.EQUAL, 0, 0xff);
    gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR);
    gl.uniformMatrix4fv(this.main.uniforms.model, false, model);
    gl.uniform4fv(this.main.uniforms.tint, tint);
    gl.uniform1f(this.main.uniforms.opacity, opacity);
    gl.bindVertexArray(mesh.array);
    gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
  }

  // Objeto translúcido de várias peças: primeiro só a profundidade, depois a cor. Assim aparece
  // apenas a superfície da frente, e não as peças de dentro umas por cima das outras.
  drawTranslucent(parts, opacity) {
    const { gl } = this;
    gl.colorMask(false, false, false, false);
    for (const { mesh, model } of parts) this.draw(mesh, model);
    gl.colorMask(true, true, true, true);
    gl.depthFunc(gl.LEQUAL);
    for (const { mesh, model, tint } of parts) this.draw(mesh, model, { tint, opacity });
    gl.depthFunc(gl.LESS);
  }
}

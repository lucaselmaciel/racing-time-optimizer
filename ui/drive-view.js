"use strict";

// Visão do carro percorrendo o traçado, no tempo real da volta. `onFrame` recebe a posição do
// carro a cada quadro, ou null quando não há volta.

const GRAVITY = 9.81;
const IDENTITY = translation(0, 0, 0);
const CAMERAS = ["atrás", "a bordo"];

class DriveView {
  constructor(canvas, onFrame) {
    this.renderer = new Renderer(canvas);
    this.onFrame = onFrame;
    this.motion = null;
    this.track = null;
    this.car = null;
    this.camera = 0;
    this.clock = 0;
    // Quem pede menos animação no sistema começa com o carro parado.
    this.playing = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.visible = true;
    this.lastFrame = null;
    this.frameRequest = null;
    this.settle();
    // Fora da tela a animação para, para não gastar a placa de vídeo à toa.
    new IntersectionObserver(([entry]) => { this.visible = entry.isIntersecting; this.requestFrame(); }).observe(canvas);
    new ResizeObserver(() => this.requestFrame()).observe(canvas);
  }

  setTrack(track) {
    if (track === this.track) return;
    this.track = track;
    const { ground, objects } = buildScenery(track);
    this.renderer.release(this.ground);
    this.renderer.release(this.objects);
    this.ground = this.renderer.mesh(ground);
    this.objects = this.renderer.mesh(objects);
    this.setLap(null);
    this.clock = 0;
    this.settle();
  }

  // A volta muda a cada ponto arrastado: o carro segue do mesmo lugar da pista.
  setLap(lap) {
    if (lap === this.lap) return;
    const station = this.motion ? poseAt(this.motion, this.clock).station : 0;
    this.lap = lap;
    this.motion = lap ? buildMotion(lap, this.track.length) : null;
    if (this.motion) {
      this.clock = timeAtStation(this.motion, station);
      const line = buildLine(this.motion, this.track.length);
      if (this.line) this.renderer.fill(this.line, line);
      else this.line = this.renderer.mesh(line);
    }
    this.requestFrame();
  }

  setVehicle(vehicle) {
    this.width = vehicle.width;
    const shape = carShapeFor(vehicle);
    if (shape === this.shape) return;
    this.shape = shape;
    if (this.car) {
      for (const mesh of new Set([this.car.body, this.car.brakes, ...this.car.wheels.map((w) => w.mesh)])) this.renderer.release(mesh);
    }
    const model = shape.build();
    const uploaded = new Map();
    const upload = (builder) => {
      if (!uploaded.has(builder)) uploaded.set(builder, this.renderer.mesh(builder));
      return uploaded.get(builder);
    };
    this.car = {
      ...model, body: upload(model.body), brakes: upload(model.brakes),
      wheels: model.wheels.map((wheel) => ({ ...wheel, mesh: upload(wheel.mesh), spin: 0 })),
    };
    this.wheelbase = Math.max(...model.wheels.map((w) => w.x)) - Math.min(...model.wheels.map((w) => w.x));
    this.requestFrame();
  }

  toggle() { this.playing = !this.playing; this.requestFrame(); }

  nextCamera() { this.camera = (this.camera + 1) % CAMERAS.length; this.requestFrame(); }

  // Leva o carro até um ponto da pista, medido na linha central.
  seek(station) {
    if (!this.motion) return;
    this.clock = timeAtStation(this.motion, station);
    this.settle();
    this.requestFrame();
  }

  // Esquece o balanço anterior: a câmera e o corpo já começam no lugar.
  settle() { this.smooth = null; }

  requestFrame() {
    if (this.frameRequest === null) this.frameRequest = requestAnimationFrame((now) => this.frame(now));
  }

  frame(now) {
    this.frameRequest = null;
    const running = this.playing && this.visible && this.motion;
    const dt = running && this.lastFrame !== null ? Math.min((now - this.lastFrame) / 1000, 0.1) : 0;
    this.lastFrame = running ? now : null;
    if (this.motion) this.clock = (this.clock + dt) % this.motion.lapTime;
    this.render(dt);
    if (running) this.requestFrame();
  }

  render(dt) {
    if (!this.motion || !this.car) { this.onFrame(null); return; }
    const pose = poseAt(this.motion, this.clock);
    const { renderer, car } = this;

    // Câmera e carroceria reagem com atraso, como molas.
    const target = { heading: pose.heading, along: pose.along, lateral: pose.lateral };
    if (!this.smooth) this.smooth = target;
    const follow = (from, to, rate) => from + (to - from) * (1 - Math.exp(-rate * dt));
    const turn = Math.atan2(Math.sin(pose.heading - this.smooth.heading), Math.cos(pose.heading - this.smooth.heading));
    this.smooth = {
      heading: follow(this.smooth.heading, this.smooth.heading + turn, 5),
      along: follow(this.smooth.along, target.along, 9),
      lateral: follow(this.smooth.lateral, target.lateral, 9),
    };
    const { along, lateral } = this.smooth;
    const roll = car.lean ? -Math.atan(lateral / GRAVITY) : (car.roll * lateral) / GRAVITY;
    const pitch = (-car.pitch * along) / GRAVITY;
    // O desenho ganha a largura do veículo: é ela que o cálculo mantém dentro da pista.
    const heading = multiply(rotation("z", pose.heading), widen((this.width || car.width) / car.width));
    const place = multiply(translation(pose.x, pose.y, 0), heading);
    const chassis = multiply(place, multiply(rotation("x", roll), rotation("y", pitch)));
    const steer = Math.atan(this.wheelbase * pose.kappa) * (car.lean ? 0.6 : 1.5);

    const fovY = ((this.camera === 0 ? 46 : 54) + (14 * pose.v) / 90) * (Math.PI / 180);
    renderer.begin(this.camera === 0 ? this.chaseCamera(pose) : this.onboardCamera(chassis), fovY);
    renderer.draw(this.ground, IDENTITY, { layer: "ground" });
    renderer.draw(this.line, IDENTITY, { layer: "ground", opacity: 0.8 });

    const parts = [{ mesh: car.body, model: chassis }];
    for (const wheel of car.wheels) {
      wheel.spin = (wheel.spin + (pose.v * dt) / wheel.radius) % (2 * Math.PI);
      const hub = multiply(translation(wheel.x, wheel.y, wheel.radius), rotation("z", wheel.steers ? steer : 0));
      parts.push({ mesh: wheel.mesh, model: multiply(car.lean ? chassis : place, multiply(hub, rotation("y", wheel.spin))) });
    }
    const flatten = flattenToGround(SUN, 0.01);
    for (const part of parts) renderer.draw(part.mesh, multiply(flatten, part.model), { layer: "shadow", tint: [0.03, 0.04, 0.06, 1], opacity: 0.5 });
    renderer.draw(this.objects, IDENTITY);
    for (const part of parts) renderer.draw(part.mesh, part.model);
    renderer.draw(car.brakes, chassis, { tint: [1, 0.12, 0.08, pose.along < -2.5 ? 1 : 0] });
    this.onFrame(pose);
  }

  chaseCamera(pose) {
    const { back, up } = this.car.chase;
    const c = Math.cos(this.smooth.heading), s = Math.sin(this.smooth.heading);
    return cameraBasis([pose.x - back * c, pose.y - back * s, up], [pose.x + 5 * c, pose.y + 5 * s, 0.35 * up], UP);
  }

  onboardCamera(chassis) {
    const { eye, drop } = this.car.onboard;
    const at = ([x, y, z]) => [0, 1, 2].map((i) => chassis[i] * x + chassis[4 + i] * y + chassis[8 + i] * z + chassis[12 + i]);
    const bodyUp = [chassis[8], chassis[9], chassis[10]];
    // Na moto o piloto mantém a cabeça mais reta que o corpo: a câmera inclina só a metade.
    const up = this.car.lean ? unit3(bodyUp).map((c, i) => c + UP[i]) : bodyUp;
    return cameraBasis(at(eye), at([eye[0] + 1, eye[1], eye[2] - drop]), up);
  }
}

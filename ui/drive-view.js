"use strict";

// Visão do carro percorrendo o traçado, no tempo real da volta. Com uma volta de referência,
// ela aparece como um carro fantasma, translúcido. `onFrame` recebe a cada quadro a posição do
// carro e a do fantasma; null quando não há volta.

const GRAVITY = 9.81;
const IDENTITY = translation(0, 0, 0);
const CAMERAS = { chase: "atrás", onboard: "a bordo", ghost: "atrás do fantasma" };
const GHOST_COLOR = [0.95, 0.66, 0.13]; // a cor da referência nos gráficos, mais clara
const NO_TINT = [0, 0, 0, 0];

// 0 abaixo de `from`, 1 acima de `to`.
const ramp = (value, from, to) => Math.min(Math.max((value - from) / (to - from), 0), 1);

class DriveView {
  constructor(canvas, onFrame) {
    this.renderer = new Renderer(canvas);
    this.onFrame = onFrame;
    this.driver = { car: null, lap: null, motion: null, line: null, smooth: null };
    this.ghost = { car: null, lap: null, motion: null, line: null, smooth: null };
    this.models = new Map();
    this.track = null;
    this.camera = "chase";
    this.clock = 0;
    this.together = 0; // ponto da pista em que os dois carros passam juntos (m)
    this.ghostOffset = 0; // quanto o relógio do fantasma está adiantado (s)
    // Quem pede menos animação no sistema começa com o carro parado.
    this.playing = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.visible = true;
    this.lastFrame = null;
    this.frameRequest = null;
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
    this.setReference(null, null);
    this.clock = 0;
    this.meetAt(0);
    this.settle();
  }

  // De 0, pista seca com sol, a 1, molhada com o céu fechado.
  setWetness(wetness) {
    if (wetness === this.renderer.wetness) return;
    this.renderer.wetness = wetness;
    this.requestFrame();
  }

  // A volta muda a cada ponto arrastado: o carro segue do mesmo lugar da pista.
  setLap(lap) {
    if (lap === this.driver.lap) return;
    const station = this.driver.motion ? poseAt(this.driver.motion, this.clock).station : 0;
    this.load(this.driver, lap);
    if (lap) this.clock = timeAtStation(this.driver.motion, station);
    this.meetAt(this.together);
  }

  // A volta do carro fantasma e o veículo dele; null para tirá-lo da pista.
  setReference(lap, vehicle) {
    if (lap) this.ghost.car = this.carFor(vehicle);
    if (lap === this.ghost.lap) return;
    this.load(this.ghost, lap, { half: 0.1, colorAt: () => GHOST_COLOR, dashed: true });
    this.ghost.smooth = null;
    if (!lap && this.camera === "ghost") this.camera = "chase";
    this.meetAt(this.together);
  }

  load(runner, lap, paint) {
    runner.lap = lap;
    runner.motion = lap ? buildMotion(lap, this.track.length) : null;
    if (!lap) return;
    const line = buildLine(runner.motion, this.track.length, paint);
    if (runner.line) this.renderer.fill(runner.line, line);
    else runner.line = this.renderer.mesh(line);
  }

  setVehicle(vehicle) { this.driver.car = this.carFor(vehicle); }

  // O carro desenhado para o veículo. Os modelos já montados ficam guardados: o fantasma pode
  // ser outro carro, e trocar de veículo é comum.
  carFor(vehicle) {
    const shape = carShapeFor(vehicle);
    if (!this.models.has(shape)) this.models.set(shape, this.uploadModel(shape.build()));
    const model = this.models.get(shape);
    // O desenho ganha a largura do veículo: é ela que o cálculo mantém dentro da pista.
    return { ...model, stretch: (vehicle.width || model.width) / model.width };
  }

  uploadModel(model) {
    const uploaded = new Map();
    const upload = (builder) => {
      if (!uploaded.has(builder)) uploaded.set(builder, this.renderer.mesh(builder));
      return uploaded.get(builder);
    };
    const axles = model.wheels.map((wheel) => wheel.x);
    return {
      ...model, body: upload(model.body), brakes: upload(model.brakes),
      wheels: model.wheels.map((wheel) => ({ ...wheel, mesh: upload(wheel.mesh) })),
      wheelbase: Math.max(...axles) - Math.min(...axles),
    };
  }

  toggle() { this.playing = !this.playing; this.requestFrame(); }

  nextCamera() {
    const available = Object.keys(CAMERAS).filter((name) => name !== "ghost" || this.ghost.motion);
    this.camera = available[(available.indexOf(this.camera) + 1) % available.length];
    this.requestFrame();
  }

  setCamera(name) {
    if (name in CAMERAS && (name !== "ghost" || this.ghost.motion)) this.camera = name;
    this.requestFrame();
  }

  // Leva os carros, juntos, até um ponto da pista, medido na linha central.
  seek(station) {
    if (!this.driver.motion) return;
    this.clock = timeAtStation(this.driver.motion, station);
    this.meetAt(station);
    this.settle();
  }

  // Acerta o relógio do fantasma para os dois passarem juntos por este ponto.
  meetAt(station) {
    this.together = station;
    this.ghostOffset = this.driver.motion && this.ghost.motion
      ? timeAtStation(this.ghost.motion, station) - timeAtStation(this.driver.motion, station) : 0;
    this.requestFrame();
  }

  // Esquece o balanço anterior: a câmera e o corpo já começam no lugar.
  settle() { this.driver.smooth = this.ghost.smooth = null; }

  requestFrame() {
    if (this.frameRequest === null) this.frameRequest = requestAnimationFrame((now) => this.frame(now));
  }

  frame(now) {
    this.frameRequest = null;
    const { motion } = this.driver;
    const running = this.playing && this.visible && motion;
    const dt = running && this.lastFrame !== null ? Math.min((now - this.lastFrame) / 1000, 0.1) : 0;
    this.lastFrame = running ? now : null;
    if (motion) {
      this.clock += dt;
      if (this.clock >= motion.lapTime) {
        // Volta nova: os dois largam juntos outra vez.
        this.clock %= motion.lapTime;
        this.meetAt(0);
      }
    }
    this.render(dt);
    if (running) this.requestFrame();
  }

  render(dt) {
    if (!this.driver.motion || !this.driver.car) { this.onFrame(null, null); return; }
    const { renderer } = this;
    const driver = this.placeCar(this.driver, this.clock, dt);
    const ghost = this.ghost.motion ? this.placeCar(this.ghost, this.clock + this.ghostOffset, dt) : null;

    const followed = this.camera === "ghost" ? ghost : driver;
    const onboard = this.camera === "onboard";
    const camera = onboard ? this.onboardCamera(driver) : this.chaseCamera(followed);
    renderer.begin(camera, ((onboard ? 54 : 46) + (14 * followed.pose.v) / 90) * (Math.PI / 180));
    renderer.draw(this.ground, IDENTITY, { layer: "ground" });
    if (ghost) renderer.draw(this.ghost.line, IDENTITY, { layer: "ground", opacity: 0.75 });
    renderer.draw(this.driver.line, IDENTITY, { layer: "ground", opacity: 0.8 });

    // Um carro some quando chega perto demais da câmera, e o fantasma também quando os dois
    // estão no mesmo lugar.
    const { eye } = camera;
    const clear = ({ pose }) => ramp(Math.hypot(pose.x - eye[0], pose.y - eye[1]), 3, 5.5);
    const driverOpacity = this.camera === "ghost" ? clear(driver) : 1;
    const apart = ghost ? Math.hypot(ghost.pose.x - driver.pose.x, ghost.pose.y - driver.pose.y) : 0;
    const ghostOpacity = ghost ? 0.6 * ramp(apart, 0.6, 2.6) * clear(ghost) : 0;

    this.drawShadow(driver, 0.5 * driverOpacity);
    this.drawShadow(ghost, 0.4 * ghostOpacity);
    renderer.draw(this.objects, IDENTITY);
    if (driverOpacity === 1) for (const part of driver.parts) renderer.draw(part.mesh, part.model, { tint: part.tint });
    else if (driverOpacity > 0) renderer.drawTranslucent(driver.parts, driverOpacity);
    if (ghostOpacity > 0) {
      const tint = [...GHOST_COLOR, 0.6];
      renderer.drawTranslucent(ghost.parts.map((part) => (part.tint === NO_TINT ? { ...part, tint } : part)), ghostOpacity);
    }
    this.onFrame(driver.pose, ghost && {
      pose: ghost.pose, together: this.together,
      gap: gapTo(this.driver.motion, this.clock, this.ghost.motion, this.ghostOffset),
    });
  }

  // As peças do carro no instante `clock` da volta dele, com o corpo balançando nas curvas.
  placeCar(runner, clock, dt) {
    const { car } = runner;
    const pose = poseAt(runner.motion, clock);
    // Câmera e carroceria reagem com atraso, como molas.
    if (!runner.smooth) runner.smooth = { heading: pose.heading, along: pose.along, lateral: pose.lateral };
    const { smooth } = runner;
    const follow = (from, to, rate) => from + (to - from) * (1 - Math.exp(-rate * dt));
    const turn = Math.atan2(Math.sin(pose.heading - smooth.heading), Math.cos(pose.heading - smooth.heading));
    smooth.heading = follow(smooth.heading, smooth.heading + turn, 5);
    smooth.along = follow(smooth.along, pose.along, 9);
    smooth.lateral = follow(smooth.lateral, pose.lateral, 9);

    const roll = car.lean ? -Math.atan(smooth.lateral / GRAVITY) : (car.roll * smooth.lateral) / GRAVITY;
    const pitch = (-car.pitch * smooth.along) / GRAVITY;
    const heading = multiply(rotation("z", pose.heading), widen(car.stretch));
    const place = multiply(translation(pose.x, pose.y, 0), heading);
    const chassis = multiply(place, multiply(rotation("x", roll), rotation("y", pitch)));
    const steer = Math.atan(car.wheelbase * pose.kappa) * (car.lean ? 0.6 : 1.5);

    const braking = pose.along < -2.5;
    const parts = [
      { mesh: car.body, model: chassis, tint: NO_TINT },
      { mesh: car.brakes, model: chassis, tint: braking ? [1, 0.12, 0.08, 1] : NO_TINT },
    ];
    for (const wheel of car.wheels) {
      const hub = multiply(translation(wheel.x, wheel.y, wheel.radius), rotation("z", wheel.steers ? steer : 0));
      const spin = rotation("y", (pose.station / wheel.radius) % (2 * Math.PI));
      parts.push({ mesh: wheel.mesh, model: multiply(car.lean ? chassis : place, multiply(hub, spin)), tint: NO_TINT });
    }
    return { car, pose, chassis, heading: smooth.heading, parts };
  }

  drawShadow(placed, opacity) {
    if (!placed || opacity <= 0) return;
    const flatten = flattenToGround(SUN, 0.01);
    for (const { mesh, model } of placed.parts) {
      this.renderer.draw(mesh, multiply(flatten, model), { layer: "shadow", tint: [0.03, 0.04, 0.06, 1], opacity });
    }
  }

  chaseCamera({ car, pose, heading }) {
    const { back, up } = car.chase;
    const c = Math.cos(heading), s = Math.sin(heading);
    return cameraBasis([pose.x - back * c, pose.y - back * s, up], [pose.x + 5 * c, pose.y + 5 * s, 0.35 * up], UP);
  }

  onboardCamera({ car, chassis }) {
    const { eye, drop } = car.onboard;
    const at = ([x, y, z]) => [0, 1, 2].map((i) => chassis[i] * x + chassis[4 + i] * y + chassis[8 + i] * z + chassis[12 + i]);
    const bodyUp = [chassis[8], chassis[9], chassis[10]];
    // Na moto o piloto mantém a cabeça mais reta que o corpo: a câmera inclina só a metade.
    const up = car.lean ? unit3(bodyUp).map((c, i) => c + UP[i]) : bodyUp;
    return cameraBasis(at(eye), at([eye[0] + 1, eye[1], eye[2] - drop]), up);
  }
}

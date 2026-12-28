import * as THREE from 'three';
import { buildWorld } from './world.js';
import { Sim, AutoDriver, WHEELS, WX, WR, DROOP, rnd, clamp, add, sub, mul, cross, norm, len, rot } from './physics.js';
import { Critters, Husky, DINOS } from './animals.js';
import { Sounds } from './sound.js';
import { ScreenMud } from './screenmud.js';

const $ = id => document.getElementById(id);

class Rig {                                      // puts the simulated truck on screen
  constructor(W, sim) {
    const n = W.nodes;
    Object.assign(this, { W, sim, root: n.Truck, mode: 0, camP: null, next: 0 });
    this.parts = WHEELS.map(([t]) => [n['Wheel ' + t], n['Shock ' + t], n['Spring ' + t]]);
    this.axles = [n['Front Axle'], n['Rear Axle']];
    this.clods = Array.from({ length: 60 }, () => ({ v: null, t: 0, p: [0, 0, -500], s: [1, 1, 1] }));
    this.dog = new Husky({ lean: n['Husky Lean'], head: n['Husky Head'], tail: n['Husky Tail'], earL: n['Husky Ear L'], earR: n['Husky Ear R'] }, sim);
    this.wash();
  }
  wash() { this.mud = { body: 0, FL: 0, FR: 0, RL: 0, RR: 0, axles: 0 }; this.paint(); }
  paint() { for (const k in this.mud) this.W.mud[k].u.value.x = this.mud[k]; }
  dirty(dt) {
    const s = this.sim, m = this.mud, speed = len(s.v);
    let total = 0;
    WHEELS.forEach(([tag], i) => {
      const wet = s.hit[i] ? s.hit[i].mud : 0, spin = Math.abs(s.rate[i]) * WR;
      total += wet / 4;
      m[tag] += (wet * (.1 + spin * .06) * Math.max(0, 1 - m[tag]) - (wet > .1 ? 0 : .0011 * spin)) * dt;
      m[tag] = clamp(m[tag], m[tag] > .22 ? .22 : 0, 1);
    });
    m.axles += total * (.1 + speed * .05) * (.85 - m.axles) * dt;
    m.body += total * speed * .075 * (.70 - m.body) * dt;
    this.paint();
  }
  apply() {
    const s = this.sim, rear = -.45 * s.steer * Math.max(0, 1 - Math.abs(s.speed()) / 12), zs = [];
    this.root.position.set(...s.p);
    this.root.quaternion.set(s.q[1], s.q[2], s.q[3], s.q[0]);
    WHEELS.forEach(([, wx, wy], i) => {
      const [wh, sh, sp] = this.parts[i], z = DROOP + s.comp[i];
      zs.push(z);
      wh.position.set(wx, wy, z);
      wh.rotation.set(-(s.roll[i] % (2 * Math.PI)), 0, wy > 0 ? s.steer : rear);
      const d = new THREE.Vector3(Math.sign(wx) * .82, wy, z).sub(sh.position), l = d.length(), r = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, -1), d.divideScalar(l));
      for (const o of [sh, sp]) { o.quaternion.copy(r); o.scale.set(1, 1, l); }
    });
    this.axles.forEach((ax, k) => { const a = zs[k * 2], b = zs[k * 2 + 1]; ax.position.z = (a + b) / 2; ax.rotation.set(0, -Math.atan2(b - a, 2 * WX), 0); });
  }
  spray(dt) {
    const s = this.sim, o = new THREE.Object3D(), im = this.W.clods;
    s.hit.forEach((h, i) => {
      if (!h) return;
      const amount = h.mud * (h.slip * 2.2 + len(s.v) * 1.3) + (1 - h.mud) * Math.max(0, h.slip - 5) * .35;
      if (Math.random() < amount * dt * (i > 1 ? 3.2 : 1.2)) {
        const c = this.clods[this.next], k = rnd(.5, 2);
        this.next = (this.next + 1) % this.clods.length;
        c.p = add(h.cp, [rnd(-.3, .3), rnd(-.3, .3), .25]);
        c.v = add(sub(mul(s.v, .45), mul(h.d, rnd(1, 2 + h.slip * .4))), [rnd(-2, 2), rnd(-2, 2), rnd(2.5, 6.5)]);
        c.t = 1.6; c.s = [k, k * rnd(.6, 1.3), k];
      }
    });
    this.clods.forEach((c, i) => {
      if (c.v) {
        c.t -= dt; c.v[2] -= 9.81 * dt;
        c.p = add(c.p, mul(c.v, dt));
        if (c.t <= 0 || c.p[2] < s.g.height(c.p[0], c.p[1]) - .1) { c.v = null; c.p = [0, 0, -500]; }
      }
      o.position.set(...c.p); o.scale.set(...c.s); o.updateMatrix(); im.setMatrixAt(i, o.matrix);
    });
    im.instanceMatrix.needsUpdate = true;
  }
  camera(cam, dt) {
    const s = this.sim;
    let f = s.fwd;
    if (this.mode === 1) {                       // hood
      cam.position.set(...add(s.p, rot(s.q, [0, 1, 2.35])));
      cam.up.set(...rot(s.q, [0, 0, 1]));
      cam.lookAt(...add(s.p, rot(s.q, [0, 14, 1.2])));
      this.camP = null;
      return;
    }
    cam.up.set(0, 0, 1);
    f = Math.hypot(f[0], f[1]) > .1 ? norm([f[0], f[1], 0]) : [0, 1, 0];
    const want = this.mode === 2 ? add(add(s.p, mul(f, 5)), add(mul(cross(f, [0, 0, 1]), 7.5), [0, 0, .8])) : add(s.p, add(mul(f, -10.5), [0, 0, 3.3]));
    this.camP = this.camP ? add(this.camP, mul(sub(want, this.camP), 1 - Math.exp(-5.5 * dt))) : want;
    this.camP[2] = Math.max(this.camP[2], s.g.height(this.camP[0], this.camP[1]) + 1.2);
    cam.position.set(...this.camP);
    cam.lookAt(...add(add(s.p, [0, 0, 2.5]), this.mode === 0 ? mul(f, 2.5) : [0, 0, 0]));
  }
}

class Game {
  constructor(renderer, W) {
    Object.assign(this, { renderer, W, mode: 'menu', down: new Set(), clock: 0, snd: null, slow: 0, ratio: Math.min(devicePixelRatio || 1, 1.5), paused: false });
    this.cam = new THREE.PerspectiveCamera(45.2, 1, .25, 2600);
    this.sim = new Sim(W.ground, W.trail, W.objects);
    this.mudGlass = new ScreenMud();
    this.setup(false);
    this.resize();
    addEventListener('resize', () => this.resize());
    this.last = performance.now();
    renderer.setAnimationLoop(() => this.frame());
  }
  setup(gentle) {
    this.sim.spawn(0);
    this.rig = new Rig(this.W, this.sim);
    this.critters = new Critters(this.W.critters, this.W.trail, this.W.ground, gentle);
    this.auto = new AutoDriver();
    this.mudGlass.clear();
    this.down.clear();
    this.space = false; this.goUntil = 0; this.dry = 0; this.escAt = null;
    for (let i = 0; i < 60; i++) this.sim.advance(1 / 60, 0, 0, false);
    this.sim.crash = this.sim.thump = 0;
    this.rig.apply();
  }
  start(kids) {
    if (!this.snd) try { this.snd = new Sounds(this.W.sounds); } catch (e) { console.warn('No sound:', e); }
    this.snd?.ctx.resume();
    this.mode = kids ? 'kids' : 'drive';
    this.setup(kids);
    document.body.className = this.mode;
    document.activeElement?.blur();
  }
  menu() { this.mode = 'menu'; this.setup(false); document.body.className = 'menu'; }
  going() { return this.space || this.clock < this.goUntil; }
  press(on) { if (on) this.space = true; else if (this.space) { this.space = false; this.goUntil = this.clock + 2.5; } }     // little taps still give a good long go
  say = (...a) => this.snd?.shot(...a);
  resize() {
    const w = innerWidth, h = innerHeight;
    this.renderer.setPixelRatio(this.ratio);
    this.renderer.setSize(w, h);
    this.cam.aspect = w / h;
    this.cam.fov = 2 * Math.atan(Math.max(1 / 2.4, .50 / this.cam.aspect)) * 180 / Math.PI;     // tall phone screens see a bit more
    this.cam.updateProjectionMatrix();
  }
  frame() {
    const now = performance.now(), gap = now - this.last;
    if (gap < 6) return;
    this.last = now;
    if (this.paused) return;                     // only used for testing; a hidden tab stops drawing by itself
    if (this.snd && this.snd.ctx.state !== 'running' && !document.hidden && now > (this.wake || 0)) { this.wake = now + 1000; this.snd.ctx.resume(); }
    this.watchSpeed(gap);
    this.tick(Math.min(gap / 1000, .06));
    this.render();
  }
  watchSpeed(gap) {                              // slow computer or tablet: draw fewer pixels rather than stutter
    this.slow = clamp(this.slow + (gap > 24 && gap < 250 ? 1 : -1.5), 0, 100);
    if (this.slow >= 90 && this.ratio > .6) { this.ratio = Math.max(.6, this.ratio * .8); this.slow = 0; this.resize(); if (this.ratio < .8) this.W.sun.shadow.autoUpdate = true; }
  }
  tick(dt) {
    this.clock += dt;
    const s = this.sim, k = this.down;
    if (this.mode === 'menu') {
      s.advance(dt, 0, 0, true);
      this.critters.update(dt, s, () => {});
      this.rig.apply();
      this.rig.dog.update(dt, s, []);
      const a = this.clock * .16 + 2.2, c = add(s.p, [Math.cos(a) * 9.5, Math.sin(a) * 9.5, 1.6]);
      c[2] = Math.max(c[2], s.g.height(c[0], c[1]) + .9);
      this.cam.up.set(0, 0, 1); this.cam.position.set(...c); this.cam.lookAt(s.p[0], s.p[1], s.p[2] + .35);
      this.snd?.silence(dt);
    } else {
      let wiper = k.has('wipe');
      if (this.mode === 'kids') {
        this.dry = s.hit.some(h => h && h.mud > .2) ? 0 : this.dry + dt;
        wiper = this.dry > 1.6 && this.mudGlass.blobs.length > 14;                                 // wipers run themselves
        s.advance(dt, ...this.auto.drive(s, dt, this.going()));
        if (this.escAt !== null && this.clock - this.escAt > 1) return this.menu();
      } else s.advance(dt, k.has('up') - k.has('down'), k.has('left') - k.has('right'), k.has('brake'));
      this.critters.update(dt, s, this.say);
      this.mudGlass.update(dt, s, this.rig.mode === 0, this.say, wiper, this.cam);
      this.rig.dirty(dt);
      this.rig.apply();
      this.rig.dog.update(dt, s, this.critters.all);
      if (this.rig.dog.woof) this.say('bark', .55, rnd(.92, 1.12));
      this.rig.spray(dt);
      this.rig.camera(this.cam, dt);
      this.snd?.update(s, dt, k.has('horn'));
      this.hud();
    }
    this.W.followSun(s.p);
  }
  hud() {
    const c = this.critters, sc = c.score, hot = c.flash > 0, set = (id, t) => { const e = $(id); if (e.textContent !== t) e.textContent = t; };
    if (this.mode === 'kids') {
      set('count', c.total ? (hot ? `SMOOSH! ${c.total}` : `Smooshed: ${c.total}`) : '');
      $('go').classList.toggle('show', !this.going() && Math.abs(this.sim.speed()) < 2.5);
    } else {
      set('mph', String(Math.round(Math.abs(this.sim.speed()) * 2.23694)));
      set('count', (hot ? 'SMOOSHED!' : 'Smooshed') + `  Deer ${sc.deer}  Cats ${sc.cat}  Elephants ${sc.elephant}  Rhinos ${sc.rhino}  Dinos ${DINOS.reduce((a, d) => a + sc[d], 0)}  Bigfoot ${sc.bigfoot}`);
      $('mud').classList.toggle('show', this.sim.hit.some(h => h && h.mud > .4));
    }
    $('count').classList.toggle('hot', hot);
  }
  render() {
    const r = this.renderer;
    r.autoClear = true;
    r.render(this.W.scene, this.cam);
    if (this.mode !== 'menu' && this.rig.mode === 0) { r.autoClear = false; this.mudGlass.draw(r, this.cam, innerWidth, innerHeight); }
  }
}

const KEYS = { KeyW: 'up', ArrowUp: 'up', KeyS: 'down', ArrowDown: 'down', KeyA: 'left', ArrowLeft: 'left', KeyD: 'right', ArrowRight: 'right', Space: 'brake', KeyH: 'horn', KeyE: 'wipe' };

function controls(g) {
  const act = {
    reset() { g.sim.reset(); g.mudGlass.clear(); g.rig.camP = null; },
    camera() { g.rig.mode = (g.rig.mode + 1) % 3; g.rig.camP = null; },
    sound() { if (g.snd) { g.snd.mute(!g.snd.muted); $('sound').textContent = g.snd.muted ? 'Sound off' : 'Sound on'; } },
    full() { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.().catch(() => {}); },
  };
  addEventListener('keydown', e => {
    if (g.mode === 'menu') return;
    if (KEYS[e.code] || e.code === 'Escape') e.preventDefault();
    if (g.mode === 'kids') {                     // only the space bar does anything; grown-ups hold Esc
      if (e.code === 'Space') g.press(true);
      if (e.code === 'Escape' && g.escAt === null) g.escAt = g.clock;
      return;
    }
    if (KEYS[e.code]) g.down.add(KEYS[e.code]);
    else if (!e.repeat) ({ KeyR: act.reset, KeyC: act.camera, KeyM: act.sound, Escape: () => g.menu() })[e.code]?.();
  });
  addEventListener('keyup', e => {
    if (KEYS[e.code]) g.down.delete(KEYS[e.code]);
    if (e.code === 'Space') g.press(false);
    if (e.code === 'Escape') g.escAt = null;
  });
  const drop = () => { g.down.clear(); g.press(false); g.escAt = null; };
  addEventListener('blur', drop);
  document.addEventListener('visibilitychange', () => {
    drop();
    if (g.snd) document.hidden ? g.snd.ctx.suspend() : g.snd.ctx.resume();
  });
  for (const t of ['pointerdown', 'keydown']) addEventListener(t, () => { if (g.snd?.ctx.state !== 'running') g.snd?.ctx.resume(); }, true);
  addEventListener('contextmenu', e => e.preventDefault());
  addEventListener('pointerdown', e => { if (e.pointerType === 'touch') document.documentElement.classList.add('touch'); }, true);
  // hold-down touch buttons: several fingers at once
  for (const b of document.querySelectorAll('[data-hold]')) {
    const off = () => { g.down.delete(b.dataset.hold); b.classList.remove('on'); };
    b.addEventListener('pointerdown', e => { e.preventDefault(); b.setPointerCapture(e.pointerId); g.down.add(b.dataset.hold); b.classList.add('on'); });
    for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(t, off);
  }
  for (const b of document.querySelectorAll('[data-tap]')) b.addEventListener('click', () => { act[b.dataset.tap](); b.blur(); });
  $('drive').addEventListener('click', () => g.start(false));
  $('kids').addEventListener('click', () => g.start(true));
  // kids mode: a finger or mouse button anywhere on the picture makes it go
  const c = g.renderer.domElement;
  for (const el of [c, $('go')]) el.addEventListener('pointerdown', e => { if (g.mode === 'kids') { e.preventDefault(); g.press(true); } });
  for (const t of ['pointerup', 'pointercancel']) addEventListener(t, () => { if (g.mode === 'kids') g.press(false); });
  const home = $('home');                        // a tap in DRIVE, a one-second hold in KIDS
  home.addEventListener('click', () => { if (g.mode === 'drive') g.menu(); home.blur(); });
  home.addEventListener('pointerdown', e => { if (g.mode === 'kids') { e.stopPropagation(); g.escAt = g.clock; } });
  for (const t of ['pointerup', 'pointerleave', 'pointercancel']) home.addEventListener(t, () => { g.escAt = null; });
  if (matchMedia('(pointer: coarse)').matches) document.documentElement.classList.add('touch');
}

async function boot() {
  const say = t => { $('status').textContent = t; };
  try {
    const text = $('data').textContent.trim();
    const bytes = Uint8Array.fromBase64 ? Uint8Array.fromBase64(text) : Uint8Array.from(atob(text), c => c.charCodeAt(0));
    $('data').remove();
    const all = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    const jl = new DataView(all).getUint32(0, true), G = JSON.parse(new TextDecoder().decode(new Uint8Array(all, 4, jl))), buf = all.slice(4 + jl);
    say('Building the mountains…');
    await new Promise(r => setTimeout(r, 30));
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.toneMapping = THREE.AgXToneMapping;
    renderer.toneMappingExposure = 2 ** .45;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    $('view').append(renderer.domElement);
    const W = buildWorld(renderer, G, buf);
    W.objects = G.objects;
    W.followSun([W.trail[0][0], W.trail[0][1], 0]);
    const g = window.game = new Game(renderer, W);
    controls(g);
    document.body.className = 'menu';
  } catch (e) {
    console.error(e);
    say('This browser could not start the game. Try an up-to-date Chrome, Edge, Safari or Firefox.');
  }
}
boot();

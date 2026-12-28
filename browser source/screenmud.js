// Mud thrown at the chase view by the back tyres, as if the screen were a windshield. Positions are in screen heights.
import * as THREE from 'three';
import { rnd, pick, clamp, rot, add, WHEELS, WR, DROOP } from './physics.js';
const SEG = 32, ROWS = 7, MAX = 170, GLASS = 1.7, MIN_SPEED = 6, REACH = .97, SWEEP = 1.15, LOW = 1.5 * Math.PI / 180, HIGH = 112 * Math.PI / 180;
const MAXV = 70000, MAXI = 300000, PI2 = Math.PI * 2;
const RX = [], RY = [];
for (let i = 0; i < SEG; i++) { RX.push(Math.cos(PI2 * i / SEG)); RY.push(Math.sin(PI2 * i / SEG)); }
const gauss = (m, s) => m + s * Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(PI2 * Math.random());
const COLOURS = [[.23, .135, .065], [.28, .165, .08], [.19, .11, .055], [.32, .20, .105]];
const V = () => new THREE.Vector3();

function outline(r) {
  const ph = [rnd(0, PI2), rnd(0, PI2), rnd(0, PI2)], out = new Float32Array(SEG), lobes = [];
  for (let k = r > .018 ? 2 + Math.floor(Math.random() * 4) : Math.floor(Math.random() * 3); k > 0; k--) lobes.push([rnd(-Math.PI, Math.PI), rnd(.12, .42), rnd(.13, .24)]);
  for (let i = 0; i < SEG; i++) {
    const t = PI2 * i / SEG;
    let o = 1 + .09 * Math.sin(2 * t + ph[0]) + .07 * Math.sin(3 * t + ph[1]) + .03 * Math.sin(5 * t + ph[2]);
    for (const [c, h, w] of lobes) { const d = Math.atan2(Math.sin(t - c), Math.cos(t - c)); o += h * Math.exp(-((d / w) ** 2)); }
    out[i] = o;
  }
  return out;
}

export class ScreenMud {
  constructor() {
    this.aspect = 1.7; this.P0 = 1.44; this.P1 = 2.4;
    this.pos = new Float32Array(MAXV * 3); this.col = new Float32Array(MAXV * 4); this.idx = new Uint32Array(MAXI);
    const g = this.geo = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('color', new THREE.BufferAttribute(this.col, 4).setUsage(THREE.DynamicDrawUsage));
    g.setIndex(new THREE.BufferAttribute(this.idx, 1).setUsage(THREE.DynamicDrawUsage));
    const m = new THREE.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide, uniforms: { aspect: { value: 1 } },
      vertexShader: 'attribute vec4 color; varying vec4 c; uniform float aspect; void main(){ c = color; gl_Position = vec4(position.x / aspect * 2. - 1., position.y * 2. - 1., 0., 1.); }',
      fragmentShader: 'varying vec4 c; void main(){ gl_FragColor = c; }' });
    this.mesh = new THREE.Mesh(g, m);
    this.mesh.frustumCulled = false;
    this.scene = new THREE.Scene();
    this.scene.add(this.mesh);
    this.camera = new THREE.Camera();
    this.phase = 0; this.cycles = 0; this.held = false; this.wasIn = false;
    this.clear();
  }
  clear() { this.blobs = []; this.queue = []; this.debt = 0; this.smears = []; this.flying = []; this.cycles = this.phase = 0; this.held = false; }
  pivots() { return [[this.aspect * .10, -.015], [this.aspect * .53, -.015]]; }
  blade() { return LOW + (HIGH - LOW) * (.5 - .5 * Math.cos(PI2 * this.phase)); }
  wipe(dt, pressed, say) {
    if (pressed && !this.held) this.cycles = Math.max(this.cycles, 2);
    else if (pressed && this.cycles < 1) this.cycles = 1;
    this.held = pressed;
    for (const m of this.smears) m.age += dt;
    this.smears = this.smears.filter(m => m.age < 2.5).slice(-60);
    if (this.cycles < 1) return;
    const a0 = this.blade(), p0 = this.phase;
    this.phase += dt / SWEEP;
    if (p0 === 0 || (p0 < .5 && this.phase >= .5)) say('wipe', .22, p0 === 0 ? 1 : .88);
    if (this.phase >= 1) { this.phase = 0; this.cycles--; }
    const a1 = this.blade(), lo = Math.min(a0, a1) - .015, hi = Math.max(a0, a1) + .015;
    this.blobs = this.blobs.filter(b => {
      for (const [px, py] of this.pivots()) {
        const dx = b.x - px, dy = b.y - py, d = Math.hypot(dx, dy), pad = b.r / Math.max(d, .05), a = Math.atan2(dy, dx);
        if (d > .05 && d < REACH + b.r * .5 && a > lo - pad && a < hi + pad) {
          if (b.r > .012) this.smears.push({ px, py, rad: Math.min(d, REACH), a0: a, a1: a + (a1 >= a0 ? 1 : -1) * rnd(.15, .5), hw: b.r * .5, age: 0, col: b.col });
          return false;
        }
        const ty = b.y0 - py, at = Math.atan2(ty, dx);
        if (Math.hypot(dx, ty) < REACH && at > lo && at < hi) b.y0 = b.y;            // only the streak was crossed
      }
      return true;
    });
  }
  launch(force, sim, cam) {                      // throw one clump off a back tyre, tracked in camera space
    let wheels = [2, 3].filter(i => sim.hit[i] && sim.hit[i].mud > .15);
    if (!wheels.length) wheels = [2, 3];
    const i = pick(wheels), a = rnd(.15, 1.25);
    const q = add(sim.p, rot(sim.q, [WHEELS[i][1] + rnd(-.34, .34), WHEELS[i][2] - Math.cos(a) * WR * 1.05, DROOP + sim.comp[i] + Math.sin(a) * WR * 1.05]));
    const inv = cam.quaternion.clone().invert(), start = V().set(...q).sub(cam.position).applyQuaternion(inv);
    if (start.z > -3) return;
    const hits = Math.random() < .52, k = Math.random(), as = this.aspect;
    let r = (k < .62 ? rnd(.007, .020) : k < .92 ? rnd(.022, .042) : rnd(.05, .085)) * (.8 + .4 * force);
    const sx = (this.P0 * start.x / -start.z + 1) / 2 * as;
    let x = Math.random() < .6 ? gauss(sx, .34 * as) : rnd(0, as), y;
    if (hits) { x = clamp(x, .01, as - .01); y = rnd(.16, 1) ** .8; } else { r *= .8; y = Math.random() < .5 ? rnd(1.12, 1.7) : rnd(-.9, -.15); }
    this.flying.push({ a: start, b: V().set(GLASS * (2 * x / as - 1) / this.P0, GLASS * (2 * y - 1) / this.P1, -GLASS), up: V().set(0, 0, 1).applyQuaternion(inv).multiplyScalar(rnd(.5, 2)),
      t: 0, T: rnd(.42, .80) - .12 * force, R: 2 * r * GLASS / this.P1, r, x, y, hits, shape: outline(r), col: pick(COLOURS), turn: rnd(-9, 9) });
  }
  where(m, t) {
    const u = Math.max(0, t / m.T), h = 4 * u * (1 - u), c = ax => m.a[ax] + (m.b[ax] - m.a[ax]) * u + m.up[ax] * h, z = Math.max(-c('z'), .3);
    return [(this.P0 * c('x') / z + 1) / 2 * this.aspect, (this.P1 * c('y') / z + 1) / 2, m.R * this.P1 / z / 2];
  }
  blob(x, y, r, col) {
    return { x, y, y0: y, r, shape: outline(r), col, age: 0, v: 0, stick: rnd(.4, 1.8) * (r < .02 ? 1.4 : .7), vmax: rnd(.014, .034) + r * rnd(.55, 1.2),
      ph: rnd(0, 6.3), life: rnd(16, 24), wob: Array.from({ length: ROWS }, () => rnd(-.12, .12)) };
  }
  land(m) {
    if (m.r > .03) for (let k = 3 + Math.floor(Math.random() * 5); k > 0; k--) {     // droplets scattered round a big splat
      const a = rnd(0, 6.283), q = m.r * rnd(1.35, 2.3), d = this.blob(m.x + Math.cos(a) * q, m.y + Math.sin(a) * q, m.r * rnd(.08, .22), m.col);
      d.stick = rnd(1.2, 4);
      this.blobs.push(d);
    }
    this.blobs.push(this.blob(m.x, m.y, m.r, m.col));
  }
  update(dt, sim, on, say, wiper, cam) {
    if (!on) { this.clear(); this.wasIn = false; return; }
    this.wipe(dt, wiper, say);
    const mud = [2, 3].reduce((a, i) => a + (sim.hit[i] ? sim.hit[i].mud : 0), 0) / 2, speed = Math.hypot(sim.v[0], sim.v[1]), inside = mud > .25;
    if (inside && speed > MIN_SPEED) {
      const force = Math.min(1, (speed - MIN_SPEED) / 11);
      this.debt += mud * (24 + 150 * force) * dt;
      if (!this.wasIn) { this.debt += 8 + 34 * force; say('splat', .20 + .30 * force, .7); }
      for (; this.debt >= 1; this.debt--) this.queue.push([rnd(0, .22), force]);
    }
    this.wasIn = inside;
    this.queue = this.queue.filter(q => { q[0] -= dt; if (q[0] <= 0) this.launch(q[1], sim, cam); return q[0] > 0; });
    for (const m of this.flying) { m.t += dt; if (m.t >= m.T && m.hits) this.land(m); }
    this.flying = this.flying.filter(m => m.t < m.T).slice(-220);
    for (const b of this.blobs) {
      b.age += dt;
      if (b.age > b.stick) {                     // lets go, then slides in fits and starts
        const grip = .55 + .45 * Math.sin(b.age * 3.1 + b.ph) * Math.sin(b.age * 1.3 + 2 * b.ph);
        b.v += (b.vmax * Math.max(.08, grip) - b.v) * Math.min(1, 3.5 * dt);
        b.y -= b.v * dt;
        b.x += Math.sin(b.age * 2.2 + b.ph) * b.v * .05 * dt;
      }
    }
    this.blobs = this.blobs.filter(b => b.age < b.life && b.y0 > -.02 && b.y > -.35).slice(-MAX);
  }
  vert(x, y, c, s, a) {
    const n = this.nv++, p = n * 3, q = n * 4;
    this.pos[p] = x; this.pos[p + 1] = y;
    this.col[q] = Math.min(1, c[0] * s); this.col[q + 1] = Math.min(1, c[1] * s); this.col[q + 2] = Math.min(1, c[2] * s); this.col[q + 3] = a;
    return n;
  }
  tri(a, b, c) { this.idx[this.ni++] = a; this.idx[this.ni++] = b; this.idx[this.ni++] = c; }
  splat(x, y, r, gx, gy, col, al, shine, body, rim, ox, oy, edge) {                 // centre, inner, body and soft edge rings
    if (this.nv + 1 + 3 * SEG > MAXV) return;
    const c = this.vert(x + ox * r, y + oy * r, col, shine, al), b = this.nv;
    for (let i = 0; i < SEG; i++) this.vert(x + gx[i] * r * .55 + ox * r * .27, y + gy[i] * r * .55 + oy * r * .27, col, body, al);
    for (let i = 0; i < SEG; i++) this.vert(x + gx[i] * r, y + gy[i] * r, col, rim, al);
    for (let i = 0; i < SEG; i++) this.vert(x + gx[i] * (r + edge), y + gy[i] * (r + edge), col, rim, 0);
    for (let i = 0; i < SEG; i++) {
      const j = (i + 1) % SEG;
      this.tri(c, b + i, b + j);
      for (let k = 0; k < 2; k++) { const p = b + k * SEG, q = p + SEG; this.tri(p + i, q + i, q + j); this.tri(p + i, q + j, p + j); }
    }
  }
  strip(row, col, s) {                           // four columns: soft, solid, solid, soft
    if (this.nv + ROWS * 4 > MAXV) return;
    const b = this.nv;
    for (let k = 0; k < ROWS; k++) { const [pts, a] = row(k); pts.forEach(([x, y], c) => this.vert(x, y, col, s, c === 0 || c === 3 ? 0 : a)); }
    for (let k = 0; k < ROWS - 1; k++) for (let c = 0; c < 3; c++) { const v = b + k * 4 + c; this.tri(v, v + 1, v + 5); this.tri(v, v + 5, v + 4); }
  }
  draw(renderer, cam, w, h) {
    this.aspect = w / h;
    this.P0 = cam.projectionMatrix.elements[0]; this.P1 = cam.projectionMatrix.elements[5];
    this.nv = this.ni = 0;
    const gx = new Float32Array(SEG), gy = new Float32Array(SEG);
    this.flying.sort((a, b) => a.t / a.T - b.t / b.T);
    for (const m of this.flying) {
      const [x, y, r1] = this.where(m, m.t), [x0, y0] = this.where(m, m.t - .022), r = Math.max(r1, .0022), L = Math.hypot(x - x0, y - y0);
      const ex = L > 1e-6 ? (x - x0) / L : 0, ey = L > 1e-6 ? (y - y0) / L : 1, ca = Math.cos(m.turn * m.t), sa = Math.sin(m.turn * m.t), st = Math.min(1.8, L / r * .55);
      for (let i = 0; i < SEG; i++) {
        const px = RX[i] * m.shape[i], py = RY[i] * m.shape[i], qx = px * ca - py * sa, qy = px * sa + py * ca, al = qx * ex + qy * ey, k = al < 0 ? st * al : 0;
        gx[i] = qx + k * ex; gy[i] = qy + k * ey;                                  // stretched back along its path, like motion blur
      }
      this.splat(x, y, r, gx, gy, m.col, .97, 1.3, 1.08, .72, -.2, .28, .0016);
    }
    for (const s of this.smears) this.strip(k => {
      const u = k / (ROWS - 1), a = s.a0 + (s.a1 - s.a0) * u, wd = s.hw * (1 - .7 * u);
      return [[-1.3, -.5, .5, 1.3].map(f => [s.px + Math.cos(a) * (s.rad + f * wd), s.py + Math.sin(a) * (s.rad + f * wd)]), (1 - u) * .42 * (1 - s.age / 2.5)];
    }, s.col, 1);
    for (const b of this.blobs) {
      const fade = Math.min(1, (b.life - b.age) / 3), drop = b.y0 - b.y, r = b.r * Math.min(1, .8 + b.age / .3) * Math.max(.62, 1 - drop * .45);
      if (drop > r * .4) this.strip(k => {       // wet streak left above the sliding blob
        const u = k / (ROWS - 1), wd = r * (.70 - .42 * u) * (1 + b.wob[k] * 2), cx = b.x + b.wob[k] * r * .8 * u;
        return [[-1.25, -.8, .8, 1.25].map(f => [cx + f * wd, b.y + drop * u]), (.80 - .62 * u) * fade];
      }, b.col, .92);
      const sag = Math.min(.55, b.v * 6), ooze = Math.min(.75, drop * 4);
      for (let i = 0; i < SEG; i++) {
        const k = b.shape[i] * (1 - ooze) + ooze;
        gx[i] = RX[i] * k * (1 - .25 * sag);
        gy[i] = RY[i] * k * (RY[i] < 0 ? 1 + sag : 1 - .3 * sag);
      }
      this.splat(b.x, b.y, r, gx, gy, b.col, .97 * fade, 1.55, 1.14, .66, -.22, .30, .0022);
    }
    const a = this.blade(), ux = Math.cos(a), uy = Math.sin(a);
    for (const [px, py] of this.pivots()) for (const [r0, r1, w0, w1, off, g] of [[0, .60, .011, .006, .010, .06], [.12, REACH, .0075, .0065, 0, .015], [.12, REACH, .0018, .0018, .006, .20]]) {
      const at = (r, o) => this.vert(px + ux * r - uy * o, py + uy * r + ux * o, [g, g, g], 1, 1), e = [at(r0, off - w0), at(r0, off + w0), at(r1, off * .3 + w1), at(r1, off * .3 - w1)];
      this.tri(e[0], e[1], e[2]); this.tri(e[0], e[2], e[3]);
    }
    for (const [at, n] of [[this.geo.attributes.position, this.nv * 3], [this.geo.attributes.color, this.nv * 4], [this.geo.index, this.ni]]) { at.clearUpdateRanges(); at.addUpdateRange(0, n); at.needsUpdate = true; }
    this.geo.setDrawRange(0, this.ni);
    this.mesh.material.uniforms.aspect.value = this.aspect;
    renderer.render(this.scene, this.camera);
  }
}

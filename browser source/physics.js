// Truck, ground and self-driving: a line-for-line translation of drive.py. No graphics in here.
export const WX = 1.32, WY = 1.85, WR = .84, DROOP = -.86, TRAVEL = .75, MASS = 4500;
const INERTIA = [10500, 6000, 11500], K_SPRING = 44000, C_DAMP = 6500, DRIVE = 14500, TOP = 75;
export const WHEELS = [['FL', -WX, WY], ['FR', WX, WY], ['RL', -WX, -WY], ['RR', WX, -WY]];
const HALF_W = 1.70, HALF_L = 3.25, TREE_R = 1.1;
const HULL = [[-1, 3, .4], [1, 3, .4], [-1, -3, .4], [1, -3, .4], [-1, 2.9, 1.1], [1, 2.9, 1.1], [-1, -2.9, 1.35], [1, -2.9, 1.35],
  [-.78, .25, 2.03], [.78, .25, 2.03], [-.78, -.6, 2.03], [.78, -.6, 2.03], [0, 0, -.1]];

export const clamp = (v, a, b) => v < a ? a : v > b ? b : v;
export const rnd = (a, b) => a + Math.random() * (b - a);
export const pick = a => a[Math.floor(Math.random() * a.length)];
export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = a => Math.hypot(a[0], a[1], a[2]);
export const norm = a => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
// quaternions are [w, x, y, z]
export const rot = (q, v) => {
  const [w, x, y, z] = q, tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
  return [v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx];
};
export const conj = q => [q[0], -q[1], -q[2], -q[3]];
const qmul = (a, b) => [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3], a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
  a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1], a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]];
function fromAxes(r, f, u) {                     // columns: right, forward, up
  const t = r[0] + f[1] + u[2];
  let q;
  if (t > 0) { const s = Math.sqrt(t + 1) * 2; q = [s / 4, (f[2] - u[1]) / s, (u[0] - r[2]) / s, (r[1] - f[0]) / s]; }
  else if (r[0] > f[1] && r[0] > u[2]) { const s = Math.sqrt(1 + r[0] - f[1] - u[2]) * 2; q = [(f[2] - u[1]) / s, s / 4, (f[0] + r[1]) / s, (u[0] + r[2]) / s]; }
  else if (f[1] > u[2]) { const s = Math.sqrt(1 + f[1] - r[0] - u[2]) * 2; q = [(u[0] - r[2]) / s, (f[0] + r[1]) / s, s / 4, (u[1] + f[2]) / s]; }
  else { const s = Math.sqrt(1 + u[2] - r[0] - f[1]) * 2; q = [(r[1] - f[0]) / s, (u[0] + r[2]) / s, (u[1] + f[2]) / s, s / 4]; }
  return q;
}
export const cellKey = (i, j) => (i + 500) * 1000 + j + 500;

export class Ground {
  constructor(n, size, z, mud) { Object.assign(this, { n, size, z, mud, k: (n - 1) / size, a: 0, fx: 0, fy: 0 }); }
  cell(x, y) {
    const lim = this.n - 1.001, gx = clamp((x + this.size / 2) * this.k, 0, lim), gy = clamp((y + this.size / 2) * this.k, 0, lim);
    const i = Math.floor(gx), j = Math.floor(gy);
    this.a = j * this.n + i; this.fx = gx - i; this.fy = gy - j;
  }
  sample(x, y) {                                 // height, unit normal
    this.cell(x, y);
    const { a, fx, fy, z, n, k } = this, z00 = z[a], z10 = z[a + 1], z01 = z[a + n], z11 = z[a + n + 1];
    const l = z00 + (z01 - z00) * fy, r = z10 + (z11 - z10) * fy;
    return [l + (r - l) * fx, norm([-(r - l) * k, -((z01 - z00) * (1 - fx) + (z11 - z10) * fx) * k, 1])];
  }
  height(x, y) {
    this.cell(x, y);
    const { a, fx, fy, z, n } = this, l = z[a] + (z[a + n] - z[a]) * fy, r = z[a + 1] + (z[a + n + 1] - z[a + 1]) * fy;
    return l + (r - l) * fx;
  }
  mudAt(x, y) { this.cell(x, y); return this.mud[this.a]; }
}

export class Sim {
  static DT = 1 / 200;
  constructor(ground, trail, objects) {
    this.g = ground;
    this.trail = trail;
    this.movers = [];
    this.grid = new Map();
    for (const o of objects) {
      const tree = o.name.startsWith('Pine Tree');
      if (!tree && !o.name.startsWith('Boulder')) continue;
      const [x, y, z] = o.loc, k = (Math.abs(o.scale[0]) + Math.abs(o.scale[1])) / 2;
      const ob = tree ? [x, y, TREE_R * k, z + 8 * o.scale[2]] : [x, y, .8 * k, z + .7 * o.scale[2]];
      for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) {
        const key = cellKey(Math.floor(x / 6) + i, Math.floor(y / 6) + j);
        if (!this.grid.has(key)) this.grid.set(key, []);
        this.grid.get(key).push(ob);
      }
    }
    this.spawn(0);
  }
  spawn(i) {
    const n = this.trail.length, [x, y] = this.trail[i % n], [x2, y2] = this.trail[(i + 3) % n];
    const [h, nrm] = this.g.sample(x, y);
    let f = [x2 - x, y2 - y, 0];
    f = norm(sub(f, mul(nrm, dot(f, nrm))));
    this.q = fromAxes(cross(f, nrm), f, nrm);
    this.p = add([x, y, h], mul(nrm, 1.6));
    this.v = [0, 0, 0]; this.w = [0, 0, 0];
    this.steer = this.throttle = 0;
    this.comp = [.25, .25, .25, .25];
    this.roll = [0, 0, 0, 0];
    this.rate = [0, 0, 0, 0];
    this.hit = [null, null, null, null];
    this.acc = 0;
    this.crash = this.thump = 0;
  }
  nearest() {
    let b = 0, bd = 1e18;
    const t = this.trail, x = this.p[0], y = this.p[1];
    for (let i = 0; i < t.length; i++) { const dx = t[i][0] - x, dy = t[i][1] - y, d = dx * dx + dy * dy; if (d < bd) { bd = d; b = i; } }
    return b;
  }
  reset() { this.spawn(this.nearest()); }
  get fwd() { return rot(this.q, [0, 1, 0]); }
  speed() { return dot(this.v, this.fwd); }
  advance(dt, gas, turn, brake) {
    this.acc = Math.min(this.acc + dt, .06);
    while (this.acc >= Sim.DT) { this.acc -= Sim.DT; this.step(Sim.DT, gas, turn, brake); }
  }
  step(dt, gas, turn, brake) {
    const { q, p, v, w, g } = this;
    const up = rot(q, [0, 0, 1]), fw = rot(q, [0, 1, 0]), rt = rot(q, [1, 0, 0]);
    const spd = dot(v, fw), lim = .55 / (1 + (Math.abs(spd) / 13) ** 2) + .05;
    this.steer += clamp(turn * lim - this.steer, -2.4 * dt, 2.4 * dt);
    this.throttle += clamp(gas - this.throttle, -5 * dt, 5 * dt);
    const thr = this.throttle, braking = brake || (gas < 0 && spd > 1.5) || (gas > 0 && spd < -1.5);
    let F = add([0, 0, -9.81 * MASS], mul(v, -len(v) * 1.6)), T = [0, 0, 0];
    const rear = -.45 * this.steer * Math.max(0, 1 - Math.abs(spd) / 12);
    for (let i = 0; i < 4; i++) {
      const wx = WHEELS[i][1], wy = WHEELS[i][2];
      const arm0 = add(mul(rt, wx), mul(fw, wy)), c = add(add(p, arm0), mul(up, DROOP));
      const [h, n] = g.sample(c[0], c[1]), mud = g.mudAt(c[0], c[1]), un = dot(up, n);
      const pen = WR - .16 * mud - (c[2] - h) * n[2], comp = un > .15 ? pen / Math.max(un, .35) : 0;
      if (comp <= 0) {
        this.comp[i] += (0 - this.comp[i]) * Math.min(1, 12 * dt);
        this.hit[i] = null;
        this.rate[i] += ((brake ? 0 : thr * (thr > 0 ? 34 : 14)) - this.rate[i]) * Math.min(1, 4 * dt);
        this.roll[i] += this.rate[i] * dt;
        continue;
      }
      const vis = Math.min(comp, TRAVEL);
      this.comp[i] = vis;
      const cp = sub(add(add(p, arm0), mul(up, DROOP + vis)), mul(n, WR)), arm = sub(cp, p), vc = add(v, cross(w, arm)), vn = dot(vc, n);
      const N = clamp(K_SPRING * vis + 260000 * Math.max(0, comp - TRAVEL) - C_DAMP * vn, 0, 90000);
      if (!this.hit[i]) this.thump = Math.max(this.thump, -vn);
      const st = wy > 0 ? this.steer : rear;
      let d = sub(mul(fw, Math.cos(st)), mul(rt, Math.sin(st)));
      d = norm(sub(d, mul(n, dot(d, n))));
      const s = cross(d, n), vl = dot(vc, d), vs = dot(vc, s), mu = 1.22 - .50 * mud;
      let want = 0, fl;
      if (braking) fl = -clamp(vl / .4, -1, 1) * 9500;
      else {
        want = thr * DRIVE * (thr > 0 ? 1 : .6) * Math.max(0, 1 - Math.abs(vl) / (thr > 0 ? TOP : 11));
        fl = want - vl * (60 + 420 * mud + (Math.abs(gas) < .05 ? 260 : 0));
        if (Math.abs(gas) < .05 && Math.abs(vl) < .6) fl = -vl * 16000;
      }
      let fs = -vs * 13000;
      const m = Math.hypot(fl, fs), slip = Math.max(0, Math.abs(want) - mu * N * .8) / DRIVE;
      if (m > mu * N) { fl *= mu * N / m; fs *= mu * N / m; }
      const ft = add(mul(d, fl), mul(s, fs)), fn = mul(n, N);
      F = add(F, add(fn, ft));
      T = add(T, add(cross(arm, fn), cross(add(arm, mul(up, .75)), ft)));
      const at = Math.abs(thr);
      const tgt = brake && mud > .3 ? 0 : vl / WR + Math.sign(thr) * Math.min(1, slip * 1.6 + mud * .5 * at) * 14 * at;
      this.rate[i] += (tgt - this.rate[i]) * Math.min(1, 25 * dt);
      this.roll[i] += this.rate[i] * dt;
      this.hit[i] = { cp, mud, d, slip: Math.abs(this.rate[i] * WR - vl) };
    }
    for (const hp of HULL) {                     // body hitting the ground
      const a = rot(q, hp), c = add(p, a), [h, n] = g.sample(c[0], c[1]), pen = (h - c[2]) * n[2];
      if (pen > 0) {
        const vc = add(v, cross(w, a)), vn = dot(vc, n);
        this.crash = Math.max(this.crash, -vn);
        const N = clamp(130000 * pen - 6000 * vn, 0, 120000), tv = sub(vc, mul(n, vn)), tl = len(tv);
        let f = mul(n, N);
        if (tl > 1e-4) f = sub(f, mul(tv, Math.min(4000, .5 * N / tl)));
        F = add(F, f);
        T = add(T, cross(a, f));
      }
    }
    const e = g.size / 2 - 6;                    // keep inside the drivable square
    for (let ax = 0; ax < 2; ax++) {
      const over = Math.abs(p[ax]) - e;
      if (over > 0) F[ax] -= Math.sign(p[ax]) * over * 60000 + v[ax] * 6000;
    }
    if (!this.hit.some(Boolean)) {               // gentle levelling in the air
      T = add(T, mul(cross(up, [0, 0, 1]), 18000));
      T = add(T, mul(rt, -thr * 2500));
    }
    for (let k = 0; k < 3; k++) v[k] += F[k] * dt / MASS;
    const qi = conj(q);
    let wb = rot(qi, w), tb = rot(qi, T);
    tb = sub(tb, cross(wb, [wb[0] * INERTIA[0], wb[1] * INERTIA[1], wb[2] * INERTIA[2]]));
    wb = wb.map((c, k) => (c + tb[k] / INERTIA[k] * dt) * Math.max(0, 1 - .5 * dt));
    const wl = len(wb);
    if (wl > 7) wb = mul(wb, 7 / wl);
    this.w = rot(q, wb);
    this.p = add(p, mul(v, dt));
    const a = len(this.w) * dt;
    if (a > 1e-9) {
      const ax = mul(this.w, Math.sin(a / 2) / len(this.w)), r = qmul([Math.cos(a / 2), ...ax], q), l = Math.hypot(...r);
      this.q = r.map(c => c / l);
    }
    this.solid();
  }
  solid() {                                      // trees and boulders are immovable
    const { p, v, w } = this, here = this.grid.get(cellKey(Math.floor(p[0] / 6), Math.floor(p[1] / 6)));
    if (!here && !this.movers.length) return;
    let f = this.fwd, fl = Math.hypot(f[0], f[1]);
    if (fl < .05) { f = rot(this.q, [0, 0, -1]); fl = Math.max(Math.hypot(f[0], f[1]), 1e-6); }
    const fx = f[0] / fl, fy = f[1] / fl;
    for (const list of [here || [], this.movers]) for (const [x, y, r, top] of list) {
      if (p[2] - 1.2 > top) continue;            // jumped clean over it
      const dx = x - p[0], dy = y - p[1], lx = dx * fy - dy * fx, ly = dx * fx + dy * fy;
      const cx = clamp(lx, -HALF_W, HALF_W), cy = clamp(ly, -HALF_L, HALF_L), ex = cx - lx, ey = cy - ly, d = Math.hypot(ex, ey);
      if (d >= r) continue;
      let nx, ny, pen;
      if (d > 1e-6) { nx = ex / d; ny = ey / d; pen = r - d; }
      else {
        const ox = HALF_W - Math.abs(lx), oy = HALF_L - Math.abs(ly);
        if (ox < oy) { nx = lx < 0 ? 1 : -1; ny = 0; pen = ox + r; } else { nx = 0; ny = ly < 0 ? 1 : -1; pen = oy + r; }
      }
      const wnx = nx * fy + ny * fx, wny = -nx * fx + ny * fy, ax = cx * fy + cy * fx, ay = -cx * fx + cy * fy;
      p[0] += wnx * pen; p[1] += wny * pen;
      const ux = v[0] - w[2] * ay, uy = v[1] + w[2] * ax, vn = ux * wnx + uy * wny;
      if (vn < 0) {
        const rn = ax * wny - ay * wnx, j = -1.18 * vn / (1 / MASS + rn * rn / INERTIA[2]);
        const tx = -wny, ty = wnx, vt = ux * tx + uy * ty, rt = ax * ty - ay * tx;
        const jt = clamp(-vt / (1 / MASS + rt * rt / INERTIA[2]), -.25 * j, .25 * j), jx = wnx * j + tx * jt, jy = wny * j + ty * jt;
        v[0] += jx / MASS; v[1] += jy / MASS;
        this.w[2] += (ax * jy - ay * jx) / INERTIA[2];
        this.crash = Math.max(this.crash, -vn);
      }
    }
  }
}

export class AutoDriver {                        // kids mode: follows the trail by itself
  constructor() { this.stuck = 0; }
  drive(sim, dt, go) {
    const tr = sim.trail, n = tr.length, v = sim.speed(), i = sim.nearest(), f = sim.fwd;
    const heading = (a, b) => Math.atan2(tr[b % n][1] - tr[a % n][1], tr[b % n][0] - tr[a % n][0]);
    const [x, y] = tr[(i + Math.floor(5 + Math.abs(v) * .6)) % n], ax = x - sim.p[0], ay = y - sim.p[1];
    const turn = Math.atan2(f[0] * ay - f[1] * ax, f[0] * ax + f[1] * ay) * 2.6;
    let bend = 0;
    for (let k = 0; k < 24; k += 6) {
      const d = heading(i + k + 6, i + k + 10) - heading(i + k, i + k + 4);
      bend = Math.max(bend, Math.abs(Math.atan2(Math.sin(d), Math.cos(d))));
    }
    const want = Math.max(7, 14 - 7 * bend), up = rot(sim.q, [0, 0, 1])[2];
    this.stuck = (go && Math.abs(v) < .6) || up < .4 ? this.stuck + dt : 0;
    if (this.stuck > 2) { sim.reset(); this.stuck = 0; }
    if (go) return [clamp((want - v) * .7 + .15, 0, 1), clamp(turn, -1, 1), v > want + 2];
    const k = Math.max(0, 1 - 1.1 * dt);
    sim.v[0] *= k; sim.v[1] *= k;
    return [0, clamp(turn, -1, 1), Math.abs(v) < 1.2];
  }
}

export function unpackTerrain(t, u16, u8) {      // heights are stored as row differences
  const N = t.n, dz = u16(t.dz), mask = u8(t.mask), z = new Float32Array(N * N), k = (t.hi - t.lo) / 65535;
  for (let j = 0; j < N; j++) { let s = 0; for (let i = 0; i < N; i++) { s = (s + dz[j * N + i]) & 65535; z[j * N + i] = t.lo + s * k; } }
  const mud = new Float32Array(N * N);
  for (let i = 0; i < mud.length; i++) mud[i] = mask[N * N + i] / 255;
  return { z, mask, ground: new Ground(N, t.size, z, mud) };
}

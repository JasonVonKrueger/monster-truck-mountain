// Deer, cats, elephants, rhinos and dinosaurs (Critters), and the husky in the truck bed (Husky).
import { Quaternion, Vector3 } from 'three';
import { clamp, rnd, pick, rot, conj, sub, add, mul, len, cellKey, WY } from './physics.js';

//            alert dist, freeze odds, run, walk, stride, call
export const KINDS = { deer: [17, .55, 6, 1.3, 3.6, 'snort'], cat: [11, .50, 4.2, .9, 8, 'meow'], elephant: [24, .60, 4, 1, 1.7, 'trumpet'],
  rhino: [20, .45, 6, 1.1, 2.6, 'grunt'], trex: [36, 0, 10.5, 1.5, 1.15, 'roar'], raptor: [18, .30, 9, 1.8, 2.4, 'screech'],
  triceratops: [20, .50, 5.5, 1, 2.2, 'bellow'], stegosaurus: [18, .60, 3.8, .8, 2.2, 'bellow'], brontosaurus: [28, .70, 2.6, .9, 1.1, 'bellow'], bigfoot: [32, 0, 6, 2.2, 1.9, 'howl'] };
export const DINOS = ['trex', 'raptor', 'triceratops', 'stegosaurus', 'brontosaurus'];
const HEAVY = { elephant: 1.25, rhino: 1, trex: 1.1, triceratops: 1.15, stegosaurus: 1.1, brontosaurus: 1.7, bigfoot: .62 };
const FLATTEN = { elephant: 8.5, rhino: 8.5, triceratops: 8.5, stegosaurus: 8.5, trex: 11, brontosaurus: 13, bigfoot: 5 };
const UP = new Vector3(0, 0, 1), TUMBLE = new Vector3(1, .3, .2).normalize();
const tilt = new Quaternion(), yawQ = new Quaternion(), tmpV = new Vector3(), tmpQ = new Quaternion();
const wrap = a => Math.atan2(Math.sin(a), Math.cos(a));

class Critter {
  constructor(o, gentle, road) {
    // gentle (kids mode): always hops clear, never squashed. Slowpokes can be flattened in both modes.
    this.ob = o.node; this.legs = o.legs; this.name = o.name; this.kind = o.critter;
    this.gentle = gentle && !road; this.soft = gentle; this.road = road;
    this.light = this.kind === 'deer' || this.kind === 'raptor';
    this.big = HEAVY[this.kind] || 0;
    [this.alert, this.freeze, this.run, this.walk, this.stride, this.call] = KINDS[this.kind];
    this.size = o.base_scale;
    this.p0 = o.loc;
    this.p = [...o.loc];
    if (road) { const [x, y] = pick(road); this.p[0] = x + rnd(-1.2, 1.2); this.p[1] = y + rnd(-1.2, 1.2); }
    this.need = !this.big ? 0 : road ? (gentle ? 0 : 5) : FLATTEN[this.kind];
    const f = rot(o.quat, [0, 1, 0]);
    this.yaw = Math.atan2(-f[0], f[1]);
    this.state = 'ok'; this.t = road ? 0 : rnd(0, 4);
    this.goal = this.mood = null;
    this.spd = this.phase = this.spin = this.roll = this.flat = this.chase = 0;
    this.v = [0, 0, 0];
    this.met = false; this.rise = this.hoot = this.wave = 0;      // Bigfoot: seen the truck, arms up 0..1, next howl
  }
  update(dt, sim, say) {
    const g = sim.g, p = this.p;
    let dx = p[0] - sim.p[0], dy = p[1] - sim.p[1];
    const dist = Math.hypot(dx, dy);
    if (dist > 130 && this.state === 'ok') return false;
    let event = false;
    const near = Math.max(0, 1 - dist / 45), f = sim.fwd, fl = Math.max(Math.hypot(f[0], f[1]), 1e-3), fx = f[0] / fl, fy = f[1] / fl;
    const lx = dx * fy - dy * fx, ly = dx * fx + dy * fy, speed = Math.hypot(sim.v[0], sim.v[1]);
    if (this.state === 'ok') {
      const alert = this.alert;
      if (dist < alert && speed > 2) {
        if (!this.mood && this.kind === 'trex' && !this.gentle) {
          this.mood = 'chase'; this.chase = rnd(9, 14);
          say(this.call, .35 + .6 * near, rnd(.9, 1.1));
        } else if (!this.mood) {
          this.mood = this.road ? 'lazy' : !this.gentle && Math.random() < this.freeze ? 'freeze' : 'flee';
          say(this.call, .15 + .5 * near, rnd(.85, 1.2));
        }
      } else if (dist > alert * 1.7) this.mood = null;
      let want = 0, turn = null;
      const scare = this.kind === 'bigfoot' && this.mood !== null && dist < alert * 1.2;
      this.rise += (scare - this.rise) * Math.min(1, 7 * dt);
      if (scare) {                               // Bigfoot stands his ground: faces the truck, arms up, howling
        this.met = true; turn = Math.atan2(dx, -dy);
        this.hoot -= dt;
        if (this.hoot <= 0) { this.hoot = rnd(3, 4.5); say(this.call, .35 + .6 * near, rnd(.9, 1.1)); }
      } else if (this.mood === 'chase') {               // the T-rex comes after the truck, then runs out of puff
        this.chase -= dt;
        if (this.chase > 0) {
          turn = Math.atan2(dx, -dy); want = dist > 7.5 ? this.run : 0;
          if (this.chase % 4 < dt) say(this.call, .25 + .6 * near, rnd(.85, 1.1));
        } else this.mood = 'flee';               // and gets out of the way
      } else if (this.mood === 'flee' && dist < alert * 1.5) {
        const side = lx >= 0 ? 1 : -1, ax = side * fy + .5 * fx, ay = -side * fx + .5 * fy;
        turn = Math.atan2(-ax, ay); want = this.run;
        if (this.gentle) {
          want = Math.max(want, 7);
          if (Math.abs(lx) > 5 + this.big) { turn = Math.atan2(dx, -dy); want = 0; }   // safe: watch the truck go by
        }
      } else if (this.mood !== 'freeze') {
        this.t -= dt;
        if (this.t <= 0) {
          if (this.goal) { this.goal = null; this.t = this.road ? rnd(1, 4) : rnd(1.5, 6); }
          else if (this.road) { const [x, y] = pick(this.road); this.goal = [x + rnd(-1.3, 1.3), y + rnd(-1.3, 1.3)]; this.t = 25; }
          else { const a = rnd(0, 6.283), r = rnd(3, 11); this.goal = [this.p0[0] + Math.cos(a) * r, this.p0[1] + Math.sin(a) * r]; this.t = rnd(4, 10); }
        }
        if (this.goal) {
          const ax = this.goal[0] - p[0], ay = this.goal[1] - p[1];
          if (Math.hypot(ax, ay) < .6) this.t = 0;
          else { turn = Math.atan2(-ax, ay); want = this.walk * (this.road ? .6 : 1); }
        }
      }
      if (turn !== null) this.yaw += clamp(wrap(turn - this.yaw) * 3, -1, 1) * (want > 3 ? 7 : 2.5) * (scare ? 2.2 : this.kind === 'trex' ? .75 : this.big ? .45 : 1) * dt;
      this.spd += (want - this.spd) * Math.min(1, 6 * dt);
      p[0] -= Math.sin(this.yaw) * this.spd * dt;
      p[1] += Math.cos(this.yaw) * this.spd * dt;
      for (const [x, y, r] of sim.grid.get(cellKey(Math.floor(p[0] / 6), Math.floor(p[1] / 6))) || []) {
        const ex = p[0] - x, ey = p[1] - y, d = Math.hypot(ex, ey), gap = r + (this.big || .3);
        if (d > 1e-3 && d < gap) { p[0] = x + ex / d * gap; p[1] = y + ey / d * gap; }
      }
      const lim = g.size / 2 - 8;
      p[0] = clamp(p[0], -lim, lim); p[1] = clamp(p[1], -lim, lim);
      p[2] = g.height(p[0], p[1]);
      this.flat *= Math.max(0, 1 - 9 * dt);
      const tyre = sim.p[2] - 1.45, al = Math.abs(lx), af = Math.abs(ly);
      if (this.gentle) {
        const clear = 2 + (this.big * this.size || .6);
        if (af < 4.4 + this.big && al < clear) {
          const step = Math.min(clear - al, 10 * dt) * (lx >= 0 ? 1 : -1);
          p[0] += fy * step; p[1] -= fx * step;
        }
      } else if (this.big) {
        const rad = this.big * this.size;
        if (speed < this.need) { if (dist < 9) sim.movers.push([p[0], p[1], rad, p[2] + 2 * this.size]); }     // too slow: like hitting a wall
        else if (speed > .8 && al < 1.5 + rad && af < 3.3 + rad && tyre < p[2] + 1.6 * this.size) {
          this.state = 'flat'; this.t = rnd(12, 18); event = true;
          say('crash', .7, .8); say('splat', 1, .6);
          sim.v = mul(sim.v, this.soft ? .85 : .72);
          sim.v[2] += this.soft ? 1.5 : 2.4;
        }
      } else if (speed > .8 && tyre < p[2] + (this.light ? 1.5 : .7)) {
        const under = al < 1.95 && Math.abs(af - WY) < 1, nose = this.light && al < 1.5 && af < 3.6;
        if (nose && speed > 7 && ly > 1) {
          this.state = 'fly'; event = true;
          const k = rnd(1, 4) * (lx < 0 ? -1 : 1);
          this.v = [sim.v[0] * 1.15 + fy * k, sim.v[1] * 1.15 - fx * k, rnd(4, 7)];
          this.spin = pick([-1, 1]) * rnd(6, 11); this.roll = 0;
          say('thump', .8, 1.2);
          sim.v = mul(sim.v, .97);
        } else if (under || nose) {
          this.state = 'flat'; this.t = rnd(10, 16); event = true;
          say('splat', 1, this.light ? rnd(.8, 1) : rnd(1.15, 1.4));
          sim.v = mul(sim.v, .985);
          sim.v[2] += this.light ? .5 : .2;
        }
      }
    } else if (this.state === 'fly') {
      this.v[2] -= 9.81 * dt;
      this.p = add(p, mul(this.v, dt));
      this.roll += this.spin * dt;
      const h = g.height(this.p[0], this.p[1]);
      if (this.p[2] <= h && this.v[2] < 0) { this.p[2] = h; this.state = 'flat'; this.t = rnd(10, 16); say('splat', .3 + .7 * near, rnd(.8, 1)); }
    } else {
      this.flat += (1 - this.flat) * Math.min(1, 22 * dt);
      p[2] = g.height(p[0], p[1]);
      this.t -= dt;
      if (this.t <= 0 && dist > 9) {             // shake it off
        this.state = 'ok'; this.mood = this.goal = null; this.t = 2; this.spd = 0;
        say('boing', .5 * near, { deer: 1, cat: 1.5 }[this.kind] || .6);
      }
    }
    this.pose(dt, g);
    return event;
  }
  pose(dt, g) {
    const n = g.sample(this.p[0], this.p[1])[1], fl = this.flat, k = this.size, ob = this.ob, flying = this.state === 'fly';
    yawQ.setFromAxisAngle(UP, this.yaw);
    if (flying) {
      ob.position.set(this.p[0], this.p[1], this.p[2] + .9);
      ob.quaternion.copy(yawQ).multiply(tmpQ.setFromAxisAngle(TUMBLE, this.roll));
    } else {
      ob.position.set(this.p[0] + n[0] * .05 * fl, this.p[1] + n[1] * .05 * fl, this.p[2] + n[2] * .05 * fl);
      tilt.setFromUnitVectors(UP, tmpV.set(...n));
      if (fl <= .05) tilt.slerp(tmpQ.identity(), .4);
      ob.quaternion.copy(tilt).multiply(yawQ);
    }
    ob.scale.set(k * (1 + .75 * fl), k * (1 + .30 * fl), k * (1 - (this.big ? .96 : .93) * fl));
    this.phase += this.spd * dt * this.stride;
    const amp = Math.min(this.kind === 'trex' ? .62 : this.big ? .45 : .75, this.spd * (this.kind === 'cat' ? .35 : .22));
    this.wave += dt * 9;
    this.legs.forEach((leg, i) => {
      let a = flying ? Math.sin(this.roll * 2 + i * 1.7) * .9
        : this.spd > 3 && this.legs.length === 4 && this.kind !== 'bigfoot' ? Math.sin(this.phase * .8 + (i < 2 ? 0 : 2.4) + (i % 2) * .35) * amp
          : Math.sin(this.phase + (i === 0 || i === 3 ? 0 : Math.PI)) * amp;
      if (this.kind === 'bigfoot' && i < 2) a += (2.65 + .32 * Math.sin(this.phase + this.wave + i * 1.2) - a) * this.rise;     // wave both arms
      leg.rotation.set(a * (1 - fl) + (i < 2 ? .6 : -.6) * fl, (i % 2 ? -1 : 1) * 1.25 * fl, 0);
    });
  }
}

const stretch = (trail, i) => Array.from({ length: 11 }, (_, k) => trail[(i + k - 5 + trail.length) % trail.length]);

export class Critters {
  constructor(list, trail, ground, gentle) {
    const seen = {};
    this.all = list.map(o => {
      let road = null;
      seen[o.critter] = (seen[o.critter] || 0) + 1;
      if (o.critter !== 'trex' && o.critter !== 'raptor' && [1, 3, 4].includes(seen[o.critter] % 5)) {      // three in every five are slowpokes
        let b = 0, bd = 1e9;
        trail.forEach(([x, y], i) => { const d = Math.hypot(x - o.loc[0], y - o.loc[1]); if (d < bd) { bd = d; b = i; } });
        road = [];
        for (let k = -7; k < 8; k++) { const q = trail[(b + k + trail.length) % trail.length]; if (Math.hypot(q[0] - trail[0][0], q[1] - trail[0][1]) > 16) road.push(q); }
        if (!road.length) road = null;
      }
      if (o.critter === 'bigfoot') road = stretch(trail, Math.floor(trail.length * rnd(.08, .30)));      // somewhere different every game
      return new Critter(o, gentle, road);
    });
    for (const c of this.all) { c.p[2] = ground.height(c.p[0], c.p[1]); c.pose(0, ground); }
    this.score = Object.fromEntries(Object.keys(KINDS).map(k => [k, 0]));
    this.flash = 0;
    this.trail = trail;
  }
  sneak(c, sim) {                                // once the truck has gone by, Bigfoot turns up on another part of the trail
    const [sx, sy] = this.trail[0], spots = this.trail.flatMap(([x, y], i) => Math.hypot(x - sim.p[0], y - sim.p[1]) > 75 && Math.hypot(x - sx, y - sy) > 25 ? [i] : []);
    if (!spots.length) return;
    c.road = stretch(this.trail, pick(spots));
    [c.p[0], c.p[1]] = pick(c.road);
    c.met = false; c.mood = c.goal = null; c.t = c.flat = c.rise = c.hoot = 0;
  }
  get total() { return Object.values(this.score).reduce((a, b) => a + b, 0); }
  update(dt, sim, say) {
    this.flash = Math.max(0, this.flash - dt);
    sim.movers = [];
    for (const c of this.all) if (c.met && c.state === 'ok' && Math.hypot(c.p[0] - sim.p[0], c.p[1] - sim.p[1]) > 75) this.sneak(c, sim);
    for (const c of this.all) if (c.update(dt, sim, say)) { this.score[c.kind]++; this.flash = 1.2; }
  }
}

export class Husky {                             // leans, hops, wags, looks around and barks at the animals
  constructor(parts, sim) {
    Object.assign(this, parts);                  // lean, head, tail, earL, earR
    this.dp = [0, 0, 0]; this.dv = [0, 0, 0];
    this.pv = [...sim.v]; this.air = 0; this.woof = false;
    this.look = this.gaze = this.wag = this.clock = this.barks = this.barkT = this.jerk = 0;
    this.lookT = 2; this.prey = null; this.told = new Map();
  }
  spot(dt, sim, animals) {
    this.barkT -= dt;
    const away = c => Math.hypot(c.p[0] - sim.p[0], c.p[1] - sim.p[1]);
    if (this.prey && (this.prey.state !== 'ok' || away(this.prey) > 24 || (this.barks <= 0 && this.barkT < -.5))) { this.prey = null; this.barkT = rnd(1.4, 3.2); }
    if (!this.prey && this.barkT <= 0) {
      let best = 1e9;
      for (const c of animals) {
        const d = away(c);
        if (c.state === 'ok' && d < (c.big ? 18 : 13) && d < best && this.clock - (this.told.get(c.name) ?? -99) > 15) { best = d; this.prey = c; }
      }
      if (this.prey) { this.told.set(this.prey.name, this.clock); this.barks = pick([2, 3]); this.barkT = .15; }
    }
    if (this.prey) {
      const d = rot(conj(sim.q), sub(this.prey.p, sim.p));
      this.gaze = clamp(Math.atan2(-d[0], d[1] + 2), -2.3, 2.3);
      this.lookT = .8;
      if (this.barks > 0 && this.barkT <= 0) { this.barks--; this.barkT = rnd(.26, .42); this.woof = true; }
    }
  }
  update(dt, sim, animals) {
    if (dt <= 0) return;
    const a = rot(conj(sim.q), mul(sub(sim.v, this.pv), 1 / dt)).map(c => clamp(c, -40, 40)), speed = len(sim.v), flying = !sim.hit.some(Boolean);
    this.pv = [...sim.v];
    this.clock += dt;
    const p = this.dp, v = this.dv;
    if (flying && this.air === 0 && speed > 5) v[2] = Math.max(v[2], .8);
    const was = this.air;
    this.air = flying ? this.air + dt : 0;
    this.woof = was < .45 && this.air >= .45;    // a happy bark on every big jump
    const want = [clamp(a[1] * .02, -.24, .24), clamp(-a[0] * .02, -.24, .24)];
    for (let i = 0; i < 2; i++) { v[i] += (80 * (want[i] - p[i]) - 9 * v[i]) * dt; p[i] = clamp(p[i] + v[i] * dt, -.35, .35); }
    v[2] -= Math.max(1.5, 9.81 + a[2]) * dt;     // weightless in the air, back down on landing
    p[2] += v[2] * dt;
    if (p[2] <= 0 || p[2] > .22) { p[2] = clamp(p[2], 0, .22); v[2] = 0; }
    this.spot(dt, sim, animals);
    if (this.woof) this.jerk = 1;
    this.jerk = Math.max(0, this.jerk - 6 * dt);
    this.lookT -= dt;
    if (this.lookT <= 0) { this.gaze = pick([0, 0, .2, -.2, .9, -.9, 2.25, -2.25]); this.lookT = rnd(1.2, 3.2); }
    this.look += (this.gaze - this.look) * Math.min(1, (this.prey ? 10 : 6) * dt);
    this.wag += dt * (flying || Math.abs(this.gaze) > 2 ? 17 : 11);
    this.lean.position.z = p[2];
    this.lean.rotation.set(p[0], p[1], this.look * .12);
    this.head.rotation.set(-.6 * p[0] + .05 * Math.sin(this.clock * 9) - (flying ? .12 : 0) + .30 * Math.sin(Math.PI * this.jerk), -.6 * p[1], this.look * .88);
    this.tail.rotation.set(0, .10 * Math.sin(this.wag + .8), .42 * Math.sin(this.wag));
    const back = Math.min(.55, speed * .026) * Math.max(0, Math.cos(this.look));
    [[this.earL, -1, 0], [this.earR, 1, 1.3]].forEach(([e, s, ph]) =>
      e.rotation.set(back + Math.min(.12, speed * .008) * Math.sin(this.clock * 31 + ph) - (flying ? .2 : 0), s * .14, 0));
  }
}

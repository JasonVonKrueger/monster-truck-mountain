import { rnd, clamp, len, WR } from './physics.js';
const LOOPS = ['idle', 'load', 'whine', 'gravel', 'mud', 'air', 'horn'], GEARS = [8, 15, 24, 40];
export class Sounds {
  constructor(clips) {                           // must be made from a click or key press
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    this.out = this.ctx.createGain();
    const squash = this.ctx.createDynamicsCompressor();
    this.out.connect(squash).connect(this.ctx.destination);
    this.buf = {}; this.loops = {}; this.quiet = {}; this.vol = {};
    for (const [k, pcm] of Object.entries(clips)) {
      const b = this.buf[k] = this.ctx.createBuffer(1, pcm.length, 22050), d = b.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = pcm[i] / 32768;
    }
    for (const k of LOOPS) {
      const s = this.ctx.createBufferSource(), g = this.ctx.createGain();
      s.buffer = this.buf[k]; s.loop = true; g.gain.value = 0;
      s.connect(g).connect(this.out); s.start();
      this.loops[k] = [s, g]; this.vol[k] = 0;
    }
    this.rpm = 900; this.gear = 0; this.wet = 0; this.muted = false; this.played = {};
  }
  mute(m) { this.muted = m; this.out.gain.setTargetAtTime(m ? 0 : 1, this.ctx.currentTime, .02); }
  shot = (name, vol, pitch) => {
    if (this.quiet[name] > 0 || this.muted || this.ctx.state !== 'running') return;
    this.quiet[name] = .25;
    this.played[name] = (this.played[name] || 0) + 1;
    const s = this.ctx.createBufferSource(), g = this.ctx.createGain();
    s.buffer = this.buf[name]; s.playbackRate.value = pitch; g.gain.value = Math.min(vol, 1);
    s.connect(g).connect(this.out); s.start();
  };
  set(goal, dt) {
    for (const k of LOOPS) {
      this.vol[k] += (goal[k] - this.vol[k]) * Math.min(1, (k === 'horn' ? 30 : 12) * dt);
      this.loops[k][1].gain.setTargetAtTime(this.vol[k], this.ctx.currentTime, .015);
    }
  }
  silence(dt) { this.set({ idle: 0, load: 0, whine: 0, gravel: 0, mud: 0, air: .10, horn: 0 }, dt); for (const k in this.quiet) this.quiet[k] -= dt; }
  update(sim, dt, horn) {
    for (const k in this.quiet) this.quiet[k] -= dt;
    const gas = Math.abs(sim.throttle), wheel = sim.rate.reduce((a, r) => a + Math.abs(r), 0) / 4 * WR;
    if (wheel > GEARS[this.gear] * .96 && this.gear < 3) this.gear++;
    else if (this.gear && wheel < GEARS[this.gear - 1] * .72) this.gear--;
    this.rpm += (850 + 4700 * Math.min(1.1, wheel / GEARS[this.gear]) + 700 * gas - this.rpm) * Math.min(1, 9 * dt);
    const pitch = this.rpm / 2200, down = sim.hit.filter(Boolean), speed = len(sim.v);
    const mud = down.reduce((a, h) => a + h.mud, 0) / 4, slip = down.reduce((a, h) => a + Math.min(h.slip, 12), 0) / 4, rev = Math.min(1, this.rpm / 5500);
    this.set({ idle: .42 - .17 * gas, load: gas * (.34 + .20 * rev) + .06 * rev, whine: .07 * gas * rev + .015 * rev,
      gravel: Math.min(.30, speed * .013 + slip * .02) * (down.length / 4) * (1 - mud), mud: Math.min(.55, speed * .05 + slip * .05) * mud, air: .13, horn: horn ? .40 : 0 }, dt);
    const L = this.loops, rate = (k, v) => { L[k][0].playbackRate.setTargetAtTime(clamp(v, .1, 4), this.ctx.currentTime, .015); };
    rate('idle', pitch); rate('load', pitch); rate('whine', .5 + pitch * .75);
    rate('gravel', .7 + Math.min(speed, 25) * .025); rate('mud', .75 + Math.min(speed + slip, 25) * .02);
    if (sim.crash > 1.2) this.shot('crash', .25 + sim.crash * .06, rnd(.85, 1.1));
    if (sim.thump > 2.2) this.shot('thump', .12 + sim.thump * .08, rnd(.85, 1.1));
    if (mud > .35 && this.wet < .1 && speed > 2) this.shot('splash', .2 + speed * .03, rnd(.8, 1.05));
    this.wet = mud;
    sim.crash = sim.thump = 0;
  }
}

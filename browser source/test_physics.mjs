// Compares the browser truck with drives recorded from the Blender version. node test_physics.mjs <data folder>
import fs from 'fs';
import { Sim, AutoDriver, unpackTerrain } from './physics.js';
const d = process.argv[2], G = JSON.parse(fs.readFileSync(d + '/game.json')), B = fs.readFileSync(d + '/game.bin'), ref = JSON.parse(fs.readFileSync(d + '/reference.json'));
const buf = B.buffer.slice(B.byteOffset, B.byteOffset + B.length);
const T = unpackTerrain(G.terrain, ([a, n]) => new Uint16Array(buf, a, n), ([a, n]) => new Uint8Array(buf, a, n));
const trail = []; for (let i = 0; i < G.trail.length; i += 2) trail.push([G.trail[i], G.trail[i + 1]]);
const gap = (S, r) => Math.hypot(S.p[0] - r[0], S.p[1] - r[1], S.p[2] - r[2]);
let S = new Sim(T.ground, trail, G.objects), A = new AutoDriver(), e = [];
for (let k = 0; k < 2400; k++) { S.advance(1 / 60, ...A.drive(S, 1 / 60, true)); if (k % 30 === 29) e.push(gap(S, ref.kids[(k - 29) / 30])); }
console.log('kids 40 s: worst gap m', Math.max(...e).toFixed(3), 'final', e.at(-1).toFixed(3));
S.spawn(100); e = [];
for (let k = 0; k < 720; k++) { S.advance(1 / 60, k < 500 ? 1 : -1, .5 * Math.sin(k / 45), k > 300 && k < 330); if (k % 15 === 14) e.push(gap(S, ref.drive[(k - 14) / 15])); }
console.log('drive 12 s: gaps m', e.filter((_, i) => i % 6 === 5).map(x => x.toFixed(3)).join(' '));
const t0 = performance.now(); let laps = 0, prog = 0, last = 0, resets = 0, off = 0; S.spawn(0); A = new AutoDriver(); const r0 = S.reset.bind(S); S.reset = () => { resets++; r0(); };
let t = 0; for (; t < 200 && prog < 2 * trail.length; t += 1 / 60) { S.advance(1 / 60, ...A.drive(S, 1 / 60, true)); const i = S.nearest(), dd = (i - last + trail.length) % trail.length; if (dd < 60) prog += dd; last = i; off = Math.max(off, Math.hypot(trail[i][0] - S.p[0], trail[i][1] - S.p[1])); }
console.log('two kids laps', t.toFixed(1), 's, resets', resets, 'max off trail', off.toFixed(2), 'm; cost', ((performance.now() - t0) / (t * 60)).toFixed(3), 'ms/frame');

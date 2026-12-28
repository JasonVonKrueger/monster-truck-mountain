// Builds the scene from the exported Blender data: land, sky, trees, rocks, flags, animals, truck and husky.
import * as THREE from 'three';
import { unpackTerrain } from './physics.js';

const NOISE = `
uint hsh(ivec3 p){ uvec3 v = uvec3(p) * uvec3(1664525u, 1013904223u, 2654435761u); uint h = v.x ^ (v.y << 7) ^ v.z ^ (v.y >> 5); h ^= h >> 16; h *= 2246822519u; h ^= h >> 13; h *= 3266489917u; return h ^ (h >> 16); }
float grd(ivec3 c, vec3 f){ uint h = hsh(c) & 15u; float u = h < 8u ? f.x : f.y; float v = h < 4u ? f.y : (h == 12u || h == 14u) ? f.x : f.z; return ((h & 1u) == 0u ? u : -u) + ((h & 2u) == 0u ? v : -v); }
float pn(vec3 p){ vec3 b = floor(p), f = p - b; ivec3 i = ivec3(b); vec3 u = f*f*f*(f*(f*6.-15.)+10.); ivec2 e = ivec2(0, 1);
  return mix(mix(mix(grd(i, f), grd(i+e.yxx, f-vec3(1,0,0)), u.x), mix(grd(i+e.xyx, f-vec3(0,1,0)), grd(i+e.yyx, f-vec3(1,1,0)), u.x), u.y),
             mix(mix(grd(i+e.xxy, f-vec3(0,0,1)), grd(i+e.yxy, f-vec3(1,0,1)), u.x), mix(grd(i+e.xyy, f-vec3(0,1,1)), grd(i+e.yyy, f-vec3(1,1,1)), u.x), u.y), u.z); }
float fbm(vec3 p, int oct, float rough){ float a = 1., s = 0., t = 0.; for (int i = 0; i < oct; i++) { s += a * pn(p); t += a; a *= rough; p *= 2.; } return .5 + .5 * .982 * s / t; }
float lin(float a, float b, float x){ return clamp((x - a) / (b - a), 0., 1.); }
`;
const SUN = new THREE.Vector3(.41763, .67371, -.60967);

// AgX in three.js is the plain look; the Blender scene uses "Medium High Contrast"
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace('// v = agxLook(v, look);',
  'color = pow( max( color, vec3( 0.0 ) ), vec3( 1.32 ) ); { float lm = dot( color, vec3( 0.2126, 0.7152, 0.0722 ) ); color = lm + 1.14 * ( color - lm ); }');

function sky(renderer) {
  const geo = new THREE.SphereGeometry(10, 48, 32);
  const mk = ground => new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false,
    vertexShader: 'varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: NOISE + `varying vec3 d;
    float cloud(vec3 n, vec2 o){ float f = max(n.z, 0.) + .16; vec3 p = vec3(n.xy / f + o, 4.2) * .95; p += .25 * vec3(pn(p + 13.5), pn(p + 27.1), pn(p + 5.7)); return fbm(p, 8, .52); }
    void main(){ vec3 n = normalize(d); float up = n.z;
      vec3 c = up < .16 ? mix(vec3(.56,.74,.93), vec3(.20,.44,.85), clamp(up / .16, 0., 1.)) : mix(vec3(.20,.44,.85), vec3(.045,.17,.56), clamp((up - .16) / .44, 0., 1.));
      float c0 = cloud(n, vec2(0.)), c1 = cloud(n, vec2(.16, -.22));
      float cover = smoothstep(.50, .60, c0) * smoothstep(.015, .09, up);
      c = mix(c, mix(vec3(.62,.70,.84), vec3(1.55,1.50,1.42), smoothstep(-.07, .08, c0 - c1)), cover);
      ${ground ? 'c = mix(c, vec3(.17,.20,.09), smoothstep(.02, -.06, up));' : ''}
      gl_FragColor = vec4(c * .95, 1.); }` });
  const shoot = (ground, size) => {
    const s = new THREE.Scene(), rt = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
    s.add(new THREE.Mesh(geo, mk(ground)));
    const tm = renderer.toneMapping;
    renderer.toneMapping = THREE.NoToneMapping;
    new THREE.CubeCamera(.1, 100, rt).update(renderer, s);
    renderer.toneMapping = tm;
    return rt.texture;
  };
  const pm = new THREE.PMREMGenerator(renderer);
  return { background: shoot(false, 1024), environment: pm.fromCubemap(shoot(true, 256)).texture };
}

function noiseTile() {                           // 16 noise cells, repeats seamlessly. R height, GB slope, A second noise
  const S = 1024, CELLS = 16, perm = new Uint8Array(512);
  let seed = 7; const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const base = [...Array(256).keys()];
  for (let i = 255; i > 0; i--) { const j = Math.floor(rand() * (i + 1)); [base[i], base[j]] = [base[j], base[i]]; }
  for (let i = 0; i < 512; i++) perm[i] = base[i & 255];
  const G = Array.from({ length: 16 }, (_, i) => [Math.cos(i * Math.PI / 8) * 1.25, Math.sin(i * Math.PI / 8) * 1.25]);
  const layer = off => {
    const out = new Float32Array(S * S);
    let amp = 1, tot = 0;
    for (let o = 0, per = CELLS; o < 5; o++, per *= 2, amp *= .5) {
      tot += amp;
      const fade = new Float32Array(S), cell = new Int32Array(S), frac = new Float32Array(S);
      for (let i = 0; i < S; i++) { const t = i / S * per; cell[i] = Math.floor(t); const f = frac[i] = t - cell[i]; fade[i] = f * f * f * (f * (f * 6 - 15) + 10); }
      for (let y = 0; y < S; y++) {
        const cy = cell[y], fy = frac[y], uy = fade[y], r0 = perm[(cy + off + o * 37) & 255], r1 = perm[((cy + 1) % per + off + o * 37) & 255];
        for (let x = 0; x < S; x++) {
          const cx = cell[x], fx = frac[x], ux = fade[x], c1 = (cx + 1) % per;
          const a = G[perm[(r0 + cx) & 255] & 15], b = G[perm[(r0 + c1) & 255] & 15], c = G[perm[(r1 + cx) & 255] & 15], d = G[perm[(r1 + c1) & 255] & 15];
          const p = a[0] * fx + a[1] * fy, q = b[0] * (fx - 1) + b[1] * fy, r = c[0] * fx + c[1] * (fy - 1), s = d[0] * (fx - 1) + d[1] * (fy - 1);
          const t = p + (q - p) * ux, v = r + (s - r) * ux;
          out[y * S + x] += amp * (t + (v - t) * uy);
        }
      }
    }
    for (let i = 0; i < out.length; i++) out[i] = .5 + .5 * out[i] / tot;
    return out;
  };
  const h = layer(0), h2 = layer(101), px = new Uint8Array(S * S * 4), k = S / CELLS / 2;
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const i = y * S + x, dx = (h[y * S + (x + 1) % S] - h[y * S + (x + S - 1) % S]) * k, dy = (h[((y + 1) % S) * S + x] - h[((y + S - 1) % S) * S + x]) * k;
    px[i * 4] = h[i] * 255; px[i * 4 + 1] = Math.max(0, Math.min(255, 128 + dx * 40)); px[i * 4 + 2] = Math.max(0, Math.min(255, 128 + dy * 40)); px[i * 4 + 3] = h2[i] * 255;
  }
  const t = new THREE.DataTexture(px, S, S, THREE.RGBAFormat);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 4; t.needsUpdate = true;
  return t;
}

const patch = (m, key, fn) => { m.onBeforeCompile = fn; m.customProgramCacheKey = () => key; return m; };

function groundMaterial(tile) {
  return patch(new THREE.MeshStandardMaterial({ roughness: .95, metalness: 0, envMapIntensity: 1 }), 'ground', s => {
    s.uniforms.tile = { value: tile };
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 mask; varying vec4 vMask; varying vec3 vW;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvMask = mask; vW = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform sampler2D tile; varying vec4 vMask; varying vec3 vW;\n#define RP(a,b,x) clamp(((x)-(a))/((b)-(a)),0.,1.)')
      .replace('#include <color_fragment>', `
        vec4 t1 = texture2D(tile, vW.xy * .12 / 16.), t2 = texture2D(tile, (vW.xy + vW.z * .6) * 1.1 / 16.), t3 = texture2D(tile, (vW.yx + vW.z * .6) * 7. / 16.);
        float n1 = t1.r, n2 = mix(t2.r, texture2D(tile, vW.yx * .37 / 16.).a, .3), n3 = t3.r, e = (n2 - .5) * .9;
        n2 = .5 + (n2 - .5) * 1.25;
        vec3 grass = mix(vec3(.045,.085,.018), vec3(.13,.13,.035), RP(.35,.65,n1)); grass = mix(grass, vec3(.075,.10,.03), RP(.3,.75,n3));
        vec3 rk = mix(vec3(.11,.10,.09), vec3(.21,.195,.175), RP(.3,.7,n2));
        vec3 dirt = mix(vec3(.17,.088,.042), vec3(.33,.19,.10), RP(.3,.7,n2)); dirt = mix(dirt, vec3(.36,.25,.16), RP(.55,.8,n3));
        vec3 mudc = mix(vec3(.030,.016,.008), vec3(.085,.045,.022), RP(.35,.65,n2));
        vec3 gc = mix(grass, rk, RP(.35,.65,vMask.b + e)); gc = mix(gc, vec3(.82,.87,.95), RP(.4,.6,vMask.a + e)); gc = mix(gc, dirt, RP(.35,.65,vMask.r + e));
        float mk = RP(.3,.55,vMask.g + e); gc = mix(gc, mudc, mk);
        diffuseColor.rgb = gc;`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = .95 - .22 * mk;')
      .replace('#include <normal_fragment_maps>', `
        { vec2 g = (t2.gb - .502) * 255. / 40. * 1.1 + (t3.bg - .502) * 255. / 40. * 7. * .4 * smoothstep(60., 5., length(vViewPosition));
          vec3 wn = normalize(inverseTransformDirection(normal, viewMatrix) - vec3(g, 0.) * .25 * .55 * smoothstep(400., 60., length(vViewPosition))); normal = normalize((viewMatrix * vec4(wn, 0.)).xyz); }`)
      .replace('#include <lights_physical_fragment>', '#include <lights_physical_fragment>\nmaterial.specularColor *= .15; material.specularColorBlended *= .15; material.specularF90 *= .15;')
      .replace('#include <opaque_fragment>', '#include <opaque_fragment>\ngl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(.50,.64,.82) * .85, RP(90., 1300., length(vViewPosition)) * .72);');
  });
}

// one material for everything whose colours are stored per vertex; "spots" adds noise patches between two colours
function paintedMaterial(spots) {
  return patch(new THREE.MeshStandardMaterial({ roughness: 1, metalness: 0 }), 'painted' + spots, s => {
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nattribute vec4 c1; varying vec4 vC1; varying vec3 vO; ${spots ? 'attribute vec4 c2; varying vec4 vC2; attribute vec3 sc; varying vec3 vS;' : ''}`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>\nvC1 = c1; vO = position; ${spots ? 'vC2 = c2; vS = sc;' : ''}`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\n${spots ? NOISE + 'varying vec4 vC2; varying vec3 vS;' : ''} varying vec4 vC1; varying vec3 vO;`)
      .replace('#include <color_fragment>', `diffuseColor.rgb = vC1.rgb * vC1.rgb; ${spots ? 'if (vS.x > 0.) diffuseColor.rgb = mix(diffuseColor.rgb, vC2.rgb * vC2.rgb, lin(.5 - vC2.a, .5 + vC2.a, fbm(vO * vS, 3, .5)));' : ''}`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = vC1.a;')
      .replace('#include <lights_physical_fragment>', '#include <lights_physical_fragment>\nmaterial.specularF90 *= .3;');
  });
}

// truck paint, with a mud layer that builds up; mud = {amount, lift} shared by all parts of one group
function truckMaterial(name, d, mud) {
  const flame = name === 'Bull Paint' ? 1 : name === 'Horn Paint' ? 2 : 0;
  const m = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(...d.color), roughness: d.rough, metalness: d.metal, clearcoat: d.coat, clearcoatRoughness: .03,
    emissive: new THREE.Color(...d.color), emissiveIntensity: d.emit });
  return patch(m, 'truck' + flame + (d.coat > 0), s => {
    s.uniforms.mud = mud;
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vO;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvO = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\n' + NOISE + `uniform vec2 mud; varying vec3 vO;
      vec3 flames(float f){ vec3 a = vec3(.72,.022,.010), b = vec3(.95,.17,.008), c = vec3(1.,.34,.012), d = vec3(1.,.60,.03); return f < .07 ? mix(a, b, clamp(f / .07, 0., 1.)) : f < .38 ? mix(b, c, (f - .07) / .31) : mix(c, d, clamp((f - .38) / .37, 0., 1.)); }`)
      .replace('#include <color_fragment>', `
        ${flame ? `float fn = fbm(vec3(0., vO.y * 1.1, (vO.z + vO.y * .55) * 5.) * 1.7, 4, .5) - .5; diffuseColor.rgb = flames(${flame === 1 ? '.92 - vO.z + fn * 2.3' : '1.25 - vO.y + fn * .9'});` : ''}
        float mm = 0.;
        if (mud.x > .02) { float mf = fbm(vO * 13., 3, .5), mb = fbm(vO * 2.6, 5, .68);
          float need = lin(.36,.66,mb) * .72 + lin(.30,.70,mf) * .28 + lin(.15,1.9,vO.z) * mud.y * .62 + .03;
          mm = lin(0., .045, mud.x * 1.12 - need);
          diffuseColor.rgb = mix(diffuseColor.rgb, mix(vec3(.050,.026,.012), vec3(.135,.075,.036), lin(.3,.7,mf)), mm); }`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mix(roughness, .68, mm);')
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = metalness * (1. - mm);')
      .replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance *= 1. - mm;')
      .replace('#include <lights_physical_fragment>', '#include <lights_physical_fragment>\n#ifdef USE_CLEARCOAT\nmaterial.clearcoat *= 1. - mm;\n#endif');
  });
}

export function buildWorld(renderer, G, buf) {
  const u16 = ([a, n]) => new Uint16Array(buf, a, n), i16 = ([a, n]) => new Int16Array(buf, a, n), u8 = ([a, n]) => new Uint8Array(buf, a, n), i8 = ([a, n]) => new Int8Array(buf, a, n), u32 = ([a, n]) => new Uint32Array(buf, a, n);
  const scene = new THREE.Scene(), W = { scene, nodes: {}, critters: [], mud: {} };
  Object.assign(scene, sky(renderer));
  const sun = W.sun = new THREE.DirectionalLight(new THREE.Color(1, .90, .76), 5.5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -46, right: 46, top: 46, bottom: -46, near: 1, far: 260 });
  sun.shadow.bias = -.0004; sun.shadow.normalBias = .05; sun.shadow.radius = 2;
  sun.shadow.camera.up.set(0, 0, 1);
  scene.add(sun, sun.target);
  W.followSun = p => {                           // keep the shadow area round the truck, moving in whole steps so edges do not crawl
    const s = 92 / 2048 * 16, x = Math.round(p[0] / s) * s, y = Math.round(p[1] / s) * s, z = Math.round(p[2] / s) * s;
    sun.target.position.set(x, y, z);
    sun.position.set(x, y, z).addScaledVector(SUN, -130);
  };

  // ---- land ----
  const T = unpackTerrain(G.terrain, u16, u8), N = G.terrain.n, size = G.terrain.size, step = size / (N - 1), CH = 64;
  W.ground = T.ground;
  const gm = groundMaterial(noiseTile()), index = new Uint16Array(CH * CH * 6);
  for (let j = 0, k = 0; j < CH; j++) for (let i = 0; i < CH; i++) { const a = j * (CH + 1) + i, b = a + CH + 1; index.set([a, a + 1, b + 1, a, b + 1, b], k); k += 6; }
  const land = new THREE.BufferAttribute(index, 1);
  for (let cj = 0; cj < N - 1; cj += CH) for (let ci = 0; ci < N - 1; ci += CH) {
    const M = (CH + 1) ** 2, pos = new Float32Array(M * 3), nor = new Float32Array(M * 3), mask = new Uint8Array(M * 4);
    for (let j = 0, v = 0; j <= CH; j++) for (let i = 0; i <= CH; i++, v++) {
      const x = ci + i, y = cj + j, a = y * N + x, xl = Math.max(x - 1, 0), xr = Math.min(x + 1, N - 1), yl = Math.max(y - 1, 0), yr = Math.min(y + 1, N - 1);
      pos.set([x * step - size / 2, y * step - size / 2, T.z[a]], v * 3);
      const dx = (T.z[y * N + xr] - T.z[y * N + xl]) / ((xr - xl) * step), dy = (T.z[yr * N + x] - T.z[yl * N + x]) / ((yr - yl) * step), l = Math.hypot(dx, dy, 1);
      nor.set([-dx / l, -dy / l, 1 / l], v * 3);
      for (let k = 0; k < 4; k++) mask[v * 4 + k] = T.mask[N * N * k + a];
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); g.setAttribute('mask', new THREE.BufferAttribute(mask, 4, true));
    g.setIndex(land);
    const m = new THREE.Mesh(g, gm);
    m.receiveShadow = true;
    scene.add(m);
  }

  // ---- meshes ----
  const root = Math.sqrt, isPainted = {}, geos = {};
  const rockSpec = { color: [.09, .082, .075], spots: [.27, .25, .225], scale: [1.6, 1.6, 1.6], soft: .22, rough: .92 };
  const spec = n => n === 'Boulder' ? rockSpec : G.materials[n];
  function raw(d) { return { pos: i16(d.pos), nor: i8(d.nor), idx: d.wide ? u32(d.idx) : u16(d.idx) }; }
  function painted(key) {                        // bake all of a mesh's materials into its vertices, so it draws in one go
    if (geos[key]) return geos[key];
    const d = G.meshes[key], { pos, nor, idx } = raw(d), fur = d.fur && u8(d.fur), k = d.scale / 32767;
    const spotty = d.groups.some(g => spec(g[2]).spots), P = [], Q = [], A = [], B = [], S = [], I = [];
    for (const [at, n, name] of d.groups) {
      const map = new Map(), m = spec(name), furry = fur && name === 'Husky Fur';
      for (let i = at; i < at + n; i++) {
        const v = idx[i];
        if (!map.has(v)) {
          map.set(v, P.length / 3);
          P.push(pos[v * 3] * k, pos[v * 3 + 1] * k, pos[v * 3 + 2] * k); Q.push(nor[v * 3], nor[v * 3 + 1], nor[v * 3 + 2]);
          const c = furry ? [0, 1, 2].map(j => Math.pow(fur[v * 4 + j] / 255, 1.1)) : m.color.map(root);
          A.push(...c.map(x => x * 255), m.rough * 255);
          if (spotty) { B.push(...(m.spots || m.color).map(x => root(x) * 255), (m.soft || .03) * 255); S.push(...(m.scale || [0, 0, 0])); }
        }
        I.push(map.get(v));
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(Q), 3, true));
    g.setAttribute('c1', new THREE.BufferAttribute(new Uint8Array(A), 4, true));
    if (spotty) { g.setAttribute('c2', new THREE.BufferAttribute(new Uint8Array(B), 4, true)); g.setAttribute('sc', new THREE.Float32BufferAttribute(S, 3)); }
    g.setIndex(I);
    isPainted[key] = spotty;
    return geos[key] = g;
  }
  function grouped(key) {                        // truck parts keep separate materials
    if (geos[key]) return geos[key];
    const d = G.meshes[key], { pos, nor, idx } = raw(d), g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(Float32Array.from(pos, v => v * d.scale / 32767), 3)); g.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(nor), 3, true));
    g.setIndex(new THREE.BufferAttribute(idx.slice(), 1));
    d.groups.forEach(([a, n], i) => g.addGroup(a, n, i));
    return geos[key] = g;
  }
  const PM = [paintedMaterial(false), paintedMaterial(true)], pmat = key => PM[isPainted[key] ? 1 : 0];
  const water = new THREE.MeshStandardMaterial({ color: new THREE.Color(...G.materials['Muddy Water'].color), roughness: .16, envMapIntensity: .55 });
  const place = (n, o) => { n.position.set(...o.loc); n.quaternion.set(o.quat[1], o.quat[2], o.quat[3], o.quat[0]); n.scale.set(...o.scale); return n; };

  const crowds = {};
  for (const o of G.objects) {
    if (['Trees', 'Rocks', 'Jump Flags'].includes(o.coll)) { (crowds[o.mesh] ||= []).push(o); continue; }
    if (o.coll === 'Mud Spray') { W.clodMesh = o.mesh; continue; }
    if (o.name === 'Far Mountains') {
      const d = G.meshes[o.mesh], { pos, nor, idx } = raw(d), g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(Float32Array.from(pos, v => v * d.scale / 32767), 3)); g.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(nor), 3, true));
      g.setAttribute('mask', new THREE.BufferAttribute(u8(d.mask).slice(), 4, true)); g.setIndex(new THREE.BufferAttribute(idx.slice(), 1));
      scene.add(new THREE.Mesh(g, gm));
      continue;
    }
    let n;
    if (!o.mesh) n = new THREE.Object3D();
    else if (o.name.startsWith('Mud Puddle')) { n = new THREE.Mesh(grouped(o.mesh), [water]); n.receiveShadow = true; }
    else if (o.coll === 'Monster Truck') {
      const tag = o.name.startsWith('Wheel ') ? o.name.slice(6) : /^(Shock|Spring|Front Axle|Rear Axle)/.test(o.name) ? 'axles' : 'body';
      const mud = W.mud[tag] ||= { u: { value: new THREE.Vector2(0, tag === 'body' ? 1 : 0) }, mats: {} };
      n = new THREE.Mesh(grouped(o.mesh), G.meshes[o.mesh].groups.map(([, , name]) => mud.mats[name] ||= truckMaterial(name, G.materials[name], mud.u)));
      n.castShadow = n.receiveShadow = true;
    } else {
      n = new THREE.Mesh(painted(o.mesh), null);
      n.material = pmat(o.mesh);
      n.castShadow = n.receiveShadow = true;
    }
    place(n, o);
    n.rotation.order = 'ZYX';                    // Blender's XYZ
    n.name = o.name;
    W.nodes[o.name] = n;
    if (o.critter) W.critters.push({ ...o, node: n, legs: [] });
  }
  for (const o of G.objects) {
    const n = W.nodes[o.name];
    if (!n) continue;
    (o.parent ? W.nodes[o.parent] : scene).add(n);
    if (o.leg !== undefined) W.critters.find(c => c.name === o.parent).legs.push([o.leg, n]);
  }
  for (const c of W.critters) c.legs = c.legs.sort((a, b) => a[0] - b[0]).map(l => l[1]);
  W.critters.sort((a, b) => a.name < b.name ? -1 : 1);

  const mt = new THREE.Matrix4(), tmp = new THREE.Object3D();
  for (const [key, list] of Object.entries(crowds)) {
    const im = new THREE.InstancedMesh(painted(key), null, list.length);
    im.material = pmat(key);
    list.forEach((o, i) => { place(tmp, o); tmp.updateMatrix(); im.setMatrixAt(i, tmp.matrix); });
    im.castShadow = im.receiveShadow = true;
    im.frustumCulled = false;
    scene.add(im);
  }
  W.clods = new THREE.InstancedMesh(painted(W.clodMesh), null, 60);
  W.clods.material = pmat(W.clodMesh);
  W.clods.frustumCulled = false;
  mt.makeTranslation(0, 0, -500);
  for (let i = 0; i < 60; i++) W.clods.setMatrixAt(i, mt);
  scene.add(W.clods);
  W.trail = [];
  for (let i = 0; i < G.trail.length; i += 2) W.trail.push([G.trail[i], G.trail[i + 1]]);
  W.sounds = Object.fromEntries(Object.entries(G.sounds).map(([k, r]) => [k, i16(r)]));
  return W;
}

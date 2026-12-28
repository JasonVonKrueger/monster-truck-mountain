"""Builds the 'Monster Truck Mountain' scene: terrain, trails, mud, trees, rocks, light."""
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector, Matrix

SCENE = "Monster Truck Mountain"
SIZE = 340.0      # drivable square, metres
N = 513           # terrain vertices per side
rng = np.random.default_rng(7)
random.seed(7)

# ---------- scene (only ever replaces our own scene) ----------
old = bpy.data.scenes.get(SCENE)
if old:
    if len(bpy.data.scenes) == 1:
        bpy.data.scenes.new("Scene")
    for o in list(old.collection.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.collection.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.scenes.remove(old)
sc = bpy.data.scenes.new(SCENE)
for w in bpy.context.window_manager.windows:
    w.scene = sc
sc.unit_settings.system = 'METRIC'


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_TER, C_VEG, C_ROCK, C_LIGHT = coll("Terrain"), coll("Trees"), coll("Rocks"), coll("Lighting")

# ---------- noise ----------
P = rng.permutation(256)
P = np.concatenate([P, P, P])
ANG = rng.random(256) * 2 * np.pi
GX, GY = np.cos(ANG), np.sin(ANG)


def perlin(x, y):
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    xf, yf = x - xi, y - yi
    xi &= 255
    yi &= 255
    u = xf**3 * (xf * (xf * 6 - 15) + 10)
    v = yf**3 * (yf * (yf * 6 - 15) + 10)

    def g(ix, iy, dx, dy):
        h = P[P[ix] + iy]
        return GX[h] * dx + GY[h] * dy
    a = g(xi, yi, xf, yf)
    b = g(xi + 1, yi, xf - 1, yf)
    c = g(xi, yi + 1, xf, yf - 1)
    d = g(xi + 1, yi + 1, xf - 1, yf - 1)
    return ((a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v) * 1.5


def fbm(x, y, s, octv=5):
    t, a, f = 0, 1.0, 1.0 / s
    for i in range(octv):
        t = t + a * perlin(x * f + 17.3 * i, y * f - 9.1 * i)
        a *= .5
        f *= 2.03
    return t


def ridged(x, y, s, octv=6):
    t, a, f, tot = 0, 1.0, 1.0 / s, 0
    for i in range(octv):
        t = t + a * (1 - np.abs(perlin(x * f + 31.7 * i, y * f + 5.3 * i)))**2
        tot += a
        a *= .5
        f *= 2.07
    return t / tot


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def base_height(x, y):
    r = np.hypot(x, y)
    h = 7 * fbm(x, y, 70) + 2
    h = h + 26 * np.exp(-((x + 50)**2 + (y - 45)**2) / (2 * 30**2))
    h = h + 15 * np.exp(-((x - 62)**2 + (y + 48)**2) / (2 * 24**2))
    # low rolling country with a few separate peaks, so most of the view is sky
    a = np.arctan2(y, x)
    peaks = sstep(.05, .55, perlin(np.cos(a) * 1.9 + 7.3, np.sin(a) * 1.9 + 3.1) + .15)
    h = h + sstep(165, 640, r) * (9 + (16 + 135 * peaks) * ridged(x, y, 230)**1.8) * (1 - .6 * sstep(720, 1100, r))
    return h


# ---------- trails ----------
def spline(pts, closed):
    pts = np.array(pts, float)
    n = len(pts)
    out = []
    for i in range(n if closed else n - 1):
        if closed:
            p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        else:
            p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n - 1)]
        for t in np.linspace(0, 1, 60, endpoint=False):
            out.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                             + (3 * p1 - p0 - 3 * p2 + p3) * t**3))
    if not closed:
        out.append(pts[-1])
    out = np.array(out)
    ref = np.vstack([out, out[:1]]) if closed else out
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(ref, axis=0).T))])
    m = int(s[-1])
    q = np.linspace(0, s[-1], m, endpoint=not closed)
    return np.stack([np.interp(q, s, ref[:, 0]), np.interp(q, s, ref[:, 1])], 1)


def smooth(h, sig, closed):
    k = np.arange(-int(3 * sig), int(3 * sig) + 1)
    w = np.exp(-k**2 / (2 * sig**2))
    w /= w.sum()
    return np.convolve(np.pad(h, len(k) // 2, mode='wrap' if closed else 'edge'), w, 'valid')


loop = spline([(0, -112), (48, -104), (98, -78), (112, -28), (84, 6), (108, 52), (80, 102), (28, 92),
               (-4, 112), (-52, 104), (-70, 66), (-108, 48), (-112, -8), (-76, -34), (-96, -80), (-48, -100)], True)
cut = spline([(0, -112), (6, -76), (-22, -46), (4, -14), (34, 14), (18, 50), (28, 92)], False)
hl = smooth(base_height(*loop.T), 9, True)
hc = smooth(base_height(*cut.T), 8, False)
e = np.minimum(np.arange(len(hc)), np.arange(len(hc))[::-1])     # meet the loop at both ends
near0 = hl[np.argmin(np.hypot(*(loop - cut[0]).T))]
near1 = hl[np.argmin(np.hypot(*(loop - cut[-1]).T))]
ends = np.where(np.arange(len(hc)) < len(hc) / 2, near0, near1)
hc = hc + (ends - hc) * (1 - sstep(0, 28, e))

nl = len(loop)
# dirt jumps: (place along the trail, height). A ramp that keeps steepening, then a short back side
LOOP_JUMPS = ((.130, 2.0), (.300, 2.4), (.375, 2.1), (.420, 2.6), (.620, 2.5), (.662, 2.2), (.800, 2.4), (.860, 2.9))
CUT_JUMPS = ((.40, 2.0), (.68, 2.2))


def add_jumps(hh, places, closed):
    m = len(hh)
    for frac, top in places:
        i0 = int(frac * m)
        for k in range(-12, 5):
            j = (i0 + k) % m if closed else i0 + k
            hh[j] += top * (((k + 12) / 12)**1.5 if k <= 0 else (1 - k / 5)**1.2)


add_jumps(hl, LOOP_JUMPS, True)
add_jumps(hc, CUT_JUMPS, False)
path = np.vstack([loop, cut])
ph = np.concatenate([hl, hc])

mud_pits = [(loop[int(f * nl)], r) for f, r in ((.055, 8), (.22, 10), (.47, 9), (.55, 7), (.73, 11), (.93, 8))]
mud_pits += [(cut[int(f * len(cut))], r) for f, r in ((.24, 9), (.55, 11), (.8, 8))]


def trail_field(x, y):
    """distance to nearest trail and blended trail height"""
    dist, hh = np.empty(len(x)), np.empty(len(x))
    for a in range(0, len(x), 8000):
        d2 = (x[a:a + 8000, None] - path[None, :, 0])**2 + (y[a:a + 8000, None] - path[None, :, 1])**2
        m = d2.min(1)
        w = np.exp(-(d2 - m[:, None]) / 14)
        dist[a:a + 8000] = np.sqrt(m)
        hh[a:a + 8000] = (w * ph).sum(1) / w.sum(1)
    return dist, hh


def full_height(x, y):
    d, th = trail_field(x, y)
    wob = d + 1.2 * fbm(x, y, 9, 2)
    k = 1 - sstep(3.8, 14, d)
    h = base_height(x, y) + .5 * fbm(x, y, 7, 3) * (1 - k)
    h = h * (1 - k) + th * k + k * .10 * fbm(x, y, 3.2, 2)
    trail = 1 - sstep(3.2, 5.2, wob)
    rut = np.exp(-((d - 1.35) / .5)**2)
    h = h - .13 * rut * trail
    berm = np.exp(-((d - 5.2) / 1.0)**2)
    h = h + .35 * berm
    mud = np.zeros_like(h)
    for (c, r) in mud_pits:
        q = np.hypot(x - c[0], y - c[1]) + 1.8 * fbm(x, y, 6, 2)
        m = 1 - sstep(r * .55, r, q)
        mud = np.maximum(mud, m)
    h = h - mud * (.75 + .22 * fbm(x, y, 2.4, 2))
    return h, d, trail, mud


def grid_mesh(name, xs, ys, z, keep=None):
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    co = np.stack([X.ravel(), Y.ravel(), z], 1).astype(np.float32)
    i = (np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None]).ravel()
    if keep is not None:
        i = i[keep(co[i])]
    f = np.stack([i, i + 1, i + nx + 1, i + nx], 1).astype(np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(0, f.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    return me


def set_mask(me, r, g, b, a):
    at = me.attributes.new("mask", 'FLOAT_COLOR', 'POINT')
    at.data.foreach_set("color", np.stack([r, g, b, a], 1).astype(np.float32).ravel())


# ---------- materials ----------
class NT:
    def __init__(self, name):
        self.m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.t = self.m.node_tree
        self.t.nodes.clear()
        self.out = self.n('ShaderNodeOutputMaterial')

    def n(self, kind, props=None, **inputs):
        nd = self.t.nodes.new(kind)
        for k, v in (props or {}).items():
            setattr(nd, k, v)
        for k, v in inputs.items():
            self.set(nd.inputs[k.replace('_', ' ')], v)
        return nd

    def set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        else:
            sock.default_value = v

    def mix(self, f, a, b):
        nd = self.t.nodes.new('ShaderNodeMix')
        nd.data_type = 'RGBA'
        self.set(nd.inputs[0], f)
        self.set(nd.inputs[6], a)
        self.set(nd.inputs[7], b)
        return nd.outputs[2]

    def math(self, op, a, b=0.0, clamp=False):
        nd = self.t.nodes.new('ShaderNodeMath')
        nd.operation = op
        nd.use_clamp = clamp
        self.set(nd.inputs[0], a)
        self.set(nd.inputs[1], b)
        return nd.outputs[0]

    def noise(self, vec, scale, detail=4):
        nd = self.n('ShaderNodeTexNoise', Vector=vec, Scale=scale, Detail=float(detail))
        return nd.outputs[0]

    def ramp(self, v, lo, hi):
        nd = self.t.nodes.new('ShaderNodeMapRange')
        self.set(nd.inputs[0], v)
        nd.inputs[1].default_value = lo
        nd.inputs[2].default_value = hi
        return nd.outputs[0]


def simple(name, col, rough=.6, metal=0.0, emit=0.0, **kw):
    t = NT(name)
    p = t.n('ShaderNodeBsdfPrincipled', Roughness=rough, Metallic=metal)
    p.inputs['Base Color'].default_value = (*col, 1)
    if emit:
        p.inputs['Emission Color'].default_value = (*col, 1)
        p.inputs['Emission Strength'].default_value = emit
    for k, v in kw.items():
        p.inputs[k.replace('_', ' ')].default_value = v
    t.set(t.out.inputs[0], p.outputs[0])
    t.m.diffuse_color = (*col, 1)
    return t.m


def terrain_material():
    t = NT("Mountain Ground")
    pos = t.n('ShaderNodeNewGeometry').outputs['Position']
    at = t.n('ShaderNodeAttribute', {'attribute_name': 'mask'})
    sep = t.n('ShaderNodeSeparateColor', Color=at.outputs['Color'])
    trail, mud, rock = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    snow = at.outputs['Alpha']
    n1, n2, n3 = t.noise(pos, .12), t.noise(pos, 1.1, 5), t.noise(pos, 7.0, 4)
    edge = t.math('MULTIPLY', t.math('SUBTRACT', n2, .5), .9)

    def crisp(m, lo=.35, hi=.65):
        return t.ramp(t.math('ADD', m, edge), lo, hi)
    grass = t.mix(t.ramp(n1, .35, .65), (.045, .085, .018, 1), (.13, .13, .035, 1))
    grass = t.mix(t.ramp(n3, .3, .75), grass, (.075, .10, .03, 1))
    rockc = t.mix(t.ramp(n2, .3, .7), (.11, .10, .09, 1), (.21, .195, .175, 1))
    dirt = t.mix(t.ramp(n2, .3, .7), (.17, .088, .042, 1), (.33, .19, .10, 1))
    dirt = t.mix(t.ramp(n3, .55, .8), dirt, (.36, .25, .16, 1))
    mudc = t.mix(t.ramp(n2, .35, .65), (.030, .016, .008, 1), (.085, .045, .022, 1))
    c = t.mix(crisp(rock), grass, rockc)
    c = t.mix(crisp(snow, .4, .6), c, (.82, .87, .95, 1))
    c = t.mix(crisp(trail), c, dirt)
    mk = crisp(mud, .3, .55)
    c = t.mix(mk, c, mudc)
    # aerial haze with distance
    far = t.n('ShaderNodeCameraData').outputs['View Distance']
    haze = t.math('MULTIPLY', t.ramp(far, 90, 1300), .72)
    bump = t.n('ShaderNodeBump', Strength=.55, Distance=.25,
               Height=t.math('ADD', n2, t.math('MULTIPLY', n3, .4)))
    rough = t.math('SUBTRACT', .95, t.math('MULTIPLY', mk, .22))
    p = t.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=rough, Specular_IOR_Level=.10, Normal=bump.outputs[0])
    em = t.n('ShaderNodeEmission', Color=(.50, .64, .82, 1), Strength=.85)
    mx = t.n('ShaderNodeMixShader')
    t.set(mx.inputs[0], haze)
    t.set(mx.inputs[1], p.outputs[0])
    t.set(mx.inputs[2], em.outputs[0])
    t.set(t.out.inputs[0], mx.outputs[0])
    return t.m


M_GROUND = terrain_material()

# ---------- terrain ----------
xs = np.linspace(-SIZE / 2, SIZE / 2, N)
X, Y = (a.ravel() for a in np.meshgrid(xs, xs))
Z, D, TR, MUD = full_height(X, Y)


def slope_masks(z, nx, step, x, y):
    gy, gx = np.gradient(z.reshape(nx, nx), step)
    s = np.hypot(gx, gy).ravel()
    return s, sstep(.6, 1.05, s), sstep(62, 92, z + 14 * fbm(x, y, 60, 3)) * (1 - sstep(1.5, 2.6, s))


S, ROCKM, SNOW = slope_masks(Z, N, xs[1] - xs[0], X, Y)
me = grid_mesh("Terrain", xs, xs, Z)
set_mask(me, TR, MUD, ROCKM, SNOW)
me.materials.append(M_GROUND)
ter = bpy.data.objects.new("Terrain", me)
ter["grid_n"], ter["grid_size"] = N, SIZE
C_TER.objects.link(ter)

nb = 361
bx = np.linspace(-1100, 1100, nb)
BX, BY = (a.ravel() for a in np.meshgrid(bx, bx))
BZ = base_height(BX, BY)
_, br, bs = slope_masks(BZ, nb, bx[1] - bx[0], BX, BY)
inside = np.maximum(np.abs(BX), np.abs(BY))
BZ = BZ - 2.5 * (1 - sstep(166, 178, inside))
half = SIZE / 2 - 7
me = grid_mesh("Far Mountains", bx, bx, BZ,
               keep=lambda c: ~((np.abs(c[:, 0] + 3) < half - 3) & (np.abs(c[:, 1] + 3) < half - 3)))
set_mask(me, 0 * BX, 0 * BX, br, bs)
me.materials.append(M_GROUND)
C_TER.objects.link(bpy.data.objects.new("Far Mountains", me))


def zat(x, y):
    gx = min(max((x + SIZE / 2) / SIZE * (N - 1), 0), N - 1.001)
    gy = min(max((y + SIZE / 2) / SIZE * (N - 1), 0), N - 1.001)
    i, j = int(gx), int(gy)
    fx, fy = gx - i, gy - j
    q = Z.reshape(N, N)
    return ((q[j, i] * (1 - fx) + q[j, i + 1] * fx) * (1 - fy) + (q[j + 1, i] * (1 - fx) + q[j + 1, i + 1] * fx) * fy)


# a pair of flags at the lip of every jump
M_POLE = simple("Flag Pole", (.85, .85, .82), .4)
M_FLAG = [simple("Flag Orange", (1.0, .22, .01), .6), simple("Flag Yellow", (1.0, .68, .02), .6)]
C_FLAG = coll("Jump Flags")
for pts, places in ((loop, LOOP_JUMPS), (cut, CUT_JUMPS)):
    for q, (frac, top) in enumerate(places):
        i0 = int(frac * len(pts))
        a, b = pts[i0], pts[(i0 + 2) % len(pts)]
        f = (b - a) / np.hypot(*(b - a))
        for s in (-1, 1):
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=.05, radius2=.04, depth=3.6, matrix=Matrix.Translation((0, 0, 1.6)))
            n0 = len(bm.faces)
            rows = [[bm.verts.new((s * (.04 + 1.15 * u), .10 * math.sin(u * 7), 3.35 - .75 * v * (1 - u) - .375 * u)) for u in np.linspace(0, 1, 8)] for v in (0, 1)]
            for k in range(7):
                bm.faces.new((rows[0][k], rows[0][k + 1], rows[1][k + 1], rows[1][k]))
            bm.faces.ensure_lookup_table()
            for fc in bm.faces[n0:]:
                fc.material_index = 1
            me = bpy.data.meshes.new("Jump Flag")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(M_POLE)
            me.materials.append(M_FLAG[q % 2])
            o = bpy.data.objects.new("Jump Flag", me)
            x, y = a[0] + s * f[1] * 5.6, a[1] - s * f[0] * 5.6
            o.location = (x, y, zat(x, y))
            o.rotation_euler = (0, 0, math.atan2(-f[0], f[1]))
            C_FLAG.objects.link(o)

# muddy water lying in the pits
M_WATER = simple("Muddy Water", (.10, .056, .028), .16, Specular_IOR_Level=.22)
for k, (c, r) in enumerate(mud_pits):
    q = np.hypot(X - c[0], Y - c[1]) < r * .6
    lvl = float(np.percentile(Z[q], 38))
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=40, radius=r * .8)
    me = bpy.data.meshes.new(f"Mud Puddle {k + 1}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M_WATER)
    o = bpy.data.objects.new(me.name, me)
    o.location = (c[0], c[1], lvl)
    C_TER.objects.link(o)

# ---------- trees ----------
M_BARK = simple("Bark", (.075, .045, .028), .95)
M_PINE = [simple(f"Pine {i}", c, .9) for i, c in
          enumerate([(.018, .055, .020), (.028, .072, .022), (.040, .075, .028)])]


def pine(i):
    r = random.Random(i)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=7, radius1=.22, radius2=.05, depth=6.5,
                          matrix=Matrix.Translation((0, 0, 2.75)))
    for f in bm.faces:
        f.material_index = 0
    tiers = 6
    for k in range(tiers):
        u = k / (tiers - 1)
        rad, dep = 2.0 * (1 - u) + .45, 2.1 - .6 * u
        res = bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=rad, radius2=.03, depth=dep,
                                    matrix=Matrix.Translation((0, 0, 2.0 + u * 5.2))
                                    @ Matrix.Rotation(r.random() * 6, 4, 'Z'))
        for n, v in enumerate(res['verts']):
            for f in v.link_faces:
                f.material_index = 1
            if v.co.xy.length > .1:               # jagged, drooping branch tips
                s = r.uniform(.68, .82) if n % 2 else r.uniform(1.0, 1.18)
                v.co.x *= s
                v.co.y *= s
                v.co.z -= .28 * (s - .7)
    me = bpy.data.meshes.new(f"Pine {i}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M_BARK)
    me.materials.append(M_PINE[i % 3])
    return me


pines = [pine(i) for i in range(4)]
obst, placed = [], []
clump = fbm(X, Y, 45, 2)
cand = np.where((D > 8.5) & (S < .75) & (Z < 85) & (clump > -.18) & (np.maximum(abs(X), abs(Y)) < 164))[0]
for idx in rng.permutation(cand):
    x, y = X[idx], Y[idx]
    if any((x - a)**2 + (y - b)**2 < 10 for a, b in placed):
        continue
    placed.append((x, y))
    s = random.uniform(.7, 1.6)
    o = bpy.data.objects.new("Pine Tree", random.choice(pines))
    o.location = (x, y, Z[idx] - .25)
    o.scale = (s, s, s * random.uniform(.9, 1.2))
    o.rotation_euler = (random.uniform(-.04, .04), random.uniform(-.04, .04), random.random() * 6.28)
    C_VEG.objects.link(o)
    obst += [float(x), float(y), .28 * s]
    if len(placed) >= 150:
        break

# ---------- rocks ----------
t = NT("Boulder")
gp = t.n('ShaderNodeNewGeometry').outputs['Position']
rn = t.noise(gp, 1.6, 6)
pb = t.n('ShaderNodeBsdfPrincipled', Roughness=.92,
         Base_Color=t.mix(t.ramp(rn, .3, .7), (.09, .082, .075, 1), (.27, .25, .225, 1)),
         Normal=t.n('ShaderNodeBump', Strength=.6, Distance=.1, Height=rn).outputs[0])
t.set(t.out.inputs[0], pb.outputs[0])
M_ROCK = t.m
rocks = []
for i in range(5):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1)
    r = random.Random(50 + i)
    planes = [(Vector((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1))).normalized(), r.uniform(.55, .85)) for _ in range(12)]
    for v in bm.verts:
        for nrm, dd in planes:                    # chisel flat facets
            k = v.co.dot(nrm) - dd
            if k > 0:
                v.co -= nrm * k
    me = bpy.data.meshes.new(f"Rock {i}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M_ROCK)
    rocks.append(me)
cand = np.where((D > 5.8) & (np.maximum(abs(X), abs(Y)) < 164))[0]
for k, idx in enumerate(rng.permutation(cand)[:240]):
    big = k < 70 and D[idx] > 8.5
    s = random.uniform(.9, 2.4) if big else random.uniform(.12, .42)
    o = bpy.data.objects.new("Boulder" if big else "Stone", random.choice(rocks))
    o.location = (X[idx], Y[idx], Z[idx] + s * .15)
    o.scale = (s * random.uniform(.8, 1.3), s * random.uniform(.8, 1.3), s * random.uniform(.6, 1))
    o.rotation_euler = [random.random() * 6.28 for _ in range(3)]
    C_ROCK.objects.link(o)
    if big:
        obst += [float(X[idx]), float(Y[idx]), s * .75]

# data the driving script reads
sc["trail_xy"] = [float(v) for v in loop.ravel()]
sc["obstacles"] = obst

# ---------- light, sky, render settings ----------
ld = bpy.data.lights.new("Sun", 'SUN')
ld.energy, ld.angle, ld.color = 5.5, math.radians(.8), (1, .90, .76)
sun = bpy.data.objects.new("Sun", ld)
sun.rotation_euler = (math.radians(52), math.radians(8), math.radians(-38))
sun.location = (0, 0, 80)
C_LIGHT.objects.link(sun)

wd = bpy.data.worlds.get("Mountain Sky") or bpy.data.worlds.new("Mountain Sky")
wd.use_nodes = True
nt = wd.node_tree
nt.nodes.clear()
def wn(kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def wm(op, a, b=0.0, clamp=False):
    n = wn('ShaderNodeMath', operation=op, use_clamp=clamp)
    for s, v in zip(n.inputs, (a, b)):
        if isinstance(v, (int, float)):
            s.default_value = v
        else:
            nt.links.new(v, s)
    return n.outputs[0]


def wramp(v, lo, hi, smooth=True):
    n = wn('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP' if smooth else 'LINEAR')
    nt.links.new(v, n.inputs[0])
    n.inputs[1].default_value, n.inputs[2].default_value = lo, hi
    return n.outputs[0]


def wmix(f, a, b):
    n = wn('ShaderNodeMix', data_type='RGBA')
    for s, v in ((n.inputs[0], f), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, tuple):
            s.default_value = v
        else:
            nt.links.new(v, s)
    return n.outputs[2]


tc, sx = wn('ShaderNodeTexCoord'), wn('ShaderNodeSeparateXYZ')
nt.links.new(tc.outputs['Generated'], sx.inputs[0])
up = sx.outputs[2]
cr = wn('ShaderNodeValToRGB')
nt.links.new(up, cr.inputs[0])
el = cr.color_ramp.elements
el[0].position, el[0].color = 0.0, (.56, .74, .93, 1)
el[1].position, el[1].color = .60, (.045, .17, .56, 1)
q = el.new(.16)
q.color = (.20, .44, .85, 1)
# puffy clouds on a flat layer overhead, sampled twice so the side facing the sun is brighter
flat = wm('ADD', wm('MAXIMUM', up, 0.0), .16)


def cloud(dx, dy):
    cb = wn('ShaderNodeCombineXYZ')
    nt.links.new(wm('ADD', wm('DIVIDE', sx.outputs[0], flat), dx), cb.inputs[0])
    nt.links.new(wm('ADD', wm('DIVIDE', sx.outputs[1], flat), dy), cb.inputs[1])
    cb.inputs[2].default_value = 4.2
    n = wn('ShaderNodeTexNoise')
    nt.links.new(cb.outputs[0], n.inputs['Vector'])
    for k, v in (('Scale', .95), ('Detail', 7.0), ('Roughness', .52), ('Distortion', .25)):
        n.inputs[k].default_value = v
    return n.outputs[0]


c0, c1 = cloud(0, 0), cloud(.16, -.22)
cover = wm('MULTIPLY', wramp(c0, .50, .60), wramp(up, .015, .09))
light = wramp(wm('SUBTRACT', c0, c1), -.07, .08)
puff = wmix(light, (.62, .70, .84, 1), (1.55, 1.50, 1.42, 1))
bg, ow = wn('ShaderNodeBackground'), wn('ShaderNodeOutputWorld')
nt.links.new(wmix(cover, cr.outputs[0], puff), bg.inputs[0])
bg.inputs[1].default_value = .95
nt.links.new(bg.outputs[0], ow.inputs[0])
sc.world = wd

for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.view_settings.exposure = .45
try:
    sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
sc.eevee.taa_samples = 8
sc.eevee.taa_render_samples = 32
sc.render.resolution_x, sc.render.resolution_y = 1600, 900
cd = bpy.data.cameras.new("Chase Camera")
cd.lens, cd.clip_end = 26, 4000
cam = bpy.data.objects.new("Chase Camera", cd)
sc.collection.objects.link(cam)
sc.camera = cam
result_terrain = {"verts": len(Z), "loop_m": nl, "cut_m": len(cut), "zmin": float(Z.min()), "zmax": float(Z.max()),
                  "trees": len(placed), "max_trail_grade": float(np.abs(np.diff(hl)).max())}

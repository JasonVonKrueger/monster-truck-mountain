"""Builds the bull monster truck (replaces any earlier truck). Run after build_terrain.py.
Truck space: origin = centre of gravity, +Y forward, +X right, +Z up."""
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector, Matrix

sc = bpy.data.scenes["Monster Truck Mountain"]
NAME = "COOPER"
WX, WY, WR = 1.32, 1.85, .84                  # must match drive.py

old = bpy.data.collections.get("Monster Truck")
if old:
    for o in list(old.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(old)
C_TRK = bpy.data.collections.new("Monster Truck")
sc.collection.children.link(C_TRK)


# ---------- materials ----------
def simple(name, col, rough=.6, metal=0.0, emit=0.0, coat=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out, p = nt.nodes.new('ShaderNodeOutputMaterial'), nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(p.outputs[0], out.inputs[0])
    for k, v in (('Base Color', (*col, 1)), ('Roughness', rough), ('Metallic', metal), ('Coat Weight', coat)):
        p.inputs[k].default_value = v
    if emit:
        p.inputs['Emission Color'].default_value = (*col, 1)
        p.inputs['Emission Strength'].default_value = emit
    m.diffuse_color = (*col, 1)
    return m


def flames(name, horn=False):
    m = simple(name, (.72, .022, .010), .30, 0, 0, .8)
    nt = m.node_tree
    p = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')

    def math_(op, a, b):
        n = nt.nodes.new('ShaderNodeMath')
        n.operation = op
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)):
                s.default_value = v
            else:
                nt.links.new(v, s)
        return n.outputs[0]
    tc, sx = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Object'], sx.inputs[0])
    y, z = sx.outputs[1], sx.outputs[2]
    cb = nt.nodes.new('ShaderNodeCombineXYZ')     # tongues sweep up and back
    nt.links.new(math_('MULTIPLY', y, 1.1), cb.inputs[1])
    nt.links.new(math_('MULTIPLY', math_('ADD', z, math_('MULTIPLY', y, .55)), 5.0), cb.inputs[2])
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value, nz.inputs['Detail'].default_value = 1.7, 3.0
    nt.links.new(cb.outputs[0], nz.inputs['Vector'])
    if horn:
        f = math_('SUBTRACT', 1.25, y)
        f = math_('ADD', f, math_('MULTIPLY', math_('SUBTRACT', nz.outputs[0], .5), .9))
    else:
        f = math_('SUBTRACT', .92, z)
        f = math_('ADD', f, math_('MULTIPLY', math_('SUBTRACT', nz.outputs[0], .5), 2.3))
    cr = nt.nodes.new('ShaderNodeValToRGB')
    e = cr.color_ramp.elements
    e[0].position, e[0].color = .0, (.72, .022, .010, 1)
    e[1].position, e[1].color = .75, (1.0, .60, .03, 1)
    q = e.new(.07)
    q.color = (.95, .17, .008, 1)
    q = e.new(.38)
    q.color = (1.0, .34, .012, 1)
    nt.links.new(f, cr.inputs[0])
    nt.links.new(cr.outputs[0], p.inputs['Base Color'])
    return m


PAINT, HORN = flames("Bull Paint"), flames("Horn Paint", True)
RED = simple("Bull Red", (.72, .022, .010), .30, 0, 0, .8)
BLACK = simple("Black Frame", (.014, .014, .016), .42, .2)
CHROME = simple("Chrome", (.8, .8, .82), .14, 1.0)
GREY = simple("Hub Grey", (.42, .43, .45), .35, .8)
TIRE = simple("Tyre Rubber", (.022, .020, .019), .88)
TOOTH = simple("Tooth", (.88, .86, .78), .25, 0, .05, .5)
GUM = simple("Gum", (.045, .008, .008), .5)
WHITE = simple("White Lettering", (.92, .92, .90), .5, 0, .12)
YELLOW = simple("Yellow Lettering", (1.0, .62, .03), .4, 0, .22)
EYE = simple("Bull Eye", (1.0, .72, .05), .15, 0, 1.6)
GOLD = simple("Gold", (.95, .60, .13), .2, 1.0)
TAIL = simple("Tail Light", (.9, .015, .01), .3, 0, 2)
SUIT = simple("Driver Suit", (.03, .06, .30), .7)

root = bpy.data.objects.new("Truck", None)
root.empty_display_size = .5
root.rotation_mode = 'QUATERNION'
C_TRK.objects.link(root)


# ---------- helpers ----------
def add(name, bm, mats, parent=root, loc=(0, 0, 0), bevel=0.0, smooth=None):
    me = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    C_TRK.objects.link(o)
    o.parent, o.location = parent, loc
    if bevel:
        b = o.modifiers.new("Bevel", 'BEVEL')
        b.width, b.segments, b.limit_method, b.harden_normals = bevel, 3, 'ANGLE', True
        me.shade_smooth()
    if smooth:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth))
    return o


def box(bm, c, s, rot=None):
    m = Matrix.Translation(c) @ (rot if rot is not None else Matrix())
    bmesh.ops.create_cube(bm, size=1, matrix=m @ Matrix.Diagonal((*s, 1)))


def ball(bm, c, r, rot=None):
    m = Matrix.Translation(c) @ (rot if rot is not None else Matrix())
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1, matrix=m @ Matrix.Diagonal((*r, 1)))


def tube(bm, a, b, r, seg=12, r2=None):
    a, b = Vector(a), Vector(b)
    d = b - a
    m = Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=d.length, matrix=m)


def rings(bm, rs, close=True):
    vs = [[bm.verts.new(p) for p in r] for r in rs]
    n = len(rs[0])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    if close:
        bm.faces.new(vs[0][::-1])
        bm.faces.new(vs[-1])


def slab(bm, pts, x0, x1):
    a = [bm.verts.new((x0, y, z)) for y, z in pts]
    b = [bm.verts.new((x1, y, z)) for y, z in pts]
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((a[i], b[i], b[j], a[j]))


def arch_z(y, cy, r=1.0, cz=-.1):
    d = r * r - (y - cy)**2
    return cz + math.sqrt(d) if d > 0 else -9


def curve(y, keys):
    """smooth interpolation through (y, value) keys"""
    ks, vs = zip(*keys)
    i = max(0, min(len(ks) - 2, int(np.searchsorted(ks, y)) - 1))
    t = max(0, min(1, (y - ks[i]) / (ks[i + 1] - ks[i])))
    m = [(vs[min(k + 1, len(vs) - 1)] - vs[max(k - 1, 0)]) / (ks[min(k + 1, len(ks) - 1)] - ks[max(k - 1, 0)]) for k in (i, i + 1)]
    h = ks[i + 1] - ks[i]
    return ((2 * t**3 - 3 * t**2 + 1) * vs[i] + (t**3 - 2 * t**2 + t) * h * m[0]
            + (-2 * t**3 + 3 * t**2) * vs[i + 1] + (t**3 - t**2) * h * m[1])


# ---------- bull head: hood, fenders and snout in one lofted shell ----------
W = [(-.90, .97), (0, .97), (.9, 1.0), (1.9, 1.06), (2.6, 1.0), (3.0, .86), (3.25, .62), (3.38, .36)]
TOP = [(-.90, 1.30), (.6, 1.30), (1.2, 1.29), (1.9, 1.19), (2.5, 1.03), (2.95, .90), (3.2, .80), (3.38, .64)]
LOW = [(-.90, .32), (2.6, .32), (2.85, .33), (3.1, .36), (3.38, .50)]
EXP = [(-.90, 6), (.9, 5), (1.9, 3.6), (2.8, 2.9), (3.38, 2.3)]


def low(y):
    return max(curve(y, LOW), arch_z(y, WY))


def side_x(y, z):
    zb, zt, e = low(y), curve(y, TOP), curve(y, EXP)
    t = min(1, abs(z - (zb + zt) / 2) / ((zt - zb) / 2))
    return curve(y, W) * (1 - t**e)**(1 / e)


ys = sorted(set(np.round(np.concatenate([np.linspace(-.9, 3.38, 90), WY - .917 + np.array([-.01, .004, .015, .03]),
                                         WY + .917 + np.array([.01, -.004, -.015, -.03])]), 4)))
secs = []
for y in ys:
    w, zb, zt, e = curve(y, W), low(y), curve(y, TOP), curve(y, EXP)
    sec = []
    for k in range(44):
        a = 2 * math.pi * k / 44
        c, s = math.cos(a), math.sin(a)
        sec.append((w * math.copysign(abs(c)**(2 / e), c), y, (zb + zt) / 2 + (zt - zb) / 2 * math.copysign(abs(s)**(2 / e), s)))
    secs.append(sec)
bm = bmesh.new()
rings(bm, secs)
add("Bull Head Body", bm, PAINT, smooth=38)

# teeth and gums follow the jaw line over the front wheels and round the snout
bt, bg = bmesh.new(), bmesh.new()
jaw = [y for y in np.linspace(WY - .90, 3.30, 400)]
pts = [Vector((0, y, low(y))) for y in jaw]
acc, step, last = 0, .150, None
for a, b in zip(pts, pts[1:]):
    acc += (b - a).length
    if acc < step:
        continue
    acc = 0
    y, tan = b.y, (b - a).normalized()
    up = Vector((0, -tan.z, tan.y))
    big = 1.35 if y < 1.35 else 1.0               # fangs at the corner of the mouth
    if low(y) + .1 > curve(y, TOP):
        continue
    c = b + up * .085 * big
    x = side_x(y, c.z)
    dxdy = (side_x(min(y + .04, 3.36), c.z) - side_x(y - .04, c.z)) / .08 if y > 2.3 else 0
    for s in (-1, 1):
        R = Matrix((Vector((s, 0, 0)), tan, up)).transposed().to_4x4()
        R = Matrix.Rotation(-s * math.atan(max(-1.6, min(0, dxdy))) * -1, 4, 'Z') @ R
        box(bt, (s * (x + .012), c.y, c.z), (.06, .134, .215 * big), R)
    if last:
        for s in (-1, 1):
            tube(bg, (s * last[0], last[1], last[2]), (s * x, b.y, b.z), .040, 8)
    last = (x, b.y, b.z)
for x in np.linspace(-.27, .27, 5):               # front teeth
    box(bt, (x, 3.37, .50), (.105, .06, .17))
add("Teeth", bt, TOOTH, bevel=.022)
add("Gums", bg, GUM, smooth=40)

bm = bmesh.new()                                  # brows and hood ridges
for s in (-1, 1):
    ball(bm, (s * .50, 1.78, 1.20), (.30, .44, .13), Matrix.Rotation(-.14, 4, 'X') @ Matrix.Rotation(s * -.30, 4, 'Y'))
    ball(bm, (s * .23, 3.06, .88), (.17, .24, .10), Matrix.Rotation(-.35, 4, 'X'))
ball(bm, (0, 2.45, 1.02), (.20, .70, .10), Matrix.Rotation(-.27, 4, 'X'))
add("Brows", bm, RED, smooth=60)
bm, bp = bmesh.new(), bmesh.new()
for s in (-1, 1):
    ball(bm, (s * .50, 2.17, 1.155), (.19, .11, .095), Matrix.Rotation(s * -.32, 4, 'Y'))
    ball(bp, (s * .47, 2.262, 1.160), (.045, .035, .075))
    ball(bp, (s * .23, 3.27, .87), (.075, .055, .045))
add("Bull Eyes", bm, EYE, smooth=60)
add("Pupils and Nostrils", bp, BLACK, smooth=60)
bm = bmesh.new()                                  # gold nose ring
rs = []
for a in np.linspace(0, 2 * math.pi, 33)[:-1]:
    c, d = Vector((.17 * math.cos(a), 3.43, .60 + .17 * math.sin(a))), Vector((math.cos(a), 0, math.sin(a)))
    rs.append([c + (d * math.cos(b) + Vector((0, 1, 0)) * math.sin(b)) * .028 for b in np.linspace(0, 2 * math.pi, 11)[:-1]])
rings(bm, rs + [rs[0]], close=False)
add("Nose Ring", bm, GOLD, smooth=60)

# ---------- cab ----------
bm = bmesh.new()
secs = []
for y, w, zc, h in ((-.92, .60, 1.93, .02), (-.88, .74, 1.95, .07), (-.6, .80, 1.98, .09), (-.1, .79, 1.99, .09),
                    (.25, .76, 1.96, .07), (.33, .70, 1.94, .02)):
    secs.append([(w * math.copysign(abs(math.cos(a))**.5, math.cos(a)), y, zc + h * math.copysign(abs(math.sin(a))**.5, math.sin(a)))
                 for a in np.linspace(0, 2 * math.pi, 29)[:-1]])
rings(bm, secs)
ball(bm, (0, -.38, 2.06), (.50, .42, .17))        # crown between the horns
add("Roof", bm, RED, smooth=45)
bm = bmesh.new()
for s in (-1, 1):
    tube(bm, (s * .93, 1.02, 1.24), (s * .74, .27, 1.95), .062, 12)
    a = [bm.verts.new((s * x, y, z)) for x, y, z in ((.965, -.90, 1.24), (.965, -.42, 1.24), (.80, -.58, 1.97), (.80, -.90, 1.97))]
    b = [bm.verts.new((s * (x - .08), y, z)) for x, y, z in ((.965, -.90, 1.24), (.965, -.42, 1.24), (.80, -.58, 1.97), (.80, -.90, 1.97))]
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    for i in range(4):
        bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
add("Cab Pillars", bm, RED, bevel=.018)

# horns: thick at the crown, sweeping out and forward to a point
bm = bmesh.new()
for s in (-1, 1):
    k = [Vector((s * .12, -.42, 2.10)), Vector((s * .52, -.40, 2.17)), Vector((s * .84, -.12, 2.22)), Vector((s * .92, .38, 2.22)),
         Vector((s * .84, .92, 2.25)), Vector((s * .70, 1.38, 2.36))]
    path = []
    for i in range(len(k) - 1):
        p0, p1, p2, p3 = k[max(i - 1, 0)], k[i], k[i + 1], k[min(i + 2, len(k) - 1)]
        for t in np.linspace(0, 1, 8, endpoint=False):
            path.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t**3))
    path.append(k[-1])
    rs = []
    for i, c in enumerate(path):
        d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        u = d.cross(Vector((0, 0, 1))).normalized()
        v = u.cross(d)
        r = .165 * (1 - (i / (len(path) - 1))**1.7) + .006
        rs.append([c + (u * math.cos(a) + v * math.sin(a)) * r for a in np.linspace(0, 2 * math.pi, 17)[:-1]])
    rings(bm, rs)
add("Bull Horns", bm, HORN, smooth=60)

bm = bmesh.new()                                  # cage, seat, rear bars, cab interior
for s in (-1, 1):
    tube(bm, (s * .80, .80, 1.28), (s * .62, .20, 1.92), .032)
    tube(bm, (s * .80, -.35, 1.28), (s * .66, .18, 1.92), .028)
    tube(bm, (s * .80, .25, 1.28), (s * .66, -.45, 1.92), .028)
    tube(bm, (s * .70, -.80, 2.02), (s * .84, -2.75, 1.36), .038)
    tube(bm, (s * .70, -.80, 1.88), (s * .84, -2.55, 1.32), .034)
    tube(bm, (s * .25, -.80, 2.02), (s * .40, -2.75, 1.36), .034)
    tube(bm, (s * .76, -1.55, 1.74), (s * .84, -1.75, 1.05), .034)
tube(bm, (-.62, .20, 1.92), (.62, .20, 1.92), .032)
for y, z in ((-1.55, 1.75), (-2.75, 1.36)):           # open in the middle: the husky sits there
    tube(bm, (-.82, y, z), (.82, y, z), .034)
box(bm, (0, -.55, 1.55), (.58, .14, .62), Matrix.Rotation(-.12, 4, 'X'))
box(bm, (0, .03, 1.312), (1.62, 1.55, .02))
box(bm, (0, .55, 1.36), (1.35, .22, .14))
add("Roll Cage", bm, BLACK, smooth=40)
bm = bmesh.new()                                  # driver
ball(bm, (0, -.36, 1.48), (.26, .17, .24))
for s in (-1, 1):
    tube(bm, (s * .22, -.30, 1.56), (s * .15, .22, 1.52), .055)
add("Driver", bm, SUIT, smooth=50)
bm = bmesh.new()
ball(bm, (0, -.30, 1.76), (.135, .155, .150))
add("Driver Helmet", bm, WHITE, smooth=60)
bm = bmesh.new()
ball(bm, (0, -.235, 1.765), (.112, .105, .062))
tube(bm, (0, .22, 1.52), (0, .245, 1.54), .15, 20)
add("Visor and Wheel", bm, BLACK, smooth=50)

# ---------- bed ----------
bm = bmesh.new()
a0 = math.asin(.42)
side = [(-.86, 1.42), (-2.98, 1.42), (-2.98, .55), (-2.70, .32)]
side += [(-WY + math.cos(a), -.1 + math.sin(a)) for a in np.linspace(math.pi - a0, a0, 26)] + [(-.86, .32)]
for s in (-1, 1):
    slab(bm, side, s * .92, s * 1.0)
box(bm, (0, -2.95, 1.02), (1.90, .08, .80))
add("Bed", bm, PAINT, bevel=.018)
bm = bmesh.new()
box(bm, (0, -1.9, 1.02), (1.84, 2.08, .04))
for s in (-1, 1):
    zs = [(-WY + 1.0 * math.cos(a), -.1 + 1.0 * math.sin(a)) for a in np.linspace(math.pi - a0, a0, 22)]
    for (y0, z0), (y1, z1) in zip(zs, zs[1:]):
        tube(bm, (s * .985, y0, z0), (s * .985, y1, z1), .034, 8)
tube(bm, (-.95, -3.08, .46), (.95, -3.08, .46), .07, 14)
for s in (-1, 1):
    tube(bm, (s * .5, -2.7, .32), (s * .5, -3.08, .46), .05)
add("Bed Floor and Trim", bm, BLACK, smooth=40)
bm = bmesh.new()
for s in (-1, 1):
    box(bm, (s * .82, -2.995, .74), (.20, .03, .10))
add("Tail Lights", bm, TAIL, bevel=.01)


# ---------- lettering: chunky, uneven letters ----------
def word_mesh(word, height, width, depth=.02, grow=0.0, wild=1.0):
    """list of (verts, faces) in the XY plane, centred, front towards +Z"""
    r = random.Random(5)
    glyphs, x = [], 0
    for i, ch in enumerate(word):
        cu = bpy.data.curves.new("tmp", 'FONT')
        cu.body, cu.size, cu.extrude, cu.offset, cu.resolution_u = ch, 1, depth, .035 + grow, 3
        ob = bpy.data.objects.new("tmp", cu)
        sc.collection.objects.link(ob)
        bpy.context.view_layer.update()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        vs = [v.co.copy() for v in me.vertices]
        fs = [tuple(f.vertices) for f in me.polygons]
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)
        bpy.data.meshes.remove(me)
        x0, x1 = min(v.x for v in vs) + grow, max(v.x for v in vs) - grow
        sy, rot, up = 1 + wild * r.uniform(-.06, .16), wild * r.uniform(-.10, .10), wild * (.05 if i % 2 else -.04)
        cx, cy = (x0 + x1) / 2, .35
        out = []
        for v in vs:
            a, b = v.x - cx, (v.y - cy) * sy
            out.append(Vector((a * math.cos(rot) - b * math.sin(rot) + x + (x1 - x0) / 2, a * math.sin(rot) + b * math.cos(rot) + up, v.z)))
        glyphs.append((out, fs))
        x += (x1 - x0) + .10
    total = x - .10
    for vs, _ in glyphs:
        for v in vs:
            v.x = (v.x - total / 2) * width / total
            v.y *= height / .82
    return glyphs


def put(bm, glyphs, fn, mat=0):
    for vs, fs in glyphs:
        b = [bm.verts.new(fn(v)) for v in vs]
        for f in fs:
            try:
                bm.faces.new([b[i] for i in f]).material_index = mat
            except ValueError:
                pass


face, edge = word_mesh(NAME, .27, 1.72, .016), word_mesh(NAME, .27, 1.72, .008, .045)
bm = bmesh.new()
for g, m, off in ((edge, 1, 1.004), (face, 0, 1.012)):
    put(bm, g, lambda v: (off + v.z, -1.92 + v.x, 1.205 + v.y), m)      # right side, reads front-left to rear
    put(bm, g, lambda v: (-off - v.z, -1.92 - v.x, 1.205 + v.y), m)
add("Side Name", bm, [YELLOW, BLACK])
bm = bmesh.new()
for word, high, wide, z in ((NAME + "'S", .27, 1.70, 1.225), ("TRUCK", .27, 1.18, .865)):       # two lines
    face, edge = word_mesh(word, high, wide, .016), word_mesh(word, high, wide, .008, .04)
    for g, m, off in ((edge, 1, 2.994), (face, 0, 3.002)):
        put(bm, g, lambda v: (v.x, -off - v.z, z + v.y), m)
add("Tailgate Name", bm, [YELLOW, BLACK])

# ---------- chassis ----------
bm = bmesh.new()
for s in (-1, 1):
    tube(bm, (s * .48, -2.8, .24), (s * .48, 2.8, .24), .055)
    tube(bm, (s * .48, -1.0, -.14), (s * .48, 1.0, -.14), .05)
    for y in (-1, 1):
        tube(bm, (s * .48, y, -.14), (s * .48, y * 1.75, .24), .045)
        tube(bm, (s * .48, y, -.14), (s * .48, y * .5, .24), .035)
        tube(bm, (s * .48, y * .1, -.14), (s * .48, y * .5, .24), .035)
        tube(bm, (s * .48, y * 1.2, .24), (s * .62, y * 1.55, .66), .045)
        tube(bm, (s * .48, y * 2.0, .24), (s * .62, y * 1.55, .66), .045)
for y in (-2.7, -1.55, -1, 1, 1.55, 2.7):
    tube(bm, (-.62, y, .24), (.62, y, .24), .045)
for y in (-1.55, 1.55):
    tube(bm, (-.62, y, .66), (.62, y, .66), .045)
for y in (-1, 1):
    tube(bm, (-.48, y, -.14), (.48, y, -.14), .045)
box(bm, (0, 0, .02), (.62, 1.5, .34))
box(bm, (0, -1.9, .72), (.9, .55, .42))            # fuel cell under the bed
add("Tube Frame", bm, BLACK, smooth=40)
bm = bmesh.new()
for s in (-1, 1):                                  # exhaust headers
    for k in range(4):
        y = .55 - k * .22
        tube(bm, (s * .30, y, .22), (s * .60, y - .05, .20), .036)
        tube(bm, (s * .60, y - .05, .20), (s * .70, y - .22, -.02), .036)
    tube(bm, (s * .70, .35, -.03), (s * .70, -.62, -.05), .062, 14)
    tube(bm, (s * .70, -.62, -.05), (s * .92, -.92, -.04), .062, 14)
add("Exhaust Headers", bm, CHROME, smooth=40)


# ---------- wheels (axle along X) ----------
def wheel_mesh():
    bm = bmesh.new()
    prof = [(-.30, .43), (-.365, .52), (-.385, .64), (-.35, .745), (-.20, .785), (0, .79), (.20, .785), (.35, .745), (.385, .64),
            (.365, .52), (.30, .43)]

    def lathe(pf, seg, mats):
        n0 = len(bm.faces)
        rr = [[bm.verts.new((x, r * math.cos(a), r * math.sin(a))) for x, r in pf] for a in np.linspace(0, 2 * math.pi, seg, endpoint=False)]
        for i in range(seg):
            for j in range(len(pf) - 1):
                f = bm.faces.new((rr[i][j], rr[i][j + 1], rr[(i + 1) % seg][j + 1], rr[(i + 1) % seg][j]))
                f.material_index = mats[j] if isinstance(mats, (list, tuple)) else mats
                f.smooth = True
        return n0

    def mark(n0, k):
        bm.faces.ensure_lookup_table()
        for f in bm.faces[n0:]:
            f.material_index = k
    lathe(prof, 48, 0)
    L = 22
    for k in range(L):
        for s in (-1, 1):
            a = 2 * math.pi * (k + (.5 if s > 0 else 0)) / L
            R = Matrix.Rotation(a, 4, 'X')
            bmesh.ops.create_cube(bm, size=1, matrix=R @ Matrix.Translation((s * .185, 0, .797)) @ Matrix.Rotation(s * .55, 4, 'Z')
                                  @ Matrix.Diagonal((.40, .085, .09, 1)))
            bmesh.ops.create_cube(bm, size=1, matrix=R @ Matrix.Translation((s * .362, s * .105, .752)) @ Matrix.Diagonal((.045, .085, .09, 1)))
    text = word_mesh(NAME, .125, .62, .006, 0, .3)
    for s in (-1, 1):
        lathe([(s * x, r) for x, r in ((.33, .455), (.385, .45), (.39, .385), (.35, .365), (.22, .35), (.17, .20), (.17, .10))], 40,
              [1, 1, 1, 4, 2, 2])                 # red beadlock ring, chrome lip, black dish
        n0 = len(bm.faces)
        for k in range(16):
            a = k * math.pi / 8
            bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=.015, radius2=.015, depth=.02,
                                  matrix=Matrix.Rotation(a, 4, 'X') @ Matrix.Translation((s * .395, 0, .418)) @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=.155, radius2=.155, depth=.12,
                              matrix=Matrix.Translation((s * .20, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
        mark(n0, 3)
        for turn in (0, math.pi):                 # name on the sidewall, bent round the tyre
            def bend(v, s=s, turn=turn):
                r = .600 + v.y
                a = turn - s * v.x / .60
                xw = np.interp(r, [.52, .64, .745], [.365, .385, .35]) + .008 + v.z
                return (s * xw, -r * math.sin(a) * 1.0, r * math.cos(a))
            put(bm, text, bend, 5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Monster Wheel")
    bm.to_mesh(me)
    bm.free()
    for m in (TIRE, RED, BLACK, GREY, CHROME, WHITE):
        me.materials.append(m)
    return me


wm = wheel_mesh()
for tag, x, y in (("FL", -WX, WY), ("FR", WX, WY), ("RL", -WX, -WY), ("RR", WX, -WY)):
    o = bpy.data.objects.new("Wheel " + tag, wm)
    C_TRK.objects.link(o)
    o.parent, o.rotation_mode, o.location = root, 'XYZ', (x, y, -.61)
    s = 1 if x > 0 else -1
    for part, m in (("Shock ", CHROME), ("Spring ", RED)):
        bm = bmesh.new()                          # unit length along -Z, the driver stretches it
        if part == "Shock ":
            tube(bm, (0, 0, 0), (0, 0, -1), .05)
            tube(bm, (.13, 0, 0), (.13, 0, -1), .04)
        else:
            for k in range(10):
                bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=.088, radius2=.088, depth=.038, matrix=Matrix.Translation((0, 0, -.1 - k * .075)))
        so = add(part + tag, bm, m, loc=(s * .62, y * .84, .60), smooth=40)
        so.rotation_mode = 'QUATERNION'
for tag, y in (("Front", WY), ("Rear", -WY)):
    bm = bmesh.new()
    tube(bm, (-WX, 0, 0), (WX, 0, 0), .095, 14)
    ball(bm, (0, 0, 0), (.23, .21, .23))
    n0 = len(bm.faces)
    d = -1 if y > 0 else 1
    for s in (-1, 1):                             # four-link bars to the frame
        tube(bm, (s * .80, 0, -.10), (s * .42, d * 1.45, .30), .034)
        tube(bm, (s * .45, 0, .16), (s * .36, d * 1.30, .52), .030)
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index = 1
    add(tag + " Axle", bm, [BLACK, CHROME], loc=(0, y, -.61), smooth=40)

# ---------- pool of flying mud clods ----------
if not bpy.data.collections.get("Mud Spray"):
    C_MUD = bpy.data.collections.new("Mud Spray")
    sc.collection.children.link(C_MUD)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=.07)
    cm = bpy.data.meshes.new("Mud Clod")
    bm.to_mesh(cm)
    bm.free()
    cm.materials.append(simple("Mud Clod", (.07, .038, .02), .5))
    for i in range(60):
        o = bpy.data.objects.new(f"Clod {i:02d}", cm)
        o.location = (0, 0, -500)
        C_MUD.objects.link(o)

# ---------- mud layer: covers every truck material by the amount in each object's colour ----------
def mud_group():
    g = bpy.data.node_groups.get("Truck Mud")
    if g:
        bpy.data.node_groups.remove(g)
    g = bpy.data.node_groups.new("Truck Mud", 'ShaderNodeTree')
    g.interface.new_socket("Mask", in_out='OUTPUT', socket_type='NodeSocketFloat')
    g.interface.new_socket("Mud", in_out='OUTPUT', socket_type='NodeSocketShader')
    N, L = g.nodes.new, g.links.new

    def m(op, a, b, clamp=False):
        n = N('ShaderNodeMath')
        n.operation, n.use_clamp = op, clamp
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)):
                s.default_value = v
            else:
                L(v, s)
        return n.outputs[0]

    def rng_(v, a, b):
        n = N('ShaderNodeMapRange')
        L(v, n.inputs[0])
        n.inputs[1].default_value, n.inputs[2].default_value = a, b
        return n.outputs[0]
    col = N('ShaderNodeSeparateColor')
    L(N('ShaderNodeObjectInfo').outputs['Color'], col.inputs[0])
    amount, lift = col.outputs[0], col.outputs[1]
    tc, sx = N('ShaderNodeTexCoord'), N('ShaderNodeSeparateXYZ')
    L(tc.outputs['Object'], sx.inputs[0])

    def noise(scale, detail, rough=.6):
        n = N('ShaderNodeTexNoise')
        L(tc.outputs['Object'], n.inputs['Vector'])
        for k, v in (('Scale', scale), ('Detail', detail), ('Roughness', rough)):
            n.inputs[k].default_value = v
        return n.outputs[0]
    big, fine = noise(2.6, 5, .68), noise(13, 3)
    patch = m('ADD', m('MULTIPLY', rng_(big, .36, .66), .72), m('MULTIPLY', rng_(fine, .30, .70), .28))
    high = m('MULTIPLY', m('MULTIPLY', rng_(sx.outputs[2], .15, 1.9), lift), .62)      # low panels get dirty first
    need = m('ADD', m('ADD', patch, high), .03)
    mask = rng_(m('SUBTRACT', m('MULTIPLY', amount, 1.12), need), 0, .045)
    ramp = N('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = .3, (.050, .026, .012, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = .7, (.135, .075, .036, 1)
    L(fine, ramp.inputs[0])
    bump = N('ShaderNodeBump')
    bump.inputs['Strength'].default_value, bump.inputs['Distance'].default_value = .7, .03
    L(m('ADD', m('MULTIPLY', mask, .6), fine), bump.inputs['Height'])
    p = N('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value, p.inputs['Specular IOR Level'].default_value = .62, .3
    L(ramp.outputs[0], p.inputs['Base Color'])
    L(bump.outputs[0], p.inputs['Normal'])
    o = N('NodeGroupOutput')
    L(mask, o.inputs[0])
    L(p.outputs[0], o.inputs[1])
    return g


def muddy_materials():
    g = mud_group()
    for mt in {ms.material for o in C_TRK.objects if o.type == 'MESH' for ms in o.material_slots if ms.material}:
        nt = mt.node_tree
        out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        clean = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        for n in [n for n in nt.nodes if n.type in {'GROUP', 'MIX_SHADER'}]:
            nt.nodes.remove(n)
        gn, mx = nt.nodes.new('ShaderNodeGroup'), nt.nodes.new('ShaderNodeMixShader')
        gn.node_tree = g
        nt.links.new(gn.outputs[0], mx.inputs[0])
        nt.links.new(clean.outputs[0], mx.inputs[1])
        nt.links.new(gn.outputs[1], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs[0])
    for o in C_TRK.objects:
        o.color = (0, 0, 0, 1)


muddy_materials()

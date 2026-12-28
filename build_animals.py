"""Adds deer and house cats beside the trails. Run after the terrain, truck and drive.py are in the file.
Each animal is a body object with four leg children; origin at the feet, +Y forward."""
import bpy, bmesh, math, random
from mathutils import Vector, Matrix

sc = bpy.data.scenes["Monster Truck Mountain"]
_ns = {"__name__": "lib"}
exec(bpy.data.texts["drive.py"].as_string(), _ns)
ground = _ns["Ground"](sc.objects["Terrain"])
rnd = random.Random(12)

old = bpy.data.collections.get("Animals")
if old:
    for o in list(old.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(old)
C_ANI = bpy.data.collections.new("Animals")
sc.collection.children.link(C_ANI)


def mat(name, col, col2=None, scale=(1, 1, 1), rough=.85):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(p.outputs[0], out.inputs[0])
    p.inputs['Roughness'].default_value = rough
    p.inputs['Base Color'].default_value = (*col, 1)
    if col2:                                     # stripes or patches
        tc = nt.nodes.new('ShaderNodeTexCoord')
        mp = nt.nodes.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = scale
        nz = nt.nodes.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 1.0
        cr = nt.nodes.new('ShaderNodeValToRGB')
        cr.color_ramp.elements[0].position, cr.color_ramp.elements[0].color = .47, (*col, 1)
        cr.color_ramp.elements[1].position, cr.color_ramp.elements[1].color = .53, (*col2, 1)
        nt.links.new(tc.outputs['Object'], mp.inputs[0])
        nt.links.new(mp.outputs[0], nz.inputs['Vector'])
        nt.links.new(nz.outputs[0], cr.inputs[0])
        nt.links.new(cr.outputs[0], p.inputs['Base Color'])
    m.diffuse_color = (*col, 1)
    return m


BLACK = mat("Animal Black", (.012, .010, .010), rough=.25)
WHITE = mat("Animal White", (.80, .76, .70))
PINK = mat("Animal Pink", (.75, .28, .27))
ANTLER = mat("Antler", (.42, .30, .18))


class Mesh:
    def __init__(self):
        self.bm = bmesh.new()

    def _mat(self, res, k):
        for f in {f for v in res['verts'] for f in v.link_faces}:
            f.material_index = k
            f.smooth = True

    def ball(self, c, r, k=0, rot=0.0):
        m = Matrix.Translation(c) @ Matrix.Rotation(rot, 4, 'X') @ Matrix.Diagonal((*r, 1))
        self._mat(bmesh.ops.create_uvsphere(self.bm, u_segments=16, v_segments=10, radius=1, matrix=m), k)

    def limb(self, a, b, ra, rb, k=0):
        a, b = Vector(a), Vector(b)
        d = b - a
        m = Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        self._mat(bmesh.ops.create_cone(self.bm, cap_ends=True, segments=10, radius1=ra, radius2=rb, depth=d.length, matrix=m), k)

    def chain(self, pts, rad, k=0):
        for a, b, r0, r1 in zip(pts, pts[1:], rad, rad[1:]):
            self.limb(a, b, r0, r1, k)
            self.ball(b, (r1,) * 3, k)

    def done(self, name, mats):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in mats:
            me.materials.append(m)
        return me


def deer_meshes(stag, coat):
    b = Mesh()
    b.ball((0, 0, 1.02), (.25, .60, .29))
    b.ball((0, .36, 1.05), (.235, .30, .32))
    b.ball((0, -.38, 1.05), (.24, .28, .30))
    b.ball((0, .02, .90), (.18, .46, .20), 1)
    b.limb((0, .48, 1.12), (0, .80, 1.62), .19, .105)
    b.ball((0, .86, 1.68), (.105, .17, .115), 0, -.25)
    b.ball((0, 1.02, 1.62), (.062, .13, .062), 0, -.25)
    b.ball((0, 1.135, 1.605), (.036, .03, .032), 2)
    b.ball((0, -.64, 1.14), (.07, .07, .14), 1, .4)
    for s in (-1, 1):
        b.ball((s * .092, .91, 1.71), (.022, .03, .03), 2)
        b.ball((s * .17, .76, 1.79), (.10, .03, .055), 0)
        if stag:
            p = [(s * .05, .80, 1.77), (s * .20, .72, 2.02), (s * .33, .78, 2.24), (s * .30, .90, 2.42)]
            for q, r in zip(p, p[1:]):
                b.limb(q, r, .022, .017, 3)
            b.limb(p[1], (s * .20, .92, 2.16), .017, .007, 3)
            b.limb(p[2], (s * .46, .82, 2.38), .016, .007, 3)
    leg = Mesh()
    leg.limb((0, 0, .06), (0, 0, -.42), .085, .042)
    leg.limb((0, 0, -.42), (0, 0, -.80), .040, .030)
    leg.limb((0, .01, -.80), (0, .01, -.90), .036, .046, 2)
    n = "Stag" if stag else "Doe"
    ms = [coat, WHITE, BLACK, ANTLER]
    return b.done(n, ms), leg.done(n + " Leg", ms), .90, (.145, .40)


def cat_meshes(name, coat, eye):
    b = Mesh()
    b.ball((0, 0, .285), (.095, .24, .105))
    b.ball((0, .14, .29), (.09, .12, .11))
    b.ball((0, .10, .24), (.06, .14, .07), 1)
    b.ball((0, .31, .41), (.105, .095, .092))
    b.ball((0, .385, .385), (.045, .04, .032), 1)
    b.ball((0, .422, .398), (.013, .010, .010), 2)
    for s in (-1, 1):
        b.limb((s * .058, .31, .465), (s * .073, .30, .565), .042, .004)
        b.limb((s * .058, .322, .468), (s * .072, .312, .545), .026, .002, 2)
        b.ball((s * .042, .385, .432), (.021, .016, .023), 3)
        b.ball((s * .043, .399, .432), (.008, .006, .019), 4)
    t = [(0, -.21, .33), (0, -.33, .40), (0, -.38, .53), (0, -.34, .66), (0, -.38, .75)]
    for q, r in zip(t, t[1:]):
        b.limb(q, r, .031, .028)
        b.ball(r, (.029, .029, .029))
    leg = Mesh()
    leg.limb((0, 0, .03), (0, 0, -.20), .040, .026)
    leg.ball((0, .015, -.205), (.034, .046, .024), 1)
    ms = [coat, WHITE, PINK, eye, BLACK]
    return b.done(name, ms), leg.done(name + " Leg", ms), .225, (.058, .155)


def elephant_meshes(skin):
    b = Mesh()
    b.ball((0, 0, 1.78), (.86, 1.35, .88))
    b.ball((0, -.75, 1.75), (.78, .70, .82))
    b.ball((0, 1.42, 2.20), (.50, .55, .58), 0, .15)
    b.ball((0, 1.50, 2.55), (.36, .36, .26))
    for s in (-1, 1):
        b.ball((s * .80, 1.22, 2.16), (.50, .085, .62), 0, .12)
        b.ball((s * .80, 1.265, 2.15), (.38, .075, .49), 1, .12)
        b.ball((s * .40, 1.83, 2.33), (.055, .06, .06), 2)
        t = [(s * .27, 1.80, 1.92), (s * .33, 2.15, 1.62), (s * .32, 2.50, 1.62), (s * .28, 2.72, 1.80)]
        for (q, r), w in zip(zip(t, t[1:]), (.085, .065, .042)):
            b.limb(q, r, w, w * .68, 3)
            b.ball(r, (w * .68,) * 3, 3)
    t = [(0, 1.86, 2.12), (0, 2.12, 1.75), (0, 2.22, 1.30), (0, 2.22, .88), (0, 2.32, .58), (0, 2.50, .52)]
    for i, (q, r) in enumerate(zip(t, t[1:])):
        w = .22 - i * .032
        b.limb(q, r, w, w - .032)
        b.ball(r, (w - .032,) * 3)
    b.limb((0, -1.40, 1.95), (0, -1.58, 1.15), .05, .025)
    b.ball((0, -1.59, 1.08), (.045, .045, .12), 2)
    leg = Mesh()
    leg.limb((0, 0, .15), (0, 0, -1.12), .29, .235)
    leg.ball((0, .02, -1.10), (.25, .27, .09))
    for x in (-.12, 0, .12):
        leg.ball((x, .235, -1.12), (.05, .04, .05), 3)
    ms = [skin, PINK_GREY, BLACK, IVORY]
    return b.done("Elephant", ms), leg.done("Elephant Leg", ms), 1.17, (.46, .82)


def rhino_meshes(skin):
    b = Mesh()
    b.ball((0, 0, 1.14), (.62, 1.10, .60))
    b.ball((0, .62, 1.22), (.58, .55, .58))
    b.ball((0, -.62, 1.14), (.60, .58, .58))
    b.ball((0, 1.18, 1.14), (.38, .46, .42), 0, -.3)
    b.ball((0, 1.62, .92), (.27, .48, .28), 0, -.35)
    b.ball((0, 1.98, .78), (.21, .20, .19))
    b.limb((0, 1.96, .90), (0, 2.10, 1.28), .115, .062, 3)
    b.limb((0, 2.10, 1.28), (0, 2.08, 1.62), .062, .008, 3)
    b.limb((0, 1.68, 1.10), (0, 1.74, 1.40), .085, .010, 3)
    for s in (-1, 1):
        b.ball((s * .235, 1.60, 1.06), (.035, .045, .045), 2)
        b.ball((s * .12, 2.14, .80), (.04, .04, .035), 2)
        b.ball((s * .25, 1.20, 1.55), (.075, .045, .15), 0, .2)
    b.limb((0, -1.14, 1.35), (0, -1.28, .88), .035, .02)
    b.ball((0, -1.285, .84), (.03, .03, .08), 2)
    leg = Mesh()
    leg.limb((0, 0, .15), (0, 0, -.70), .22, .145)
    leg.ball((0, .02, -.70), (.165, .18, .07))
    for x in (-.08, 0, .08):
        leg.ball((x, .155, -.71), (.04, .03, .04), 3)
    ms = [skin, PINK_GREY, BLACK, IVORY]
    return b.done("Rhino", ms), leg.done("Rhino Leg", ms), .75, (.34, .66)


IVORY = mat("Ivory", (.78, .70, .54), rough=.4)
PINK_GREY = mat("Elephant Ear", (.33, .23, .21))
ELEPHANT = elephant_meshes(mat("Elephant Skin", (.115, .105, .10), (.145, .13, .125), (4, 4, 9), .9))
RHINO = rhino_meshes(mat("Rhino Skin", (.15, .13, .11), (.115, .10, .085), (5, 5, 5), .9))
FUR = mat("Deer Coat", (.30, .145, .055), (.36, .19, .08), (3, 3, 3))
GREEN, GOLD = mat("Cat Eye Green", (.20, .60, .12), rough=.1), mat("Cat Eye Gold", (.85, .50, .04), rough=.1)
DEER = [deer_meshes(False, FUR), deer_meshes(True, FUR)]
CATS = [cat_meshes("Orange Tabby", mat("Orange Tabby", (.62, .24, .05), (.36, .10, .015), (3, 17, 4)), GREEN),
        cat_meshes("Grey Tabby", mat("Grey Tabby", (.26, .25, .24), (.07, .07, .07), (3, 17, 4)), GOLD),
        cat_meshes("Black Cat", mat("Black Cat", (.022, .020, .022)), GOLD),
        cat_meshes("Calico Cat", mat("Calico Cat", (.72, .68, .62), (.55, .19, .04), (6, 6, 6)), GREEN)]

xy = list(sc["trail_xy"])
trail = list(zip(xy[::2], xy[1::2]))
trees = [(o.location.x, o.location.y) for o in sc.objects if o.name.startswith(("Pine Tree", "Boulder"))]


def spawn(name, kind, parts, scale, idx, clear=3, off_trail=None):
    body, leg, hip, (lx, ly) = parts
    n = len(trail)
    for _ in range(60):
        (x, y), (x2, y2) = trail[idx % n], trail[(idx + 2) % n]
        L = math.hypot(x2 - x, y2 - y)
        off = rnd.choice((-1, 1)) * rnd.uniform(*off_trail) if off_trail else rnd.uniform(-3.5, 3.5)
        x, y = x + (y2 - y) / L * off, y - (x2 - x) / L * off
        if all((x - a)**2 + (y - b)**2 > clear**2 for a, b in trees):
            break
        idx += 3
    o = bpy.data.objects.new(name, body)
    C_ANI.objects.link(o)
    o["critter"] = kind
    o["base_scale"] = scale
    o.scale = (scale,) * 3
    o.location = (x, y, ground.sample(x, y)[0])
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = Matrix.Rotation(rnd.random() * 6.28, 3, 'Z').to_quaternion()
    for i, (sx, sy) in enumerate(((-1, 1), (1, 1), (-1, -1), (1, -1))[:2 if ly == 0 else 4]):
        g = bpy.data.objects.new(f"{name} Leg {i + 1}", leg)
        C_ANI.objects.link(g)
        g.parent = o
        g.location = (sx * lx, sy * ly, hip)
        g["leg"] = i


N_DEER, N_CATS, N_ELEPHANTS, N_RHINOS = 14, 16, 3, 4
n = len(trail)
for i in range(N_DEER):
    spawn(f"Deer {i + 1:02d}", "deer", DEER[i % 3 == 0], rnd.uniform(1.0, 1.2) * (1.08 if i % 3 == 0 else 1), 45 + int(i * (n - 60) / N_DEER))
for i in range(N_CATS):                          # a bit larger than life so you can see them from the truck
    spawn(f"House Cat {i + 1:02d}", "cat", CATS[i % 4], rnd.uniform(1.5, 1.8), 28 + int(i * (n - 50) / N_CATS))
for i in range(N_ELEPHANTS):
    spawn(f"Elephant {i + 1:02d}", "elephant", ELEPHANT, rnd.uniform(.95, 1.12), 72 + int(i * n / N_ELEPHANTS), 5)
for i in range(N_RHINOS):
    spawn(f"Rhino {i + 1:02d}", "rhino", RHINO, rnd.uniform(1.0, 1.15), 150 + int(i * n / N_RHINOS), 4)


# ---------- dinosaurs ----------
MOUTH = mat("Dino Mouth", (.45, .05, .05), rough=.4)


def dino_mats(name, skin, spots, belly, accent, scale=(2, 5, 2)):
    return [mat(name + " Skin", skin, spots, scale, .75), mat(name + " Belly", belly), BLACK, IVORY, mat(name + " Accent", accent), GOLD, MOUTH]


def eyes(b, x, y, z, r):
    for s in (-1, 1):
        b.ball((s * x, y, z), (r * .7, r, r), 5)
        b.ball((s * (x + r * .52), y + r * .25, z), (r * .3, r * .32, r * .75), 2)


def hunter(name, ms, crest):
    """T-rex and raptor body plan: two legs, big jaws, tiny arms"""
    b = Mesh()
    b.ball((0, 0, 2.35), (.60, 1.05, .70))
    b.ball((0, .72, 2.62), (.50, .72, .60))
    b.ball((0, .42, 2.22), (.44, .95, .50), 1)
    b.chain([(0, 1.05, 2.85), (0, 1.38, 3.25), (0, 1.62, 3.62)], (.46, .38, .34))
    b.ball((0, 1.86, 3.76), (.36, .52, .35))
    b.ball((0, 2.34, 3.70), (.275, .56, .20), 0, -.08)
    b.ball((0, 2.18, 3.50), (.235, .58, .09), 6, -.12)
    b.ball((0, 2.14, 3.33), (.245, .60, .12), 0, -.26)
    for s in (-1, 1):
        for i in range(8):                       # teeth, top and bottom
            y = 1.98 + i * .105
            w = .25 * (1 - max(0, (y - 2.3) / .62)**2)**.5 if y < 2.9 else .06
            b.limb((s * w, y, 3.60), (s * w, y + .01, 3.45), .036, .004, 3)
            if i % 2 and i < 7:
                b.limb((s * w * .85, y, 3.33 - (y - 2.14) * .2), (s * w * .85, y, 3.47 - (y - 2.14) * .2), .030, .004, 3)
        b.ball((s * .22, 1.98, 4.02), (.09, .22, .07), 4, .1)
        b.ball((s * .10, 2.74, 3.765), (.035, .04, .03), 2)
        b.chain([(s * .42, 1.12, 2.50), (s * .54, 1.32, 2.20), (s * .46, 1.58, 2.28)], (.11, .075, .055))
        for d in (-.05, .05):
            b.limb((s * .46 + d, 1.58, 2.28), (s * .46 + d, 1.70, 2.18), .032, .004, 3)
    eyes(b, .29, 1.98, 3.90, .095)
    b.chain([(0, -.75, 2.38), (0, -1.65, 2.44), (0, -2.55, 2.55), (0, -3.55, 2.50)], (.55, .37, .21, .04))
    for i in range(11):                          # ridge down the back, or a feather crest
        y = 1.35 - i * .36
        z = 3.52 - i * .13 if y > .3 else 3.03 - max(0, -.2 - y) * .13 - (.12 if y < -.6 else 0) - max(0, -1 - y) * .10
        h = (.34 if crest else .17) * (1 - i / 14)
        b.limb((0, y, z - .06), (0, y - h * .6, z + h), .085, .006, 4)
    leg = Mesh()
    leg.ball((0, .05, -.18), (.30, .42, .56))
    leg.chain([(0, .10, -.35), (0, .26, -.92), (0, -.20, -1.50), (0, .02, -1.98)], (.28, .19, .125, .115))
    for x in (-.17, 0, .17):
        leg.limb((x * .5, .02, -1.99), (x * 1.5, .44, -2.03), .10, .065)
        leg.limb((x * 1.5, .43, -2.03), (x * 1.7, .60, -2.07), .055, .006, 3)
    return b.done(name, ms), leg.done(name + " Leg", ms), 2.10, (.46, 0)


def triceratops(ms):
    b = Mesh()
    b.ball((0, 0, 1.45), (.78, 1.35, .74))
    b.ball((0, -.5, 1.50), (.74, .85, .76))
    b.ball((0, .1, 1.18), (.62, 1.15, .55), 1)
    b.ball((0, 1.66, 1.42), (.42, .62, .42), 0, -.2)
    b.ball((0, 2.18, 1.18), (.23, .34, .22), 0, -.3)
    b.ball((0, 2.42, 1.08), (.12, .17, .17), 3, -.4)
    b.ball((0, 1.22, 1.98), (.92, .13, .80), 0, .42)
    b.ball((0, 1.285, 1.98), (.76, .12, .64), 4, .42)
    for i in range(11):
        a = math.pi * (i / 10)
        c = Vector((.90 * math.cos(a), 1.22 - .33 * math.sin(a), 1.98 + .72 * math.sin(a)))
        b.limb(c, c + Vector((.20 * math.cos(a), -.08 * math.sin(a), .20 * math.sin(a))), .075, .006, 3)
    for s in (-1, 1):
        b.chain([(s * .25, 1.72, 1.72), (s * .34, 2.18, 2.00), (s * .33, 2.68, 2.18)], (.115, .075, .012), 3)
    b.limb((0, 2.20, 1.34), (0, 2.34, 1.66), .09, .008, 3)
    eyes(b, .36, 1.90, 1.55, .075)
    b.chain([(0, -1.10, 1.50), (0, -1.75, 1.35), (0, -2.45, 1.05)], (.48, .28, .05))
    leg = Mesh()
    leg.limb((0, 0, .2), (0, 0, -.86), .27, .19)
    leg.ball((0, .02, -.86), (.21, .23, .08))
    for x in (-.1, 0, .1):
        leg.ball((x, .20, -.885), (.05, .05, .045), 3)
    return b.done("Triceratops", ms), leg.done("Triceratops Leg", ms), .93, (.48, .82)


def stegosaurus(ms):
    b = Mesh()
    b.ball((0, -.1, 1.62), (.66, 1.35, .86))
    b.ball((0, .05, 1.25), (.54, 1.10, .58), 1)
    b.chain([(0, .95, 1.50), (0, 1.50, 1.22), (0, 1.88, 1.12)], (.48, .28, .20))
    b.ball((0, 2.10, 1.10), (.18, .32, .17))
    b.ball((0, 2.36, 1.05), (.10, .11, .09), 3)
    eyes(b, .145, 2.14, 1.18, .055)
    b.chain([(0, -1.15, 1.62), (0, -1.90, 1.42), (0, -2.75, 1.42), (0, -3.25, 1.52)], (.48, .28, .14, .05))
    for i in range(10):                          # two staggered rows of plates
        y = 1.45 - i * .42
        z = 2.46 - ((y + .1) / 1.35)**2 * .82 if y > -1.25 else 1.86 - (-1.25 - y) * .22
        h = (.20 + .36 * math.exp(-((y + .2) / 1.0)**2))
        b.ball(((.13 if i % 2 else -.13), y, z + h * .72), (.045, h * .72, h), 4, .15)
    for s in (-1, 1):
        for y in (-2.80, -3.08):
            b.limb((0, y, 1.48), (s * .55, y - .22, 1.80), .065, .006, 3)
    leg = Mesh()
    leg.limb((0, 0, .2), (0, 0, -.88), .25, .165)
    leg.ball((0, .02, -.88), (.19, .21, .075))
    for x in (-.09, 0, .09):
        leg.ball((x, .18, -.90), (.045, .045, .04), 3)
    return b.done("Stegosaurus", ms), leg.done("Stegosaurus Leg", ms), .95, (.40, .80)


def brontosaurus(ms):
    b = Mesh()
    b.ball((0, 0, 2.65), (1.05, 1.90, 1.05))
    b.ball((0, 0, 2.28), (.88, 1.65, .80), 1)
    b.chain([(0, 1.35, 3.05), (0, 2.10, 3.75), (0, 2.70, 4.65), (0, 3.05, 5.55), (0, 3.30, 6.00)], (.66, .47, .35, .28, .25))
    b.ball((0, 3.58, 6.02), (.25, .46, .24), 0, -.15)
    b.ball((0, 3.88, 5.92), (.20, .26, .16), 0, -.15)
    for s in (-1, 1):
        b.ball((s * .08, 4.02, 6.00), (.03, .035, .03), 2)
    eyes(b, .205, 3.66, 6.14, .075)
    b.chain([(0, -1.45, 2.65), (0, -2.60, 2.42), (0, -3.80, 2.10), (0, -5.20, 1.95)], (.72, .44, .22, .035))
    for i in range(14):
        y = 1.2 - i * .38
        z = 3.70 - (y / 1.9)**2 * .75 if y > -1.5 else 3.08 - (-1.5 - y) * .42
        b.limb((0, y, z - .08), (0, y - .08, z + .16), .09, .01, 4)
    leg = Mesh()
    leg.limb((0, 0, .3), (0, 0, -1.92), .42, .29)
    leg.ball((0, .03, -1.92), (.33, .36, .10))
    for x in (-.16, 0, .16):
        leg.ball((x, .32, -1.95), (.075, .07, .06), 3)
    return b.done("Brontosaurus", ms), leg.done("Brontosaurus Leg", ms), 2.0, (.62, 1.10)


TREX = hunter("T-Rex", dino_mats("T-Rex", (.11, .17, .045), (.045, .075, .022), (.36, .33, .17), (.30, .06, .02)), False)
RAPTORS = [hunter("Raptor " + n, dino_mats("Raptor " + n, a, c, d, e, (3, 9, 3)), True) for n, a, c, d, e in (
    ("Blue", (.035, .14, .30), (.012, .035, .09), (.42, .42, .36), (.95, .26, .02)),
    ("Purple", (.20, .06, .26), (.06, .015, .09), (.45, .38, .36), (.20, .75, .12)))]
TRIKE = triceratops(dino_mats("Triceratops", (.34, .14, .06), (.22, .08, .035), (.50, .36, .20), (.85, .30, .04)))
STEGO = stegosaurus(dino_mats("Stegosaurus", (.10, .24, .10), (.05, .14, .06), (.38, .40, .20), (.90, .24, .03)))
BRONTO = brontosaurus(dino_mats("Brontosaurus", (.10, .22, .30), (.065, .15, .22), (.36, .42, .40), (.05, .10, .16)))
for name, kind, sets, sizes, places, clear, off in (
        ("T-Rex", "trex", [TREX], (1.0, 1.12), (.27, .70), 5, (3, 8)),
        ("Raptor", "raptor", RAPTORS, (.40, .47), (.10, .33, .58, .90), 3, None),
        ("Triceratops", "triceratops", [TRIKE], (1.0, 1.15), (.16, .64), 5, (1, 6)),
        ("Stegosaurus", "stegosaurus", [STEGO], (1.05, 1.2), (.40, .82), 5, (1, 6)),
        ("Brontosaurus", "brontosaurus", [BRONTO], (.95, 1.1), (.06, .52), 7, (7, 11))):
    for i, at in enumerate(places):
        spawn(f"{name} {i + 1:02d}", kind, sets[i % len(sets)], rnd.uniform(*sizes), int(at * n), clear, off)

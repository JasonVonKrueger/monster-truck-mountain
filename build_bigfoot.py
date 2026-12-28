"""Adds Bigfoot. Run after build_animals.py (which clears the Animals collection first).
One body with two arms (leg 0 and 1) and two legs (leg 2 and 3); origin at the feet, +Y forward."""
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix

sc = bpy.data.scenes["Monster Truck Mountain"]
C_ANI = bpy.data.collections["Animals"]
for o in [o for o in C_ANI.objects if o.name.startswith("Bigfoot")]:
    bpy.data.objects.remove(o, do_unlink=True)
for me in [m for m in bpy.data.meshes if m.name.startswith("Bigfoot") and not m.users]:
    bpy.data.meshes.remove(me)
# share the material and mesh helpers with the other animals
_src = open(os.path.join(globals().get("HERE") or bpy.path.abspath("//"), "build_animals.py"), encoding="utf-8").read()
exec(_src[_src.index("def mat("):_src.index("def deer_meshes")])
rnd = random.Random(5)
MATS = [mat("Bigfoot Fur", (.070, .030, .012), (.120, .055, .023), (4, 4, 1.6), .95), mat("Bigfoot Skin", (.20, .115, .075), rough=.7),
        BLACK, WHITE, mat("Dino Mouth", (.45, .05, .05), rough=.4)]


def shag(b, c, r, count, size=.17, keep=lambda n: True):
    """hanging tufts of fur over an egg shape"""
    count = int(count * 1.7)
    for i in range(count):
        z = 1 - 2 * (i + .5) / count
        a = i * 2.39996 + rnd.uniform(-.25, .25)
        n = Vector((math.cos(a) * (1 - z * z)**.5, math.sin(a) * (1 - z * z)**.5, z))
        if not keep(n):
            continue
        p = Vector(c) + Vector((n.x * r[0], n.y * r[1], n.z * r[2])) * .95
        d = (n * .30 + Vector((0, 0, -1))).normalized() * size * rnd.uniform(.8, 1.3)
        m = Matrix.Translation(p + d * .35) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        b._mat(bmesh.ops.create_cone(b.bm, cap_ends=False, segments=4, radius1=size * .30, radius2=.004, depth=d.length, matrix=m), 0)


b = Mesh()
for c, r, k in (((0, -.02, 1.30), (.43, .34, .42), 60), ((0, .02, 1.78), (.58, .40, .46), 90), ((0, .02, 2.12), (.42, .30, .24), 34)):
    b.ball(c, r)
    shag(b, c, r, k, .20)
for s in (-1, 1):
    b.ball((s * .52, .02, 2.03), (.24, .25, .24))
    shag(b, (s * .52, .02, 2.03), (.24, .25, .24), 24, .17)
b.ball((0, .16, 2.44), (.29, .30, .33))
b.ball((0, .06, 2.72), (.17, .20, .19))         # pointed crown
shag(b, (0, .14, 2.48), (.30, .30, .36), 60, .15, lambda n: n.y < .35)
b.ball((0, .36, 2.41), (.205, .13, .22), 1)     # face
b.ball((0, .425, 2.27), (.165, .12, .11), 1)
b.ball((0, .43, 2.545), (.21, .085, .045), 0)   # heavy brow
b.ball((0, .505, 2.385), (.07, .055, .05), 1)
for s in (-1, 1):
    b.ball((s * .03, .55, 2.37), (.016, .012, .014), 2)
    b.ball((s * .088, .462, 2.475), (.048, .035, .044), 3)
    b.ball((s * .083, .492, 2.472), (.022, .014, .024), 2)
    b.limb((s * .058, .528, 2.275), (s * .058, .53, 2.215), .018, .005, 3)
b.ball((0, .515, 2.245), (.098, .028, .042), 4)
for i in range(9):                               # beard
    a = (i - 4) / 4
    b.limb((a * .17, .44 - abs(a) * .09, 2.18 + abs(a) * .07), (a * .15, .45 - abs(a) * .08, 1.97 + abs(a) * .08), .05, .004)
body = b.done("Bigfoot", MATS)

b = Mesh()                                       # arm, hanging from the shoulder
b.ball((0, 0, 0), (.20,) * 3)
b.chain([(0, 0, 0), (0, .02, -.60), (0, .12, -1.10)], (.195, .165, .125))
shag(b, (0, .01, -.32), (.19, .19, .42), 40, .17)
shag(b, (0, .07, -.86), (.165, .165, .34), 36, .17)
b.ball((0, .15, -1.24), (.115, .085, .14), 1)
for i in range(4):
    x = (i - 1.5) * .058
    b.chain([(x, .16, -1.33), (x * 1.15, .20, -1.46), (x * 1.15, .25, -1.53)], (.034, .030, .024), 1)
b.limb((0, .20, -1.18), (0, .31, -1.27), .036, .026, 1)
arm = b.done("Bigfoot Arm", MATS)

b = Mesh()                                       # leg, and the famous feet
b.ball((0, 0, 0), (.26, .27, .24))
b.chain([(0, 0, 0), (0, .07, -.48), (0, 0, -.90)], (.255, .195, .150))
shag(b, (0, .03, -.25), (.25, .25, .36), 40, .18)
shag(b, (0, .03, -.70), (.19, .19, .30), 36, .17)
b.ball((0, .14, -.985), (.165, .35, .085), 1)
b.ball((0, .02, -.93), (.145, .17, .12), 1)
for i in range(5):
    b.ball(((i - 2) * .072, .475 - abs(i - 1.2) * .028, -1.0), (.043 - i * .002, .06, .046), 1)
leg = b.done("Bigfoot Leg", MATS)

xy = list(sc["trail_xy"])
i = int(len(xy) / 2 * .2)
ns = {"__name__": "lib"}
exec(bpy.data.texts["drive.py"].as_string(), ns)
x, y = xy[2 * i] + 4, xy[2 * i + 1]
o = bpy.data.objects.new("Bigfoot", body)
C_ANI.objects.link(o)
o["critter"], o["base_scale"] = "bigfoot", 1.42
o.scale = (1.42,) * 3
o.location = (x, y, ns["Ground"](sc.objects["Terrain"]).sample(x, y)[0])
o.rotation_mode = 'QUATERNION'
for k, (me, p) in enumerate(((arm, (-.62, .02, 2.03)), (arm, (.62, .02, 2.03)), (leg, (-.25, 0, 1.06)), (leg, (.25, 0, 1.06)))):
    g = bpy.data.objects.new(f"Bigfoot {'Arm' if k < 2 else 'Leg'} {k % 2 + 1}", me)
    C_ANI.objects.link(g)
    g.parent, g.location = o, p
    g["leg"] = k

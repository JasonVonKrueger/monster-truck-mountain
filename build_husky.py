"""Builds the Siberian Husky that rides in the truck bed. Run after build_truck.py.
Dog space: origin = bed floor under the dog, +Y forward, +Z up."""
import bpy, bmesh, math
from mathutils import Vector, Matrix, noise

sc = bpy.data.scenes["Monster Truck Mountain"]
truck = sc.objects["Truck"]
old = bpy.data.collections.get("Husky")
if old:
    for o in list(old.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(old)
COL = bpy.data.collections.new("Husky")
sc.collection.children.link(COL)
DARK, WHITE = Vector((.065, .072, .088)), Vector((.86, .86, .84))


def plain(name, col, rough=.5, emit=0.0, metal=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    p = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    p.inputs['Base Color'].default_value = (*col, 1)
    p.inputs['Roughness'].default_value, p.inputs['Metallic'].default_value = rough, metal
    p.inputs['Emission Color'].default_value, p.inputs['Emission Strength'].default_value = (*col, 1), emit
    m.diffuse_color = (*col, 1)
    return m


def fur():
    m = plain("Husky Fur", (.5, .5, .5), .9)
    nt = m.node_tree
    for n in [n for n in nt.nodes if n.type not in {'BSDF_PRINCIPLED', 'OUTPUT_MATERIAL'}]:
        nt.nodes.remove(n)
    p = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    at, tc, nz, bp = (nt.nodes.new(t) for t in ('ShaderNodeVertexColor', 'ShaderNodeTexCoord', 'ShaderNodeTexNoise', 'ShaderNodeBump'))
    at.layer_name = "fur"
    nz.inputs['Scale'].default_value, nz.inputs['Detail'].default_value = 55, 3
    bp.inputs['Strength'].default_value, bp.inputs['Distance'].default_value = .55, .02
    p.inputs['Emission Strength'].default_value = 0
    L = nt.links.new
    L(tc.outputs['Object'], nz.inputs['Vector'])
    L(nz.outputs[0], bp.inputs['Height'])
    L(bp.outputs[0], p.inputs['Normal'])
    L(at.outputs[0], p.inputs['Base Color'])
    return m


FUR = fur()
BLACK = plain("Husky Nose", (.010, .010, .012), .25)
BLUE = plain("Husky Eye", (.10, .42, .95), .1, .7)
PINK = plain("Husky Tongue", (.85, .20, .24), .4)
EARPINK = plain("Husky Inner Ear", (.62, .36, .33), .8)
RED = plain("Husky Collar", (.75, .02, .02), .45)
GOLD = plain("Husky Tag", (.95, .60, .13), .2, 0, 1.0)


def ball(bm, c, r, tilt=0.0, mi=0):
    k = len(bm.faces)
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1,
                              matrix=Matrix.Translation(c) @ Matrix.Rotation(tilt, 4, 'X') @ Matrix.Diagonal((*r, 1)))
    bm.faces.ensure_lookup_table()
    for f in bm.faces[k:]:
        f.material_index, f.smooth = mi, True


def chain(bm, pts, rad, steps=6):
    for (a, b), (r0, r1) in zip(zip(pts, pts[1:]), zip(rad, rad[1:])):
        for i in range(steps + 1):
            t = i / steps
            r = r0 + (r1 - r0) * t
            ball(bm, Vector(a).lerp(Vector(b), t), (r, r, r))


def obj(name, me, parent, loc):
    o = bpy.data.objects.new(name, me)
    COL.objects.link(o)
    o.parent, o.location = parent, loc
    return o


def furry(name, bm, parent, loc, white, voxel=.014):
    """melt overlapping balls into one soft body, then paint the coat; white(p) > 0 means white fur"""
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = obj(name, me, parent, loc)
    r = o.modifiers.new("r", 'REMESH')
    r.mode, r.voxel_size = 'VOXEL', voxel
    s = o.modifiers.new("s", 'SMOOTH')
    s.factor, s.iterations = .5, 5
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    new = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    o.data = new
    bpy.data.meshes.remove(me)
    new.name = name
    for v in new.vertices:                       # fluffy tufts
        v.co += v.normal * (.010 * noise.noise(v.co * 26) + .004)
    at = new.color_attributes.new("fur", 'FLOAT_COLOR', 'POINT')
    for v in new.vertices:
        w = white(v.co) + .030 * noise.noise(v.co * 45) + .015 * noise.noise(v.co * 12)
        t = max(0, min(1, w / .022 + .5))
        c = DARK.lerp(WHITE, t) * (1 + .22 * noise.noise(v.co * 34))
        at.data[v.index].color = (*c, 1)
    new.materials.clear()
    new.materials.append(FUR)
    new.shade_smooth()
    return o


root = obj("Husky", None, truck, (0, -2.02, 1.04))
root.scale = (1.15,) * 3
lean = obj("Husky Lean", None, root, (0, 0, 0))        # drive.py rocks this one

# ---------- body, sitting ----------
bm = bmesh.new()
ball(bm, (0, -.22, .20), (.20, .23, .20))
chain(bm, [(0, -.17, .27), (0, .02, .46), (0, .11, .62)], (.185, .185, .19))
ball(bm, (0, .19, .57), (.150, .12, .20))              # fluffy chest
chain(bm, [(0, .12, .70), (0, .16, .90)], (.165, .135))
for s in (-1, 1):
    ball(bm, (s * .16, -.10, .17), (.085, .20, .155), .25)
    ball(bm, (s * .175, .09, .04), (.052, .13, .042))
    ball(bm, (s * .10, .12, .48), (.085, .10, .16))
    chain(bm, [(s * .10, .17, .42), (s * .10, .20, .20), (s * .10, .20, .05)], (.066, .052, .050))
    ball(bm, (s * .10, .245, .040), (.058, .085, .042))


def coat(p):
    if p.z < .10 or (p.y > .10 and p.z < .42):
        return .1                                       # white legs and feet
    ax = -.17 + (p.z - .27) * .80 if p.z < .62 else .11 + (p.z - .62) * .18
    return p.y - ax - .045 - .35 * max(0, abs(p.x) - .12)


furry("Husky Body", bm, lean, (0, 0, 0), coat)
bm = bmesh.new()                                       # collar and tag
bmesh.ops.create_cone(bm, segments=28, radius1=.172, radius2=.166, depth=.045,
                      matrix=Matrix.Translation((0, .145, .80)) @ Matrix.Rotation(-.2, 4, 'X'))
for f in bm.faces:
    f.smooth = True
ball(bm, (0, .325, .745), (.032, .010, .032), 0, 1)
me = bpy.data.meshes.new("Husky Collar")
bm.to_mesh(me)
bm.free()
me.materials.append(RED)
me.materials.append(GOLD)
obj("Husky Collar", me, lean, (0, 0, 0))

# ---------- head ----------
head = obj("Husky Head", None, lean, (0, .165, .90))
bm = bmesh.new()
ball(bm, (0, -.01, .0), (.130, .125, .10))
ball(bm, (0, .04, .105), (.142, .148, .125))
for s in (-1, 1):
    ball(bm, (s * .075, .055, .055), (.088, .105, .085))
ball(bm, (0, .195, .062), (.064, .125, .050), -.10)
ball(bm, (0, .165, .010), (.047, .105, .024), -.28)


def mask(p):
    ax = abs(p.x)
    if p.y > .15:                                      # muzzle: white with a thin dark stripe on top
        return .06 if p.z < .088 else ax - .020
    brow = .036 - math.hypot(ax - .058, (p.z - .182) * 1.3)    # the white eyebrow spots
    cheek = .118 - p.z + .30 * (ax - .06) if p.y > .02 else -.06 - p.z
    return max(brow, cheek) if p.y > .02 else cheek


furry("Husky Face", bm, head, (0, 0, 0), mask, .009)
bm = bmesh.new()
for s in (-1, 1):
    ball(bm, (s * .060, .163, .128), (.026, .020, .024), 0, 0)
    ball(bm, (s * .060, .171, .128), (.021, .017, .019), 0, 1)
    ball(bm, (s * .059, .183, .128), (.0145, .009, .0140), 0, 0)
ball(bm, (0, .318, .080), (.029, .022, .022), 0, 0)
ball(bm, (0, .170, .024), (.043, .095, .012), -.18, 0)
ball(bm, (0, .235, .004), (.029, .060, .008), -.35, 2)
ball(bm, (0, .288, -.045), (.028, .013, .045), .15, 2)
me = bpy.data.meshes.new("Husky Features")
bm.to_mesh(me)
bm.free()
for m in (BLACK, BLUE, PINK):
    me.materials.append(m)
obj("Husky Features", me, head, (0, 0, 0))
for s, tag in ((-1, "L"), (1, "R")):                   # pricked ears, each on its own hinge
    bm = bmesh.new()
    n, rows = 14, 7
    vs = []
    for j in range(rows):
        t = j / (rows - 1)
        w = 1 - t**1.35 * .96
        vs.append([bm.verts.new((s * .012 * t + .074 * w * math.cos(a), .032 * w * math.sin(a) - .010 * t, -.03 + .175 * t))
                   for a in (2 * math.pi * i / n for i in range(n))])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            f = bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
            f.smooth = True
            mid = f.calc_center_median()
            f.material_index = 1 if mid.y > .008 and abs(mid.x) < .046 and mid.z < .10 else 0
    bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Husky Ear " + tag)
    bm.to_mesh(me)
    bm.free()
    at = me.color_attributes.new("fur", 'FLOAT_COLOR', 'POINT')
    for v in me.vertices:
        at.data[v.index].color = (*DARK, 1)
    me.materials.append(FUR)
    me.materials.append(EARPINK)
    o = obj("Husky Ear " + tag, me, head, (s * .088, .015, .205))
    o.rotation_euler = (0, s * .14, 0)

# ---------- curled tail ----------
bm = bmesh.new()
chain(bm, [(0, 0, 0), (0, -.13, .08), (0, -.18, .23), (0, -.13, .37), (0, -.02, .41), (0, .05, .35)], (.055, .078, .092, .092, .078, .035))
furry("Husky Tail", bm, lean, (0, -.38, .17), lambda p: .09 - math.hypot(p.y + .01, p.z - .30))

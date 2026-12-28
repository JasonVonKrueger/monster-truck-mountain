"""Exports the game's models, land and sounds for the browser version. Reads the .blend, never saves it.
blender -b monster_truck_mountain.blend --python export_from_blender.py -- <output folder>"""
import bpy, sys, json, math, os, gzip
import numpy as np
out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
sc = bpy.data.scenes["Monster Truck Mountain"]
bpy.context.window.scene = sc
dg = bpy.context.evaluated_depsgraph_get()
ns = {"__name__": "lib"}
exec(bpy.data.texts["drive.py"].as_string(), ns)
blob, head = bytearray(), {"meshes": {}, "materials": {}, "objects": [], "sounds": {}}


def put(a):
    while len(blob) % 4:
        blob.append(0)
    at = len(blob)
    blob.extend(a.tobytes())
    return [at, int(a.size)]


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= .0031308, c * 12.92, 1.055 * c**(1 / 2.4) - .055)


def material(m):
    if m.name in head["materials"]:
        return
    d = {}
    p = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if p:
        g = lambda k: p.inputs[k].default_value
        d = {"color": [round(v, 4) for v in g('Base Color')[:3]], "rough": round(g('Roughness'), 3), "metal": round(g('Metallic'), 3),
             "coat": round(g('Coat Weight'), 3), "emit": round(g('Emission Strength'), 3) if sum(g('Emission Color')[:3]) else 0}
        ramp = next((n for n in m.node_tree.nodes if n.type == 'VALTORGB'), None)
        mp = next((n for n in m.node_tree.nodes if n.type == 'MAPPING'), None)
        if mp and ramp:
            e = ramp.color_ramp.elements
            d["color"], d["spots"] = [list(e[k].color)[:3] for k in (0, 1)]
            d["scale"] = list(mp.inputs['Scale'].default_value)
    head["materials"][m.name] = d


def mesh(key, me):
    me.calc_loop_triangles()
    nt, nl = len(me.loop_triangles), len(me.loops)
    tri, tm = np.empty(nt * 3, np.int32), np.empty(nt, np.int32)
    me.loop_triangles.foreach_get("loops", tri)
    me.loop_triangles.foreach_get("material_index", tm)
    lv, co, nr = np.empty(nl, np.int32), np.empty(len(me.vertices) * 3, np.float32), np.empty(nl * 3, np.float32)
    me.loops.foreach_get("vertex_index", lv)
    me.vertices.foreach_get("co", co)
    me.corner_normals.foreach_get("vector", nr)
    nq = np.round(nr.reshape(-1, 3) * 127).astype(np.int8)
    keys = np.concatenate([lv[:, None], nq.astype(np.int32)], 1)
    uq, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.ravel()
    pos = co.reshape(-1, 3)[uq[:, 0]]
    scale = float(np.abs(pos).max()) or 1.0
    idx, groups, at = [], [], 0
    tri = inv[tri].reshape(-1, 3)
    for k in np.unique(tm):
        part = tri[tm == k]
        idx.append(part)
        groups.append([at, int(part.size), me.materials[int(k)].name])
        material(me.materials[int(k)])
        at += part.size
    idx = np.concatenate(idx).ravel()
    d = {"scale": scale, "pos": put(np.round(pos / scale * 32767).astype(np.int16)), "nor": put(uq[:, 1:].astype(np.int8)),
         "idx": put(idx.astype(np.uint16 if len(uq) < 65536 else np.uint32)), "wide": len(uq) >= 65536, "groups": groups}
    for name in ("fur", "mask"):
        at = me.attributes.get(name)
        if at:
            c = np.empty(len(me.vertices) * 4, np.float32)
            at.data.foreach_get("color", c)
            c = c.reshape(-1, 4)[uq[:, 0]]
            if name == "fur":
                c[:, :3] = srgb(c[:, :3])
            d[name] = put(np.round(np.clip(c, 0, 1) * 255).astype(np.uint8))
    head["meshes"][key] = d


ter = sc.objects["Terrain"]
N = int(ter["grid_n"])
co = np.empty(N * N * 3, np.float32)
ter.data.vertices.foreach_get("co", co)
z = co[2::3]
ma = np.empty(N * N * 4, np.float32)
ter.data.attributes["mask"].data.foreach_get("color", ma)
lo, hi = float(z.min()), float(z.max())
zq = np.round((z - lo) / (hi - lo) * 65535).astype(np.uint16).reshape(N, N)
dz = np.diff(zq.astype(np.int32), axis=1, prepend=0).astype(np.uint16)       # row differences pack much smaller
head["terrain"] = {"n": N, "size": float(ter["grid_size"]), "lo": lo, "hi": hi, "dz": put(dz),
                   "mask": put(np.round(np.clip(ma, 0, 1) * 255).astype(np.uint8).reshape(-1, 4).T.copy())}
material(ter.data.materials[0])

ns_clean = {}
for o in sc.objects:
    if o == ter or o.type in {'CAMERA', 'LIGHT'}:
        continue
    key = None
    if o.type == 'MESH':
        key = o.name if o.modifiers else o.data.name
        if key not in head["meshes"]:
            mesh(key, o.evaluated_get(dg).data if o.modifiers else o.data)
    l, q, s = o.matrix_local.decompose()
    d = {"name": o.name, "coll": o.users_collection[0].name, "loc": [round(v, 4) for v in l], "quat": [round(v, 5) for v in q], "scale": [round(v, 4) for v in s]}
    if key:
        d["mesh"] = key
    if o.parent:
        d["parent"] = o.parent.name
    for k in ("critter", "leg", "base_scale"):
        if k in o:
            d[k] = o[k]
    head["objects"].append(d)
head["trail"] = [round(v, 3) for v in sc["trail_xy"]]

for k, v in ns["make_sounds"]().items():
    n = len(v) // 2
    y = np.fft.irfft(np.fft.rfft(v)[:n // 2 + 1], n) * n / len(v)
    head["sounds"][k] = put(np.round(np.clip(y, -1, 1) * 32767).astype(np.int16))

# reference drives, to check that the browser truck handles the same
ref = {}
S = ns["Sim"](sc)
A = ns["AutoDriver"]()
log = []
for k in range(60 * 40):
    S.advance(1 / 60, *A.drive(S, 1 / 60, True))
    if k % 30 == 29:
        log.append([round(float(v), 4) for v in (*S.p, *S.q)])
ref["kids"] = log
S.spawn(100)
log = []
for k in range(60 * 12):
    S.advance(1 / 60, 1 if k < 500 else -1, .5 * math.sin(k / 45), 300 < k < 330)
    if k % 15 == 14:
        log.append([round(float(v), 4) for v in (*S.p, *S.q)])
ref["drive"] = log
json.dump(ref, open(os.path.join(out, "reference.json"), "w"))
json.dump(head, open(os.path.join(out, "game.json"), "w"), separators=(",", ":"))
open(os.path.join(out, "game.bin"), "wb").write(blob)
print("EXPORTED", len(blob), "gz", len(gzip.compress(bytes(blob), 9)), "json", os.path.getsize(os.path.join(out, "game.json")), "meshes", len(head["meshes"]), "objects", len(head["objects"]))
print("MATERIALS", json.dumps(head["materials"])[:3500])

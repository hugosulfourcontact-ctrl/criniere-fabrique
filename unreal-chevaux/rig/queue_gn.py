# Queue en vrais poils avec le système de poils de Blender (Geometry Nodes : Duplicate / Curl / Frizz / Noise / Trim / Smooth)
# 1) mèches guides tracées depuis le tronçon de queue (sortie de la croupe, arc, chute, ondulation en S, évasement)
# 2) milliers de poils générés autour des guides, bouclés, frisottés, effilés
# 3) conversion en fines cartes de poils (temps réel) + poids sur les os de la queue + données de vent
# Blender -b --factory-startup -P queue_gn.py -- <crins.blend> <nom> [densité]
import bpy, sys, os, math, random
import numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
BL, NOM = a[0], a[1]; DENS = int(a[2]) if len(a) > 2 else 46
random.seed(11); np.random.seed(11)
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; arm.data.pose_position = 'REST'
body = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
for o in [o for o in sc.objects if o.name.startswith('Queue_')]: bpy.data.objects.remove(o)
BV = np.array([v.co[:] for v in body.data.vertices]); H = float(BV[:, 2].max() - BV[:, 2].min()); G = float(BV[:, 2].min())
B = {b.name: (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local) for b in arm.data.bones}
troot = B['Tail1'][0] + Vector((0, -0.04 * H, -0.04 * H))
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
def colle(p):
    q, n, _, _ = bvh.find_nearest(p)
    return (q - n * 0.003 * H) if q is not None else p

# ---------- 1) guides ----------
NP = 40; guides = []
for i in range(84):
    td = random.random() ** 0.7
    ang = random.uniform(0, 2 * math.pi); rad = random.uniform(0.3, 1.0) * 0.028 * H * (1 - 0.4 * td)
    r = troot + Vector((0, 0.05 * H * td, -0.16 * H * td)) + Vector((math.cos(ang) * rad, math.sin(ang) * rad * 0.7, 0))
    r = colle(r)
    d = Vector((0, 0.55, -0.35 - 0.3 * td)).normalized()
    L = (r.z - G) * random.uniform(0.9, 1.08)
    flare = random.uniform(0.04, 0.1) * H; ph = random.uniform(0, 6.28); wn = random.uniform(1.6, 2.6)
    p = Vector(r); pts = []
    for k in range(NP):
        u = k / (NP - 1)
        if k:
            dd = (d * (1 - u) ** 5 + Vector((0, 0.05, -1)) * (1 - (1 - u) ** 5)).normalized(); p = p + dd * (L / (NP - 1))
        q = p + Vector((math.cos(ang) * flare * u ** 1.3, math.sin(ang) * flare * 0.55 * u ** 1.3, 0)) \
              + Vector((math.sin(ph + u * wn * 6.28) * 0.05 * H * u ** 0.8, math.cos(ph + u * wn * 6.28) * 0.035 * H * u ** 0.8, 0))
        if u < 0.12:
            qq, nn, _, dist = bvh.find_nearest(q)
            if qq is not None and dist < 0.03 * H: q = q.lerp(qq + nn * 0.004 * H, 1 - u / 0.12)
        q.z = max(q.z, G + 0.004 * H); pts.append(q)
    guides.append(pts)
hc = bpy.data.hair_curves.new('GuidesQueue')
hc.add_curves([NP] * len(guides))
co = np.array([v[:] for g in guides for v in g], np.float32)
hc.position_data.foreach_set('vector', co.ravel())
go = bpy.data.objects.new('Queue_' + NOM, hc); sc.collection.objects.link(go)
print('[queue] guides', len(guides))

# ---------- 2) poils : outils de poils de Blender ----------
F = [f for f in [os.path.join(bpy.utils.resource_path('LOCAL'), 'datafiles', 'assets', 'geometry_nodes', 'procedural_hair_node_assets.blend')] if os.path.exists(f)][0]
with bpy.data.libraries.load(F) as (src, dst): dst.node_groups = [n for n in src.node_groups if n in ('Duplicate Hair Curves', 'Curl Hair Curves', 'Frizz Hair Curves', 'Hair Curves Noise', 'Trim Hair Curves', 'Smooth Hair Curves')]
def gn(nom, reglages):
    m = go.modifiers.new(nom, 'NODES'); ng = bpy.data.node_groups[nom]; m.node_group = ng
    ids = {i.name: i.identifier for i in ng.interface.items_tree if getattr(i, 'in_out', '') == 'INPUT'}
    for k, v in reglages.items(): m[ids[k]] = v
gn('Duplicate Hair Curves', {'Amount': DENS, 'Viewport Amount': 1.0, 'Radius': 0.008 * H, 'Distribution Shape': 0.4, 'Tip Roundness': 0.6, 'Seed': 3})
gn('Hair Curves Noise', {'Factor': 1.0, 'Distance': 0.006 * H, 'Shape': 0.6, 'Scale': 12.0, 'Scale along Curve': 2.0, 'Offset per Curve': 0.6, 'Seed': 5})
gn('Curl Hair Curves', {'Factor': 0.7, 'Subdivision': 0, 'Curl Start': 0.25, 'Radius': 0.006 * H, 'Factor Start': 0.0, 'Factor End': 0.6, 'Frequency': 4.0, 'Random Offset': 1.0, 'Seed': 7})
gn('Frizz Hair Curves', {'Factor': 0.35, 'Distance': 0.0035 * H, 'Shape': 0.7, 'Seed': 9})
gn('Smooth Hair Curves', {'Amount': 0.25, 'Iterations': 3, 'Lock Tips': False, 'Preserve Length': True})
bpy.context.view_layer.objects.active = go; go.select_set(True)
dg = bpy.context.evaluated_depsgraph_get(); ev = go.evaluated_get(dg)
eh = ev.data
ncurves = len(eh.curves); pos = np.zeros(len(eh.points) * 3, np.float32); eh.position_data.foreach_get('vector', pos); pos = pos.reshape(-1, 3)
offs = np.zeros(ncurves + 1, np.int32); eh.curve_offset_data.foreach_get('value', offs)
print('[queue] poils', ncurves, 'points', len(pos))

# ---------- 3) cartes fines ----------
verts, faces, uvs, cols = [], [], [], []
side_ref = np.array((1.0, 0, 0))
for c in range(ncurves):
    pts = pos[offs[c]:offs[c + 1]]
    pts = pts[:max(3, int(len(pts) * random.uniform(0.82, 1.0)))]
    if len(pts) < 3: continue
    pts = pts[::2] if len(pts) > 24 else pts               # alléger pour le temps réel
    m = len(pts); t = np.gradient(pts, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    w0 = 0.0026 * H * random.uniform(0.7, 1.3); base = len(verts)
    for j in range(m):
        u = j / (m - 1)
        sv = np.cross(t[j], side_ref); nv = np.linalg.norm(sv); sv = sv / nv if nv > 1e-6 else np.array((0, 1.0, 0))
        sv = np.cross(t[j], sv)                              # ruban face à l'extérieur (vu de côté)
        w = w0 * (1 - 0.8 * u ** 1.4)
        verts += [pts[j] - sv * w, pts[j] + sv * w]; uvs += [(0.0, u), (1.0, u)]; cols += [(u, 0.66, 0, 1)] * 2
        if j: faces.append((base + 2 * j - 2, base + 2 * j - 1, base + 2 * j + 1, base + 2 * j))
bpy.data.objects.remove(go)
me = bpy.data.meshes.new('Queue_' + NOM); me.from_pydata([tuple(v) for v in verts], [], faces)
uvl = me.uv_layers.new(name='UVMap')
li = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', li)
uvl.data.foreach_set('uv', np.array(uvs, np.float32)[li].ravel())
ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.array(cols, np.float32).ravel())
for p in me.polygons: p.use_smooth = True
q = bpy.data.objects.new('Queue_' + NOM, me); sc.collection.objects.link(q)
crmat = (bpy.data.materials.get('Crins') or bpy.data.materials.get('CrinsFin')).copy(); crmat.name = 'CrinsQueue'
bs_ = crmat.node_tree.nodes['Principled BSDF']
for l in list(bs_.inputs['Alpha'].links): crmat.node_tree.links.remove(l)
bs_.inputs['Alpha'].default_value = 1.0
try: crmat.surface_render_method = 'DITHERED'
except Exception: pass
q.data.materials.append(crmat)
# poids : os de la queue (distance au segment, 2 os les plus proches)
tb = [b for b in arm.data.bones if b.name.startswith('Tail')]
A_ = np.array([(arm.matrix_world @ b.head_local)[:] for b in tb]); B_ = np.array([(arm.matrix_world @ b.tail_local)[:] for b in tb]); AB = B_ - A_
V = np.array(verts)
T = np.clip(((V[:, None, :] - A_[None]) * AB[None]).sum(2) / (AB * AB).sum(1)[None], 0, 1)
Dd = np.linalg.norm(V[:, None, :] - (A_[None] + T[..., None] * AB[None]), axis=2)
o2 = np.argsort(Dd, 1)[:, :2]; W = np.exp(-np.take_along_axis(Dd, o2, 1) / (0.05 * H)); W /= W.sum(1, keepdims=True)
vgs = [q.vertex_groups.new(name=b.name) for b in tb]
for j in range(len(tb)):
    for k in range(2):
        sel = np.where(o2[:, k] == j)[0]
        for i, wv in zip(sel, W[sel, k]): vgs[j].add([int(i)], float(wv), 'REPLACE')
kd = KDTree(len(BV))
for i_, c_ in enumerate(BV): kd.insert(c_, i_)
kd.balance(); gidx = {g.index: g.name for g in body.vertex_groups}
U = np.array(cols)[:, 0]
for i in np.where(U < 0.35)[0]:
    x_ = float(U[i] / 0.35); k_ = x_ * x_ * (3 - 2 * x_)
    for ge in list(q.data.vertices[int(i)].groups):
        q.vertex_groups[ge.group].add([int(i)], ge.weight * k_, 'REPLACE')
    _, vi, _ = kd.find(Vector(verts[i]))
    for ge in body.data.vertices[vi].groups:
        nm = gidx[ge.group]; vg_ = q.vertex_groups.get(nm) or q.vertex_groups.new(name=nm)
        vg_.add([int(i)], ge.weight * (1 - k_), 'ADD')
md = q.modifiers.new('arm', 'ARMATURE'); md.object = arm; q.parent = arm
arm.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] queue', len(V), 'sommets')

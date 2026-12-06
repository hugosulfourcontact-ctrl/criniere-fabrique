# Cheval rigué + animé par Rodin (bibliothèque Heavy Hooved) -> prêt pour le jeu
# - soude le maillage, l'allège (garde les poids), corrige les fanons gauche/droite mêlés
# - renomme squelette / corps / animations pour le jeu (Idle, Walk, Trot, Canter, Gallop...)
# - masque des crins (crinière, toupet, fanons) dans un attribut de couleur 'ventData' -> les crins ondulent en jeu
# Blender -b --factory-startup -P rodin_prep.py -- <rodin.glb> <sortie.blend> <nom> "<num>=<Nom>,..." [faces]
import bpy, bmesh, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT, NOM, MAP = a[0], a[1], a[2], dict(x.split('=') for x in a[3].split(','))
FACES = int(a[4]) if len(a) > 4 else 200000
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=SRC)
sc = bpy.context.scene
arm = [o for o in sc.objects if o.type == 'ARMATURE'][0]; arm.name = 'Cheval_Rig'
for o in [o for o in sc.objects if o.type == 'MESH' and len(o.data.vertices) < 1000]: bpy.data.objects.remove(o)
ob = max([o for o in sc.objects if o.type == 'MESH'], key=lambda o: len(o.data.vertices)); ob.name = 'Corps_' + NOM
# ---- animations : garder et renommer celles choisies ----
for act in list(bpy.data.actions):
    num = act.name.split('_')[1] if '_' in act.name else act.name
    if num in MAP: act.name = MAP[num]; act.use_fake_user = True
    else: bpy.data.actions.remove(act)
print('[animations]', sorted(x.name for x in bpy.data.actions))
# ---- bas des jambes moins cassé : la flexion des pieds/boulets est adoucie (rotation ramenée vers le repos) ----
import os
from mathutils import Quaternion
K = float(os.environ.get('PLIE', '1'))
KB = float(os.environ.get('BRAS', '0.6'))
bas = ('FrontFoot', 'FrontToeBase', 'HindFoot', 'HindToeBase')
for act in bpy.data.actions:
    for b in arm.data.bones:
        Kb = K if b.name.endswith(bas) else (KB if b.name in ('LeftArm', 'RightArm') and act.name in ('Walk', 'Trot', 'TrotStop', 'Canter', 'RunStop', 'Gallop') else None)
        if Kb is None or Kb == 1: continue
        dp = 'pose.bones["%s"].rotation_quaternion' % b.name
        fcs = [act.fcurves.find(dp, index=i) for i in range(4)]
        if not all(fcs): continue
        n = len(fcs[0].keyframe_points)
        if any(len(f.keyframe_points) != n for f in fcs): continue
        for k in range(n):
            q = Quaternion([fcs[i].keyframe_points[k].co[1] for i in range(4)]).normalized()
            q2 = Quaternion((1, 0, 0, 0)).slerp(q, Kb)
            for i in range(4):
                kp = fcs[i].keyframe_points[k]; d = q2[i] - kp.co[1]
                kp.co[1] = q2[i]; kp.handle_left[1] += d; kp.handle_right[1] += d
print('[jambes adoucies] pieds', K, 'avant-bras', KB)
# ---- soudure + allègement (les poids suivent) ----
bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.to_mesh(ob.data); bm.free()
bpy.context.view_layer.objects.active = ob
if len(ob.data.polygons) > FACES:
    d = ob.modifiers.new('dec', 'DECIMATE'); d.ratio = FACES / len(ob.data.polygons); bpy.ops.object.modifier_apply(modifier='dec')
P = np.zeros(len(ob.data.vertices) * 3, np.float32); ob.data.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
z0 = P[:, 2].min(); H = P[:, 2].max() - z0
print('[maillage]', len(P), 'sommets', len(ob.data.polygons), 'faces, hauteur', round(H, 3))
names = {g.index: g.name for g in ob.vertex_groups}; gidx = {g.name: g for g in ob.vertex_groups}
mw = ob.matrix_world.inverted() @ arm.matrix_world
def tete(n): b = arm.data.bones[n]; return np.array((mw @ b.head_local)[:])
def queue_(n): b = arm.data.bones[n]; return np.array((mw @ b.tail_local)[:])
mid = tete('Hips')[0]
# ---- fanons gauche/droite mêlés : chaque sommet bas suit le pied de son côté, la soudure entre les deux est coupée ----
cote = {}; n_ = 0
for v in ob.data.vertices:
    if v.co.z > z0 + 0.2 * H: continue
    ws = {names[g.group]: g.weight for g in v.groups}
    for av in ('Front', 'Hind'):
        mem = (lambda k: ('Front' in k or 'Arm' in k)) if av == 'Front' else (lambda k: ('Hind' in k or 'Leg' in k))
        l = sum(w for k, w in ws.items() if k.startswith('Left') and mem(k))
        r = sum(w for k, w in ws.items() if k.startswith('Right') and mem(k))
        if l < 0.02 and r < 0.02: continue
        s = 'Left' if v.co.x > mid else 'Right'
        if l > 0.02 and r > 0.02:
            o_ = 'Right' if s == 'Left' else 'Left'
            for k, w in ws.items():
                if k.startswith(o_) and mem(k):
                    gidx[k].remove([v.index]); t = s + k[len(o_):]
                    if t in gidx:
                        try: w0 = gidx[t].weight(v.index)
                        except RuntimeError: w0 = 0.0
                        gidx[t].add([v.index], w0 + w, 'REPLACE')
            n_ += 1
        cote[v.index] = (av, s)
bm = bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table()
coupe = []
for f in bm.faces:
    cs = {cote[v.index] for v in f.verts if v.index in cote}
    if len({c[1] for c in cs}) > 1 and all(v.index in cote for v in f.verts): coupe.append(f)
coupe = [e for e in bm.edges if all(v.index in cote for v in e.verts) and cote[e.verts[0].index][1] != cote[e.verts[1].index][1]]
bmesh.ops.delete(bm, geom=coupe, context='EDGES'); bm.to_mesh(ob.data); bm.free(); ob.data.update()
print('[fanons séparés] sommets', n_, 'faces coupées', len(coupe))
# ---- articulations hautes (coude, épaule, hanche, grasset) : la peau passe en douceur d'un os à l'autre au lieu de casser net ----
LISSE = int(os.environ.get('LISSE_ART', '60'))
if LISSE:
    P = np.zeros(len(ob.data.vertices) * 3, np.float32); ob.data.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
    gl = list(ob.vertex_groups); G = len(gl); Wm = np.zeros((len(P), G), np.float32)
    for v in ob.data.vertices:
        for g in v.groups: Wm[v.index, g.group] = g.weight
    M = np.zeros(len(P), np.float32)
    for side in ('Left', 'Right'):
        sg = 1 if tete(side + 'Arm')[0] > mid else -1
        for n, r in ((side + 'Arm', 0.15), (side + 'Shoulder', 0.11), (side + 'ForeArm', 0.12), (side + 'FrontFoot', 0.06), (side + 'HindFoot', 0.06), (side + 'UpLeg', 0.14), (side + 'Leg', 0.1)):
            if n not in arm.data.bones: continue
            c = tete(n); d = np.linalg.norm(P - c, axis=1)
            M = np.maximum(M, np.exp(-(d / (r * H)) ** 2) * (np.sign(P[:, 0] - mid) == sg))
    M = (M * 0.95)[:, None]
    E2 = np.zeros(len(ob.data.edges) * 2, np.int64); ob.data.edges.foreach_get('vertices', E2); E2 = E2.reshape(-1, 2)
    deg = np.bincount(E2.ravel(), minlength=len(P)).astype(np.float32)[:, None] + 1e-6
    for _ in range(LISSE):
        S_ = np.zeros_like(Wm); np.add.at(S_, E2[:, 0], Wm[E2[:, 1]]); np.add.at(S_, E2[:, 1], Wm[E2[:, 0]])
        Wm = Wm + M * (S_ / deg - Wm)
    Wm /= np.maximum(Wm.sum(1, keepdims=True), 1e-6)
    idx = np.where(M[:, 0] > 0.01)[0]
    for gi, g in enumerate(gl):
        col = Wm[idx, gi]
        for i, w in zip(idx, col):
            if w > 0.003: g.add([int(i)], float(w), 'REPLACE')
            else: g.remove([int(i)])
    print('[articulations adoucies]', len(idx), 'sommets,', LISSE, 'passes')
# ---- masque des crins : ce qui dépasse loin des os du cou/tête (crinière, toupet) et des os du bas des jambes (fanons) ----
P = np.zeros(len(ob.data.vertices) * 3, np.float32); ob.data.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
def dist_seg(Q, a_, b_):
    ab = b_ - a_; t = np.clip(((Q - a_) @ ab) / max(ab @ ab, 1e-9), 0, 1); return np.linalg.norm(Q - (a_ + t[:, None] * ab), axis=1)
def masque(os_, k_in, k_out):
    D = np.min([dist_seg(P, tete(n), queue_(n)) for n in os_], axis=0)
    r = np.percentile(D[D < np.percentile(D, 40)], 60)        # rayon typique de la peau autour de ces os
    return D, np.clip((D - k_in * r) / ((k_out - k_in) * r), 0, 1)
cou = [n for n in ('Neck', 'Neck1', 'Head') if n in arm.data.bones]
Dc, mc = masque(cou, 1.25, 1.9)
zone_cou = (P[:, 1] < tete('Spine3')[1] + 0.02 * H) & (P[:, 2] > tete('Spine3')[2] - 0.25 * H)
mc *= zone_cou
pieds = [n for n in arm.data.bones.keys() if ('Foot' in n or 'ToeBase' in n)]
Dp, mp = masque(pieds, 1.35, 2.2)
mp *= (P[:, 2] < z0 + 0.3 * H)
u = np.zeros(len(P)); zone = np.zeros(len(P))
# crinière : plus libre vers le bas des mèches
haut = tete('Neck1')[2] + 0.1 * H
u_c = np.clip((haut - P[:, 2]) / (0.45 * H), 0, 1) * 0.6 + 0.4
sel = mc > 0.01; u[sel] = (mc * u_c)[sel]; zone[sel] = 0.5
sel = (mp > 0.01) & (mp * 0.8 > u); u[sel] = (mp * np.clip(1 - (P[:, 2] - z0) / (0.3 * H), 0, 1))[sel]; zone[sel] = 0.95
ca = ob.data.color_attributes.new('ventData', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.c_[u, zone, np.zeros(len(P)), np.ones(len(P))].astype(np.float32).ravel())
ob.data.color_attributes.active_color = ca
print('[crins mobiles] crinière', int((zone == 0.5).sum()), 'fanons', int((zone == 0.95).sum()), 'sommets')
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('[ok] prêt :', OUT)

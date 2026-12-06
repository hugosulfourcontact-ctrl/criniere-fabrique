# Sculpte les muscles du visage (des deux côtés, symétriques selon l'axe réel de la tête) :
# joue ronde (masséter), arcade douce au-dessus de l'œil, petit creux derrière l'arcade, coussinet tendre sous l'œil, naseau évasé.
# Déplacement le long des normales avec un fondu doux. À lancer après rig.py et avant yeux.py.
# Blender -b --factory-startup -P visage.py -- <rig.blend> <côté,y,z de l'œil repéré> [force]
import bpy, sys, math, os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
BL = a[0]; MAIN = [float(v) for v in a[1].split(',')]; FORCE = float(a[2]) if len(a) > 2 else 1.0
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; arm.data.pose_position = 'REST'
body = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
me = body.data
P = np.array([v.co[:] for v in me.vertices]); H = float(P[:, 2].max() - P[:, 2].min())
me.calc_normals_split() if hasattr(me, 'calc_normals_split') else None
N = np.array([v.normal[:] for v in me.vertices])
bvh = BVHTree.FromPolygons([tuple(v) for v in P], [tuple(p.vertices) for p in me.polygons])
poll = arm.matrix_world @ arm.data.bones['Head'].head_local
head = P[(P[:, 1] < poll.y + 0.02 * H) & (P[:, 2] > poll.z - 0.28 * H)]
muz = head[np.argmin(head[:, 1])]
# plan médian de la tête
mids = []
for yy in np.linspace(poll.y - 0.02 * H, muz[1] + 0.03 * H, 10):
    for zz in np.linspace(muz[2], poll.z, 8):
        a_ = bvh.ray_cast(Vector((0.5 * H, yy, zz)), Vector((-1, 0, 0))); b_ = bvh.ray_cast(Vector((-0.5 * H, yy, zz)), Vector((1, 0, 0)))
        if a_[0] is not None and b_[0] is not None and a_[0].x - b_[0].x < 0.2 * H: mids.append(((a_[0].x + b_[0].x) / 2, yy, zz))
mids = np.array(mids); coef = np.linalg.lstsq(np.c_[mids[:, 1], mids[:, 2], np.ones(len(mids))], mids[:, 0], rcond=None)[0]
pn = np.array([1, -coef[0], -coef[1]]); pn /= np.linalg.norm(pn)
def miroir(p): d = (p[0] - (coef[0] * p[1] + coef[1] * p[2] + coef[2])) * pn[0]; return p - 2 * d * pn
s0 = int(MAIN[0]); h_ = bvh.ray_cast(Vector((s0 * 0.5 * H, MAIN[1], MAIN[2])), Vector((-s0, 0, 0)))
E = {s0: np.array(h_[0][:])}; E[-s0] = miroir(E[s0])
f = muz - (E[1] + E[-1]) / 2; f[0] = 0; f /= np.linalg.norm(f)          # vers le bout du nez
u = np.array([0, 0, 1.0]); u = u - f * u.dot(f); u /= np.linalg.norm(u)  # vers le haut de la tête
# (centre relatif à l'œil, rayon, amplitude) en fractions de la hauteur du cheval ; + = bombé, - = creux
REPERES = [
    ('joue (masséter)',   -0.075, -0.035, 0.055, +0.0075),
    ('arcade',            +0.026, -0.004, 0.020, +0.0035),
    ('creux de l\'arcade', +0.036, -0.038, 0.016, -0.0035),
    ('coussinet sous l\'œil', -0.022, +0.010, 0.015, +0.0022),
    ('crête faciale',     -0.045, +0.045, 0.030, +0.0025),
]
# touffe du toupet sculpté qui dépasse sur le côté de la tête : on retire ce qui sort de la largeur de la tête
import bmesh
ez = (E[1][2] + E[-1][2]) / 2
bm0 = bmesh.new(); bm0.from_mesh(me); bm0.verts.ensure_lookup_table()
kill = []
cote = -s0                                   # côté opposé à l'œil repéré = côté où pend la touffe
marge = float(os.environ.get('TOUFFE', '0.014')) * H
cache = {}
for v in bm0.verts:
    x, y, z = v.co
    if not (poll.y - 0.16 * H < y < poll.y + 0.01 * H and ez - 0.06 * H < z < poll.z - 0.005 * H): continue
    mx_ = coef[0] * y + coef[1] * z + coef[2]
    if (x - mx_) * cote <= 0: continue
    k = (round(y / (0.006 * H)), round(z / (0.006 * H)))
    if k not in cache:
        h = bvh.ray_cast(Vector((mx_, y, z)), Vector((cote, 0, 0)))
        cache[k] = h[0].x if h[0] is not None else None
    peau = cache[k]
    if peau is not None and (x - peau) * cote > marge: kill.append(v)
bmesh.ops.delete(bm0, geom=kill, context='VERTS')
# lambeaux isolés restés autour de la tête
bm0.verts.ensure_lookup_table(); vu = set(); lamb = []
for v in bm0.verts:
    if v in vu: continue
    st = [v]; comp = []; vu.add(v)
    while st:
        a_ = st.pop(); comp.append(a_)
        for e in a_.link_edges:
            o_ = e.other_vert(a_)
            if o_ not in vu: vu.add(o_); st.append(o_)
    if len(comp) < 400 and np.mean([c.co.y for c in comp]) < poll.y + 0.03 * H: lamb += comp
bmesh.ops.delete(bm0, geom=lamb, context='VERTS'); print('[visage] lambeaux retirés', len(lamb))
bm0.to_mesh(me); bm0.free(); me.update()
print('[visage] touffe retirée', len(kill), 'sommets')
P = np.array([v.co[:] for v in me.vertices]); N = np.array([v.normal[:] for v in me.vertices])
# affiner le maillage de la tête (plus de sommets = muscles plus doux et précis)
import bmesh
bm = bmesh.new(); bm.from_mesh(me)
ctrs = [E[1], E[-1]]
ed = [e for e in bm.edges if min(np.linalg.norm(np.array(((e.verts[0].co + e.verts[1].co) / 2)[:]) - c) for c in ctrs) < 0.16 * H]
bmesh.ops.subdivide_edges(bm, edges=ed, cuts=1, use_grid_fill=True, smooth=0.6)
bm.to_mesh(me); bm.free(); me.update()
P = np.array([v.co[:] for v in me.vertices]); N = np.array([v.normal[:] for v in me.vertices])
print('[visage] tête affinée :', len(P), 'sommets')
D = np.zeros(len(P))
R_OEIL = 0.0115 * H
for side in (1, -1):
    out = pn * side; msk = (N @ out) > 0.15
    e = E[side]; rel = P - e
    dist = np.linalg.norm(rel, axis=1); hauteur = rel @ u
    # muscles de l'œil : bourrelet d'orbite (anneau), pli de paupière supérieure, creux sous l'arcade, paupière inférieure
    anneau = np.exp(-((dist - 1.55 * R_OEIL) / (0.35 * R_OEIL)) ** 2)
    haut = np.clip(hauteur / (1.2 * R_OEIL), -1, 1)
    D += np.where(msk, anneau * (0.0022 + 0.0018 * np.clip(haut, 0, 1)) * H * FORCE, 0)
    pli = np.exp(-((dist - 1.25 * R_OEIL) / (0.18 * R_OEIL)) ** 2) * (haut > 0.15)
    D -= np.where(msk, pli * 0.0016 * H * FORCE, 0)
    creux = np.exp(-((dist - 2.3 * R_OEIL) / (0.5 * R_OEIL)) ** 2) * (haut > 0.3)
    D -= np.where(msk, creux * 0.0012 * H * FORCE, 0)
    inf = np.exp(-((dist - 1.3 * R_OEIL) / (0.3 * R_OEIL)) ** 2) * (haut < -0.2)
    D += np.where(msk, inf * 0.0012 * H * FORCE, 0)
for side in (1, -1):
    out = pn * side
    msk = (N @ out) > 0.15                                                  # seulement la face de ce côté
    for nom, du, df, r, amp in REPERES:
        c = E[side] + u * du * H + f * df * H
        d = np.linalg.norm(P - c, axis=1) / (r * H)
        w = np.clip(1 - d * d, 0, 1) ** 2
        D += np.where(msk, w * amp * H * FORCE, 0)
    # naseau : bombé doux sur le côté du bout du nez
    c = muz + u * 0.03 * H - f * 0.035 * H; hit = bvh.ray_cast(Vector((c + out * 0.3 * H).tolist()), Vector((-out).tolist()))
    if hit[0] is not None:
        d = np.linalg.norm(P - np.array(hit[0][:]), axis=1) / (0.022 * H); w = np.clip(1 - d * d, 0, 1) ** 2
        D += np.where(msk, w * 0.0035 * H * FORCE, 0)
P2 = P + N * D[:, None]
me.vertices.foreach_set('co', P2.ravel()); me.update()
print('[visage] sommets modelés', int((np.abs(D) > 1e-5).sum()), 'déplacement max', round(float(np.abs(D).max() / H * 100), 2), '%')
arm.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] visage')

# Masque de vent (attribut ventData) recalculé d'après les POIDS DES OS, pas d'après la géométrie.
# - crinière / toupet : sommets portés majoritairement par Neck/Neck1/Head ET éloignés de l'axe du cou (mèches)
# - queue : sommets portés par Tail*
# - jambes, fanons, corps : 0 (jamais de vent : sinon la peau des jambes est tirée -> angles cassés, cf. relais ChatGPT 28/11)
# Blender -b --factory-startup -P masque_vent.py -- <cheval.blend>
import bpy, sys, numpy as np
BL = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.open_mainfile(filepath=BL)
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
nom = {g.index: g.name for g in ob.vertex_groups}
P = np.array([v.co[:] for v in ob.data.vertices]); n = len(P)
wc = np.zeros(n); wq = np.zeros(n); wj = np.zeros(n)
for v in ob.data.vertices:
    for g in v.groups:
        k = nom[g.group]
        if k in ('Neck', 'Neck1', 'Head', 'Jaw'): wc[v.index] += g.weight
        elif k.startswith('Tail'): wq[v.index] += g.weight
        elif any(t in k for t in ('Arm', 'Leg', 'Foot', 'Toe', 'Shoulder')): wj[v.index] += g.weight
mw = ob.matrix_world.inverted() @ arm.matrix_world
def seg(nm):
    b = arm.data.bones[nm]; return np.array((mw @ b.head_local)[:]), np.array((mw @ b.tail_local)[:])
def dist(Q, a, b):
    ab = b - a; t = np.clip(((Q - a) @ ab) / max(ab @ ab, 1e-9), 0, 1); return np.linalg.norm(Q - (a + t[:, None] * ab), axis=1)
D = np.min([dist(P, *seg(k)) for k in ('Neck', 'Neck1', 'Head') if k in arm.data.bones], axis=0)
H = P[:, 2].max() - P[:, 2].min()
core = np.percentile(D[wc > 0.8], 35) if (wc > 0.8).sum() > 50 else 0.05 * H
crin = np.clip((wc - 0.5) / 0.4, 0, 1) * np.clip((D - 1.15 * core) / (0.8 * core), 0, 1) * (wj < 0.05)
queue = np.clip((wq - 0.3) / 0.5, 0, 1) * (wj < 0.05)
zt = P[:, 2].max(); u = np.zeros(n); zone = np.zeros(n)
s = crin > 0.01; u[s] = crin[s] * (0.45 + 0.55 * np.clip((zt - P[s, 2]) / (0.5 * H), 0, 1)); zone[s] = 0.5
s = queue > 0.01; u[s] = np.maximum(u[s], queue[s] * 0.9); zone[s] = 0.75
ca = ob.data.color_attributes.get('ventData') or ob.data.color_attributes.new('ventData', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.c_[u, zone, np.zeros(n), np.ones(n)].astype(np.float32).ravel())
ob.data.color_attributes.active_color = ca
jambe_actifs = int(((u > 0.01) & (wj > 0.05)).sum())
print('[masque vent] crinière', int((zone == 0.5).sum()), 'queue', int((zone == 0.75).sum()), 'sommets de jambe actifs', jambe_actifs)
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok]')

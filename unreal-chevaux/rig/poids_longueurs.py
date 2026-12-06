# ESSAI REJETÉ (02/12) : aggrave l'étirement, car il limite à 4 os par sommet (la vraie cause, voir export.py INFLUENCES=8). Gardé pour mémoire.
# Poids anti-étirement : recalcule les poids d'os des sommets de la zone (ventre derrière le coude, poitrail, aisselle)
# pour que, sur des images de toutes les allures, chaque arête de peau garde sa longueur de repos (allongement pénalisé),
# en restant proche des poids d'origine. Méthode locale/globale (type ARAP) : à chaque tour, cible de chaque arête =
# sa direction actuelle à la longueur de repos ; chaque sommet résout ses poids (moindres carrés, >= 0, somme 1, 4 os max).
# Exportable en GLB tel quel (ce ne sont que des poids).
# Blender -b --factory-startup -P poids_longueurs.py -- <entrée.blend> <sortie.blend> [rapport.json]
# env : ZONE_OS, SEUIL (0.15 d'allongement), ACTIONS, IMAGES (12), TOURS (12), REG (0.05), ANNEAUX (4)
import bpy, sys, os, json
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; src, dst = a[0], a[1]; rap = a[2] if len(a) > 2 else os.path.splitext(dst)[0] + '_poids.json'
bpy.ops.wm.open_mainfile(filepath=src); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; me = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
ZONE_OS = os.environ.get('ZONE_OS', 'Spine,Spine1,Spine2,Spine3,LeftShoulder,LeftArm,LeftForeArm,RightShoulder,RightArm,RightForeArm,Hips,LeftUpLeg,RightUpLeg').split(',')
SEUIL = float(os.environ.get('SEUIL', 0.15)); ACTIONS = os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(',')
NIMG = int(os.environ.get('IMAGES', 12)); TOURS = int(os.environ.get('TOURS', 12)); REG = float(os.environ.get('REG', 0.05)); ANN = int(os.environ.get('ANNEAUX', 4))
V = len(me.data.vertices); R = np.array([v.co for v in me.data.vertices]); E = np.array([e.vertices for e in me.data.edges]); L0 = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)
bones = [b.name for b in arm.data.bones if b.use_deform]; bi = {n: i for i, n in enumerate(bones)}; B = len(bones)
gn = {g.index: g.name for g in me.vertex_groups}; W = np.zeros((V, B))
for v in me.data.vertices:
    for g in v.groups:
        if gn.get(g.group) in bi: W[v.index, bi[gn[g.group]]] = g.weight
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
poses = []
for an in ACTIONS:
    f0, f1 = bpy.data.actions[an].frame_range; poses += [(an, f0 + (f1 - f0) * k / NIMG) for k in range(NIMG)]
F = len(poses); Ma = arm.matrix_world; Mo = me.matrix_world; Mi = Mo.inverted() @ Ma
Ms = np.zeros((F, B, 3, 4)); P0 = np.zeros((F, V, 3))
for k, (an, f) in enumerate(poses):
    arm.animation_data.action = bpy.data.actions[an]; sc.frame_set(int(f), subframe=f - int(f))
    for n, i in bi.items():
        pb = arm.pose.bones[n]; Ms[k, i] = np.array(Mi @ pb.matrix @ pb.bone.matrix_local.inverted() @ Ma.inverted() @ Mo)[:3]
    ev = me.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P0[k] = co.reshape(V, 3)
def allong(P):
    r = np.linalg.norm(P[:, E[:, 0]] - P[:, E[:, 1]], axis=2) / L0 - 1
    m = r.max(0); e = np.zeros(V); np.maximum.at(e, E[:, 0], m); np.maximum.at(e, E[:, 1], m); return e
e0 = allong(P0)
dom = W.argmax(1); zos = np.isin(dom, [bi[n] for n in ZONE_OS if n in bi])
m = ((e0 > SEUIL) & zos).astype(float)
for _ in range(ANN):
    m2 = m.copy(); np.maximum.at(m2, E[:, 0], m[E[:, 1]] * 0.8); np.maximum.at(m2, E[:, 1], m[E[:, 0]] * 0.8); m = m2
m *= zos; Z = np.where(m > 0.05)[0]; print('[zone] %d sommets' % len(Z))
nb = [[] for _ in range(V)]
for x, y in E: nb[x].append(y); nb[y].append(x)
def proj(v):
    u = np.sort(v)[::-1]; c = np.cumsum(u) - 1; k = np.arange(1, len(v) + 1); r = np.where(u - c / k > 0)[0][-1]; return np.maximum(v - c[r] / (r + 1), 0)
def simplexe_ls(A, b, x0, it=60):
    AtA = A.T @ A; Atb = A.T @ b; Lp = np.linalg.eigvalsh(AtA).max() + 1e-12; x = x0.copy(); y = x.copy(); t = 1
    for _ in range(it):
        xn = proj(y - (AtA @ y - Atb) / Lp); tn = (1 + np.sqrt(1 + 4 * t * t)) / 2; y = xn + (t - 1) / tn * (xn - x); x, t = xn, tn
    return x
Rh = np.c_[R, np.ones(V)]
cand = {}
for i in Z:
    c = set(np.where(W[i] > 1e-4)[0])
    for y in nb[i]: c |= set(np.where(W[y] > 0.05)[0])
    cand[i] = sorted(c, key=lambda j: -W[i, j])[:8]
Ai = {i: np.einsum('fjab,b->fja', Ms[:, cand[i]], Rh[i]) for i in Z}  # (F, k, 3)
Wn = W.copy(); P = P0.copy(); s = np.sqrt(REG * F)
for tour in range(TOURS):
    for i in Z:
        ns = nb[i]; A = Ai[i]; k = len(cand[i])
        # cible : p_i = p_n + L0 * direction actuelle (n -> i), pour chaque voisin n et image f ; allongement seul pénalisé
        d = P[:, i][:, None] - P[:, ns]; L = np.linalg.norm(d, axis=2, keepdims=True) + 1e-12
        l0 = np.linalg.norm(R[i] - R[ns], axis=1)[None, :, None]
        tgt = P[:, ns] + d / L * np.minimum(L, l0)            # (F, n, 3)
        rows = np.repeat(A[:, None], len(ns), 1).transpose(0, 1, 3, 2).reshape(-1, k)   # (F*n*3, k)
        b = tgt.reshape(-1); scale = np.sqrt(len(ns))
        A2 = np.r_[rows, s * scale * np.eye(k)]; b2 = np.r_[b, s * scale * W[i, cand[i]]]
        x = simplexe_ls(A2, b2, Wn[i, cand[i]] / max(Wn[i, cand[i]].sum(), 1e-9))
        if (x > 1e-4).sum() > 4:
            keep = np.argsort(-x)[:4]; x2 = simplexe_ls(A2[:, keep], b2, x[keep] / x[keep].sum()); x = np.zeros(k); x[keep] = x2
        w = np.zeros(B); w[cand[i]] = x; Wn[i] = m[i] * w + (1 - m[i]) * W[i]
        o = np.argsort(-Wn[i]); Wn[i, o[4:]] = 0; Wn[i] /= Wn[i].sum()
        P[:, i] = np.einsum('fka,k->fa', A, Wn[i, cand[i]])
    e = allong(P); print('[tour %d] zone allongement p99 %.3f p99.9 %.3f  >seuil %d' % (tour, np.percentile(e[Z], 99), np.percentile(e[Z], 99.9), (e[Z] > SEUIL).sum()), flush=True)
for j, n in enumerate(bones):
    g = me.vertex_groups.get(n)
    if g is None:
        if not (Wn[Z, j] > 1e-6).any(): continue
        g = me.vertex_groups.new(name=n)
    rm = [int(i) for i in Z if Wn[i, j] <= 1e-6]
    if rm: g.remove(rm)
    for i in Z:
        if Wn[i, j] > 1e-6: g.add([int(i)], float(Wn[i, j]), 'REPLACE')
P1 = np.zeros_like(P0)
for k, (an, f) in enumerate(poses):
    arm.animation_data.action = bpy.data.actions[an]; sc.frame_set(int(f), subframe=f - int(f))
    ev = me.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P1[k] = co.reshape(V, 3)
e1 = allong(P1); dep = np.linalg.norm(P1 - P0, axis=2).max(0)
res = {}
for t, e in [('avant', e0), ('apres', e1)]:
    res[t] = {'zone_p99': float(np.percentile(e[Z], 99)), 'zone_p999': float(np.percentile(e[Z], 99.9)), 'zone_sup_seuil': int((e[Z] > SEUIL).sum()), 'tout_p99': float(np.percentile(e, 99)), 'tout_p999': float(np.percentile(e, 99.9))}
    print('[%s] %s' % (t, {k: round(v, 3) for k, v in res[t].items()}))
print('[déplacement de la peau] médiane %.1f mm  max %.1f mm' % (1000 * np.median(dep[Z]), 1000 * dep[Z].max()))
bpy.ops.wm.save_as_mainfile(filepath=dst)
json.dump({'entree': src, 'zone': int(len(Z)), 'poses': F, **res, 'deplacement_max_mm': float(1000 * dep[Z].max())}, open(rap, 'w'), indent=1)
print('[écrit]', dst)

# ESSAI REJETÉ (02/12) : aggrave l'étirement, car il limite à 4 os par sommet (la vraie cause, voir export.py INFLUENCES=8). Gardé pour mémoire.
# Poids correctifs (méthode « ajustement des poids sur une cible lissée ») : supprime l'étirement de la peau aux plis
# (coude, aisselle, poitrail, grasset) sans modificateur, donc exportable en GLB tel quel.
#  1) pose le cheval sur des images prises dans toutes les allures et mesure l'étirement de chaque arête ;
#  2) calcule la peau « idéale » avec un lissage correctif Blender (Corrective Smooth, qui garde la forme de repos) ;
#  3) pour chaque sommet de la zone étirée, recalcule ses 4 poids d'os (moindres carrés positifs, somme 1)
#     pour que la peau skinnée suive cette peau idéale sur toutes les images ;
#  4) re-mesure et écrit un rapport.
# Blender -b --factory-startup -P poids_correctifs.py -- <entrée.blend> <sortie.blend> [rapport.json]
# Réglages (env) : ACTIONS (Walk,Trot,Canter,Gallop,TossHead), IMAGES (16 par action), SEUIL (0.12 = 12 % d'étirement),
#                  ITER_CS (12), REG (0.02 = attache aux poids d'origine), ZONE_OS (os autorisés, défaut : épaules, bras, cuisses, tronc)
import bpy, sys, os, json
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
src, dst = a[0], a[1]; rap = a[2] if len(a) > 2 else os.path.splitext(dst)[0] + '_poids.json'
bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; me = next(o for o in bpy.data.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers))
ACTIONS = os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop,TossHead').split(',')
NIMG = int(os.environ.get('IMAGES', 16)); SEUIL = float(os.environ.get('SEUIL', 0.12))
ITER_CS = int(os.environ.get('ITER_CS', 12)); REG = float(os.environ.get('REG', 0.02))
ZONE_OS = set(os.environ.get('ZONE_OS', 'Spine,Spine1,Spine2,Spine3,Hips,Neck,LeftShoulder,LeftArm,LeftForeArm,RightShoulder,RightArm,RightForeArm,LeftUpLeg,LeftLeg,RightUpLeg,RightLeg').split(','))
V = len(me.data.vertices)
R = np.array([v.co for v in me.data.vertices], np.float64)
E = np.array([e.vertices for e in me.data.edges], np.int64)
L0 = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1); okE = L0 > 1e-6
# poids actuels (groupes = os)
gn = {g.index: g.name for g in me.vertex_groups}
bones = [b.name for b in arm.data.bones if b.use_deform]; bi = {n: i for i, n in enumerate(bones)}
W = np.zeros((V, len(bones)))
for v in me.data.vertices:
    for g in v.groups:
        n = gn.get(g.group)
        if n in bi: W[v.index, bi[n]] = g.weight
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
# images échantillonnées
poses = []
for an in ACTIONS:
    ac = bpy.data.actions.get(an)
    if not ac: continue
    f0, f1 = ac.frame_range; poses += [(an, f0 + (f1 - f0) * k / NIMG) for k in range(NIMG)]
arm.animation_data_create()
Mo = me.matrix_world; Ma = arm.matrix_world; Mi = Mo.inverted() @ Ma
def matrices():
    out = np.zeros((len(bones), 4, 4))
    for n, i in bi.items():
        pb = arm.pose.bones[n]; out[i] = np.array(Mi @ pb.matrix @ pb.bone.matrix_local.inverted() @ Ma.inverted() @ Mo)
    return out
def evaluer(avec_cs):
    cs = me.modifiers.get('CS_tmp')
    if cs: cs.show_viewport = avec_cs
    P, Ms = [], []
    for an, f in poses:
        arm.animation_data.action = bpy.data.actions[an]; sc.frame_set(int(f), subframe=f - int(f))
        dg = bpy.context.evaluated_depsgraph_get(); ev = me.evaluated_get(dg)
        co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P.append(co.reshape(V, 3)); Ms.append(matrices())
    return np.array(P), np.array(Ms)
def lbs(Wm, Ms):
    Rh = np.c_[R, np.ones(V)]
    # (F, B, V, 3) trop gros : on accumule os par os
    out = np.zeros((len(Ms), V, 3))
    for j in range(len(bones)):
        w = Wm[:, j]; s = w > 1e-6
        if not s.any(): continue
        out[:, s] += w[s, None] * np.einsum('fab,vb->fva', Ms[:, j, :3, :], Rh[s])
    return out
def etirement(P):
    L = np.linalg.norm(P[:, E[:, 0]] - P[:, E[:, 1]], axis=2)
    r = np.abs(L[:, okE] / L0[okE] - 1).max(0)
    ev = np.zeros(V); np.maximum.at(ev, E[okE, 0], r); np.maximum.at(ev, E[okE, 1], r)
    return ev, r
def resume(ev, r, tag):
    if 'Z' in globals():
        print('   [%s] zone : sommets p99 %.3f  p99.9 %.3f  >seuil %d' % (tag, np.percentile(ev[Z], 99), np.percentile(ev[Z], 99.9), int((ev[Z] > SEUIL).sum())))
    dom = W.argmax(1); par = {}
    for j, n in enumerate(bones):
        s = dom == j
        if s.any(): par[n] = {'p99': round(float(np.percentile(ev[s], 99)), 3), 'max': round(float(ev[s].max()), 3), 'sommets>seuil': int((ev[s] > SEUIL).sum())}
    t = {'aretes_p99': round(float(np.percentile(r, 99)), 4), 'aretes_p999': round(float(np.percentile(r, 99.9)), 4), 'aretes>seuil': int((r > SEUIL).sum()), 'sommets>seuil': int((ev > SEUIL).sum()), 'par_os': par}
    print('[%s] arêtes p99 %.3f  p99.9 %.3f  arêtes>%.0f%% %d  sommets>seuil %d' % (tag, t['aretes_p99'], t['aretes_p999'], 100 * SEUIL, t['aretes>seuil'], t['sommets>seuil']))
    return t
P0, Ms = evaluer(False)
err_lbs = np.abs(lbs(W, Ms) - P0).max(); print('[contrôle] écart skinning maison / Blender : %.2e m' % err_lbs)
ev0, r0 = etirement(P0); avant = resume(ev0, r0, 'avant')
# zone à corriger : sommets étirés dont l'os dominant est dans ZONE_OS, élargie de 3 anneaux, masque progressif
dom = W.argmax(1); zone_os = np.isin(dom, [bi[n] for n in ZONE_OS if n in bi])
m = ((ev0 > SEUIL) & zone_os).astype(np.float64)
adj = [[] for _ in range(V)]
for x, y in E: adj[x].append(y); adj[y].append(x)
for _ in range(3):
    m2 = m.copy()
    for x, y in E: m2[x] = max(m2[x], m[y] * 0.75); m2[y] = max(m2[y], m[x] * 0.75)
    m = m2
m *= zone_os
Z = np.where(m > 0.05)[0]; print('[zone] %d sommets' % len(Z))
resume(ev0, r0, 'avant')
# cible : Corrective Smooth sur la zone
vg = me.vertex_groups.new(name='CS_zone')
for i in Z: vg.add([int(i)], float(m[i]), 'REPLACE')
cs = me.modifiers.new('CS_tmp', 'CORRECTIVE_SMOOTH'); cs.vertex_group = 'CS_zone'; cs.iterations = ITER_CS; cs.factor = float(os.environ.get('CS_FACTEUR', 0.5))
cs.smooth_type = os.environ.get('CS_TYPE', 'SIMPLE'); cs.rest_source = os.environ.get('CS_REST', 'BIND')
if cs.rest_source == 'BIND':
    arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); ov = {'object': me, 'active_object': me}
    with bpy.context.temp_override(**ov): bpy.ops.object.correctivesmooth_bind(modifier='CS_tmp')
    arm.data.pose_position = 'POSE'; cs.use_only_smooth = False
T, _ = evaluer(True)
evT, rT = etirement(T); cible = resume(evT, rT, 'cible lissée')
me.modifiers.remove(cs); me.vertex_groups.remove(vg)
# ajustement des poids sommet par sommet (moindres carrés positifs, somme 1, attache REG aux poids d'origine)
def nnls(A, b, it=200):
    # projeté sur le simplexe par gradient accéléré (petits systèmes : <= 8 inconnues)
    n = A.shape[1]; x = np.full(n, 1.0 / n); AtA = A.T @ A; Atb = A.T @ b; Lp = np.linalg.eigvalsh(AtA).max() + 1e-12; y = x.copy(); t = 1
    def proj(v):
        u = np.sort(v)[::-1]; c = np.cumsum(u) - 1; k = np.arange(1, len(v) + 1); r = np.where(u - c / k > 0)[0][-1]; return np.maximum(v - c[r] / (r + 1), 0)
    for _ in range(it):
        xn = proj(y - (AtA @ y - Atb) / Lp); tn = (1 + np.sqrt(1 + 4 * t * t)) / 2; y = xn + (t - 1) / tn * (xn - x); x, t = xn, tn
    return x
Wn = W.copy(); Rh = np.c_[R, np.ones(V)]; F = len(poses)
for i in Z:
    cand = set(np.where(W[i] > 1e-4)[0])
    for y in adj[i]: cand |= set(np.where(W[y] > 0.05)[0])
    cand = sorted(cand, key=lambda j: -W[i, j] - 0.01 * sum(W[y, j] for y in adj[i]))[:8]
    A = np.stack([np.einsum('fab,b->fa', Ms[:, j, :3, :], Rh[i]).ravel() for j in cand], 1)
    b = T[:, i].ravel(); s = np.sqrt(REG * F)
    A2 = np.r_[A, s * np.eye(len(cand))]; b2 = np.r_[b, s * W[i, cand]]
    x = nnls(A2, b2)
    if (x > 1e-4).sum() > 4:  # garde 4 os, ré-ajuste
        keep = np.argsort(-x)[:4]; cand = [cand[k] for k in keep]; x = nnls(A2[:, keep], b2)
    w = np.zeros(len(bones)); w[cand] = x; w /= max(w.sum(), 1e-9)
    Wn[i] = m[i] * w + (1 - m[i]) * W[i]
# limite à 4 os partout dans la zone
for i in Z:
    o = np.argsort(-Wn[i]); Wn[i, o[4:]] = 0; Wn[i] /= Wn[i].sum()
P1 = lbs(Wn, Ms); ev1, r1 = etirement(P1); apres = resume(ev1, r1, 'après (calcul)')
ecart = np.linalg.norm(P1 - T, axis=2).max(0)[Z]; print('[écart à la cible] médiane %.1f mm, max %.1f mm' % (1000 * np.median(ecart), 1000 * ecart.max()))
# écrit les poids
for j, n in enumerate(bones):
    g = me.vertex_groups.get(n) or me.vertex_groups.new(name=n)
    rm = [int(i) for i in Z if Wn[i, j] <= 1e-6 and W[i, j] > 0]
    if rm: g.remove(rm)
    for i in Z:
        if Wn[i, j] > 1e-6: g.add([int(i)], float(Wn[i, j]), 'REPLACE')
P2, _ = evaluer(False); ev2, r2 = etirement(P2); verif = resume(ev2, r2, 'après (Blender)')
bpy.ops.wm.save_as_mainfile(filepath=dst)
json.dump({'entree': src, 'sortie': dst, 'poses': len(poses), 'zone_sommets': int(len(Z)), 'controle_lbs_m': float(err_lbs),
           'avant': avant, 'cible': cible, 'apres': verif}, open(rap, 'w'), ensure_ascii=False, indent=1)
print('[poids correctifs] écrit', dst, rap)

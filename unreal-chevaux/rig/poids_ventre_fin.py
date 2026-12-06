# Poids de peau du ventre « fins » (Blender, sans interface) : au lieu d'un report brutal cuisse -> colonne, on RÉSOUT un champ de poids
# lisse (interpolation harmonique = chaque sommet prend la moyenne de ses voisins, comme une membrane tendue) dans la zone du ventre :
#  - fixés : la jambe elle-même (près de l'axe de l'os Arm / UpLeg) garde ses poids d'origine ; le dos et les flancs hauts gardent les leurs ;
#  - fixés : la ligne du dessous du ventre (milieu, sous le tronc) = poids de colonne (Spine/Spine1/Spine2/Hips selon la position) ;
#  - libres : tout le reste du ventre et des flancs bas -> la peau passe en douceur de la jambe au ventre, sans pli ni étirement brusque.
# Ensuite : 8 os max par sommet, normalisation, mélange avec l'original (FORCE).
# Blender -b --factory-startup -P poids_ventre_fin.py -- <entrée.blend> <sortie.blend>   env : FORCE (1.0), ITER (600), R_JAMBE (0.12 m), LARGEUR_MILIEU (0.06 m)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0])
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
FORCE = float(os.environ.get('FORCE', 1.0)); IT = int(os.environ.get('ITER', 600)); RJ = float(os.environ.get('R_JAMBE', 0.12)); LM = float(os.environ.get('LARGEUR_MILIEU', 0.06))
mw = ob.matrix_world.inverted() @ arm.matrix_world
tete = lambda n: np.array((mw @ arm.data.bones[n].head_local)[:])
n = len(ob.data.vertices); P = np.array([v.co[:] for v in ob.data.vertices]); nom = [g.name for g in ob.vertex_groups]; gi = {k: i for i, k in enumerate(nom)}
W = np.zeros((n, len(nom)), np.float32)
for v in ob.data.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
ven = np.zeros(n * 4, np.float32); ob.data.color_attributes['ventData'].data.foreach_get('color', ven); crin = ven.reshape(n, 4)[:, 0] > 0.01
x, y, z = P[:, 0], P[:, 1], P[:, 2]
ya, yh = tete('LeftForeArm')[1], tete('LeftLeg')[1]; zdos = tete('Spine1')[2]
def dseg(Q, a0, b0):
    ab = b0 - a0; t = np.clip(((Q - a0) @ ab) / (ab @ ab), 0, 1); return np.linalg.norm(Q - (a0 + t[:, None] * ab), axis=1)
dj = np.min([dseg(P, tete(b1), tete(b2)) for b1, b2 in (('LeftUpLeg', 'LeftLeg'), ('RightUpLeg', 'RightLeg'), ('LeftArm', 'LeftForeArm'), ('RightArm', 'RightForeArm'))], 0)
# zone libre : tronc entre coude et grasset, sous le milieu du flanc, hors crins, loin des jambes
yl0, yl1 = min(ya, yh) - 0.02, max(ya, yh) + 0.02
zone = (~crin) & (y > yl0) & (y < yl1) & (z > 0.55) & (z < zdos - float(os.environ.get('ZHAUT', 0.25)))
jambe = dj < RJ
libre = zone & ~jambe
# ligne du dessous : bas du tronc au milieu -> colonne
zmin_y = {}
milieu = libre & (np.abs(x) < LM)
bas = np.zeros(n, bool)
if milieu.any():
    q = np.digitize(y[milieu], np.linspace(yl0, yl1, 24)); idx = np.where(milieu)[0]
    for b in np.unique(q):
        ii = idx[q == b]; zb = z[ii].min(); bas[ii[z[ii] < zb + 0.03]] = True
col = [k for k in ('Spine3', 'Spine2', 'Spine1', 'Spine', 'Hips') if k in gi]
cy = np.array([tete(k)[1] for k in col]); o = np.argsort(cy); col = [col[i] for i in o]; cy = cy[o]
T = np.zeros((n, len(nom)), np.float32)
for i, k in enumerate(col):
    lo = cy[i - 1] if i else -9; hi = cy[i + 1] if i < len(col) - 1 else 9
    up = np.clip((y - lo) / max(cy[i] - lo, 1e-3), 0, 1) if i else np.ones(n); dn = np.clip((hi - y) / max(hi - cy[i], 1e-3), 0, 1) if i < len(col) - 1 else np.ones(n)
    T[:, gi[k]] = np.minimum(up, dn)
T /= np.maximum(T.sum(1, keepdims=True), 1e-6)
fixe = ~libre | bas
W0 = W.copy(); X = W.copy(); X[bas] = T[bas]
E = np.array([e.vertices for e in ob.data.edges]); deg = np.zeros(n); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
L = np.where(libre & ~bas)[0]
cols = np.where((W0[zone].sum(0) > 1e-3) | (T[bas].sum(0) > 1e-3))[0]       # seulement les os présents dans la zone
Xc = X[:, cols]
for it in range(IT):
    acc = np.zeros_like(Xc); np.add.at(acc, E[:, 0], Xc[E[:, 1]]); np.add.at(acc, E[:, 1], Xc[E[:, 0]])
    Xc[L] = acc[L] / np.maximum(deg[L], 1)[:, None]
X[:, cols] = Xc
# LISSE_BORD : le changement de poids (nouveau - ancien) est lissé sur une bande autour de la zone, pour qu'il n'y ait pas de cassure à la frontière jambe/ventre
NB = int(os.environ.get('LISSE_BORD', 0))
if NB:
    Dl = np.zeros_like(W0); Dl[libre] = X[libre] - W0[libre]; Dl[bas] = X[bas] - W0[bas]
    bande = libre.copy()
    for _ in range(NB):
        nb = bande.copy(); nb[E[bande[E[:, 0]], 1]] = True; nb[E[bande[E[:, 1]], 0]] = True; bande = nb & ~crin
    for _ in range(NB * 2):
        acc = np.zeros_like(Dl); np.add.at(acc, E[:, 0], Dl[E[:, 1]]); np.add.at(acc, E[:, 1], Dl[E[:, 0]])
        Dl[bande] = 0.5 * Dl[bande] + 0.5 * acc[bande] / np.maximum(deg[bande], 1)[:, None]
    X = W0 + Dl; X = np.clip(X, 0, None); libre = bande
# mélange, 8 os max, normalisation
W2 = W0.copy(); W2[libre] = (1 - FORCE) * W0[libre] + FORCE * X[libre]; W2[bas] = (1 - FORCE) * W0[bas] + FORCE * X[bas]
for i in np.where(libre)[0]:
    r = W2[i]; k = np.argsort(r)[::-1]; r[k[8:]] = 0; r[r < 0.005] = 0; s = r.sum(); W2[i] = r / s if s > 0 else W0[i]
ch = np.where(np.abs(W2 - W0).max(1) > 1e-4)[0]
jm = [gi[k] for k in ('LeftUpLeg', 'RightUpLeg', 'LeftArm', 'RightArm') if k in gi]
print('[ventre fin] zone libre %d sommets, ligne du dessous %d, modifiés %d ; part cuisses/bras sur la ligne du dessous %.0f %% -> %.0f %%' % (
    libre.sum(), bas.sum(), len(ch), 100 * W0[bas][:, jm].sum(1).mean(), 100 * W2[bas][:, jm].sum(1).mean()))
for j, k in enumerate(nom):
    g = ob.vertex_groups[k]; c = ch[np.abs(W2[ch, j] - W0[ch, j]) > 1e-5]
    for i in c:
        if W2[i, j] > 1e-5: g.add([int(i)], float(W2[i, j]), 'REPLACE')
        else: g.remove([int(i)])
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

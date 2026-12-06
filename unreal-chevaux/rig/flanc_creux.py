# Comble le creux de flanc devant le grasset (des deux côtés), sans toucher aux détails fins (selle, chaînettes).
# Repère automatiquement le creux le plus profond dans la zone flanc/grasset, puis remplit vers une surface très lissée
# (remplissage d'un seul côté : les reliefs restent), avec un fondu en ellipsoïde autour du creux.
# Blender -b --factory-startup -P flanc_creux.py -- <entree.blend> <sortie.blend>   (FORCE, RAYON en m)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
FORCE = float(os.environ.get('FORCE', '1.0')); RAY = float(os.environ.get('RAYON', '0.16'))
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
me = ob.data; n = len(me.vertices)
P = np.zeros(n * 3); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
Nm = np.zeros(n * 3); me.vertices.foreach_get('normal', Nm); Nm = Nm.reshape(-1, 3)
E = np.zeros(len(me.edges) * 2, int); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2)
deg = np.bincount(E.ravel(), minlength=n).astype(float); deg[deg == 0] = 1
def moy(X):
    S = np.zeros_like(X); np.add.at(S, E[:, 0], X[E[:, 1]]); np.add.at(S, E[:, 1], X[E[:, 0]]); return S / deg[:, None]
B = lambda k: np.array((arm.matrix_world @ arm.data.bones[k].head_local)[:])
gr = B('LeftLeg'); x, y, z = P.T
# détails fins protégés
Q = P.copy()
for _ in range(6): Q += 0.5 * (moy(Q) - Q)
pd = (np.linalg.norm(P - Q, axis=1) > 0.0085).astype(float)
for _ in range(2): pd = np.maximum(pd, (moy(pd[:, None])[:, 0] > 0.34).astype(float))
# surface très lissée et profondeur des creux
Ps = P.copy()
for _ in range(150): Ps += 0.5 * (moy(Ps) - Ps)
Nn = moy(Nm); Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-9)
d = np.maximum(((Ps - P) * Nn).sum(1), 0)
zone = (y > gr[1] - 0.35) & (y < gr[1] + 0.08) & (z > gr[2] + float(os.environ.get("ZBAS", "0.02"))) & (z < gr[2] + float(os.environ.get("ZHAUT", "0.40"))) & (np.abs(x) > 0.08) & (pd < 0.5)
total = np.zeros(n)
for cote in (1, -1):
    s = zone & (np.sign(x) == cote)
    if s.sum() < 20: continue
    i = np.where(s)[0][np.argmax((d * s)[s])]; c = P[i]
    print('[creux] côté', cote, 'centre', np.round(c, 3), 'profondeur %.1f cm' % (100 * d[i]))
    r = np.linalg.norm((P - c) / np.array([RAY * 0.8, RAY * 1.2, RAY]), axis=1)
    f = np.clip(1 - r, 0, 1) ** 1.5
    total = np.maximum(total, f)
M = FORCE * total * (1 - pd)
for _ in range(4): M = 0.5 * M + 0.5 * moy(M[:, None])[:, 0]
P = P + (M * d)[:, None] * Nn
for _ in range(8):
    for lam in (0.5, -0.53): P += lam * np.clip(M * 1.2, 0, 1)[:, None] * (moy(P) - P)
me.vertices.foreach_set('co', P.ravel()); me.update()
print('[ok] creux comblés, sommets touchés', int((M > 0.05).sum()))
bpy.ops.wm.save_as_mainfile(filepath=a[1])

# Peau étirée : là où les arêtes s'allongent le plus pendant les allures (mesuré sur le maillage déformé, plusieurs images par allure),
# les poids de peau sont lissés avec leurs voisins (moyenne pondérée, ITER passes, zone élargie de DILATE anneaux), 8 os max, normalisés.
# Seuls les sommets fautifs et leur voisinage changent ; les crins (ventData) ne sont pas touchés.
# Blender -b --factory-startup -P lisser_poids.py -- <entrée.blend> <sortie.blend>   env : SEUIL (2.5 = arête 2,5x plus longue qu'au repos), ITER (12), DILATE (3)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
SEUIL = float(os.environ.get('SEUIL', 2.5)); IT = int(os.environ.get('ITER', 12)); DIL = int(os.environ.get('DILATE', 3))
V = len(ob.data.vertices); R = np.array([v.co for v in ob.data.vertices]); E = np.array([e.vertices for e in ob.data.edges]); L0 = np.maximum(np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1), 1e-6)
crin = np.zeros(V, bool)
if 'ventData' in ob.data.color_attributes:
    c = np.zeros(V * 4, np.float32); ob.data.color_attributes['ventData'].data.foreach_get('color', c); crin = c.reshape(V, 4)[:, 0] > 0.01
fautif = np.zeros(V, bool)
for act in ('Walk', 'Trot', 'Canter', 'Gallop'):
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range)
    for f in np.linspace(f0, f1 - 1, 10).astype(int):
        sc.frame_set(int(f)); ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P = co.reshape(V, 3)
        r = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1) / L0; m = r > SEUIL; fautif[E[m, 0]] = True; fautif[E[m, 1]] = True
zone = fautif.copy()
for _ in range(DIL): z2 = zone.copy(); z2[E[zone[E[:, 0]], 1]] = True; z2[E[zone[E[:, 1]], 0]] = True; zone = z2
zone &= ~crin
nom = [g.name for g in ob.vertex_groups]; W = np.zeros((V, len(nom)), np.float32)
for v in ob.data.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
W0 = W.copy(); deg = np.zeros(V); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1); iz = np.where(zone)[0]
for _ in range(IT):
    acc = np.zeros_like(W); np.add.at(acc, E[:, 0], W[E[:, 1]]); np.add.at(acc, E[:, 1], W[E[:, 0]])
    W[iz] = 0.5 * W[iz] + 0.5 * acc[iz] / np.maximum(deg[iz], 1)[:, None]
for i in iz:
    r_ = W[i]; k = np.argsort(r_)[::-1]; r_[k[8:]] = 0; r_[r_ < 0.005] = 0; s_ = r_.sum(); W[i] = r_ / s_ if s_ > 0 else W0[i]
ch = iz[np.abs(W[iz] - W0[iz]).max(1) > 1e-4]
for j, k in enumerate(nom):
    g = ob.vertex_groups[k]; c_ = ch[np.abs(W[ch, j] - W0[ch, j]) > 1e-5]
    for i in c_:
        if W[i, j] > 1e-5: g.add([int(i)], float(W[i, j]), 'REPLACE')
        else: g.remove([int(i)])
print('[lisser poids] sommets fautifs %d, zone lissée %d, modifiés %d' % (fautif.sum(), zone.sum(), len(ch)))
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

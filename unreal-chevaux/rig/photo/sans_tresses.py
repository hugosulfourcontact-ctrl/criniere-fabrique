# Efface le relief des tresses (ou tout motif sculpté) dans la crinière du modèle : les sommets de crins de l'encolure/toupet
# (masque ventData, au-dessus du garrot) sont lissés vers leur forme moyenne (laplacien, ITER passes) ; le bord de la zone reste fixe,
# le volume global est gardé (retour partiel vers la normale). Le reste du cheval ne bouge pas.
# Blender -b --factory-startup -P photo/sans_tresses.py -- <entrée.blend> <sortie.blend>   env : ITER (40), FORCE (1.0)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
IT = int(os.environ.get('ITER', 40)); FO = float(os.environ.get('FORCE', 1.0))
V = len(ob.data.vertices); P = np.array([v.co[:] for v in ob.data.vertices]); E = np.array([e.vertices for e in ob.data.edges])
ven = np.zeros(V * 4, np.float32); ob.data.color_attributes['ventData'].data.foreach_get('color', ven); vd = ven.reshape(V, 4)
nom = {g.index: g.name for g in ob.vertex_groups}
cou = np.array([sum(g.weight for g in v.groups if nom[g.group] in ('Neck', 'Neck1', 'Head', 'Spine3')) for v in ob.data.vertices])
crin = (vd[:, 0] > 0.01) & (vd[:, 1] > 0.35) & (vd[:, 1] < 0.65) & (cou > 0.5)      # crinière (pas la queue : G ~0,83)
deg = np.zeros(V); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
X = P.copy(); idx = np.where(crin)[0]
for _ in range(IT):
    acc = np.zeros_like(X); np.add.at(acc, E[:, 0], X[E[:, 1]]); np.add.at(acc, E[:, 1], X[E[:, 0]])
    X[idx] = 0.5 * X[idx] + 0.5 * acc[idx] / np.maximum(deg[idx], 1)[:, None]
# garder le volume : le lissage fait rétrécir -> on rend la moitié du déplacement le long de la normale d'origine
nr = np.array([v.normal[:] for v in ob.data.vertices]); D = X - P; dn = np.einsum('ij,ij->i', D, nr)
X[idx] = P[idx] + FO * (D[idx] - 0.6 * dn[idx][:, None] * nr[idx])
ob.data.vertices.foreach_set('co', X.astype(np.float32).ravel()); ob.data.update()
print('[sans tresses] %d sommets de crinière lissés, déplacement médian %.1f mm, max %.1f mm' % (len(idx), 1000 * np.median(np.linalg.norm(X[idx] - P[idx], axis=1)), 1000 * np.linalg.norm(X[idx] - P[idx], axis=1).max()))
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

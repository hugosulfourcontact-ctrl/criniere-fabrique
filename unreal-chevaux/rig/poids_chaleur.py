# ESSAI REJETÉ (02/12) : aggrave l'étirement, car il limite à 4 os par sommet (la vraie cause, voir export.py INFLUENCES=8). Gardé pour mémoire.
# Essai : poids automatiques « chaleur » (bone heat) de Blender sur une zone (poitrail/aisselle), mélangés aux poids Rodin par masque.
# Mesure l'étirement avant/après sur les allures (même métrique que poids_correctifs.py).
# Blender -b --factory-startup -P poids_chaleur.py -- <entrée.blend> <sortie.blend>
# env : ZONE_OS, SEUIL (0.12), ACTIONS, IMAGES, MELANGE (1.0)
import bpy, sys, os
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; src, dst = a[0], a[1]
bpy.ops.wm.open_mainfile(filepath=src); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; me = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
ZONE_OS = os.environ.get('ZONE_OS', 'Spine2,Spine3,LeftShoulder,LeftArm,RightShoulder,RightArm').split(',')
SEUIL = float(os.environ.get('SEUIL', 0.12)); ACTIONS = os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(','); NIMG = int(os.environ.get('IMAGES', 12))
MEL = float(os.environ.get('MELANGE', 1.0))
V = len(me.data.vertices); R = np.array([v.co for v in me.data.vertices]); E = np.array([e.vertices for e in me.data.edges]); L0 = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)
poses = [(an, bpy.data.actions[an].frame_range[0] + (bpy.data.actions[an].frame_range[1] - bpy.data.actions[an].frame_range[0]) * k / NIMG) for an in ACTIONS for k in range(NIMG)]
def etir(obj):
    P = []
    for an, f in poses:
        arm.animation_data.action = bpy.data.actions[an]; sc.frame_set(int(f), subframe=f - int(f))
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P.append(co.reshape(V, 3))
    P = np.array(P); L = np.linalg.norm(P[:, E[:, 0]] - P[:, E[:, 1]], axis=2); r = np.abs(L / L0 - 1).max(0)
    e = np.zeros(V); np.maximum.at(e, E[:, 0], r); np.maximum.at(e, E[:, 1], r); return e
def poids(obj):
    gn = {g.index: g.name for g in obj.vertex_groups}; bn = [b.name for b in arm.data.bones]; W = np.zeros((V, len(bn)))
    for v in obj.data.vertices:
        for g in v.groups:
            if gn[g.group] in bn: W[v.index, bn.index(gn[g.group])] = g.weight
    return W / np.maximum(W.sum(1, keepdims=True), 1e-9), bn
W, bn = poids(me); e0 = etir(me)
dom = W.argmax(1); zone = np.isin(dom, [bn.index(n) for n in ZONE_OS]) & (e0 > SEUIL)
m = zone.astype(float)
for _ in range(4):
    m2 = m.copy(); np.maximum.at(m2, E[:, 0], m[E[:, 1]] * 0.75); np.maximum.at(m2, E[:, 1], m[E[:, 0]] * 0.75); m = m2
m *= MEL; Z = np.where(m > 0.05)[0]; print('[zone]', len(Z))
# copie avec poids chaleur
cp = me.copy(); cp.data = me.data.copy(); sc.collection.objects.link(cp); cp.vertex_groups.clear()
for o in bpy.context.selected_objects: o.select_set(False)
cp.select_set(True); arm.select_set(True); bpy.context.view_layer.objects.active = arm
cp.parent = None; cp.modifiers.clear()
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
H, _ = poids(cp); print('[chaleur] sommets sans poids', int((H.sum(1) < 0.5).sum()))
Wn = W.copy(); ok = H.sum(1) > 0.5
Wn[Z] = np.where(ok[Z, None], m[Z, None] * H[Z] + (1 - m[Z, None]) * W[Z], W[Z])
for i in Z:
    o = np.argsort(-Wn[i]); Wn[i, o[4:]] = 0; Wn[i] /= Wn[i].sum()
bpy.data.objects.remove(cp)
for j, n in enumerate(bn):
    g = me.vertex_groups.get(n)
    if g is None:
        if not (Wn[Z, j] > 1e-6).any(): continue
        g = me.vertex_groups.new(name=n)
    rm = [int(i) for i in Z if Wn[i, j] <= 1e-6]
    if rm: g.remove(rm)
    for i in Z:
        if Wn[i, j] > 1e-6: g.add([int(i)], float(Wn[i, j]), 'REPLACE')
e1 = etir(me)
for t, e in [('avant', e0), ('après', e1)]:
    print('[%s] zone p99 %.3f p99.9 %.3f >seuil %d | tout p99 %.3f p99.9 %.3f' % (t, np.percentile(e[Z], 99), np.percentile(e[Z], 99.9), (e[Z] > SEUIL).sum(), np.percentile(e, 99), np.percentile(e, 99.9)))
bpy.ops.wm.save_as_mainfile(filepath=dst); print('[écrit]', dst)

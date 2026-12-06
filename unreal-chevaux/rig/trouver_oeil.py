# Repère automatiquement l'œil d'un cheval Rodin (pour visage_rodin.py) : zone la plus sombre de la texture, sur le côté gauche
# de la tête, au-dessus de la ligne de la bouche. Écrit "x,y,z" dans <sortie.txt> (et l'affiche).
# Blender -b --factory-startup -P trouver_oeil.py -- <cheval.blend> <sortie.txt>
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0])
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
me = ob.data; P = np.array([v.co[:] for v in me.vertices]); H = np.ptp(P[:, 2])
mw = ob.matrix_world.inverted() @ arm.matrix_world
hb = arm.data.bones['Head']; h = np.array((mw @ hb.head_local)[:]); t = np.array((mw @ hb.tail_local)[:])
img = None
for m in me.materials:
    if m and m.use_nodes:
        for n in m.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image: img = n.image; break
    if img: break
w, hh = img.size; px = np.array(img.pixels[:], np.float32).reshape(hh, w, img.channels)[..., :3].mean(2)
uv = me.uv_layers.active.data; col = np.ones(len(P))
li = np.zeros(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', li)
U = np.zeros(len(me.loops) * 2, np.float32); uv.foreach_get('uv', U); U = U.reshape(-1, 2)
c = px[np.clip((U[:, 1] * hh).astype(int), 0, hh - 1), np.clip((U[:, 0] * w).astype(int), 0, w - 1)]
np.minimum.at(col, li, c)
centre = (h + t) / 2; d = np.linalg.norm(P - centre, axis=1)
cote = 1.0 if P[:, 0].max() > -P[:, 0].min() else 1.0
sel = (d < 0.2 * H) & (P[:, 0] * cote > 0.02 * H) & (P[:, 2] > t[2])     # côté gauche de la tête, au-dessus de la bouche
idx = np.where(sel)[0]
if len(idx) < 50: raise SystemExit('[oeil] zone de tête introuvable')
sombres = idx[np.argsort(col[idx])[:120]]
Q = P[sombres]; med = np.median(Q, 0); Q = Q[np.linalg.norm(Q - med, axis=1) < 0.04 * H]      # amas principal
p = Q.mean(0) if len(Q) else med
txt = '%.3f,%.3f,%.3f' % tuple(p)
open(a[1], 'w').write(txt); print('[oeil]', txt, 'sombreur', round(float(np.median(col[sombres])), 3))

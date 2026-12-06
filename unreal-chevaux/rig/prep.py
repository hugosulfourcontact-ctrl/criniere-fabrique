# Préparation d'un modèle généré : garde le cheval (plus gros morceau), retire les morceaux étrangers (bouts d'autres chevaux,
# plaques), tourne le cheval tête vers -y (convention du squelette), recentre. Blender -b -P prep.py -- <entrée.glb> <sortie.glb>
import bpy, sys, bmesh, math
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; SRC, OUT = a
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
ms = [o for o in sc.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in ms: o.select_set(True)
bpy.context.view_layer.objects.active = ms[0]
if len(ms) > 1: bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM'); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in list(sc.objects):
    if o != ob: bpy.data.objects.remove(o)
# morceaux connectés (après soudure des coutures)
bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.verts.ensure_lookup_table()
seen = set(); comps = []
for v in bm.verts:
    if v in seen: continue
    st = [v]; c = []; seen.add(v)
    while st:
        x = st.pop(); c.append(x)
        for e in x.link_edges:
            o_ = e.other_vert(x)
            if o_ not in seen: seen.add(o_); st.append(o_)
    comps.append(c)
comps.sort(key=len, reverse=True)
main = np.array([v.co[:] for v in comps[0]]); mn, mx = main.min(0), main.max(0); ctr = (mn + mx) / 2; ext = mx - mn
kill = []
for c in comps[1:]:
    p = np.array([v.co[:] for v in c]); cc = p.mean(0)
    dehors = np.any(np.abs(cc - ctr) > ext * 0.48)          # en dehors de la silhouette principale
    if dehors or len(c) < 30: kill += c
bmesh.ops.delete(bm, geom=kill, context='VERTS')
# axe de la longueur du corps (horizontal) : on l'aligne sur y
P0 = np.array([v.co[:] for v in bm.verts]); c0 = P0[:, :2] - P0[:, :2].mean(0)
w_, V_ = np.linalg.eigh(c0.T @ c0); ax = V_[:, np.argmax(w_)]
ang = math.atan2(ax[0], ax[1])
bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=__import__('mathutils').Matrix.Rotation(ang, 3, 'Z'))
# plaques plates soudées (morceaux d'image voisins) : faces toutes orientées dans l'axe du corps, tout au bout
P1 = np.array([v.co[:] for v in bm.verts]); ymn, ymx = P1[:, 1].min(), P1[:, 1].max(); L_ = ymx - ymn
bm.faces.ensure_lookup_table()
plat = [f for f in bm.faces if abs(f.normal.y) > 0.93 and min(f.calc_center_median().y - ymn, ymx - f.calc_center_median().y) < 0.08 * L_]
bmesh.ops.delete(bm, geom=plat, context='FACES')
bm.verts.ensure_lookup_table(); seen = set(); comps = []
for v in bm.verts:
    if v in seen: continue
    st = [v]; c = []; seen.add(v)
    while st:
        x = st.pop(); c.append(x)
        for e in x.link_edges:
            o_ = e.other_vert(x)
            if o_ not in seen: seen.add(o_); st.append(o_)
    comps.append(c)
comps.sort(key=len, reverse=True)
bmesh.ops.delete(bm, geom=[v for c in comps[1:] if len(c) < 0.02 * len(comps[0]) for v in c], context='VERTS')
# bande d'extrémité qui monte sur toute la hauteur = plaque (une queue ne fait jamais ça) -> retirée
bm.verts.ensure_lookup_table(); P2 = np.array([v.co[:] for v in bm.verts]); zr = P2[:, 2].max() - P2[:, 2].min()
for sens in [1] * 12 + [-1] * 12:
    y_ = P2[:, 1] * sens; bout = y_.max(); bande = y_ > bout - 0.02 * L_
    if bande.sum() and (P2[bande, 2].max() - P2[bande, 2].min()) > 0.75 * zr:
        bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.where(bande)[0]], context='VERTS'); bm.verts.ensure_lookup_table(); P2 = np.array([v.co[:] for v in bm.verts])
        print('[prep] bande-plaque retirée côté', sens)
print('[prep] plaques retirées', len(plat), 'faces ; rotation', round(math.degrees(ang)), '°')
bm.to_mesh(ob.data); bm.free(); ob.data.update()
print('[prep] morceaux', len(comps), 'retirés', len(kill), 'sommets')
P = np.array([v.co[:] for v in ob.data.vertices])
# tête = sommet le plus haut (oreilles) : elle doit être côté -y
top = P[P[:, 2] > np.percentile(P[:, 2], 99.5)]
if top[:, 1].mean() > P[:, 1].mean():
    ob.rotation_euler = (0, 0, math.pi); bpy.ops.object.transform_apply(rotation=True); print('[prep] cheval retourné tête vers -y')
P = np.array([v.co[:] for v in ob.data.vertices]); mn, mx = P.min(0), P.max(0)
ob.location = (-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -(mn[2] + mx[2]) / 2); bpy.ops.object.transform_apply(location=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=False)
print('[ok] prep', OUT)

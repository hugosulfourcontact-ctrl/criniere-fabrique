# ESSAI REJETÉ (02/12) : rotation + miroir abîment la tresse ; la descente seule ne se voit pas et crée des fils près de la tresse. Gardé pour mémoire.
# Allonge les mèches de la crinière sculptée le long de l'encolure (pas le toupet), pour coller à la photo (crinière qui
# descend jusqu'au poitrail). Coordonnées cylindriques autour de l'axe du cou (Neck/Neck1) : chaque sommet de mèche garde
# sa distance à l'axe (rho, donc ne rentre pas dans le cou) et son angle depuis le haut de l'encolure est multiplié
# (la mèche « coule » plus bas sur le côté) ; en plus, les pointes descendent à la verticale, en proportion de leur distance
# à la racine. Poids d'os inchangés ; rendu avant/après pour contrôle.
# Blender -b --factory-startup -P allonger_criniere.py -- <entrée.blend> <sortie.blend> [dossier_rendu]
# env : ANGLE (1.35 = angle x1,35), CHUTE (0.10 m de descente verticale max des pointes), ANGLE_MAX (2.6 rad)
import bpy, sys, os, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; src, dst = a[0], a[1]; drend = a[2] if len(a) > 2 else None
bpy.ops.wm.open_mainfile(filepath=src); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
KA = float(os.environ.get('ANGLE', 1.35)); CHUTE = float(os.environ.get('CHUTE', 0.10)); AMAX = float(os.environ.get('ANGLE_MAX', 2.6))
def rendu(tag):
    if not drend: return
    os.makedirs(drend, exist_ok=True); arm.data.pose_position = 'REST'
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'
    sc.display.shading.single_color = (0.85, 0.8, 0.72); sc.display.shading.show_cavity = True; sc.render.resolution_x = 900; sc.render.resolution_y = 900
    cam = bpy.data.objects.get('camR') or bpy.data.objects.new('camR', bpy.data.cameras.new('camR'))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.6; c = Vector((0, -0.55, 1.35))
    for nm, d in {'gauche': Vector((3, 0, 0)), 'avant34': Vector((2.2, -2.2, 0.2)), 'droite': Vector((-3, 0, 0))}.items():
        cam.location = c + d; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(drend, '%s_%s.png' % (tag, nm)); bpy.ops.render.render(write_still=True)
    arm.data.pose_position = 'POSE'
rendu('avant')
ca = ob.data.color_attributes['ventData']; n = len(ob.data.vertices)
vd = np.zeros(n * 4, np.float32); ca.data.foreach_get('color', vd); vd = vd.reshape(n, 4)
P = np.array([v.co[:] for v in ob.data.vertices])
nom = {g.index: g.name for g in ob.vertex_groups}; wn = np.zeros(n); wh = np.zeros(n)
for v in ob.data.vertices:
    for g in v.groups:
        k = nom[g.group]
        if k in ('Neck', 'Neck1'): wn[v.index] += g.weight
        elif k in ('Head', 'Jaw', 'Ear.L', 'Ear.R'): wh[v.index] += g.weight
mw = ob.matrix_world.inverted() @ arm.matrix_world
pts = []
for k in ('Spine3', 'Neck', 'Neck1', 'Head'):
    b = arm.data.bones[k]; pts += [np.array((mw @ b.head_local)[:])]
pts.append(np.array((mw @ arm.data.bones['Head'].head_local)[:]))
pts = np.array(pts)
# axe du cou : polyligne Spine3 -> Neck -> Neck1 -> Head ; projection de chaque sommet
def proj(Q):
    best = np.full(len(Q), 1e9); foot = np.zeros_like(Q); tan = np.zeros_like(Q); tt = np.zeros(len(Q))
    for i in range(len(pts) - 2):
        a0, b0 = pts[i], pts[i + 1]; ab = b0 - a0; t = np.clip(((Q - a0) @ ab) / (ab @ ab), 0, 1); F = a0 + t[:, None] * ab
        d = np.linalg.norm(Q - F, axis=1); s = d < best; best[s] = d[s]; foot[s] = F[s]; tan[s] = ab / np.linalg.norm(ab); tt[s] = i + t[s]
    return foot, tan, tt
masque = (vd[:, 1] > 0.4) & (vd[:, 1] < 0.6) & (vd[:, 0] > 0.01)        # zone crinière du masque de vent
mn = masque & (wn > 0.5) & (wh < 0.3)                                     # encolure seulement (pas le toupet)
idx = np.where(mn)[0]; Q = P[idx]
foot, tan, tt = proj(Q)
up = np.array([0, 0, 1.0])
c = up - (tan @ up)[:, None] * tan; c /= np.linalg.norm(c, axis=1, keepdims=True)      # direction « haut de l'encolure »
r = Q - foot; rho = np.linalg.norm(r, axis=1); s_ = np.cross(tan, c)
x = r @ np.eye(3); cx = np.einsum('ij,ij->i', r, c); sx = np.einsum('ij,ij->i', r, s_)
th = np.arctan2(sx, cx)
# force : douce à la racine (masque u faible) et pleine aux pointes ; nulle près de la tête (tt>2.5) pour ne pas toucher le toupet
u = np.clip(vd[idx, 0] / 0.8, 0, 1); fade = np.clip((2.7 - tt) / 0.5, 0, 1) * np.clip((tt - 0.2) / 0.4, 0, 1)
u = u * np.clip((np.abs(th) - 0.45) / 0.4, 0, 1)   # rien sur le dessus de l'encolure (tresse)
k = 1 + (KA - 1) * u * fade
th2 = np.clip(th * k, -AMAX, AMAX)
r2 = rho[:, None] * (np.cos(th2)[:, None] * c + np.sin(th2)[:, None] * s_)
Q2 = foot + r2
Q2[:, 2] -= CHUTE * u ** 1.5 * fade
P2 = P.copy(); P2[idx] = Q2
# lissage léger du déplacement sur la zone et ses voisins (évite les marches entre mèche et cou)
D = P2 - P; E = np.array([e.vertices for e in ob.data.edges])
for _ in range(4):
    acc = np.zeros_like(D); cnt = np.zeros(n)
    np.add.at(acc, E[:, 0], D[E[:, 1]]); np.add.at(acc, E[:, 1], D[E[:, 0]]); np.add.at(cnt, E[:, 0], 1); np.add.at(cnt, E[:, 1], 1)
    Dm = acc / np.maximum(cnt, 1)[:, None]; sel = mn | (np.linalg.norm(D, axis=1) > 0)
    D[sel] = 0.5 * D[sel] + 0.5 * Dm[sel]
P2 = P + D
ob.data.vertices.foreach_set('co', P2.astype(np.float32).ravel()); ob.data.update()
print('[crinière] sommets déplacés %d, déplacement médian %.1f mm, max %.1f mm' % ((np.linalg.norm(D, axis=1) > 1e-4).sum(), 1000 * np.median(np.linalg.norm(D[idx], axis=1)), 1000 * np.linalg.norm(D, axis=1).max()))
# MIROIR=1 : recopie en miroir (x -> -x) les mèches du côté droit (x<0, le côté fourni) sur le côté gauche (celui de la photo)
if os.environ.get('MIROIR') == '1':
    import bmesh
    cp = ob.copy(); cp.data = ob.data.copy(); sc.collection.objects.link(cp)
    bm = bmesh.new(); bm.from_mesh(cp.data); bm.verts.ensure_lookup_table()
    garde = set(int(i) for i in idx if P2[i, 0] < -float(os.environ.get('MIROIR_X', 0.08)))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in garde], context='VERTS')
    for v in bm.verts: v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(cp.data); bm.free(); print('[miroir] sommets ajoutés', len(cp.data.vertices))
    for o in bpy.context.selected_objects: o.select_set(False)
    ob.select_set(True); cp.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()
rendu('apres')
bpy.ops.wm.save_as_mainfile(filepath=dst); print('[écrit]', dst)

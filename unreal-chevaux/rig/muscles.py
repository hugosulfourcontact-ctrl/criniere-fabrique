# Muscles plus dessinés : accentue les reliefs « à l'échelle d'un muscle » déjà sculptés par Rodin (épaule, poitrail, avant-bras,
# croupe, cuisse), par un filtre passe-bande sur la géométrie : détail = lissé(peu) - lissé(beaucoup), puis P += K * détail * masque.
# Les petits détails (grain, poils) et la forme générale ne bougent pas ; poids d'os inchangés. Selle (Spine1/Spine2), crinière,
# queue, tête et bas des jambes exclus.
# Blender -b --factory-startup -P muscles.py -- <entrée.blend> <sortie.blend> [dossier_rendu]
# env : K (0.8), PEU (6 itérations), BEAUCOUP (60), OS (zones), POITRAIL=1 (devant du poitrail seulement), MODE=lisser (K = fraction de lissage)
import bpy, sys, os, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; src, dst = a[0], a[1]; drend = a[2] if len(a) > 2 else None
bpy.ops.wm.open_mainfile(filepath=src); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
K = float(os.environ.get('K', 0.8)); N1 = int(os.environ.get('PEU', 6)); N2 = int(os.environ.get('BEAUCOUP', 60))
OS = os.environ.get('OS', 'LeftShoulder,RightShoulder,LeftArm,RightArm,LeftForeArm,RightForeArm,Spine3,Hips,LeftUpLeg,RightUpLeg,LeftLeg,RightLeg').split(',')
def rendu(tag):
    if not drend: return
    os.makedirs(drend, exist_ok=True); arm.data.pose_position = 'REST'
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'
    sc.display.shading.single_color = (0.85, 0.8, 0.72); sc.display.shading.show_cavity = False; sc.render.resolution_x = 1000; sc.render.resolution_y = 800
    cam = bpy.data.objects.get('camR') or bpy.data.objects.new('camR', bpy.data.cameras.new('camR'))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2.6; c = Vector((0, 0, 1.0))
    for nm, d in {'gauche': Vector((3, 0, 0)), 'avant34': Vector((2.2, -2.4, 0.3)), 'arriere34': Vector((2.2, 2.4, 0.3))}.items():
        cam.location = c + d; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(drend, '%s_%s.png' % (tag, nm)); bpy.ops.render.render(write_still=True)
    arm.data.pose_position = 'POSE'
rendu('avant')
n = len(ob.data.vertices); P = np.array([v.co[:] for v in ob.data.vertices]); E = np.array([e.vertices for e in ob.data.edges])
deg = np.zeros(n); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
def lisse(X, it):
    X = X.copy()
    for _ in range(it):
        acc = np.zeros_like(X); np.add.at(acc, E[:, 0], X[E[:, 1]]); np.add.at(acc, E[:, 1], X[E[:, 0]])
        X = 0.5 * X + 0.5 * acc / np.maximum(deg, 1)[:, None]
    return X
nom = {g.index: g.name for g in ob.vertex_groups}; w = np.zeros(n); wx = np.zeros(n)
for v in ob.data.vertices:
    for g in v.groups:
        if nom[g.group] in OS: w[v.index] += g.weight
        else: wx[v.index] += g.weight
ven = np.zeros(n * 4, np.float32); ob.data.color_attributes['ventData'].data.foreach_get('color', ven); ven = ven.reshape(n, 4)
m = np.clip(w / np.maximum(w + wx, 1e-9), 0, 1) * (ven[:, 0] < 0.01)
# pas les fanons / bas des jambes (sous le genou/jarret ~ 0.5 m) ni le haut (selle au-dessus du garrot : z > 1.3 m hors épaule)
z = P[:, 2]; m *= np.clip((z - 0.45) / 0.1, 0, 1)
# POITRAIL=1 : seulement le devant du poitrail (normale tournée vers l'avant, devant les coudes), pour l'adoucir
if os.environ.get('POITRAIL') == '1':
    nr0 = np.array([v.normal[:] for v in ob.data.vertices]); yc = (arm.matrix_world.inverted() @ ob.matrix_world).inverted() @ arm.data.bones['LeftForeArm'].head_local
    m = (ven[:, 0] < 0.01) * np.clip((-nr0[:, 1] - 0.2) / 0.3, 0, 1) * np.clip((yc[1] + 0.05 - P[:, 1]) / 0.1, 0, 1) * np.clip((z - 0.75) / 0.1, 0, 1) * np.clip((1.55 - z) / 0.1, 0, 1)
if os.environ.get('POITRAIL') == '1':   # garder une marge autour des crins (sinon la peau se décolle de la crinière sculptée)
    cr = lisse((ven[:, 0] >= 0.01).astype(float)[:, None], 12)[:, 0]; m *= np.clip(1 - cr * 6, 0, 1)
m = lisse(m[:, None], 8)[:, 0]
S1 = lisse(P, N1); S2 = lisse(P, N2); D = (S1 - S2)
if os.environ.get('MODE') == 'lisser': D = S2 - S1   # lissage : rapproche la forme de sa version très lissée (efface creux et bosses moyens)
# n'accentue que le long de la normale (pas de glissement tangent)
nr = np.array([v.normal[:] for v in ob.data.vertices]); dn = np.einsum('ij,ij->i', D, nr)
P2 = P + (K * m * dn)[:, None] * nr
if os.environ.get('MODE') == 'lisser': P2 = P + (K * m)[:, None] * D; dn = np.linalg.norm(D, axis=1)   # vecteur entier : pas de bruit dû aux normales fines
dep = np.abs(K * m * dn)
print('[muscles] sommets touchés %d, déplacement médian %.1f mm, p99 %.1f mm, max %.1f mm' % ((m > 0.05).sum(), 1000 * np.median(dep[m > 0.05]), 1000 * np.percentile(dep[m > 0.05], 99), 1000 * dep.max()))
ob.data.vertices.foreach_set('co', P2.astype(np.float32).ravel()); ob.data.update()
rendu('apres')
bpy.ops.wm.save_as_mainfile(filepath=dst); print('[écrit]', dst)

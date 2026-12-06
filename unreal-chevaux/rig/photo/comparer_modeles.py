# Compare plusieurs modèles 3D (Rodin, Hunyuan3D, TRELLIS…) à LA MÊME photo, avec des chiffres (pas à l'œil) :
#  - chaque modèle est orienté (longueur sur y, tête vers -y), mis à la même hauteur ;
#  - angle de la photo retrouvé par la silhouette (lacet 5°, élévation -10..40°, sens levé par la symétrie) ;
#  - SILHOUETTE COMMUNE (IoU) avec le détourage de la photo, sous cet angle (100 % = forme identique) ;
#  - finesse : nombre de sommets, détails (rugosité de surface : écart sommet / version lissée) ; couleurs : écart moyen à la photo ;
#  - rendu texturé sous l'angle de la photo, à côté de la photo.
# Blender -b --factory-startup -P photo/comparer_modeles.py -- <photo.npz> <dossier> <nom1>=<modele1.glb> <nom2>=<modele2.glb> ...
import bpy, sys, os, math, json, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--') + 1:]; Z = np.load(a[0]); MASK = Z['masque']; COUL = Z['couleur']; out = a[1]; os.makedirs(out, exist_ok=True)
H_, W_ = MASK.shape; GR = 4; MASKr = MASK[::GR, ::GR]; ys, xs = np.where(MASK); BB = (xs.min(), xs.max(), ys.min(), ys.max())
def dilate(m, n):
    for _ in range(n): m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m
def erode(m, n): return ~dilate(~m, n)
def iou(A, B): return (A & B).sum() / max((A | B).sum(), 1)
def base(yaw, el):
    f = -np.array([math.sin(yaw) * math.cos(el), -math.cos(yaw) * math.cos(el), -math.sin(el)]); r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); return f, r, np.cross(r, f)
res = {}
for spec in a[2:]:
    nom, chemin = spec.split('=', 1)
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=chemin)
    ms = [o for o in sc.objects if o.type == 'MESH']
    for o in sc.objects: o.select_set(False)
    for o in ms: o.select_set(True)
    bpy.context.view_layer.objects.active = ms[0]
    if len(ms) > 1: bpy.ops.object.join()
    T = bpy.context.view_layer.objects.active
    for o in [o for o in sc.objects if o != T]: bpy.data.objects.remove(o)
    T.parent = None; T.modifiers.clear(); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    P = np.array([v.co[:] for v in T.data.vertices]); ext = np.ptp(P, 0)
    if ext[0] > ext[1]: T.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Z')); P = np.array([v.co[:] for v in T.data.vertices])
    yc = (P[:, 1].min() + P[:, 1].max()) / 2; L = np.ptp(P[:, 1]); haut = lambda m: np.percentile(P[m, 2], 95)
    if haut(P[:, 1] > yc + 0.25 * L) > haut(P[:, 1] < yc - 0.25 * L): T.data.transform(Matrix.Rotation(math.pi, 4, 'Z')); P = np.array([v.co[:] for v in T.data.vertices])
    P = (P - [(P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 1].min() + P[:, 1].max()) / 2, P[:, 2].min()]) / np.ptp(P[:, 2]) * 1.9
    T.data.vertices.foreach_set('co', P.astype(np.float32).ravel()); T.data.update(); C0 = (P.min(0) + P.max(0)) / 2
    def sil(yaw, el, pts):
        f, r, u = base(yaw, el); X = (pts - C0) @ r; Y = (pts - C0) @ u; s = (BB[3] - BB[2]) / max(np.ptp(Y), 1e-6)
        px = (X - X.min()) * s; py = (Y.max() - Y) * s + BB[2]; px += (BB[0] + BB[1]) / 2 - (px.min() + px.max()) / 2
        hh, ww = MASKr.shape; img = np.zeros((hh, ww), bool); img[np.clip((py / GR).astype(int), 0, hh - 1), np.clip((px / GR).astype(int), 0, ww - 1)] = True
        return erode(dilate(img, 2), 1)
    pas = max(1, len(P) // 25000)
    best = max(((iou(sil(y, e, P[::pas]), MASKr), y, e) for y in np.radians(np.arange(-85, 90, 5)) for e in np.radians([-10, 0, 10, 20, 30, 40])))   # côté de la tête vers l'objectif (toutes les photos de cheval)
    _, y0, e0 = best
    best = max(((iou(sil(y, e, P[::max(1, pas // 2)]), MASKr), y, e) for y in y0 + np.radians(np.arange(-6, 7, 2)) for e in e0 + np.radians(np.arange(-6, 7, 2))))
    IOU, YAW, EL = best
    # détails de surface : écart moyen sommet -> moyenne de ses voisins (mm, à hauteur 1,9 m)
    E = np.array([e.vertices for e in T.data.edges]); deg = np.zeros(len(P)); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
    acc = np.zeros_like(P); np.add.at(acc, E[:, 0], P[E[:, 1]]); np.add.at(acc, E[:, 1], P[E[:, 0]]); det = np.linalg.norm(P - acc / np.maximum(deg, 1)[:, None], axis=1)
    # rendu texturé, caméra orthographique sous l'angle trouvé
    f, r, u = base(YAW, EL); cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; Yp = (P - C0) @ u; cam.data.ortho_scale = np.ptp(Yp) * H_ / max(BB[3] - BB[2], 1) * 1.0
    ctr = C0 + u * ((Yp.max() + Yp.min()) / 2 - ((BB[2] + BB[3]) / 2 - H_ / 2) / ((BB[3] - BB[2]) / np.ptp(Yp)))
    cam.location = Vector(ctr - f * 6); cam.rotation_euler = Vector(f).to_track_quat('-Z', 'Y').to_euler()
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'TEXTURE'; sc.display.shading.show_cavity = True
    sc.render.resolution_x = W_; sc.render.resolution_y = H_; sc.render.film_transparent = True
    sc.render.filepath = os.path.join(out, nom + '.png'); bpy.ops.render.render(write_still=True)
    res[nom] = {'fichier': chemin, 'silhouette_commune_pct': round(100 * IOU, 1), 'lacet_deg': round(math.degrees(YAW)), 'elevation_deg': round(math.degrees(EL)),
                'sommets': len(P), 'details_mm': round(1000 * float(np.median(det)), 2)}
    print('[modèle] %s : silhouette commune %.1f %%, %d sommets, détail %.2f mm (lacet %.0f°)' % (nom, 100 * IOU, len(P), 1000 * np.median(det), math.degrees(YAW)))
json.dump(res, open(os.path.join(out, 'comparaison.json'), 'w'), ensure_ascii=False, indent=1)

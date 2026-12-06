# Robe depuis la photo : les couleurs de la photo sont posées sur le cheval recalé (même caméra que le recalage),
#  côté vu : pixel de la photo sous chaque sommet visible ; côté caché : couleur du sommet miroir (gauche/droite) ; dessous et trous :
#  couleur des voisins (diffusion) ; crins compris. Puis CUISSON (Cycles, émission) de ces couleurs dans une nouvelle texture sur les UV
#  du modèle, branchée comme couleur de base. Le masque des crins (ventData) n'est pas touché.
# Blender -b --factory-startup -P photo/robe_photo.py -- <recale.blend> <photo.npz> <recalage.json> <sortie.blend>   env : TEXTURE (2048)
import bpy, sys, os, json, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
Z = np.load(a[1]); MASK = Z['masque']; COUL = Z['couleur'].astype(np.float32) / 255; CAM = json.load(open(a[2]))['camera']; H_, W_ = MASK.shape
f = np.array(CAM['f']); r = np.array(CAM['r']); u = np.array(CAM['u']); C0 = np.array(CAM['C0'])
arm = bpy.data.objects['Cheval_Rig']; arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]; V = len(ob.data.vertices)
mw = np.array(ob.matrix_world); P = (mw @ np.c_[np.array([v.co for v in ob.data.vertices]), np.ones(V)].T).T[:, :3]
bvh = BVHTree.FromPolygons([Vector(p) for p in P], [tuple(p.vertices) for p in ob.data.polygons])
px = ((P - C0) @ r - CAM['XMIN']) * CAM['S'] + CAM['CX']; py = (CAM['YMAX'] - (P - C0) @ u) * CAM['S'] + CAM['BB2']
# bord du détourage : jamais de couleur prise à moins de BORD px (halo, herbe) ; près du bord, pixels trop verts écartés
BORD = int(os.environ.get('BORD', 4))
def dil(m, n):
    for _ in range(n): m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m
INT = ~dil(~MASK, BORD); PRES = INT & dil(~MASK, BORD + 10)
vert = (COUL[:, :, 1] > COUL[:, :, 0] * 1.12) & (COUL[:, :, 1] > COUL[:, :, 2] * 1.12)
# reflets colorés de l'éclairage de la photo (herbe verte, ciel bleu) : écartés PARTOUT sur le cheval, remplacés par les voisins
sat = COUL.max(2) - COUL.min(2)
vert = (COUL[:, :, 1] > COUL[:, :, 0] * 1.06) & (COUL[:, :, 1] > COUL[:, :, 2] * 1.06) & (sat > 0.04)
bleu = (COUL[:, :, 2] > COUL[:, :, 0] * 1.10) & (COUL[:, :, 2] > COUL[:, :, 1] * 1.04) & (sat > 0.05)
SUR = INT & ~vert & ~(bleu & dil(~MASK, BORD + 25))
print('[robe] pixels écartés : reflets verts %.1f %%, bleus %.1f %% du cheval' % (100 * (vert & MASK).sum() / MASK.sum(), 100 * (bleu & MASK).sum() / MASK.sum()))
col = np.zeros((V, 3)); ok = np.zeros(V, bool)
for i in range(V):
    x, y = int(px[i]), int(py[i])
    if not (0 <= x < W_ and 0 <= y < H_ and SUR[y, x]): continue
    h = bvh.ray_cast(Vector(P[i]) - Vector(f) * 3.0, Vector(f), 8.0)
    if h[0] is not None and (h[0] - Vector(P[i])).length < 0.012: col[i] = COUL[y, x]; ok[i] = True
print('[robe] %d sommets vus par la photo (%.0f %%)' % (ok.sum(), 100 * ok.mean()))
# côté caché : miroir gauche/droite
kd = KDTree(V); [kd.insert(Vector(p), i) for i, p in enumerate(P)]; kd.balance(); n_m = 0
for i in np.where(~ok)[0]:
    q = P[i].copy(); q[0] = 2 * C0[0] - q[0]; _, j, d = kd.find(Vector(q))
    if ok[j] and d < 0.03: col[i] = col[j]; n_m += 1
ok2 = ok | (np.linalg.norm(col, axis=1) > 0)
print('[robe] %d sommets remplis par symétrie' % n_m)
# trous (dessous, entre les jambes) : diffusion depuis les voisins colorés
E = np.array([e.vertices for e in ob.data.edges]); remp = ok2.copy()
for _ in range(400):
    if remp.all(): break
    acc = np.zeros((V, 3)); cnt = np.zeros(V)
    m = remp[E[:, 1]]; np.add.at(acc, E[m, 0], col[E[m, 1]]); np.add.at(cnt, E[m, 0], 1)
    m = remp[E[:, 0]]; np.add.at(acc, E[m, 1], col[E[m, 0]]); np.add.at(cnt, E[m, 1], 1)
    nouv = (~remp) & (cnt > 0); col[nouv] = acc[nouv] / cnt[nouv][:, None]; remp |= nouv
print('[robe] reste sans couleur : %d sommets' % (~remp).sum())
ca = ob.data.color_attributes.get('robe') or ob.data.color_attributes.new('robe', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.c_[col, np.ones(V)].astype(np.float32).ravel())
# cuisson dans une texture
N = int(os.environ.get('TEXTURE', 2048)); img = bpy.data.images.new('robe_photo', N, N); img.colorspace_settings.name = 'sRGB'
mat = ob.active_material; nt = mat.node_tree
att = nt.nodes.new('ShaderNodeAttribute'); att.attribute_name = 'robe'; att.attribute_type = 'GEOMETRY'
emi = nt.nodes.new('ShaderNodeEmission'); nt.links.new(att.outputs['Color'], emi.inputs['Color'])
outn = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]; ancien = outn.inputs['Surface'].links[0].from_socket if outn.inputs['Surface'].links else None
nt.links.new(emi.outputs['Emission'], outn.inputs['Surface'])
tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img; nt.nodes.active = tex
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 1; sc.render.bake.margin = 8
for o in sc.objects: o.select_set(False)
ob.select_set(True); bpy.context.view_layer.objects.active = ob
bpy.ops.object.bake(type='EMIT')
img.filepath_raw = os.path.splitext(a[3])[0] + '_robe.png'; img.file_format = 'PNG'; img.save(); img.pack()
# couleur de base = nouvelle texture
if ancien: nt.links.new(ancien, outn.inputs['Surface'])
bsdf = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED']
if bsdf: nt.links.new(tex.outputs['Color'], bsdf[0].inputs['Base Color'])
nt.nodes.remove(emi); nt.nodes.remove(att)
arm.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath=a[3]); print('[écrit]', a[3])

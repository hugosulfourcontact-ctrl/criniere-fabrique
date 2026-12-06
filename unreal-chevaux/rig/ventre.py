# Utilisé par le LiDAR auto (lidar/auto.py) contre le « ventre aspiré », avec FORCE < 1 ; gardé SEULEMENT si le rescan est meilleur. Seul (FORCE=1), essai du 02/12 : étirement du tronc pire.
# Ventre : la peau du ventre et des flancs suivait les os des cuisses (UpLeg, 60-90 %) et des bras (Arm) : au galop la cuisse
# qui part en arrière tirait le ventre (taille de guêpe, ventre « aspiré »). On reporte ces poids sur la colonne (Spine, Spine1,
# Spine2, Hips) selon la position le long du corps, avec un masque doux : plein sous le ventre, nul sur la jambe elle-même
# (distance à l'axe de l'os de la jambe). Le reste des poids ne change pas.
# Blender -b --factory-startup -P ventre.py -- <entrée.blend> <sortie.blend>
# env : R0 (0.13 m : en dessous = jambe, rien ne bouge), R1 (0.24 m : au-delà = report complet), LISSE (10)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; src, dst = a[0], a[1]
bpy.ops.wm.open_mainfile(filepath=src)
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
R0 = float(os.environ.get('R0', 0.13)); R1 = float(os.environ.get('R1', 0.24)); NL = int(os.environ.get('LISSE', 10))
mw = ob.matrix_world.inverted() @ arm.matrix_world
def tete(n): return np.array((mw @ arm.data.bones[n].head_local)[:])
def queue(n): return np.array((mw @ arm.data.bones[n].tail_local)[:])
n = len(ob.data.vertices); P = np.array([v.co[:] for v in ob.data.vertices])
nom = [g.name for g in ob.vertex_groups]; gi = {k: i for i, k in enumerate(nom)}
W = np.zeros((n, len(nom)), np.float32)
for v in ob.data.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
JAMBE = {'LeftUpLeg': ('LeftUpLeg', 'LeftLeg'), 'RightUpLeg': ('RightUpLeg', 'RightLeg'), 'LeftArm': ('LeftArm', 'LeftForeArm'), 'RightArm': ('RightArm', 'RightForeArm')}
def dseg(Q, a0, b0):
    ab = b0 - a0; t = np.clip(((Q - a0) @ ab) / (ab @ ab), 0, 1); return np.linalg.norm(Q - (a0 + t[:, None] * ab), axis=1)
# distance de chaque sommet à l'axe de sa jambe (segment os haut -> os du dessous, prolongé jusqu'à la tête de l'os)
dj = np.full(n, 9.0)
for k, (b1, b2) in JAMBE.items():
    d = dseg(P, tete(b1), tete(b2)); dj = np.minimum(dj, np.where(W[:, gi[k]] > 0.02, d, 9.0))
t = np.clip((dj - R0) / (R1 - R0), 0, 1)
# seulement le tronc : entre le coude et le grasset, sous la colonne ; pas les crins (ventData)
ven = np.zeros(n * 4, np.float32); ob.data.color_attributes['ventData'].data.foreach_get('color', ven); crin = ven.reshape(n, 4)[:, 0] > 0.01
y = P[:, 1]; z = P[:, 2]
ya, yh = tete('LeftForeArm')[1], tete('LeftLeg')[1]           # coude (avant, y<0) et grasset (arrière)
tronc = np.clip((y - (ya - 0.05)) / 0.12, 0, 1) * np.clip(((yh + 0.05) - y) / 0.12, 0, 1) * np.clip((z - 0.5) / 0.1, 0, 1)
t = t * tronc * (~crin) * float(os.environ.get('FORCE', 1.0))
E = np.array([e.vertices for e in ob.data.edges]); deg = np.zeros(n); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
for _ in range(NL):
    acc = np.zeros(n); np.add.at(acc, E[:, 0], t[E[:, 1]]); np.add.at(acc, E[:, 1], t[E[:, 0]]); t = 0.5 * t + 0.5 * acc / np.maximum(deg, 1)
# poids de colonne cibles : interpolation linéaire entre les têtes des os Hips, Spine, Spine1, Spine2, Spine3 le long de y
col = [k for k in ('Spine3', 'Spine2', 'Spine1', 'Spine', 'Hips') if k in gi]
cy = np.array([tete(k)[1] for k in col]); o = np.argsort(cy); col = [col[i] for i in o]; cy = cy[o]
T = np.zeros((n, len(col)), np.float32)
for i in range(len(col)):
    lo = cy[i - 1] if i > 0 else -9; hi = cy[i + 1] if i < len(col) - 1 else 9
    up = np.clip((y - lo) / max(cy[i] - lo, 1e-3), 0, 1) if i > 0 else (y <= cy[i]).astype(float) + (y > cy[i]) * 1.0
    dn = np.clip((hi - y) / max(hi - cy[i], 1e-3), 0, 1) if i < len(col) - 1 else (y >= cy[i]).astype(float) + (y < cy[i]) * 1.0
    T[:, i] = np.minimum(up, dn)
T /= np.maximum(T.sum(1, keepdims=True), 1e-6)
# report : la part « jambe » (cuisses, bras, épaules, jambes) multipliée par t passe sur la colonne
jam = [gi[k] for k in ('LeftUpLeg', 'RightUpLeg', 'LeftArm', 'RightArm', 'LeftShoulder', 'RightShoulder', 'LeftLeg', 'RightLeg', 'LeftForeArm', 'RightForeArm') if k in gi]
part = W[:, jam].sum(1) * t
W2 = W.copy(); W2[:, jam] *= (1 - t)[:, None]
for i, k in enumerate(col): W2[:, gi[k]] += part * T[:, i]
ch = np.where(np.abs(W2 - W).max(1) > 1e-4)[0]
print('[ventre] sommets modifiés %d, part reportée moyenne %.2f (max %.2f)' % (len(ch), part[ch].mean() if len(ch) else 0, part.max()))
for j, k in enumerate(nom):
    g = ob.vertex_groups[k]; c = ch[np.abs(W2[ch, j] - W[ch, j]) > 1e-5]
    for i in c:
        if W2[i, j] > 1e-5: g.add([int(i)], float(W2[i, j]), 'REPLACE')
        else: g.remove([int(i)])
bpy.ops.wm.save_as_mainfile(filepath=dst); print('[écrit]', dst)

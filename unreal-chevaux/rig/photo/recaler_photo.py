# Photo -> nuage de points -> cheval modèle recalé (Blender, sans interface).
#  1) angle de la photo : la silhouette du modèle (sommets projetés) est comparée au détourage de la photo pour chaque orientation
#     (lacet 360° par pas de 10°, élévation 0-30°), puis affinée ; échelle/position par les boîtes englobantes (caméra faible perspective) ;
#  2) nuage : chaque pixel du cheval devient un point 3D ; profondeur = disparité (Depth Anything) calée en mètres sur la profondeur du modèle ;
#  3) recalage non rigide du modèle (ses propres sommets : poids, squelette, animations, formes correctives restent valides) vers le nuage :
#     côté visible tiré vers les points, côté caché par symétrie gauche/droite, champ lisse du grossier au fin ; les os suivent le champ.
# Blender -b --factory-startup -P photo/recaler_photo.py -- <modele.blend> <photo.npz> <sortie.blend> <dossier_rendu>
import bpy, sys, os, math, json, numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
Z = np.load(a[1]); MASK = Z['masque']; DISP = Z['disparite']; H_, W_ = MASK.shape; out_b = a[2]; dr = a[3]; os.makedirs(dr, exist_ok=True)
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
for k in (ob.data.shape_keys.key_blocks if ob.data.shape_keys else []): k.mute = k.name != 'Basis'
mw = np.array(ob.matrix_world); V = len(ob.data.vertices)
R = (mw @ np.c_[np.array([v.co for v in ob.data.vertices]), np.ones(V)].T).T[:, :3]; C0 = (R.min(0) + R.max(0)) / 2
ven = np.zeros(V * 4, np.float32)
if 'ventData' in ob.data.color_attributes: ob.data.color_attributes['ventData'].data.foreach_get('color', ven)
crin = ven.reshape(V, 4)[:, 0] > 0.01
def base(yaw, el):
    # caméra qui regarde le centre ; avant = direction de visée
    f = np.array([math.sin(yaw) * math.cos(el), -math.cos(yaw) * math.cos(el), -math.sin(el)]); f = -f   # f : du cheval vers la caméra inversé -> visée
    up0 = np.array([0, 0, 1.0]); r = np.cross(f, up0); r /= np.linalg.norm(r); u = np.cross(r, f); return f, r, u
G = 96
mk = np.asarray(MASK[::max(1, H_ // G), ::max(1, W_ // G)][:G, :G], dtype=bool)
ys, xs = np.where(MASK); BB = (xs.min(), xs.max(), ys.min(), ys.max())
GR = 4                                              # facteur de réduction : grille 180 x 180 pour 720 x 720
MASKr = MASK[::GR, ::GR]
def silhouette(yaw, el, pts=R[::7]):
    f, r, u = base(yaw, el); X = (pts - C0) @ r; Y = (pts - C0) @ u
    # boîte du modèle projeté -> boîte du détourage (même hauteur ; centre aligné)
    s = (BB[3] - BB[2]) / max(np.ptp(Y), 1e-6); px = (X - X.min()) * s; py = (Y.max() - Y) * s
    cx = (BB[0] + BB[1]) / 2 - (px.min() + px.max()) / 2; px += cx; py += BB[2]
    hh, ww = MASKr.shape; img = np.zeros((hh, ww), bool); ix = np.clip((px / GR).astype(int), 0, ww - 1); iy = np.clip((py / GR).astype(int), 0, hh - 1); img[iy, ix] = True
    img = erode(dilate(img, 2), 1)
    return img, (s, cx, X.min(), Y.max())
def dilate(m, n):
    for _ in range(n):
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m
def erode(m, n): return ~dilate(~m, n)
def iou(A, B): return (A & B).sum() / max((A | B).sum(), 1)
cands = []
for yaw in np.radians(np.arange(-180, 180, 5)):
    for el in np.radians([-10, 0, 10, 20, 30, 40]):
        cands.append((iou(silhouette(yaw, el, R[::10])[0], MASKr), yaw, el))
cands.sort(reverse=True)
bvh0 = BVHTree.FromPolygons([Vector(p) for p in R], [tuple(p.vertices) for p in ob.data.polygons])
def pente(yaw, el):
    # sens de la profondeur : la disparité de la photo doit grandir quand le modèle est plus proche (pente < 0)
    sil, (s_, cx_, xm_, ym_) = silhouette(yaw, el, R[::5]); f_, r_, u_ = base(yaw, el)
    iy_, ix_ = np.where(MASK); k_ = max(1, len(ix_) // 1500); iy_, ix_ = iy_[::k_], ix_[::k_]
    P_ = C0 + np.outer((ix_ - cx_) / s_ + xm_, r_) + np.outer(ym_ - (iy_ - BB[2]) / s_, u_) - f_ * 3.0; t_ = []; d_ = []
    for k in range(len(ix_)):
        h = bvh0.ray_cast(Vector(P_[k]), Vector(f_), 8.0)
        if h[0] is not None: t_.append(h[3]); d_.append(DISP[iy_[k], ix_[k]])
    return np.polyfit(d_, t_, 1)[0] if len(t_) > 50 else 0
best = None
for v, yaw, el in cands[:12]:
    if v < cands[0][0] - 0.06: break
    pe = pente(yaw, el); print('[candidat] lacet %.0f° élévation %.0f° : IoU %.3f, pente profondeur %+.2f' % (math.degrees(yaw), math.degrees(el), v, pe))
    if pe < 0: best = (v, yaw, el); break
if best is None: best = cands[0]
for yaw in best[1] + np.radians(np.arange(-8, 9, 2)):
    for el in best[2] + np.radians(np.arange(-8, 9, 2)):
        v = iou(silhouette(yaw, el, R[::5])[0], MASKr)
        if v > best[0]: best = (v, yaw, el)
IOU0, YAW, EL = best; SIL0, (S_, CX, XMIN, YMAX) = silhouette(YAW, EL, R[::3]); IOU0 = iou(SIL0, MASKr)
f, r, u = base(YAW, EL)
print('[angle] lacet %.0f°, élévation %.0f°, silhouette commune (IoU) %.3f' % (math.degrees(YAW), math.degrees(EL), IOU0))
# pixel -> point du plan image (faible perspective)
def plan(px, py): return C0 + np.outer((px - CX) / S_ + XMIN, r) + np.outer(YMAX - (py - BB[2]) / S_, u)
# profondeur du modèle le long de la visée, pour caler la disparité
bvh = BVHTree.FromPolygons([Vector(p) for p in R], [tuple(p.vertices) for p in ob.data.polygons])
iy, ix = np.where(MASK); pas = max(1, len(ix) // 12000); iy, ix = iy[::pas], ix[::pas]
P0 = plan(ix + 0.5, iy + 0.5) - f * 3.0; T = np.full(len(ix), np.nan)
for k in range(len(ix)):
    h = bvh.ray_cast(Vector(P0[k]), Vector(f), 8.0)
    if h[0] is not None: T[k] = h[3]
ok = ~np.isnan(T); d = DISP[iy, ix]
A_ = np.c_[np.ones(ok.sum()), d[ok]]; al, be = np.linalg.lstsq(A_, T[ok], rcond=None)[0]      # t = al + be * disparité (be < 0)
Tp = al + be * d; NUAGE = P0 + np.outer(Tp, f)
print('[nuage] %d points ; profondeur calée sur le modèle : t = %.3f %+.3f x disparité (écart médian %.1f cm)' % (len(NUAGE), al, be, 100 * np.median(np.abs(Tp[ok] - T[ok]))))
np.save(os.path.join(dr, 'nuage.npy'), NUAGE.astype(np.float32))
# sommets visibles depuis la caméra
vis = np.zeros(V, bool)
for i in np.where(~crin)[0][::3]:
    o_ = Vector(R[i]) - Vector(f) * 3.0; h = bvh.ray_cast(o_, Vector(f), 8.0)
    if h[0] is not None and (h[0] - Vector(R[i])).length < 0.01: vis[i] = True
print('[visibles] %d sommets de peau vus par la photo' % vis.sum())
# recalage non rigide (grossier -> fin), symétrie pour le côté caché
kdN = KDTree(len(NUAGE)); [kdN.insert(Vector(p), i) for i, p in enumerate(NUAGE)]; kdN.balance()
rng = np.random.default_rng(0); iS = rng.choice(np.where(vis)[0], min(4000, int(vis.sum())), replace=False); S0 = R[iS]
kS = KDTree(len(S0)); [kS.insert(Vector(p), i) for i, p in enumerate(S0)]; kS.balance()
D = np.zeros_like(S0)
for sig in (0.20, 0.12, 0.07, 0.04):
    vois = []
    for p in S0:
        rr = kS.find_range(Vector(p), 2.5 * sig); vois.append((np.array([x[1] for x in rr]), np.exp(-0.5 * (np.array([x[2] for x in rr]) / sig) ** 2)))
    for it in range(5):
        X = S0 + D; F = np.array([np.array(kdN.find(Vector(p))[0]) for p in X]) - X
        F -= np.outer(F @ f, f) * float(os.environ.get('SANS_PROFONDEUR', '1'))   # profondeur d'une seule photo trop imprécise (±20 cm) : on ne tire que dans le plan de l'image
        Fs = np.array([(w[:, None] * F[i_]).sum(0) / w.sum() for i_, w in vois]); D += 0.5 * Fs
    print('[recalage] rayon %.2f m : écart médian modèle -> nuage %.1f mm' % (sig, 1000 * np.median(np.linalg.norm(np.array([np.array(kdN.find(Vector(p))[0]) for p in S0 + D]) - (S0 + D), axis=1))))
if os.environ.get('MODE', 'silhouette') == 'silhouette':
    # RECALAGE PAR LA SILHOUETTE (pas de profondeur à deviner) : les sommets du BORD du modèle vu sous l'angle de la photo
    # (normale presque perpendiculaire à la visée) sont tirés, dans le plan de l'image, vers le bord le plus proche du détourage ;
    # champ lisse du grossier au fin ; le reste du corps suit le champ.
    bordP = MASK & ~erode(MASK, 1); by_, bx_ = np.where(bordP)
    kB = KDTree(len(bx_)); [kB.insert(Vector((float(x), float(y), 0)), i) for i, (x, y) in enumerate(zip(bx_, by_))]; kB.balance()
    NRM = np.array([(ob.matrix_world.to_3x3() @ v.normal).normalized()[:] for v in ob.data.vertices])
    rim = (~crin) & (np.abs(NRM @ f) < 0.35)
    # seulement le CONTOUR EXTÉRIEUR : sommets qui tombent sur le bord de la silhouette du modèle lui-même (pas les bords intérieurs)
    xx0, yy0 = (R - C0) @ r, (R - C0) @ u; px0 = ((xx0 - XMIN) * S_ + CX).astype(int); py0 = ((YMAX - yy0) * S_ + BB[2]).astype(int)
    okp = (px0 >= 0) & (px0 < W_) & (py0 >= 0) & (py0 < H_); silM = np.zeros((H_, W_), bool); silM[py0[okp], px0[okp]] = True
    silM = erode(dilate(silM, 3), 2); bordM = silM & ~erode(silM, 2)
    surbord = np.zeros(V, bool); surbord[okp] = bordM[py0[okp], px0[okp]]
    rim &= surbord
    print('[silhouette] %d sommets sur le contour extérieur du modèle' % rim.sum())
    iR = rng.choice(np.where(rim)[0], min(5000, int(rim.sum())), replace=False); S0 = R[iR]
    kS = KDTree(len(S0)); [kS.insert(Vector(p), i) for i, p in enumerate(S0)]; kS.balance()
    D = np.zeros_like(S0)
    def projette(X): return (X - C0) @ r, (X - C0) @ u
    for sig in (0.20, 0.12, 0.07, 0.04):
        vois = []
        for p in S0:
            rr = kS.find_range(Vector(p), 2.5 * sig); vois.append((np.array([x[1] for x in rr]), np.exp(-0.5 * (np.array([x[2] for x in rr]) / sig) ** 2)))
        for it in range(5):
            X = S0 + D; xx, yy = projette(X); px = (xx - XMIN) * S_ + CX; py = (YMAX - yy) * S_ + BB[2]
            F = np.zeros_like(X)
            for i in range(len(X)):
                (bx, by, _), j, dpx = kB.find(Vector((px[i], py[i], 0)))
                if dpx < 25: F[i] = r * ((bx - px[i]) / S_) + u * (-(by - py[i]) / S_)
            Fs = np.array([(w[:, None] * F[i_]).sum(0) / w.sum() for i_, w in vois]); D += 0.5 * Fs
        xx, yy = projette(S0 + D); px = (xx - XMIN) * S_ + CX; py = (YMAX - yy) * S_ + BB[2]
        print('[silhouette] rayon %.2f m : écart médian bord du modèle -> bord de la photo %.1f px' % (sig, np.median([kB.find(Vector((a_, b_, 0)))[2] for a_, b_ in zip(px, py)])))
D = np.clip(D, -0.08, 0.08)
SF = 0.06
def champ(Q):
    out = np.zeros_like(Q)
    for i, p in enumerate(Q):
        for sgn in (1, -1):          # côté caché : déplacement du point miroir (x -> -x), x du déplacement inversé
            pp = p.copy(); pp[0] = C0[0] + sgn * (p[0] - C0[0]); rr = kS.find_range(Vector(pp), 3 * SF)
            if rr:
                idx = np.array([x[1] for x in rr]); w = np.exp(-0.5 * (np.array([x[2] for x in rr]) / SF) ** 2); dd = (w[:, None] * D[idx]).sum(0) / w.sum()
                if sgn < 0: dd[0] = -dd[0]
                out[i] = dd; break
    return out
DV = champ(R); DV[crin] = champ(R[crin]) * 0.6          # crins : suivent un peu (pas de déformation des mèches)
newR = R + DV; mwi = np.linalg.inv(mw)
ob.data.vertices.foreach_set('co', ((mwi @ np.c_[newR, np.ones(V)].T).T[:, :3]).astype(np.float32).ravel()); ob.data.update()
# os : suivent le champ
bpy.context.view_layer.objects.active = arm
for o in sc.objects: o.select_set(False)
arm.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); amw = arm.matrix_world; ami = amw.inverted(); eb = arm.data.edit_bones
H = np.array([(amw @ b.head)[:] for b in eb]); Q = np.array([(amw @ b.tail)[:] for b in eb]); dH = champ(H); dQ = champ(Q)
for b, h, q in zip(eb, H + dH, Q + dQ): b.head = ami @ Vector(h); b.tail = ami @ Vector(q)
bpy.ops.object.mode_set(mode='OBJECT'); arm.data.pose_position = 'POSE'
for k in (ob.data.shape_keys.key_blocks if ob.data.shape_keys else []): k.mute = False
SIL1 = silhouette(YAW, EL, newR[::3])[0]; IOU1 = iou(SIL1, MASKr)
print('[résultat] sommets déplacés : médiane %.1f mm, max %.1f cm ; silhouette commune avec la photo %.3f -> %.3f' % (1000 * np.median(np.linalg.norm(DV, axis=1)), 100 * np.linalg.norm(DV, axis=1).max(), IOU0, IOU1))
json.dump({'lacet_deg': math.degrees(YAW), 'elevation_deg': math.degrees(EL), 'iou_avant': float(IOU0), 'iou_apres': float(IOU1), 'points_nuage': int(len(NUAGE)),
           'camera': {'f': f.tolist(), 'r': r.tolist(), 'u': u.tolist(), 'C0': C0.tolist(), 'S': float(S_), 'CX': float(CX), 'XMIN': float(XMIN), 'YMAX': float(YMAX), 'BB2': float(BB[2])}}, open(os.path.join(dr, 'recalage.json'), 'w'))
np.savez_compressed(os.path.join(dr, 'silhouettes.npz'), photo=MASKr, avant=SIL0, apres=SIL1)
bpy.ops.wm.save_as_mainfile(filepath=out_b); print('[écrit]', out_b)

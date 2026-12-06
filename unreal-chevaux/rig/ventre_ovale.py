# Ventre de Perle : section ronde (ovale) au lieu d'un caisson à arêtes.
# Pour chaque tranche du tronc (de la sangle au grasset), la moitié basse de la section est ramenée vers une demi-ellipse
# (largeur = largeur du tronc à mi-hauteur, hauteur = du centre au bas du ventre). Étriers, sangles et jambes protégés.
# Blender -b --factory-startup -P ventre_ovale.py -- <entree.blend> <sortie.blend>   (FORCE=0..1, défaut 0.85)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
FORCE = float(os.environ.get('FORCE', '0.85'))
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
me = ob.data; n = len(me.vertices)
P = np.zeros(n * 3); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
E = np.zeros(len(me.edges) * 2, int); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2)
nom = {g.index: g.name for g in ob.vertex_groups}
wj = np.zeros(n)
for v in me.vertices:
    for g in v.groups:
        if any(t in nom[g.group] for t in ('Arm', 'Leg', 'Foot', 'Toe', 'Shoulder')): wj[v.index] += g.weight
B = lambda k: np.array((arm.matrix_world @ arm.data.bones[k].head_local)[:])
y_av = B('LeftArm')[1] + 0.10; y_ar = B('LeftLeg')[1] + 0.06; z_dos = B('Spine1')[2]
x, y, z = P[:, 0], P[:, 1], P[:, 2]
lisse = lambda v, a_, b_: np.clip((v - a_) / (b_ - a_), 0, 1)
# profil du tronc par tranche : bas du ventre, centre, demi-largeur à mi-hauteur
bins = np.linspace(y_av - 0.06, y_ar + 0.06, 30); yc = (bins[:-1] + bins[1:]) / 2
zb, zm, la = [], [], []
for i in range(len(bins) - 1):
    s = (y > bins[i]) & (y < bins[i + 1]) & (wj < 0.4) & (z > 0.5) & (z < z_dos)
    sc_ = s & (np.abs(x) < 0.07)
    b_ = z[sc_].min() if sc_.sum() else np.nan
    c_ = b_ + 0.42 * (z_dos - b_)
    band = s & (np.abs(z - c_) < 0.03)
    zb.append(b_); zm.append(c_); la.append(np.percentile(np.abs(x[band]), 97) if band.sum() > 10 else np.nan)
zb, zm, la = map(np.array, (zb, zm, la)); ok = ~(np.isnan(zb) | np.isnan(la))
# lissage du profil le long du corps (pas de marche entre tranches)
k = np.ones(5) / 5
f = lambda arr: np.convolve(np.pad(arr[ok], 2, mode='edge'), k, 'valid')
ZB, ZM, LA, YC = f(zb), f(zm), f(la), yc[ok]
zb_y, zm_y, la_y = (lambda q, A=A: np.interp(q, YC, A) for A in (ZB, ZM, LA))
cz = zm_y(y); bz = cz - zb_y(y); ax = la_y(y)
# zone : moitié basse du tronc, entre sangle et grasset, hors jambes
fy = lisse(y, y_av - 0.04, y_av + 0.08) * (1 - lisse(y, y_ar - 0.06, y_ar + 0.04))
fz = 1 - lisse(z, cz - 0.02, cz + 0.06)
fj = 1 - lisse(wj, 0.3, 0.6)
dx = x; dz = z - cz; r = np.sqrt((dx / ax) ** 2 + (dz / np.maximum(bz, 1e-3)) ** 2) + 1e-9
# protection : pièces qui pendent hors de l'ellipse (étriers, sangles) -> on ne touche pas ce qui sort de > 25 %
prot = (r > 1.25) | (np.abs(x) > ax * 1.15)
M = FORCE * fy * fz * fj * (~prot)

# protection des détails fins (selle capitonnée, chaînettes, sangles, franges) : ce qui dépasse d'une version
# légèrement lissée de plus de DET mètres, dilaté de quelques anneaux, n'est jamais touché
_deg = np.bincount(E.ravel(), minlength=n).astype(float); _deg[_deg == 0] = 1
def _moy(X):
    S = np.zeros_like(X); np.add.at(S, E[:, 0], X[E[:, 1]]); np.add.at(S, E[:, 1], X[E[:, 0]]); return S / _deg[:, None]
_Q = P.copy()
for _ in range(6): _Q += 0.5 * (_moy(_Q) - _Q)
_dn = np.linalg.norm(P - _Q, axis=1); print('[détail] centiles 50/80/95', np.round(np.percentile(_dn, [50, 80, 95]) * 1000, 2), 'mm')
_det = _dn > float(os.environ.get('DET', '0.0018'))
_pd = _det.astype(float)
for _ in range(int(os.environ.get('DIL', '3'))): _pd = np.maximum(_pd, (_moy(_pd[:, None])[:, 0] > 0.34).astype(float))
print('[détails protégés]', int(_pd.sum()))
M *= (1 - _pd)
# bord bas de la selle (premiers détails fins sur le flanc) : on ne travaille que la peau en dessous
_hb = z - np.interp(y, *(lambda yy, zz: (yy, zz))(*np.unique(np.round(y, 2), return_index=True)[:1], np.array([0])) ) if False else None
_bins = np.linspace(y.min(), y.max(), 60); _bord = np.full(len(_bins) - 1, np.nan)
for _i in range(len(_bins) - 1):
    _s = _det & (y > _bins[_i]) & (y < _bins[_i + 1]) & (np.abs(x) > 0.12) & (wj < 0.3) & (z > 0.8) & (z < z_dos)
    if _s.sum() > 5: _bord[_i] = np.percentile(z[_s], 3)
_yc = (_bins[:-1] + _bins[1:]) / 2; _ok = ~np.isnan(_bord)
_zs = np.interp(y, _yc[_ok], _bord[_ok]) if _ok.sum() > 2 else np.full(n, 9.0)
_sel = 1 - lisse(z, _zs - 0.04, _zs - 0.012)
print('[bord selle] z moyen %.2f' % np.nanmean(_bord))
M *= _sel
adj = np.zeros(n);
deg = np.bincount(E.ravel(), minlength=n).astype(float); deg[deg == 0] = 1
def moy(X):
    S = np.zeros_like(X); np.add.at(S, E[:, 0], X[E[:, 1]]); np.add.at(S, E[:, 1], X[E[:, 0]]); return S / deg[:, None]
for _ in range(6): M = np.minimum(M, moy(M[:, None])[:, 0] * 1.0 + 0.0) if False else moy(M[:, None])[:, 0] * 0.5 + M * 0.5
# projection sur l'ellipse (le long du rayon depuis le centre de la tranche)
Pn = P.copy()
Pn[:, 0] = x / r; Pn[:, 2] = cz + dz / r
P = P + M[:, None] * (Pn - P)
# raccord doux
for _ in range(15):
    for lam in (0.5, -0.53): P += lam * np.clip(M * 1.3, 0, 1)[:, None] * (moy(P) - P)
me.vertices.foreach_set('co', P.ravel()); me.update()
print('[ovale] sommets modifiés', int((M > 0.05).sum()), 'déplacement max %.1f cm' % (100 * np.abs(M[:, None] * (Pn - P)).max()))
bpy.ops.wm.save_as_mainfile(filepath=a[1])
print('[ok]', a[1])

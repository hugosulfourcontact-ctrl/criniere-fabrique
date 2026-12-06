# Ventre de Perle : forme ronde de vrai cheval (tonneau) au lieu d'un dessous plat + pli dur vers la cuisse.
# 1) ligne du dessous redessinée : point bas juste derrière la sangle, remonte doucement vers le flanc
# 2) lissage Taubin (sans perte de volume) de la zone ventre / flanc / jonction cuisse
# 3) poids de peau lissés dans la même zone : la peau du flanc suit progressivement la cuisse (plus d'angle quand la jambe bouge)
# Étriers et sangles protégés. Jambes non touchées (poids des os de jambe > 0,6).
# Blender -b --factory-startup -P ventre_rond.py -- <entree.blend> <sortie.blend>
import bpy, sys, os, numpy as np
ENV = lambda k, d: float(os.environ.get(k, d))
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
me = ob.data; n = len(me.vertices)
P = np.zeros(n * 3); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
Nm = np.zeros(n * 3); me.vertices.foreach_get('normal', Nm); Nm = Nm.reshape(-1, 3)
E = np.zeros(len(me.edges) * 2, int); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2)
nom = {g.index: g.name for g in ob.vertex_groups}; G = len(nom)
W = np.zeros((n, G), np.float32)
for v in me.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
jambe = [i for i, k in nom.items() if any(t in k for t in ('Arm', 'Leg', 'Foot', 'Toe', 'Shoulder'))]
wj = W[:, jambe].sum(1)
B = lambda k: np.array((arm.matrix_world @ arm.data.bones[k].head_local)[:])
y_av = B('LeftArm')[1] + 0.12; y_ar = B('LeftLeg')[1] + ENV('ARR', 0.02)
y_av = y_av + ENV('DEB', 0.0) * (y_ar - y_av)   # DEB=0.5 : seulement la moitié arrière          # de la sangle au grasset
z_dos = B('Spine1')[2]
x, y, z = P[:, 0], P[:, 1], P[:, 2]
# bas actuel du ventre (axe central), par tranche
bins = np.linspace(y_av - 0.1, y_ar + 0.05, 24); zb = []
for i in range(len(bins) - 1):
    s = (y > bins[i]) & (y < bins[i + 1]) & (np.abs(x) < 0.08) & (z > 0.55) & (z < z_dos - 0.15) & (wj < 0.5)
    zb.append(z[s].min() if s.sum() else np.nan)
yc = (bins[:-1] + bins[1:]) / 2; zb = np.array(zb); ok = ~np.isnan(zb); zb_y = lambda q: np.interp(q, yc[ok], zb[ok])
# ligne cible : point bas un peu derrière la sangle, remonte vers le flanc (tonneau)
y0 = y_av + 0.30 * (y_ar - y_av); zmin = np.nanmin(zb[ok]) + 0.004
z_front = zb_y(y_av); z_back = zb_y(y_ar) + ENV('RELEVE', 0.03)
def cible(q):
    t = np.where(q < y0, (q - y0) / (y_av - y0), (q - y0) / (y_ar - y0)); t = np.clip(t, 0, 1.3)
    return np.where(q < y0, zmin + (z_front - zmin) * t ** 2, zmin + (z_back - zmin) * t ** 2)
# zone : ventre + flanc bas, entre sangle et grasset ; fondu doux sur les bords ; jambes exclues
lisse = lambda v, a_, b_: np.clip((v - a_) / (b_ - a_), 0, 1)
fy = lisse(y, y_av - 0.08, y_av + 0.04) * (1 - lisse(y, y_ar - 0.02, y_ar + 0.12))
hb = z - zb_y(y)                                   # hauteur au-dessus du bas du ventre
fz = 1 - lisse(hb, ENV('HB0', 0.18), ENV('HB1', 0.42))
fj = np.where(z > B('LeftLeg')[2] + 0.06, 1 - lisse(wj, ENV('WJ0', 0.6), ENV('WJ1', 0.9)), 1 - lisse(wj, 0.3, 0.55))   # au-dessus du grasset la peau de cuisse est lissée aussi
M = fy * fz * fj
# protection : étriers, sangles, quartiers de selle (pièces fines qui pendent sous la selle)
etr = (y > y_av - 0.12) & (y < y_av + 0.30) & (np.abs(x) > 0.06) & (z < zb_y(y) + 0.06) & (hb < 0.06) & (np.abs(x) > 0.5 * np.abs(x).max() * 0.25)
pr = etr.astype(float)
adj = [[] for _ in range(n)]
for i, j in E: adj[i].append(j); adj[j].append(i)
for _ in range(3):   # dilate la protection
    pr = np.maximum(pr, np.array([max([pr[j] for j in adj[i]] + [pr[i]]) for i in range(n)]))
M *= (1 - pr)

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
print('[zone] sommets actifs', int((M > 0.05).sum()), 'protégés', int(pr.sum()))
# 1) ligne du dessous
d = ENV('LIGNE', 1.0) * (cible(y) - zb_y(y)) * np.exp(-(hb / 0.12) ** 2) * fy * fj * (1 - pr)
P[:, 2] += d
print('[ligne] déplacement max %.1f cm' % (100 * np.abs(d).max()))
# 2) lissage Taubin dans la zone
deg = np.bincount(E.ravel(), minlength=n).astype(float); deg[deg == 0] = 1
def moy(X):
    S = np.zeros_like(X); np.add.at(S, E[:, 0], X[E[:, 1]]); np.add.at(S, E[:, 1], X[E[:, 0]]); return S / deg[:, None]
if ENV('CREUX', 0) > 0:
    # comble seulement les creux : surface très lissée Ps ; là où la peau est SOUS Ps (rainure), on la remonte vers Ps
    Ps = P.copy()
    for _ in range(int(ENV('IT', 80))): Ps += 0.5 * (moy(Ps) - Ps)
    Nn = moy(Nm); Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-9)
    d = ((Ps - P) * Nn).sum(1); d = np.maximum(d, 0) * ENV('CREUX', 1)
    print('[creux] profondeur max comblée %.1f cm' % (100 * (M * d).max()))
    P = P + (M * d)[:, None] * Nn
    for _ in range(6):
        for lam in (0.5, -0.53): P += lam * M[:, None] * (moy(P) - P)
elif ENV('BANDE', 0) > 0:
    # filtre passe-bande : P_lisse garde la grande forme mais rétrécit ; on lui rend son volume avec la version
    # très lissée de l'écart (D_bas). Les bosses moyennes (sculpture Rodin) disparaissent, la silhouette reste.
    Ps = P.copy()
    for _ in range(int(ENV('IT', 60))): Ps += 0.5 * (moy(Ps) - Ps)
    D = P - Ps
    for _ in range(int(ENV('IT', 60)) * 3): D += 0.5 * (moy(D) - D)
    P = P + M[:, None] * ((Ps + D) - P)
else:
    for _ in range(int(ENV('IT', 30))):
        for lam in (0.55, -0.58):
            P += lam * M[:, None] * (moy(P) - P)
me.vertices.foreach_set('co', P.ravel()); me.update()
# 3) poids lissés dans la zone (+ bord de la zone), renormalisés
Mw = np.clip(M * 1.5, 0, 1)
for _ in range(16):
    W += 0.5 * Mw[:, None] * (moy(W) - W)
W = np.clip(W, 0, 1); W /= np.maximum(W.sum(1, keepdims=True), 1e-6)
idx = np.where(Mw > 0.01)[0]
for g in range(G):
    vg = ob.vertex_groups[g]; col = W[idx, g]
    for i, w in zip(idx, col):
        if w > 1e-3: vg.add([int(i)], float(w), 'REPLACE')
        else: vg.remove([int(i)])
bpy.ops.wm.save_as_mainfile(filepath=a[1])
print('[ok] ventre arrondi ->', a[1])

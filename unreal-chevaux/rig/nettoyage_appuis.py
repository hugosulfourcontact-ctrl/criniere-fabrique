# Nettoyage d'une allure capturée (MoCapAnything) : sabots calés au sol, sans glissement ni enfoncement, boucle fermée.
# 1) appuis détectés sur le mouvement capturé (plus longue suite d'images où le sabot est bas, par jambe)
# 2) trajectoire cible du sabot : appui = posé au sol, recul rectiligne ; vol = trajectoire capturée, jamais sous le sol
# 3) IK Blender (2 os postérieurs, 3 os antérieurs) + boucle fermée sur le maillage déformé, puis cuisson
# 4) boucle : les dernières images sont fondues vers les premières
# Blender -b --factory-startup -P nettoyage_appuis.py -- <cheval.blend> <ActionSource> <ActionSortie>   (env APPUI_MAX = part max de foulée en appui)
import bpy, sys, os, math, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--') + 1:]; BL, ASRC, AOUT = a[0], a[1], a[2]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
pb = arm.pose.bones
for p in pb: p.rotation_mode = 'QUATERNION'; p.scale = (1, 1, 1)
SRC = bpy.data.actions[ASRC]; f0, f1 = map(int, SRC.frame_range); N = f1 - f0
JAMBE = {'AVG': ('LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'), 'AVD': ('RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'),
         'ARG': ('LeftHindFoot', 'LeftHindToeBase', 'LeftHindToeBase'), 'ARD': ('RightHindFoot', 'RightHindToeBase', 'RightHindToeBase')}
nom = {g.index: g.name for g in ob.vertex_groups}
semelle = {k: np.array([v.index for v in ob.data.vertices if any(nom[g.group] == j[2] and g.weight > 0.5 for g in v.groups)]) for k, j in JAMBE.items()}
def mesh_world():
    dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); m = e.to_mesh()
    nv = len(m.vertices); c = np.zeros(nv * 3, np.float32); m.vertices.foreach_get('co', c); e.to_mesh_clear()
    return (np.array(ob.matrix_world) @ np.c_[c.reshape(-1, 3), np.ones(nv)].T).T[:, :3]
def bas(C, k):
    s = C[semelle[k]]; return s[s[:, 2] <= np.percentile(s[:, 2], 10)].mean(0)
arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); R0 = mesh_world()
SOL = float(min(bas(R0, k)[2] for k in JAMBE)); H = float(np.ptp(R0[:, 2])); arm.data.pose_position = 'POSE'
# ---- 1) mouvement capturé : position du sabot et pose de chaque image
arm.animation_data.action = SRC
cap = {k: [] for k in JAMBE}; poses = []
for j in range(N):
    sc.frame_set(f0 + j); C = mesh_world()
    for k in JAMBE: cap[k].append(bas(C, k))
    poses.append({p.name: (p.rotation_quaternion.copy(), p.location.copy()) for p in pb})
cap = {k: np.array(v) for k, v in cap.items()}
# lissage temporel circulaire (3 images) des positions capturées
lis = lambda x: (np.roll(x, 1, 0) + 2 * x + np.roll(x, -1, 0)) / 4
cap = {k: lis(v) for k, v in cap.items()}
APP = {}
for k in JAMBE:
    z = cap[k][:, 2] - SOL; AM = float(os.environ.get('APPUI_MAX', '0.36'))
    if os.environ.get('DETECT') == 'vitesse':
        # appui = le sabot RECULE (animation sur place : le corps avance, le sabot posé glisse vers l'arrière) ; robuste quand le sabot se lève peu
        yy = cap[k][:, 1]; vy = (np.roll(yy, -1) - np.roll(yy, 1)) / 2
        recul = 1.0 if bas(R0, 'AVG')[1] < bas(R0, 'ARG')[1] else -1.0   # l'avant du cheval est du côté des antérieurs : reculer = aller vers les postérieurs
        bas_ = vy * recul > 0
    else:
        bas_ = z <= np.percentile(z, 100 * AM)      # les images les plus basses (part = durée d'appui max)
    # plus longue suite circulaire d'images basses
    best = (0, 0);
    for s in range(N):
        if bas_[s] and not bas_[s - 1]:
            L = 0
            while L < N and bas_[(s + L) % N]: L += 1
            if L > best[1]: best = (s, L)
    s, L = best; Lmax = int(round(float(os.environ.get('APPUI_MAX', '0.36')) * N))   # galop ~0,36 ; petit galop ~0,42 ; trot ~0,48 ; pas ~0,65
    if L > Lmax:   # on garde la fenêtre de Lmax images la plus basse
        cand = [(sum(z[(s + d + i) % N] for i in range(Lmax)), (s + d) % N) for d in range(L - Lmax + 1)]
        s = min(cand)[1]; L = Lmax
    APP[k] = (s, L)
print('[appuis détectés] (début, durée)', APP)
# SYNC="AVG+ARD,AVD+ARG" (trot) : les sabots d'une même diagonale se posent et décollent ensemble (biomécanique du trot)
for paire in [p for p in os.environ.get('SYNC', '').split(',') if '+' in p]:
    k1, k2 = paire.split('+'); (s1, L1), (s2, L2) = APP[k1], APP[k2]
    d = (s2 - s1) % N; d = d - N if d > N / 2 else d
    sm = int(round(s1 + d / 2)) % N; Lm = int(round((L1 + L2) / 2)); APP[k1] = APP[k2] = (sm, Lm)
if os.environ.get('SYNC'): print('[appuis synchronisés]', APP)
def dans(k, j):
    s, L = APP[k]; return (j - s) % N < L
# vitesse du sol COMMUNE aux 4 sabots (le sol défile à la même vitesse sous tous les pieds posés) : médiane des reculs capturés
_v = []
for _k, (_s, _L) in APP.items():
    if _L > 1: _v.append((cap[_k][(_s + _L - 1) % N][1] - cap[_k][_s][1]) / (_L - 1))
V_SOL = float(np.median(_v)) if _v else 0.0
SOL_COMMUN = os.environ.get('SOL_COMMUN', '1') == '1'
print('[vitesse du sol] %.4f m/image (commune aux 4 sabots : %s)' % (V_SOL, SOL_COMMUN))
def cible(k, j):
    s, L = APP[k]; x = cap[k][j]
    if dans(k, j):
        i = (j - s) % N; u = i / max(L - 1, 1)
        y0 = cap[k][s][1]; y1 = cap[k][(s + L - 1) % N][1]
        if SOL_COMMUN: return np.array([x[0], (y0 + y1) / 2 + V_SOL * (i - (L - 1) / 2), SOL])
        return np.array([x[0], y0 + (y1 - y0) * u, SOL])
    # oscillation : trajectoire capturée, jamais sous le sol, avec un arc minimal de dégagement du sabot (LEVE = part de la hauteur).
    # RACCORD : la trajectoire capturée est décalée pour partir exactement du point où l'appui s'arrête et arriver exactement
    # au point où le prochain appui commence (sinon le sabot saute en avant/en arrière au décollage et au poser = glissement).
    s_, L_ = APP[k]; u = ((j - s_ - L_) % N) / max(N - L_, 1); u = min(max(u, 0), 1)
    fin, deb = (s_ + L_ - 1) % N, s_
    d0 = cible(k, fin)[1] - cap[k][fin][1]; d1 = cible(k, deb)[1] - cap[k][deb][1]
    lisse = u * u * (3 - 2 * u)
    arc = float(os.environ.get('LEVE', '0')) * H * math.sin(math.pi * u)
    y = x[1] + d0 + (d1 - d0) * lisse
    # DÉCOLLER / ATTERRIR VERTICALEMENT : pendant les premières et dernières images du vol, le sabot continue de suivre le sol
    # (même vitesse que pendant l'appui) en montant / descendant, puis seulement il part vers l'avant (comme un vrai sabot).
    R = float(os.environ.get('BORD', '0.10')) * N
    if R > 0:
        # en 2 temps : (A) R/2 images : le sabot MONTE jusqu'à DEGAGE en suivant exactement le sol ; (B) R images : il part vers l'avant
        i_v = (j - s_ - L_) % N; reste = (N - L_) - 1 - i_v           # images depuis le lever / jusqu'au prochain poser
        RA = max(1.0, R / 2); DEG = float(os.environ.get('DEGAGE', '0.016')) * H     # ~3 cm pour un cheval de 1,9 m
        def ligne(idx_app, t): return cible(k, idx_app)[1] + V_SOL * t
        zmin = 0.0
        for n_, ref, sg in ((i_v, fin, 1), (reste, deb, -1)):
            if n_ < RA:
                y = ligne(ref, sg * (n_ + 1)); zmin = max(zmin, DEG * (n_ + 1) / RA)
            elif n_ < RA + R:
                w = 1 - (n_ + 1 - RA) / (R + 1); w = w * w * (3 - 2 * w)
                y = w * ligne(ref, sg * (n_ + 1)) + (1 - w) * y; zmin = max(zmin, DEG)
        arc = max(arc, zmin, 0.03 * H * math.sin(math.pi * u))
    return np.array([x[0], y, max(x[2], SOL + 0.015 * H, SOL + arc)])
# ---- 2-3) IK + boucle fermée
TMP = bpy.data.actions.new('NTMP'); arm.animation_data.action = TMP
for j, kk in enumerate(poses):
    for p in pb:
        p.rotation_quaternion, p.location = kk[p.name]; p.keyframe_insert('rotation_quaternion', frame=j)
        if p.name == 'Hips': p.keyframe_insert('location', frame=j)
MODE_OS = os.environ.get('MODE_OS', '1') == '1'
# MODE_OS : l'IK vise directement l'articulation du sabot (tête de l'os ToeBase), position exacte et sans bruit ;
# le décalage tête du sabot -> semelle est mesuré une fois au milieu de l'appui (sabot à plat).
# l'IK porte sur l'os AU-DESSUS du sabot (canon) : sa queue = l'articulation du sabot ; le sabot lui-même reste hors de la chaîne,
# donc son verrouillage « à plat » (Copy Rotation) n'est pas écrasé par le solveur IK.
IKOS = {k: ((JAMBE[k][1] if k.startswith('AV') else JAMBE[k][0]) if MODE_OS else JAMBE[k][0]) for k in JAMBE}
def point_ik(k): return arm.matrix_world @ pb[IKOS[k]].tail
OFF = {k: np.zeros(3) for k in JAMBE}
if MODE_OS:
    arm.animation_data.action = TMP
    for k in JAMBE:
        s_, L_ = APP[k]; m_ = (s_ + L_ // 2) % N; sc.frame_set(m_); C = mesh_world()
        OFF[k] = np.array(point_ik(k)[:]) - bas(C, k)
cns = []
for k in JAMBE:
    e = bpy.data.objects.new('cible_' + k, None); sc.collection.objects.link(e)
    c = pb[IKOS[k]].constraints.new('IK'); c.target = e; c.use_tail = True; c.use_stretch = False
    if MODE_OS: c.chain_count = int(os.environ.get('CHAINE_AV', '3')) if k.startswith('AV') else int(os.environ.get('CHAINE_AR', '2'))   # 4/3 (épaule, cuisse) testé : peau et ventre pires
    else: c.chain_count = 3 if k.startswith('AV') else int(os.environ.get('CHAINE_AR', '2'))
    for j in range(N):
        sc.frame_set(j); e.location = point_ik(k); e.keyframe_insert('location', frame=j)
    cns.append((k, c, e))
# SABOT À PLAT pendant l'appui : l'os du sabot (ToeBase) garde la même orientation dans le monde du poser au lever
# (contrainte Copy Rotation vers une cible fixe, influence 1 en appui, fondue sur 2 images) ; seul le boulet plie au-dessus.
verrous = []
if os.environ.get('SABOT_PLAT', '1') == '1':
    for k in JAMBE:
        s_, L_ = APP[k]; os_ = JAMBE[k][2]
        if L_ < 2: continue
        sc.frame_set((s_ + L_ // 2) % N); R = (arm.matrix_world @ pb[os_].matrix).to_quaternion()
        r = bpy.data.objects.new('rot_' + k, None); sc.collection.objects.link(r); r.rotation_mode = 'QUATERNION'; r.rotation_quaternion = R
        cr = pb[os_].constraints.new('COPY_ROTATION'); cr.target = r; cr.target_space = cr.owner_space = 'WORLD'
        RAMPE = max(2, int(round(0.08 * N)))          # transition EN L'AIR (avant le poser, après le lever) : tout l'appui est à plat
        for j in range(N):
            i = (j - s_) % N
            if i < L_: w = 1.0
            else:
                d = min(i - (L_ - 1), N - i)                 # distance (en images) au lever ou au prochain poser
                u = max(0.0, 1.0 - d / (RAMPE + 1)); w = u * u * (3 - 2 * u)
            cr.influence = w; cr.keyframe_insert('influence', frame=j)
        verrous.append((os_, cr, r))
    print('[sabots à plat] verrouillés pendant l\'appui :', [v[0] for v in verrous])
voulu = {(k, j): cible(k, j) for k in JAMBE for j in range(N)}
def boucle(nit):
    global meilleur
    meilleur = {}
    for it in range(nit):
        em = 0.0
        for j in range(N):
            sc.frame_set(j); C = None if MODE_OS else mesh_world()
            for k, c, e in cns:
                mes = (np.array(point_ik(k)[:]) - OFF[k]) if MODE_OS else bas(C, k)
                err = voulu[k, j] - mes; err[0] = 0; en = float(np.linalg.norm(err)); em = max(em, en)
                fc = [f for f in e.animation_data.action.fcurves if f.data_path == 'location']
                kps = [[kp for kp in fc[ax].keyframe_points if int(round(kp.co[0])) == j][0] for ax in (1, 2)]
                cur = (kps[0].co[1], kps[1].co[1])
                if (k, j) not in meilleur or en < meilleur[k, j][0]: meilleur[k, j] = (en, cur)
                for kp, ax in zip(kps, (1, 2)):
                    dv = (1.0 if MODE_OS else 0.6) * float(err[ax]); kp.co[1] += dv; kp.handle_left[1] += dv; kp.handle_right[1] += dv
        print('[boucle]', it, 'erreur max %.1f %%H' % (100 * em / H))
    for k, c, e in cns:
        fc = [f for f in e.animation_data.action.fcurves if f.data_path == 'location']
        for (kk_, j), (en, cur) in meilleur.items():
            if kk_ != k: continue
            for v, ax in zip(cur, (1, 2)):
                kp = [kp for kp in fc[ax].keyframe_points if int(round(kp.co[0])) == j][0]
                dv = v - kp.co[1]; kp.co[1] += dv; kp.handle_left[1] += dv; kp.handle_right[1] += dv
    print('[meilleur] erreur max %.1f %%H' % (100 * max(v[0] for v in meilleur.values()) / H))
boucle(int(os.environ.get('ITER', '8' if os.environ.get('MODE_OS', '1') == '1' else '14')))
# BASSIN : aux instants où une jambe n'atteint pas sa cible (portée), le bassin descend un peu (lissé dans le temps,
# descente moyenne <= 2 cm, max 4 cm) : comme un vrai cheval qui fléchit la hanche au poser. Puis on refait la boucle.
if os.environ.get('BASSIN', '0') == '1':
    e_j = np.array([max(meilleur[k, j][0] for k in JAMBE) for j in range(N)])
    d = np.clip(0.8 * np.maximum(e_j - 0.005, 0), 0, 0.04)
    sig = max(1.0, 0.05 * N); ker = np.exp(-0.5 * (np.arange(-3 * int(sig) - 1, 3 * int(sig) + 2) / sig) ** 2); ker /= ker.sum()
    d = np.array([sum(ker[t] * d[(j + t - len(ker) // 2) % N] for t in range(len(ker))) for j in range(N)])
    if d.mean() > 0.02: d *= 0.02 / d.mean()
    hb = arm.data.bones['Hips']
    vl = hb.matrix_local.to_3x3().inverted() @ (arm.matrix_world.to_3x3().inverted() @ Vector((0, 0, -1)))
    fcs = [f for f in TMP.fcurves if f.data_path == 'pose.bones["Hips"].location']
    for f in fcs:
        for kp in f.keyframe_points:
            jj = int(round(kp.co[0]))
            if 0 <= jj < N: dv = d[jj] * vl[f.array_index]; kp.co[1] += dv; kp.handle_left[1] += dv; kp.handle_right[1] += dv
        f.update()
    print('[bassin] descente moyenne %.1f cm, max %.1f cm' % (100 * d.mean(), 100 * d.max()))
    boucle(int(os.environ.get('ITER2', '6')))

ordre = []
def visite(b): ordre.append(b.name); [visite(c) for c in b.children]
[visite(b) for b in arm.data.bones if b.parent is None]
baked = []
for j in range(N):
    sc.frame_set(j); baked.append({n: pb[n].matrix.copy() for n in ordre})
for k, c, e in cns: pb[IKOS[k]].constraints.remove(c); bpy.data.objects.remove(e)
for os_, cr, r in verrous: pb[os_].constraints.remove(cr); bpy.data.objects.remove(r)
old = bpy.data.actions.get(AOUT)
if old: bpy.data.actions.remove(old)
OUT = bpy.data.actions.new(AOUT); OUT.use_fake_user = True; arm.animation_data.action = OUT
for j in range(N):
    for n in ordre:
        Mb = baked[j][n]; pb[n].matrix = Matrix.Translation(Mb.to_translation()) @ Mb.to_quaternion().to_matrix().to_4x4(); pb[n].scale = (1, 1, 1); bpy.context.view_layer.update()  # orthonormé, échelle 1
    for p in pb:
        p.keyframe_insert('rotation_quaternion', frame=j)
        if p.name == 'Hips': p.keyframe_insert('location', frame=j)
# ---- 4) boucle fermée : clé finale = première image
for fc in OUT.fcurves:
    if len(fc.keyframe_points): fc.keyframe_points.insert(N, fc.keyframe_points[0].co[1])
bpy.data.actions.remove(TMP)
arm.animation_data.action = bpy.data.actions.get('Idle')
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok]', AOUT, N, 'images')

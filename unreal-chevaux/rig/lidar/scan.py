# LiDAR de contrôle — scanne un cheval animé (Blender, maillage réellement déformé) et mesure ce qui fait « faux ».
#  - 5 capteurs virtuels (profils G/D, 3/4 avant, 3/4 arrière, dessous) lancent une grille de rayons sur le maillage déformé
#    (BVH reconstruit à chaque image scannée) -> nuages de points (lidar_<allure>.npz) + silhouette du ventre ;
#  - mesures toutes les PAS_MS (3 ms par défaut) sur un cycle de chaque allure : corne des sabots / sol, largeur des appuis,
#    jambes qui croisent, glissement des sabots posés, port de tête, étirement de la peau ; ventre (ligne du dessous) par le LiDAR.
#  - sortie : <dossier>/scan.json = {allure: mesures} + "defauts" (score > 1 = défaut ; plus c'est grand, plus c'est grave).
# Blender -b --factory-startup -P lidar/scan.py -- <cheval.blend> <dossier> [Walk,Trot,Canter,Gallop]
# env : PAS_MS (3), RAYONS (1 : nuages LiDAR), IMAGES_LIDAR (12 par cycle), GRILLE (72x56)
import bpy, sys, os, json, math, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
out = a[1]; os.makedirs(out, exist_ok=True); ACTS = (a[2] if len(a) > 2 else 'Walk,Trot,Canter,Gallop').split(',')
EX = os.environ.get('EXIGEANT', '1') == '1'   # seuils serrés (02/12, Hugo : « parfait »)
PAS = float(os.environ.get('PAS_MS', 3)) / 1000; RAYONS = os.environ.get('RAYONS', '1') == '1'; NL = int(os.environ.get('IMAGES_LIDAR', 12))
GX, GY = map(int, os.environ.get('GRILLE', '72x56').split('x'))
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]; pb = arm.pose.bones
mw = np.array(ob.matrix_world); V = len(ob.data.vertices)
R0 = (mw @ np.c_[np.array([v.co for v in ob.data.vertices]), np.ones(V)].T).T[:, :3]; SOL = R0[:, 2].min(); H = float(np.ptp(R0[:, 2]))
E = np.array([e.vertices for e in ob.data.edges]); L0 = np.linalg.norm(R0[E[:, 0]] - R0[E[:, 1]], axis=1)
rng = np.random.default_rng(1); ES = rng.choice(len(E), min(len(E), 60000), replace=False)
nom = {g.index: g.name for g in ob.vertex_groups}
ven = np.zeros(V * 4, np.float32)
if 'ventData' in ob.data.color_attributes: ob.data.color_attributes['ventData'].data.foreach_get('color', ven)
crin = ven.reshape(V, 4)[:, 0] > 0.01
VS = np.random.default_rng(2).choice(np.where(~crin)[0], min(int((~crin).sum()), 4000), replace=False)   # tremblements : peau seulement (crins et queue bougent vite normalement)
JAMBES = {'AVG': 'LeftFrontToeBase', 'AVD': 'RightFrontToeBase', 'ARG': 'LeftHindToeBase', 'ARD': 'RightHindToeBase'}
# chaînes des jambes (de l'épaule / la hanche au sabot) : angles d'articulation et collisions entre jambes
CHAINES = {'AVG': ['LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
           'ARG': ['LeftUpLeg', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightUpLeg', 'RightLeg', 'RightHindFoot', 'RightHindToeBase']}
ARTIC = {'AV': ['coude', 'genou (carpe)', 'boulet'], 'AR': ['grasset', 'jarret', 'boulet']}
CORNE = {k: np.array([v.index for v in ob.data.vertices if not crin[v.index] and any(nom[g.group] == s and g.weight > 0.5 for g in v.groups)]) for k, s in JAMBES.items()}
poids_os = lambda noms: np.array([sum(g.weight for g in v.groups if nom[g.group] in noms) for v in ob.data.vertices])
# repos
arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
X_REPOS = {k: abs((arm.matrix_world @ pb[s].head).x) for k, s in JAMBES.items()}
_av = (X_REPOS['AVG'] + X_REPOS['AVD']) / 2
X_REF = {k: (min(x, 1.2 * _av) if k.startswith('AR') else x) for k, x in X_REPOS.items()}   # postérieurs de Rodin très écartés au repos : référence bornée à 1,2 x l'avant
NUQUE_REPOS = (arm.matrix_world @ pb['Head'].head).z
VC = np.random.default_rng(3).choice(np.where(~crin)[0], min(int((~crin).sum()), 1500), replace=False)
OS_PRINC = [nom[max(ob.data.vertices[int(i)].groups, key=lambda g: g.weight).group] if ob.data.vertices[int(i)].groups else 'Hips' for i in VC]
OS_PRINC = [n_ if n_ in pb else 'Hips' for n_ in OS_PRINC]
EP0 = []
for jv, iv in enumerate(VC):
    b = pb[OS_PRINC[jv]]; hh = np.array((arm.matrix_world @ b.head)[:]); qq = np.array((arm.matrix_world @ b.tail)[:]); ab = qq - hh
    t_ = np.clip(np.dot(R0[iv] - hh, ab) / max(np.dot(ab, ab), 1e-9), 0, 1); EP0.append(float(np.linalg.norm(R0[iv] - (hh + t_ * ab))))
# chair AUX ARTICULATIONS : sommets à poids partagés entre l'os parent et l'os enfant (jusqu'à 300 par articulation)
ART_J = [('LeftArm', 'LeftForeArm'), ('RightArm', 'RightForeArm'), ('LeftForeArm', 'LeftFrontFoot'), ('RightForeArm', 'RightFrontFoot'),
         ('LeftUpLeg', 'LeftLeg'), ('RightUpLeg', 'RightLeg'), ('LeftLeg', 'LeftHindFoot'), ('RightLeg', 'RightHindFoot')]
ART_V = {}
for par_, enf_ in ART_J:
    if par_ not in pb or enf_ not in pb: continue
    cand_ = []
    for v in ob.data.vertices:
        if crin[v.index]: continue
        w_ = {nom[g.group]: g.weight for g in v.groups}
        if w_.get(par_, 0) + w_.get(enf_, 0) > 0.5 and min(w_.get(par_, 0), w_.get(enf_, 0)) > 0.05: cand_.append((v.index, par_ if w_.get(par_, 0) >= w_.get(enf_, 0) else enf_))
    if cand_:
        sel_ = np.random.default_rng(4).choice(len(cand_), min(300, len(cand_)), replace=False); ART_V[enf_] = [cand_[int(i)] for i in sel_]
def epaisseur(P_, i, b, pose_=True):
    bb = pb[b] if pose_ else None
    hh = np.array((arm.matrix_world @ (bb.head if pose_ else arm.data.bones[b].head_local))[:]); qq = np.array((arm.matrix_world @ (bb.tail if pose_ else arm.data.bones[b].tail_local))[:]); ab = qq - hh
    t_ = np.clip(np.dot(P_[i] - hh, ab) / max(np.dot(ab, ab), 1e-9), 0, 1); return float(np.linalg.norm(P_[i] - (hh + t_ * ab)))
EP_ART = {enf_: [epaisseur(R0, i, b, False) for i, b in L_] for enf_, L_ in ART_V.items()}
OS_LONG = [b.name for b in arm.data.bones if b.use_deform and b.length > 0.03]
OS_L0 = {n_: ((arm.matrix_world @ pb[n_].tail) - (arm.matrix_world @ pb[n_].head)).length for n_ in OS_LONG}
def flexions(A):
    # A : (images, 4, 3) têtes d'os d'une jambe -> angles signés (deg) aux 2 articulations du milieu, dans le plan (y, z)
    r = []
    for j in range(2):
        u = A[:, j + 1] - A[:, j]; w = A[:, j + 2] - A[:, j + 1]
        r.append(np.degrees(np.arctan2(u[:, 1] * w[:, 2] - u[:, 2] * w[:, 1], u[:, 1] * w[:, 1] + u[:, 2] * w[:, 2])))
    return r
ANG_REPOS = {k: [float(x[0]) for x in flexions(np.array([[(arm.matrix_world @ pb[b].head)[:] for b in ch]]))] for k, ch in {
    'AVG': ['LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
    'ARG': ['LeftUpLeg', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightUpLeg', 'RightLeg', 'RightHindFoot', 'RightHindToeBase']}.items()}
yc = lambda n: (arm.matrix_world @ pb[n].head).y
Y_COUDE, Y_GRASSET = yc('LeftForeArm'), yc('LeftLeg')
DOS0 = (arm.matrix_world @ pb['Spine1'].head).z
arm.data.pose_position = 'POSE'
tronc = (~crin) & (R0[:, 1] > min(Y_COUDE, Y_GRASSET) + 0.08) & (R0[:, 1] < max(Y_COUDE, Y_GRASSET) - 0.08) & (np.abs(R0[:, 0]) < 0.12)
DOS_REPOS = (arm.matrix_world @ pb['Spine1'].head).z if False else None
VENTRE_REPOS = float(R0[tronc, 2].min()) if tronc.any() else None
fps = sc.render.fps / sc.render.fps_base
# le jeu relie les clés en ligne droite : le scan fait pareil (en mémoire seulement, le fichier n'est pas modifié)
for ac_ in bpy.data.actions:
    for fc in ac_.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
# peau du tronc (pour le ventre vu par le LiDAR) : sommets portés surtout par la colonne
TRONC_V = poids_os({'LeftForeArm', 'RightForeArm', 'LeftFrontFoot', 'RightFrontFoot', 'LeftFrontToeBase', 'RightFrontToeBase', 'LeftLeg', 'RightLeg', 'LeftHindFoot', 'RightHindFoot', 'LeftHindToeBase', 'RightHindToeBase'}) < 0.3   # pas le bas des jambes qui passe sous le ventre
def evalP():
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    co = np.zeros(len(m.vertices) * 3); m.vertices.foreach_get('co', co); P = (mw @ np.c_[co.reshape(-1, 3), np.ones(len(m.vertices))].T).T[:, :3]
    polys = [tuple(p.vertices) for p in m.polygons] if RAYONS else None
    ev.to_mesh_clear(); return P, polys
CAPTEURS = {'profil_g': Vector((3.2, 0, 0.1)), 'profil_d': Vector((-3.2, 0, 0.1)), 'avant34': Vector((2.3, -2.4, 0.3)), 'arriere34': Vector((2.3, 2.4, 0.3)), 'dessous': Vector((0.4, 0, -2.5))}
def scanner(P, polys, centre):
    bvh = BVHTree.FromPolygons([Vector(p) for p in P], polys); pts = []
    for nm, d in CAPTEURS.items():
        o = centre + d; fw = (centre - o).normalized(); up = Vector((0, 0, 1)) if abs(fw.z) < 0.9 else Vector((0, 1, 0))
        rt = fw.cross(up).normalized(); up = rt.cross(fw)
        for i in range(GX):
            for j in range(GY):
                u = (i / (GX - 1) - 0.5) * 2.6; w = (j / (GY - 1) - 0.5) * 2.0
                hit = bvh.ray_cast(o + rt * u + up * w, fw, 8.0)          # balayage parallèle (capteur à plat), comme un scanner linéaire
                if hit[0] is not None: pts.append((*hit[0], list(CAPTEURS).index(nm), float(TRONC_V[polys[hit[2]][0]])))
    return np.array(pts, np.float32)
def ventre_lidar(nu, yc_, yg_):
    m = (nu[:, 1] > min(yc_, yg_) + 0.08) & (nu[:, 1] < max(yc_, yg_) - 0.08) & (np.abs(nu[:, 0]) < 0.12) & (nu[:, 3] == 4) & (nu[:, 4] > 0.5)
    return float(nu[m, 2].min()) if m.any() else None
if RAYONS:
    arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); P_, po_ = evalP(); hp_ = arm.matrix_world @ pb['Spine1'].head
    VENTRE_REPOS = ventre_lidar(scanner(P_, po_, Vector((hp_.x, hp_.y, (hp_.z + SOL) / 2))), Y_COUDE, Y_GRASSET); arm.data.pose_position = 'POSE'
rapport = {'sol': SOL, 'hauteur': H, 'repos': {'x_sabots': X_REPOS, 'nuque': NUQUE_REPOS, 'ventre': VENTRE_REPOS}, 'allures': {}}
for act in ACTS:
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = ac.frame_range; dur = (f1 - f0) / fps
    # chaque image clé (96 i/s = les poses que reçoit le jeu) ; entre deux clés Blender évalue mal la peau (sous-images), le banc du jeu (1 ms) couvre l'entre-deux
    T = np.arange(0, round(f1 - f0)) / fps if PAS < 1 / fps else np.arange(0, dur, PAS)
    epais = []; lo_os = []; ep_art = {k_: [] for k_ in ART_V}
    corne = {k: [] for k in JAMBES}; tete = {k: [] for k in JAMBES}; nuque = []; etir = []; ventre = []; nuages = []; os_ = {k: [] for k in CHAINES}; vib = []
    iL = set(np.linspace(0, len(T) - 1, NL).astype(int).tolist()) if RAYONS else set()
    for i, t in enumerate(T):
        f = f0 + t * fps; fi = int(round(f)); sc.frame_set(fi) if abs(f - fi) < 1e-6 else sc.frame_set(int(f), subframe=f - int(f)); P, polys = evalP()
        for k, s in JAMBES.items():
            corne[k].append(P[CORNE[k], 2].min() - SOL); tete[k].append((arm.matrix_world @ pb[s].head)[:])
        nuque.append((arm.matrix_world @ pb['Head'].head).z)
        for k, ch in CHAINES.items(): os_[k].append([(arm.matrix_world @ pb[b].head)[:] for b in ch])
        vib.append(P[VS])
        # chair : 1500 sommets de peau (hors crins) suivis par rapport à l'axe de leur os principal
        for jv, iv in enumerate(VC):
            b = pb[OS_PRINC[jv]]; hh = np.array((arm.matrix_world @ b.head)[:]); qq = np.array((arm.matrix_world @ b.tail)[:]); ab = qq - hh
            t_ = np.clip(np.dot(P[iv] - hh, ab) / max(np.dot(ab, ab), 1e-9), 0, 1); d_ = np.linalg.norm(P[iv] - (hh + t_ * ab))
            epais.append(d_ / max(EP0[jv], 1e-3)) if EP0[jv] > 0.02 else None
        for enf_, L_ in ART_V.items():
            for (iv, b), e0 in zip(L_, EP_ART[enf_]):
                if e0 > 0.02: ep_art[enf_].append(epaisseur(P, iv, b) / e0)
        for nb_ in OS_LONG: lo_os.append(abs(((arm.matrix_world @ pb[nb_].tail) - (arm.matrix_world @ pb[nb_].head)).length / OS_L0[nb_] - 1))
        r = np.linalg.norm(P[E[ES, 0]] - P[E[ES, 1]], axis=1) / L0[ES]; etir.append((np.percentile(r, 99.9), r.max()))
        if i in iL:
            hp = arm.matrix_world @ pb['Spine1'].head; c = Vector((hp.x, hp.y, (hp.z + SOL) / 2))
            nu = scanner(P, polys, c); nuages.append(nu)
            # ligne du ventre vue par le LiDAR : point le plus bas touché entre coude et grasset, au milieu du corps
            yc_, yg_ = (arm.matrix_world @ pb['LeftForeArm'].head).y, (arm.matrix_world @ pb['LeftLeg'].head).y
            vz = ventre_lidar(nu, yc_, yg_)
            if vz is not None: ventre.append(vz - (hp.z - DOS0))      # ventre mesuré par rapport au dos (le corps monte et descend au galop)
    n = len(T); res = {'duree_s': round(dur, 3), 'echantillons': n, 'pas_ms': round(1000 * ((T[1] - T[0]) if n > 1 else PAS), 2)}
    # sabots : appui = corne à moins de 4 mm de son plus bas ; vitesse au sol commune = médiane des vitesses d'appui
    PAS_R = (T[1] - T[0]) if len(T) > 1 else PAS; vit = {}; app = {}
    for k in JAMBES:
        p_ = np.array(tete[k]); zb = np.percentile(p_[:, 2], 3); app[k] = p_[:, 2] < zb + 0.006      # appui = articulation du sabot au plus bas (la pince rase le sol en l'air quand le sabot bascule)
        p = np.array(tete[k]); v = (np.roll(p[:, 1], -1) - p[:, 1]) / PAS_R; vit[k] = v
    vs = np.concatenate([vit[k][app[k]] for k in JAMBES]); vg = float(np.median(vs)) if len(vs) else 0
    res['vitesse_sol_m_s'] = round(abs(vg), 3); res['sabots'] = {}
    for k in JAMBES:
        z = np.array(corne[k]) * 100; p = np.array(tete[k]); a_ = app[k]
        gl = np.abs(vit[k][a_] - vg) * 100 if a_.any() else np.array([0])
        xs = np.abs(p[a_, 0]) if a_.any() else np.abs(p[:, 0]); signe = np.sign(p[:, 0]); bon = 1 if k.endswith('G') else -1
        res['sabots'][k] = {'enfoncement_cm': round(float(max(0, -z.min())), 2), 'plus_bas_cm': round(float(z.min()), 2),
                            'glissement_median_cm_s': round(float(np.median(gl)), 2), 'glissement_p95_cm_s': round(float(np.percentile(gl, 95)), 1),
                            'largeur_appui_rapport': round(float(xs.mean() / max(X_REF[k], 1e-3)), 2), 'croise': bool((signe != bon).any() or (np.abs(p[:, 0]) < 0.02).any())}
    res['nuque_m'] = round(float(np.mean(nuque)), 3)
    # ARTICULATIONS : angle de flexion signé dans le plan de la jambe (y, z) ; le sens « normal » est celui de la plus grande flexion
    # (pendant le vol) ; un pli dans l'autre sens au-delà de 8° = articulation à l'envers (hyperextension impossible)
    res['articulations'] = {}
    for k in CHAINES:
        A = np.array(os_[k]); arts_ = {}; fl = flexions(A)
        for j, nomj in enumerate(ARTIC[k[:2]][:2]):
            if j == 0: continue          # coude / grasset : bougent dans les deux sens autour du repos (normal) ; on contrôle carpe et jarret
            ang = fl[j] - ANG_REPOS[k][j]      # par rapport à la position debout
            sens = np.sign(ang[np.argmax(np.abs(ang))]) or 1; inv = np.maximum(0, -sens * ang)
            arts_[nomj] = {'flexion_max_deg': round(float(np.abs(ang).max()), 1), 'a_l_envers_deg': round(float(inv.max()), 1)}
        res['articulations'][k] = arts_
    # COLLISIONS : distance minimale entre le bas d'une jambe (canon + sabot) et le bas des autres jambes ; < 6 cm = elles se touchent / se traversent
    def dseg(p, a, b):
        ab = b - a; t = np.clip(np.einsum('ij,ij->i', p - a, ab) / np.maximum(np.einsum('ij,ij->i', ab, ab), 1e-9), 0, 1); return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)
    col = {}
    ks = list(CHAINES)
    for i, ka in enumerate(ks):
        for kb in ks[i + 1:]:
            A = np.array(os_[ka]); Bm = np.array(os_[kb]); dm = 9
            for pa in (A[:, 2], A[:, 3], (A[:, 2] + A[:, 3]) / 2):
                for s0, s1 in ((1, 2), (2, 3)): dm = min(dm, float(dseg(pa, Bm[:, s0], Bm[:, s1]).min()))
            col['%s-%s' % (ka, kb)] = round(100 * dm, 1)
    res['collisions_cm'] = col
    # SAUTS DE POSE : accélération d'une image à l'autre des têtes d'os des jambes (une couture fait sauter le sabot de 10 cm en une image)
    # l'instant où le sabot touche le sol (±2 images) est un IMPACT : la décélération y est brutale par nature -> compté à part (info)
    sp = {}; imp = {}
    for k in CHAINES:
        A = np.array(os_[k])[:, 1:]; acc = np.linalg.norm(np.roll(A, -1, 0) - 2 * A + np.roll(A, 1, 0), axis=2).max(1)
        a_ = app[k]; pose = [i for i in range(n) if a_[i] and not a_[i - 1]]; zone_imp = np.zeros(n, bool)
        for i in pose:
            for s_ in range(-2, 3): zone_imp[(i + s_) % n] = True
        sp[k] = round(1000 * float(acc[~zone_imp].max() if (~zone_imp).any() else 0), 1); imp[k] = round(1000 * float(acc[zone_imp].max() if zone_imp.any() else 0), 1)
    res['sauts_pose_mm'] = sp; res['impacts_mm'] = imp
    # DÉTAIL IMAGE PAR IMAGE (pour cibler les planches) : instants (ms) où chaque mesure dépasse son seuil, par sabot / jambe
    ms = lambda idx: [round(float(T[i]) * 1000) for i in idx]
    lim_saut = 0.12 if act == 'Gallop' else 0.04; seuil_gl = max(0.03, 0.02 * abs(vg))
    inst = {'enfoncement': {}, 'glissement': {}, 'saut_pose': {}, 'peau': ms(np.where(np.array(etir)[:, 0] > 2.2)[0])}
    pops = {}
    for k in JAMBES:
        z = np.array(corne[k]); inst['enfoncement'][k] = ms(np.where(z < -0.01)[0])
        g_ = np.where(app[k] & (np.abs(vit[k] - vg) > seuil_gl))[0]; inst['glissement'][k] = ms(g_)
    for k in CHAINES:
        A = np.array(os_[k])[:, 1:]; acc = np.linalg.norm(np.roll(A, -1, 0) - 2 * A + np.roll(A, 1, 0), axis=2).max(1)
        inst['saut_pose'][k] = ms(np.where(acc > lim_saut)[0]); pops[k] = [round(1000 * float(x), 1) for x in acc]
    # CHAIR : épaisseur de la chair autour de son os (distance sommet -> axe de l'os qui le porte le plus), posé / repos.
    # < 0,85 = la chair s'écrase (pli « papier de bonbon » aux articulations) ; > 1,25 = elle gonfle anormalement
    ep = np.array(epais); res['chair'] = {'ecrasement_p1': round(float(np.percentile(ep, 1)), 3), 'gonflement_p99': round(float(np.percentile(ep, 99)), 3)}
    # OS : longueur de chaque os (tête -> queue) pendant l'allure, rapportée au repos (doit rester 1 : un os qui s'allonge = cheval élastique)
    res['chair_articulations'] = {k_: {'ecrasement_p2': round(float(np.percentile(v_, 2)), 3), 'gonflement_p98': round(float(np.percentile(v_, 98)), 3)} for k_, v_ in ep_art.items() if v_}
    res['os_longueur_ecart_pct'] = round(100 * float(max(lo_os)), 2) if lo_os else 0.0
    res['instants'] = inst; res['pop_par_image_mm'] = pops; res['temps_ms'] = ms(range(n))
    # SYMÉTRIE (pas, trot) : hauteur max du sabot en l'air, gauche contre droite
    if act in ('Walk', 'Trot'):
        hz = {k: float(np.array(corne[k]).max()) for k in JAMBES}
        res['symetrie'] = {'avant': round(min(hz['AVG'], hz['AVD']) / max(hz['AVG'], hz['AVD'], 1e-6), 2), 'arriere': round(min(hz['ARG'], hz['ARD']) / max(hz['ARG'], hz['ARD'], 1e-6), 2)}
    # RYTHME : ordre et part d'appui de chaque pied, suspension (aucun pied au sol)
    po = {}
    for k in JAMBES:
        a_ = app[k]; deb = [i for i in range(n) if a_[i] and not a_[i - 1]]; po[k] = {'pose': round(deb[0] / n, 3) if deb else None, 'appui_%': round(100 * a_.mean())}
    res['rythme'] = {'pieds': po, 'suspension_%': round(100 * float((~np.any([app[k] for k in JAMBES], axis=0)).mean()))}
    # TREMBLEMENTS de la peau : accélération image à image des sommets, comparée à celle de leur voisinage temporel (pics isolés = tremblote)
    Vb = np.array(vib); acc = np.linalg.norm(np.roll(Vb, -1, 0) - 2 * Vb + np.roll(Vb, 1, 0), axis=2)
    md = np.median(acc, 0) + 1e-5; res['tremblement'] = {'pic_rel_p999': round(float(np.percentile(acc / md, 99.9)), 1), 'pic_mm': round(1000 * float(np.percentile(acc, 99.9)), 1)}
    et = np.array(etir); res['peau'] = {'p999_pire': round(float(et[:, 0].max()), 2), 'max': round(float(et[:, 1].max()), 2)}
    if ventre and VENTRE_REPOS is not None: res['ventre'] = {'remontee_max_cm': round(100 * (max(ventre) - VENTRE_REPOS), 1), 'descente_max_cm': round(100 * (VENTRE_REPOS - min(ventre)), 1)}
    if nuages:
        np.savez_compressed(os.path.join(out, 'lidar_%s.npz' % act), *[x.astype(np.float16) for x in nuages])
        res['lidar'] = {'images': len(nuages), 'points_par_image': int(np.mean([len(x) for x in nuages]))}
    rapport['allures'][act] = res; print('[scan]', act, json.dumps(res, ensure_ascii=False))
# ---- défauts (score > 1 = défaut)
D = []
ref_nuque = np.median([r['nuque_m'] for k, r in rapport['allures'].items() if k in ('Trot', 'Canter', 'Gallop')] or [NUQUE_REPOS])
for act, r in rapport['allures'].items():
    for k, s in r['sabots'].items():
        D.append({'type': 'enfoncement', 'allure': act, 'jambe': k, 'valeur': s['enfoncement_cm'], 'score': s['enfoncement_cm'] / (0.5 if EX else 1.0), 'texte': 'corne du sabot sous le sol (cm)'})
        D.append({'type': 'jambes_serrees', 'allure': act, 'jambe': k, 'valeur': s['largeur_appui_rapport'], 'score': (0.7 if EX else 0.6) / max(s['largeur_appui_rapport'], 0.05), 'texte': 'largeur des appuis / repos (1 = comme debout)'})
        if s['croise']: D.append({'type': 'jambes_croisees', 'allure': act, 'jambe': k, 'valeur': 1, 'score': 2.0, 'texte': 'le sabot passe la ligne du milieu'})
        D.append({'type': 'glissement', 'allure': act, 'jambe': k, 'valeur': s['glissement_median_cm_s'], 'score': s['glissement_median_cm_s'] / (max(2.0, 1.0 * abs(r['vitesse_sol_m_s'])) if EX else max(3.0, 2.0 * abs(r['vitesse_sol_m_s']))), 'texte': 'glissement médian du sabot posé (cm/s ; seuil 2 % de la vitesse du sol, 3 cm/s min.)'})
    if act in ('Walk', 'Idle'):
        D.append({'type': 'tete_basse', 'allure': act, 'valeur': round(ref_nuque - r['nuque_m'], 3), 'score': (ref_nuque - r['nuque_m']) / (0.05 if EX else 0.08), 'texte': 'nuque plus basse qu\'aux autres allures (m)', 'cible': round(float(ref_nuque - 0.05), 3)})
    for k, arts in r.get('articulations', {}).items():
        for nomj, v in arts.items():
            D.append({'type': 'articulation_envers', 'allure': act, 'jambe': k, 'valeur': v['a_l_envers_deg'], 'score': 0.0, 'info': True, 'texte': '%s plié à l\'envers (°)' % nomj})
    for k, mm in r.get('sauts_pose_mm', {}).items():
        lim = (80.0 if act == 'Gallop' else 25.0) if EX else (120.0 if act == 'Gallop' else 40.0)            # galop : l'impact du sabot est brutal par nature
        D.append({'type': 'saut_pose', 'allure': act, 'jambe': k, 'valeur': mm, 'score': mm / lim, 'texte': 'saut de pose d\'une image à l\'autre (mm ; couture dans l\'animation)'})
    for paire, dcm in r.get('collisions_cm', {}).items():
        D.append({'type': 'collision_jambes', 'allure': act, 'jambe': paire, 'valeur': dcm, 'score': max(0.0, ((6.0 if EX else 4.0) - dcm) / 1.5), 'texte': 'distance mini entre les bas de jambes (cm ; < 6 = elles se touchent)'})
    if 'symetrie' in r:
        for c_, v in r['symetrie'].items(): D.append({'type': 'asymetrie', 'allure': act, 'jambe': c_, 'valeur': v, 'score': 0.7 / max(v, 0.05), 'texte': 'symétrie gauche/droite de la levée des sabots (1 = parfaite)'})
    if act == 'Gallop':
        D.append({'type': 'suspension', 'allure': act, 'valeur': r['rythme']['suspension_%'], 'score': 15.0 / max(r['rythme']['suspension_%'], 1), 'texte': 'temps de suspension du galop (% ; vrai cheval ~ 25-35 %)'})
    D.append({'type': 'tremblement', 'allure': act, 'valeur': r['tremblement']['pic_rel_p999'], 'score': 0.0, 'info': True, 'texte': 'pics de tremblement de la peau (x la médiane)'})
    if 'chair' in r:
        D.append({'type': 'chair_ecrasee', 'allure': act, 'valeur': r['chair']['ecrasement_p1'], 'score': (0.88 if EX else 0.8) / max(r['chair']['ecrasement_p1'], 0.05), 'texte': 'chair qui s\'écrase autour de l\'os (épaisseur posée / repos, 1 %% le pire)'})
        D.append({'type': 'chair_gonflee', 'allure': act, 'valeur': r['chair']['gonflement_p99'], 'score': r['chair']['gonflement_p99'] / (1.2 if EX else 1.35), 'texte': 'chair qui gonfle anormalement (épaisseur posée / repos, 1 %% le pire)'})
    for k_, v_ in r.get('chair_articulations', {}).items():
        D.append({'type': 'chair_articulation', 'allure': act, 'jambe': k_, 'valeur': v_['ecrasement_p2'], 'score': (0.9 if EX else 0.82) / max(v_['ecrasement_p2'], 0.05), 'texte': 'chair écrasée à l\'articulation (épaisseur posée / repos, 2 %% le pire)'})
    D.append({'type': 'os_elastique', 'allure': act, 'valeur': r.get('os_longueur_ecart_pct', 0), 'score': r.get('os_longueur_ecart_pct', 0) / 1.0, 'texte': 'os qui changent de longueur pendant l\'allure (%)'})
    D.append({'type': 'peau', 'allure': act, 'valeur': r['peau']['p999_pire'], 'score': r['peau']['p999_pire'] / (1.6 if EX else 2.2), 'texte': 'étirement de la peau (p99,9)'})
    if 'ventre' in r: D.append({'type': 'ventre', 'allure': act, 'valeur': r['ventre']['remontee_max_cm'], 'score': r['ventre']['remontee_max_cm'] / (2.0 if EX else 4.0), 'texte': 'ventre aspiré : remontée de la ligne du dessous (cm, LiDAR)'})
for d in D: d['score'] = round(float(d['score']), 2)
rapport['defauts'] = sorted([d for d in D if d['score'] > 1], key=lambda d: -d['score'])
rapport['penalite'] = round(float(sum(max(0, d['score'] - 1) for d in D)), 2)
rapport['tous'] = D
json.dump(rapport, open(os.path.join(out, 'scan.json'), 'w'), ensure_ascii=False, indent=1)
print('[défauts] %d, pénalité %.2f : %s' % (len(rapport['defauts']), rapport['penalite'], ', '.join('%s %s %s %.1f' % (d['type'], d['allure'], d.get('jambe', ''), d['score']) for d in rapport['defauts'][:12])))

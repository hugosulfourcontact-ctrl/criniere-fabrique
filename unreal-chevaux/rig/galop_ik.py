# Galop reconstruit sur une référence réelle (Muybridge « Annie G. », planche 626, 1887, domaine public).
# Calendrier du galop transverse à droite (fractions de foulée) :
#   postérieur G 0.00–0.30 · postérieur D 0.10–0.40 · antérieur G 0.35–0.65 · antérieur D 0.45–0.75 · suspension 0.75–1.00
# - Pendant l'appui : le sabot est posé au sol et recule en ligne droite (animation sur place = pas de glissement)
#   -> IK analytique à 2 segments (avant-bras+canon / jambe+canon), plan de flexion repris de la pose FK.
# - Pendant le vol : pose FK du galop BlendSwap recalée en phase pour que chaque jambe vole au bon moment.
# - Bassin : descend pendant les appuis, monte en suspension ; léger tangage avant/arrière.
# Blender -b --factory-startup -P galop_ik.py -- <cheval.blend>   (remplace l'action Gallop)
import bpy, sys, math, numpy as np
from mathutils import Vector, Matrix, Quaternion
BL = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
SRC = bpy.data.actions['Gallop']; f0, f1 = map(int, SRC.frame_range); N = f1 - f0     # cycle source (10 images)
NF = int(__import__('os').environ.get('NF', '16'))                                    # images du nouveau cycle (24 i/s)
FEN = {'ARG': (0.00, 0.30), 'ARD': (0.10, 0.40), 'AVG': (0.35, 0.65), 'AVD': (0.45, 0.75)}
JAMBE = {'AVG': ('LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'),
         'AVD': ('RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'),
         'ARG': ('LeftLeg', 'LeftHindFoot', 'LeftHindToeBase', None),
         'ARD': ('RightLeg', 'RightHindFoot', 'RightHindToeBase', None)}
pb = arm.pose.bones
for p in pb: p.rotation_mode = 'QUATERNION'
nom = {g.index: g.name for g in ob.vertex_groups}
# sommets de la sole de chaque sabot (au repos)
semelle = {}
for k, (a_, b_, c_, d_) in JAMBE.items():
    os_ = d_ or c_
    ids = [v.index for v in ob.data.vertices if any(nom[g.group] == os_ and g.weight > 0.5 for g in v.groups)]
    semelle[k] = np.array(ids)
def bas(C, k):
    s = C[semelle[k]]; return s[s[:, 2] <= np.percentile(s[:, 2], 10)].mean(0)   # même mesure que qa/mesure_appuis.py
def mesh_world():
    dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); m = e.to_mesh()
    nv = len(m.vertices); c = np.zeros(nv * 3, np.float32); m.vertices.foreach_get('co', c); e.to_mesh_clear()
    return (np.array(ob.matrix_world) @ np.c_[c.reshape(-1, 3), np.ones(nv)].T).T[:, :3]
arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); R = mesh_world()
SOL = float(min(bas(R, k)[2] for k in JAMBE))     # hauteur de la sole au repos = sol du jeu
H = float(np.ptp(R[:, 2])); YREPOS = {k: float(bas(R, k)[1]) for k in JAMBE}; arm.data.pose_position = 'POSE'
W = lambda n: arm.matrix_world @ pb[n].head
# ---------- échantillonnage FK de la source ----------
S = 40
def fk_at(ph):
    sc.frame_set(f0 + int(ph * N) % N, subframe=(ph * N) % 1.0)
arm.animation_data.action = SRC
fk = {k: [] for k in JAMBE}
for i in range(S):
    fk_at(i / S); C = mesh_world()
    for k in JAMBE: fk[k].append(bas(C, k))
fk = {k: np.array(v) for k, v in fk.items()}
# décalage de phase : le point le plus bas de chaque jambe FK = milieu de sa fenêtre d'appui
dec = {}
for k, (a, b) in FEN.items():
    pmin = np.argmin(fk[k][:, 2]) / S; dec[k] = (pmin - (a + float(__import__("os").environ.get("DEC", "0.35")) * (b - a))) % 1.0
print('[décalages FK]', {k: round(v, 2) for k, v in dec.items()})
# course du sabot au sol : moyenne de l'amplitude avant/arrière FK
course = float(np.mean([np.ptp(fk[k][:, 1]) for k in JAMBE])) * 0.40
def lerp(a, b, t): return a + (b - a) * t
def ik2(b1, b2, cible):
    """oriente b1 puis b2 pour amener la tête de l'os suivant sur `cible` (monde), plan de flexion = pose actuelle"""
    A = W(b1); Kc = W(b2); Fc = arm.matrix_world @ pb[b2].tail
    l1 = (Kc - A).length; l2 = (Fc - Kc).length
    d = (cible - A); L = min(max(d.length, abs(l1 - l2) + 1e-4), (l1 + l2) * 0.999)
    dn = d.normalized()
    n = (Kc - A).cross(Fc - A)
    if n.length < 1e-6: n = Vector((1, 0, 0))
    n.normalize(); perp = n.cross(dn).normalized()
    if perp.dot(Kc - A) < 0: perp = -perp
    x = (l1 * l1 - l2 * l2 + L * L) / (2 * L); y = math.sqrt(max(l1 * l1 - x * x, 0))
    K = A + dn * x + perp * y
    for bn, de, ve in ((b1, A, K), (b2, K, A + dn * L)):
        bpy.context.view_layer.update()
        cur = (arm.matrix_world @ pb[bn].tail - arm.matrix_world @ pb[bn].head).normalized()
        q = cur.rotation_difference((ve - de).normalized())
        M = pb[bn].matrix.copy(); t = M.to_translation()
        Mi = arm.matrix_world.inverted().to_3x3()
        qa = (Mi @ q.to_matrix() @ arm.matrix_world.to_3x3())
        Mn = Matrix.Translation(t) @ qa.to_4x4() @ Matrix.Translation(-t) @ M; pb[bn].matrix = Matrix.Translation(Mn.to_translation()) @ Mn.to_quaternion().to_matrix().to_4x4(); pb[bn].scale = (1, 1, 1)
    bpy.context.view_layer.update()
# trajectoire imposée du sabot sur tout le cycle (IK permanente) :
#  appui  : au sol, recule en ligne droite de y_pose (avant) à y_lever (arrière)
#  vol    : revient vers l'avant (accélération douce) avec une arche ; antérieurs plus hauts (repli du genou)
HVOL = {'AVG': 0.20, 'AVD': 0.20, 'ARG': 0.15, 'ARD': 0.15}
def traj(k, ph, x):
    a, b = FEN[k]; ym = YREPOS[k] if k.startswith('AV') else fk[k][:, 1].mean(); c_ = course * (float(__import__('os').environ.get('CAV', '0.8')) if k.startswith('AV') else 1.0); y_pose, y_lev = ym - c_ / 2, ym + c_ / 2
    u = (ph - a) % 1.0; d = b - a
    if u < d: return np.array([x, y_pose + (y_lev - y_pose) * u / d, SOL])
    s_ = (u - d) / (1 - d); e = 0.5 - 0.5 * math.cos(math.pi * s_)
    return np.array([x, y_lev + (y_pose - y_lev) * e, SOL + HVOL[k] * H * math.sin(math.pi * s_) ** 1.3 * (1 - 0.35 * s_)])
# ---------- construction du nouveau cycle ----------
keys = []
for j in range(NF):
    ph = j / NF
    poses = {}
    # 1) pose FK de chaque jambe à sa phase décalée -> on mémorise les rotations locales
    for k in JAMBE:
        arm.animation_data.action = SRC; fk_at((ph + dec[k]) % 1.0)
        poses[k] = {n: pb[n].rotation_quaternion.copy() for n in JAMBE[k] if n} | ({'LeftShoulder': pb['LeftShoulder'].rotation_quaternion.copy()} if k == 'AVG' else {}) \
            | ({'RightShoulder': pb['RightShoulder'].rotation_quaternion.copy()} if k == 'AVD' else {}) \
            | ({'LeftUpLeg': pb['LeftUpLeg'].rotation_quaternion.copy()} if k == 'ARG' else {}) | ({'RightUpLeg': pb['RightUpLeg'].rotation_quaternion.copy()} if k == 'ARD' else {})
    arm.animation_data.action = SRC; fk_at(ph)   # corps, cou, queue : phase de référence
    base = {p.name: (p.rotation_quaternion.copy(), p.location.copy()) for p in pb}
    arm.animation_data.action = None
    for p in pb: p.rotation_quaternion, p.location = base[p.name]
    for k in poses:
        for n, q in poses[k].items(): pb[n].rotation_quaternion = q
    # 2) bassin : bas pendant les appuis (deux bosses), haut en suspension ; tangage
    appuis = sum(1 for k, (a, b) in FEN.items() if a <= ph < b)
    dz = -float(__import__("os").environ.get("DZ", "0.03")) * H * (appuis / 2.0) + 0.018 * H * (1 if appuis == 0 else 0)
    tang = math.radians(float(__import__("os").environ.get("PIT", "0"))) * math.sin(2 * math.pi * (ph - 0.30))   # avant-main basse vers 0.55 (appui des antérieurs)
    hp = pb['Hips']; hp.location = hp.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, dz + base['Hips'][1].z * 0))
    hp.rotation_quaternion = Quaternion((1, 0, 0), tang) @ base['Hips'][0]
    bpy.context.view_layer.update()
    bpy.context.view_layer.update()
    C = mesh_world(); cib = {}
    for k, (a, b) in FEN.items():
        sole = bas(C, k); off = np.array(W(JAMBE[k][2])[:]) - sole
        cs = traj(k, ph, sole[0]); inf = 1.0
        cib[k] = (Vector((cs + off).tolist()), inf)
    keys.append(({p.name: (p.rotation_quaternion.copy(), p.location.copy()) for p in pb}, cib))
# ---------- pose FK clée, puis IK Blender (contrainte) et cuisson ----------
TMP = bpy.data.actions.new('GTMP'); arm.animation_data.action = TMP
for j, (kk, _) in enumerate(keys):
    for p in pb:
        p.rotation_quaternion, p.location = kk[p.name]
        p.keyframe_insert('rotation_quaternion', frame=j)
        if p.name == 'Hips': p.keyframe_insert('location', frame=j)
cns = []
for k in JAMBE:
    e = bpy.data.objects.new('cible_' + k, None); sc.collection.objects.link(e)
    c = pb[JAMBE[k][1]].constraints.new('IK'); c.target = e; c.chain_count = 3 if k.startswith("AV") else 2; c.use_tail = True; c.use_stretch = False
    for j, (_, cib) in enumerate(keys):
        e.location = cib[k][0]; e.keyframe_insert('location', frame=j)
        c.influence = cib[k][1]; c.keyframe_insert('influence', frame=j)
    cns.append((pb[JAMBE[k][1]], c, e))
# boucle fermée : on mesure la sole réelle (maillage déformé) et on corrige la cible jusqu'à sole = sol, recul rectiligne
voulu = {}
for k in JAMBE:
    for j, (_, cib) in enumerate(keys):
        voulu[k, j] = None
meilleur = {}
for it in range(14):
    errmax = 0.0
    for j, (_, cib) in enumerate(keys):
        sc.frame_set(j); C = mesh_world()
        for (p, c, e), k in zip(cns, JAMBE):
            if cib[k][1] < 0.999: continue
            sole = bas(C, k)
            if voulu[k, j] is None: voulu[k, j] = traj(k, j / NF, sole[0])
            err = voulu[k, j] - sole; err[0] = 0; (it == 13 and abs(err).max() > 0.01 * H) and print('  ', k, j, np.round(100 * err / H, 1), 'cible', np.round(np.array(e.matrix_world.translation) , 2), 'racine', np.round(np.array(W(JAMBE[k][0])), 2)); errmax = max(errmax, float(np.abs(err).max()))
            fc = [f for f in e.animation_data.action.fcurves if f.data_path == 'location']
            kps = [[kp for kp in fc[ax].keyframe_points if int(round(kp.co[0])) == j][0] for ax in (1, 2)]
            cur = (kps[0].co[1], kps[1].co[1]); en = float(np.linalg.norm(err))
            if (k, j) not in meilleur or en < meilleur[k, j][0]: meilleur[k, j] = (en, cur)
            for kp, ax in zip(kps, (1, 2)):
                dv = 0.6 * float(err[ax]); kp.co[1] += dv; kp.handle_left[1] += dv; kp.handle_right[1] += dv
    print('[boucle]', it, 'erreur max %.1f %%H' % (100 * errmax / H))
for (p, c, e), k in zip(cns, JAMBE):   # on garde, image par image, la cible qui a donné la plus petite erreur
    fc = [f for f in e.animation_data.action.fcurves if f.data_path == 'location']
    for (kk_, j), (en, cur) in meilleur.items():
        if kk_ != k: continue
        for v, ax in zip(cur, (1, 2)):
            kp = [kp for kp in fc[ax].keyframe_points if int(round(kp.co[0])) == j][0]
            dv = v - kp.co[1]; kp.co[1] += dv; kp.handle_left[1] += dv; kp.handle_right[1] += dv
print('[meilleur] erreur max %.1f %%H' % (100 * max(v[0] for v in meilleur.values()) / H))
for ob_ in [o for o in sc.objects if o.name.startswith('cible_')]:
    for fc in ob_.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
ordre = []
def visite(b):
    ordre.append(b.name); [visite(c) for c in b.children]
[visite(b) for b in arm.data.bones if b.parent is None]
baked = []
for j in range(NF):
    sc.frame_set(j); baked.append({n: pb[n].matrix.copy() for n in ordre})
for p, c, e in cns: p.constraints.remove(c); bpy.data.objects.remove(e)
OUT = bpy.data.actions.new('GallopIK'); OUT.use_fake_user = True; arm.animation_data.action = OUT
for j in range(NF):
    for n in ordre:
        Mb = baked[j][n]; pb[n].matrix = Matrix.Translation(Mb.to_translation()) @ Mb.to_quaternion().to_matrix().to_4x4(); pb[n].scale = (1, 1, 1); bpy.context.view_layer.update()
    for p in pb:
        p.keyframe_insert('rotation_quaternion', frame=j)
        if p.name == 'Hips': p.keyframe_insert('location', frame=j)
bpy.data.actions.remove(TMP)
for fc in OUT.fcurves:
    if len(fc.keyframe_points): fc.keyframe_points.insert(NF, fc.keyframe_points[0].co[1])
old = bpy.data.actions['Gallop']; old.name = 'GallopBS'; old.use_fake_user = False
OUT.name = 'Gallop'
arm.animation_data.action = bpy.data.actions.get('Idle')
bpy.data.actions.remove(bpy.data.actions['GallopBS'])
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] galop IK', NF, 'images')

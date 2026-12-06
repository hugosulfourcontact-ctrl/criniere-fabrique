# Pose automatique du squelette (sans site ni API) : un cheval 3D SANS squelette (Rodin brut, générateur local…) reçoit le squelette,
# les poids de peau et les animations d'un cheval modèle déjà réglé (Perle).
#  1) import du nouveau maillage, soudure, allègement ; orientation (tête vers -y, comme le modèle) et taille ramenées à celles du modèle ;
#  2) recalage NON RIGIDE du modèle sur le nouveau cheval : champ de déplacement lisse, du grossier au fin (rayon 25 cm -> 4 cm),
#     calculé sur des points des deux surfaces (plus proches voisins dans les deux sens) ;
#  3) les os (têtes et queues) suivent ce champ -> squelette ajusté aux jambes, à l'encolure, à la queue du nouveau cheval ;
#  4) poids de peau (8 os max) et masque des crins (ventData) transférés depuis la peau du modèle recalée (plus proche face) ;
#  5) animations du modèle gardées (rotations d'os ; même taille de cheval).
# Blender -b --factory-startup -P squelette_auto.py -- <modele.blend> <nouveau.glb> <sortie.blend>   env : FACES (200000), POINTS (5000), R_OS (0.16 m : un sommet plus loin d'un os de jambe ne le suit pas)
import bpy, bmesh, sys, os, math, numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree
a = sys.argv[sys.argv.index('--') + 1:]; src, tgt, dst = a[0], a[1], a[2]
FACES = int(os.environ.get('FACES', 200000)); NP = int(os.environ.get('POINTS', 5000))
bpy.ops.wm.open_mainfile(filepath=src); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; S = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
for o in list(sc.objects):
    if o.type == 'MESH' and o != S: bpy.data.objects.remove(o)
arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
SR = np.array([S.matrix_world @ v.co for v in S.data.vertices])          # modèle au repos, monde
# ---- 1) nouveau cheval
avant = set(sc.objects); bpy.ops.import_scene.gltf(filepath=tgt); neufs = [o for o in sc.objects if o not in avant]
for o in neufs:
    if o.type == 'ARMATURE': bpy.data.objects.remove(o)
mesh = [o for o in sc.objects if o not in avant and o.type == 'MESH']
for o in sc.objects: o.select_set(False)
for o in mesh: o.select_set(True)
bpy.context.view_layer.objects.active = mesh[0]
if len(mesh) > 1: bpy.ops.object.join()
T = bpy.context.view_layer.objects.active; T.parent = None
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in [o for o in sc.objects if o not in avant and o != T]: bpy.data.objects.remove(o)
bm = bmesh.new(); bm.from_mesh(T.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002); bm.to_mesh(T.data); bm.free()
if len(T.data.polygons) > FACES:
    md = T.modifiers.new('dec', 'DECIMATE'); md.ratio = FACES / len(T.data.polygons); bpy.ops.object.modifier_apply(modifier=md.name)
P = np.array([v.co[:] for v in T.data.vertices])
# orientation : longueur du corps sur y, tête du côté -y (la tête est le bout le plus haut)
ext = np.ptp(P, 0)
if ext[0] > ext[1]: R = Matrix.Rotation(math.pi / 2, 4, 'Z'); T.data.transform(R); P = np.array([v.co[:] for v in T.data.vertices])
yc = (P[:, 1].min() + P[:, 1].max()) / 2; L = np.ptp(P[:, 1])
haut = lambda m: np.percentile(P[m, 2], 95) if m.any() else 0
if haut(P[:, 1] > yc + 0.25 * L) > haut(P[:, 1] < yc - 0.25 * L): T.data.transform(Matrix.Rotation(math.pi, 4, 'Z')); P = np.array([v.co[:] for v in T.data.vertices])
# taille et position du modèle
s = np.ptp(SR[:, 2]) / np.ptp(P[:, 2]); P = P * s
P[:, 0] += (SR[:, 0].min() + SR[:, 0].max()) / 2 - (P[:, 0].min() + P[:, 0].max()) / 2
P[:, 1] += (SR[:, 1].min() + SR[:, 1].max()) / 2 - (P[:, 1].min() + P[:, 1].max()) / 2
P[:, 2] += SR[:, 2].min() - P[:, 2].min()
T.data.vertices.foreach_set('co', P.astype(np.float32).ravel()); T.data.update()
print('[nouveau cheval] %d sommets, échelle x%.3f, longueur %.2f m (modèle %.2f m)' % (len(P), s, np.ptp(P[:, 1]), np.ptp(SR[:, 1])))
# ---- 1b) POSTURE DES JAMBES : le nouveau cheval ne se tient pas comme le modèle au repos. Axe de chaque jambe mesuré par tranches sur les deux
# maillages ; les os du bas de jambe du modèle sont tournés (en pose, de haut en bas) pour suivre l'axe du nouveau cheval.
# La peau du modèle POSÉE sert ensuite au recalage et au transfert ; à la fin le nouveau cheval est ramené dans la pose de repos du modèle.
POSE = os.environ.get('POSE', '1') == '1'
CHAINE_P = {'AVG': ['LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
            'ARG': ['LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightLeg', 'RightHindFoot', 'RightHindToeBase']}
ZJ0 = float(os.environ.get('ZJ', 0.62))
def axes_jambes(X):
    pieds = {k: np.array((arm.matrix_world @ arm.data.bones[ch[-1]].head_local)[:]) for k, ch in CHAINE_P.items()}
    sol0 = X[:, 2].min(); bas0 = np.where(X[:, 2] < ZJ0 + 0.12)[0]; kp_ = list(CHAINE_P)
    qui0 = np.argmin(np.array([np.linalg.norm(X[bas0, :2] - pieds[k][:2], axis=1) for k in kp_]), 0); ax = {}
    for n0, k in enumerate(kp_):
        Y = X[bas0[qui0 == n0]]; pts = []
        for z0 in np.arange(sol0 + 0.01, ZJ0 + 0.12, 0.02):
            m = np.abs(Y[:, 2] - z0) < 0.012
            if m.sum() > 20: pts.append((z0, *np.median(Y[m, :2], 0)))
        ax[k] = np.array(pts)
    return ax
def point_axe(ax, k, z): A = ax[k]; return np.array([np.interp(z, A[:, 0], A[:, 1]), np.interp(z, A[:, 0], A[:, 2]), z])
if POSE:
    axT = axes_jambes(P); axS = axes_jambes(SR)
    arm.data.pose_position = 'POSE'; arm.animation_data.action = None
    for pbn in arm.pose.bones: pbn.rotation_mode = 'QUATERNION'; pbn.rotation_quaternion = (1, 0, 0, 0); pbn.location = (0, 0, 0)
    bpy.context.view_layer.update(); angles = []
    for k, ch in CHAINE_P.items():
        for j, b in enumerate(ch[:-1]):
            pbb = arm.pose.bones[b]; h = arm.matrix_world @ pbb.head; c = arm.matrix_world @ arm.pose.bones[ch[j + 1]].head
            # direction voulue : même décalage que celui de l'axe du modèle par rapport à ses os, appliqué à l'axe du nouveau cheval
            dS = point_axe(axS, k, c.z) - point_axe(axS, k, h.z); dT = point_axe(axT, k, c.z) - point_axe(axT, k, h.z)
            if np.linalg.norm(dS) < 1e-4 or np.linalg.norm(dT) < 1e-4: continue
            q = Vector(dS).rotation_difference(Vector(dT)); ang = math.degrees(q.angle)
            if ang > 35: continue                       # garde-fou : pas de rotation folle sur un axe mal mesuré
            M = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h)
            pbb.matrix = arm.matrix_world.inverted() @ M @ arm.matrix_world @ pbb.matrix; bpy.context.view_layer.update(); angles.append(ang)
    ev = S.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = ev.to_mesh()
    SR_pose = np.array([S.matrix_world @ v.co for v in me.vertices]); ev.to_mesh_clear()
    MPOSE = {b.name: arm.matrix_world @ arm.pose.bones[b.name].matrix @ b.matrix_local.inverted() @ arm.matrix_world.inverted() for b in arm.data.bones}
    print('[posture] %d os de jambe tournés pour suivre le nouveau cheval (angle médian %.1f°, max %.1f°)' % (len(angles), np.median(angles) if angles else 0, max(angles) if angles else 0))
else:
    SR_pose = SR
# ---- 2) recalage non rigide
rng = np.random.default_rng(0)
iS = rng.choice(len(SR), min(NP, len(SR)), replace=False); iT = rng.choice(len(P), min(NP, len(P)), replace=False)
S0 = SR_pose[iS]; TT = P[iT]
kdT = KDTree(len(P));  [kdT.insert(Vector(p), i) for i, p in enumerate(P)]; kdT.balance()
def kd_de(X):
    k = KDTree(len(X)); [k.insert(Vector(p), i) for i, p in enumerate(X)]; k.balance(); return k
kdS0 = kd_de(S0)
voisins = {}
def lissage(F, sig):
    if sig not in voisins:
        L_ = []
        for i, p in enumerate(S0):
            r = kdS0.find_range(Vector(p), 2.5 * sig); idx = np.array([x[1] for x in r]); d = np.array([x[2] for x in r])
            L_.append((idx, np.exp(-0.5 * (d / sig) ** 2)))
        voisins[sig] = L_
    out = np.zeros_like(F)
    for i, (idx, w) in enumerate(voisins[sig]): out[i] = (w[:, None] * F[idx]).sum(0) / w.sum()
    return out
D = np.zeros_like(S0)
for sig in (0.25, 0.16, 0.10, 0.06, 0.04):
    for it in range(6):
        X = S0 + D
        f1 = np.array([np.array(kdT.find(Vector(p))[0]) for p in X]) - X                       # modèle -> nouveau
        kX = kd_de(X); f2 = np.zeros_like(X); c2 = np.zeros(len(X))
        for t in TT: _, j, _ = kX.find(Vector(t)); f2[j] += t - X[j]; c2[j] += 1               # nouveau -> modèle
        f2[c2 > 0] /= c2[c2 > 0][:, None]
        F = np.where(c2[:, None] > 0, 0.5 * f1 + 0.5 * f2, f1)
        D += 0.6 * lissage(F, sig)
    err = np.median(np.linalg.norm(np.array([np.array(kdT.find(Vector(p))[0]) for p in S0 + D]) - (S0 + D), axis=1))
    print('[recalage] rayon %.2f m : écart médian modèle -> nouveau %.1f mm' % (sig, 1000 * err))
SIGF = 0.05
def champ(Xq):
    out = np.zeros_like(Xq)
    for i, p in enumerate(Xq):
        r = kdS0.find_range(Vector(p), 3 * SIGF)
        if not r: _, j, d = kdS0.find(Vector(p)); out[i] = D[j]; continue
        idx = np.array([x[1] for x in r]); w = np.exp(-0.5 * (np.array([x[2] for x in r]) / SIGF) ** 2); out[i] = (w[:, None] * D[idx]).sum(0) / w.sum()
    return out
# ---- 3) os
bpy.context.view_layer.objects.active = arm
for o in sc.objects: o.select_set(False)
arm.select_set(True); bpy.ops.object.mode_set(mode='EDIT')
mw = arm.matrix_world; mi = mw.inverted(); eb = arm.data.edit_bones
H = np.array([(mw @ b.head)[:] for b in eb]); Q = np.array([(mw @ b.tail)[:] for b in eb])
if POSE:
    # position POSÉE de chaque bout d'os -> déplacement du champ -> ramené dans le repère de repos de l'os (inverse de sa matrice de pose)
    Mp = MPOSE
    Hp = np.array([(Mp[b.name] @ Vector(h))[:] for b, h in zip(eb, H)]); Qp = np.array([(Mp[b.name] @ Vector(q))[:] for b, q in zip(eb, Q)])
    dHp = champ(Hp); dQp = champ(Qp)
    dH = np.array([(Mp[b.name].to_3x3().inverted() @ Vector(d))[:] for b, d in zip(eb, dHp)]); dQ = np.array([(Mp[b.name].to_3x3().inverted() @ Vector(d))[:] for b, d in zip(eb, dQp)])
else:
    dH = champ(H); dQ = champ(Q)
for b, h, q in zip(eb, H + dH, Q + dQ):
    if b.use_connect and b.parent is not None: pass
    b.head = mi @ Vector(h); b.tail = mi @ Vector(q)
bpy.ops.object.mode_set(mode='OBJECT')
print('[os] %d os déplacés, médiane %.1f cm, max %.1f cm' % (len(H), 100 * np.median(np.linalg.norm(dH, axis=1)), 100 * np.linalg.norm(dH, axis=1).max()))
# ---- 4) poids de peau et masque des crins
Wp = SR_pose + champ(SR_pose)
for o in sc.objects: o.select_set(False)
S.data.vertices.foreach_set('co', np.array([S.matrix_world.inverted() @ Vector(p) for p in Wp]).astype(np.float32).ravel()); S.data.update()
for m in list(S.modifiers): S.modifiers.remove(m)                                     # la peau source n'est plus déformée par les os
T.vertex_groups.clear()
for g in S.vertex_groups: T.vertex_groups.new(name=g.name)
dt = T.modifiers.new('poids', 'DATA_TRANSFER'); dt.object = S; dt.use_vert_data = True
dt.data_types_verts = {'VGROUP_WEIGHTS'}; dt.vert_mapping = 'POLYINTERP_NEAREST'; dt.layers_vgroup_select_src = 'ALL'; dt.layers_vgroup_select_dst = 'NAME'
bpy.context.view_layer.objects.active = T; T.select_set(True); bpy.ops.object.modifier_apply(modifier=dt.name)
if 'ventData' in S.data.color_attributes:
    ca = S.data.color_attributes['ventData']
    if 'ventData' not in T.data.color_attributes: T.data.color_attributes.new('ventData', ca.data_type, ca.domain)
    try:
        dc = T.modifiers.new('crins', 'DATA_TRANSFER'); dc.object = S
        if ca.domain == 'POINT': dc.use_vert_data = True; dc.data_types_verts = {'COLOR_VERTEX'}; dc.vert_mapping = 'POLYINTERP_NEAREST'
        else: dc.use_loop_data = True; dc.data_types_loops = {'COLOR_CORNER'}; dc.loop_mapping = 'POLYINTERP_NEAREST'
        bpy.ops.object.modifier_apply(modifier=dc.name); print('[crins] masque ventData transféré')
    except Exception as x: print('[crins] transfert impossible :', x)
# DÉPOSE : le nouveau cheval est dans la posture estimée ; on le ramène dans la pose de repos du modèle (skinning inverse, poids transférés)
if POSE:
    for o in sc.objects: o.select_set(False)
    bpy.context.view_layer.objects.active = T; T.select_set(True)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    nomg = {g.index: g.name for g in T.vertex_groups}; mwT = T.matrix_world; miT = mwT.inverted(); co = []; ecart = []
    for v in T.data.vertices:
        p_ = mwT @ v.co; M = Matrix(((0, 0, 0, 0),) * 4); tw = 0
        for x in v.groups:
            if nomg[x.group] in MPOSE and x.weight > 0: M = M + MPOSE[nomg[x.group]] * x.weight; tw += x.weight
        q = (M * (1 / tw)).inverted_safe() @ p_ if tw > 0 else p_
        co.append((miT @ q)[:]); ecart.append((q - p_).length)
    T.data.vertices.foreach_set('co', np.array(co, np.float32).ravel()); T.data.update()
    for pbn in arm.pose.bones: pbn.rotation_quaternion = (1, 0, 0, 0); pbn.location = (0, 0, 0)
    bpy.context.view_layer.update()
    print('[dépose] nouveau cheval ramené dans la pose de repos du modèle : sommets déplacés médiane %.1f cm, max %.1f cm' % (100 * np.median(ecart), 100 * max(ecart)))
if os.environ.get('AXES', '0') == '1':   # (désactivé par défaut : depuis l'estimation de posture, le recentrage abîme plus qu'il n'aide)
    # BAS DES JAMBES PAR LEUR AXE (le transfert depuis le modèle se trompe là où les jambes diffèrent) :
    #  - les sommets bas (z < ZJ) sont rangés par jambe (plus proche pied du modèle recalé, en (x, y)) ;
    #  - axe de chaque jambe = centres des tranches de 2 cm ; les articulations du modèle sous ZJ sont reposées sur cet axe, à la même hauteur relative ;
    #  - poids du bas de jambe = position le long de l'axe (fondu de 3 cm autour de chaque articulation) ; au-dessus de ZJ+0,1 : poids transférés ;
    #    entre les deux : mélange progressif.
    amw = arm.matrix_world; ami = amw.inverted()
    PT = np.array([T.matrix_world @ v.co for v in T.data.vertices]); gi = {g.name: g.index for g in T.vertex_groups}
    JAMBES_B = {'AVG': ['LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
                'ARG': ['LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightLeg', 'RightHindFoot', 'RightHindToeBase']}
    ZJ = float(os.environ.get('ZJ', 0.62)); sol_ = PT[:, 2].min()
    pieds = {k: np.array((amw @ arm.data.bones[ch[-1]].head_local)[:]) for k, ch in JAMBES_B.items()}
    bas_ = np.where(PT[:, 2] < ZJ + 0.1)[0]
    kp = list(JAMBES_B); dxy = np.array([np.linalg.norm(PT[bas_, :2] - pieds[k][:2], axis=1) for k in kp]); qui = np.argmin(dxy, 0)
    axes = {}
    for n_, k in enumerate(kp):
        X = PT[bas_[qui == n_]]; zz = np.arange(sol_ + 0.01, ZJ + 0.1, 0.02); pts = []
        for z0 in zz:
            m = np.abs(X[:, 2] - z0) < 0.012
            if m.sum() > 20: pts.append((z0, *np.median(X[m, :2], 0)))
        axes[k] = np.array(pts)                                   # (z, x, y)
    def sur_axe(k, z):
        A = axes[k]; return np.array([np.interp(z, A[:, 0], A[:, 1]), np.interp(z, A[:, 0], A[:, 2]), z])
    bpy.context.view_layer.objects.active = arm
    for o in sc.objects: o.select_set(False)
    arm.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); eb = arm.data.edit_bones; dep = []
    # translation horizontale d'un bloc du bas de chaque jambe (direction des os gardée : les animations sont des rotations relatives à elle)
    for k, ch in JAMBES_B.items():
        pts = [(amw @ getattr(eb[b], bout)) for b in ch for bout in ('head', 'tail')]; pts = [p_ for p_ in pts if p_.z < ZJ]
        if not pts: continue
        off = np.mean([sur_axe(k, p_.z)[:2] - np.array(p_[:2]) for p_ in pts], 0); dep.append(float(np.linalg.norm(off)))
        for b in ch:
            e = eb[b]
            for bout in ('head', 'tail'):
                p_ = amw @ getattr(e, bout)
                if p_.z < ZJ + 0.05:
                    w = 1.0 if p_.z < ZJ else (ZJ + 0.05 - p_.z) / 0.05
                    setattr(e, bout, ami @ Vector((p_.x + w * off[0], p_.y + w * off[1], p_.z)))
    bpy.ops.object.mode_set(mode='OBJECT')
    print('[jambes] axes mesurés (%s tranches) ; articulations reposées sur l\'axe : déplacement médian %.1f cm, max %.1f cm' % (
        ', '.join('%s %d' % (k, len(v)) for k, v in axes.items()), 100 * np.median(dep), 100 * max(dep)))
    # poids le long de l'axe
    s3 = lambda u: np.clip(u, 0, 1) ** 2 * (3 - 2 * np.clip(u, 0, 1))
    for n_, (k, ch) in enumerate(JAMBES_B.items()):
        idx = bas_[qui == n_]; z = PT[idx, 2]
        jz = [(amw @ arm.data.bones[b].head_local).z for b in ch]          # hauteurs des articulations (haut -> bas)
        W = np.zeros((len(ch), len(idx)))
        for j in range(len(ch)):
            haut_ = jz[j]; bas2 = jz[j + 1] if j + 1 < len(ch) else -9
            a1 = s3((haut_ + 0.03 - z) / 0.06) if j > 0 else np.ones(len(z))          # entre dans l'os sous son articulation du haut
            a2 = 1 - s3((bas2 + 0.03 - z) / 0.06) if j + 1 < len(ch) else np.ones(len(z))
            W[j] = a1 * a2
        W /= np.maximum(W.sum(0), 1e-9)
        mel = s3((ZJ + 0.1 - z) / 0.1)                  # 1 = tout le bas de jambe recalculé, 0 = poids transférés gardés
        for c, i in enumerate(idx):
            v = T.data.vertices[int(i)]; anc = {T.vertex_groups[x.group].name: x.weight for x in v.groups}
            nv = {nm: (1 - mel[c]) * w for nm, w in anc.items()}
            for j, b in enumerate(ch): nv[b] = nv.get(b, 0) + mel[c] * W[j, c]
            for nm, w in nv.items():
                if w > 1e-4: T.vertex_groups[nm].add([int(i)], float(w), 'REPLACE')
                elif nm in anc: T.vertex_groups[nm].remove([int(i)])
    print('[jambes] poids du bas des jambes recalculés le long de l\'axe (%d sommets)' % len(bas_))
queue = [b.name for b in arm.data.bones if b.name.startswith('Tail')]
for o in sc.objects: o.select_set(False)
bpy.context.view_layer.objects.active = T; T.select_set(True)
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=8)
bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
am = T.modifiers.new('Armature', 'ARMATURE'); am.object = arm; T.parent = arm; T.matrix_parent_inverse = arm.matrix_world.inverted()
nom = S.name; bpy.data.objects.remove(S); T.name = nom; T.data.name = nom
arm.data.pose_position = 'POSE'
# contrôle : sommets sans aucun poids
sans = sum(1 for v in T.data.vertices if not v.groups)
print('[peau] %d sommets, %d sans poids, %d groupes' % (len(T.data.vertices), sans, len(T.vertex_groups)))
arm.animation_data.action = bpy.data.actions.get('Idle') or arm.animation_data.action
bpy.ops.wm.save_as_mainfile(filepath=dst); print('[écrit]', dst)

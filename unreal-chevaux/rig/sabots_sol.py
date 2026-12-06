# Sabots qui piquent dans le sol : pendant l'appui, la corne (sans les crins des fanons) descend jusqu'à 5 cm sous le sol.
# Pour chaque allure et chaque jambe : levée verticale d(t) = enfoncement mesuré sur le maillage déformé (lissée dans le temps),
# obtenue par IK sur la jambe (cible = articulation du sabot + d, même x/y : aucun glissement ajouté), le sabot gardant son
# orientation d'origine dans le monde ; 2 passes (mesure -> correction). Cuisson image par image.
# IK=analytique (défaut, 03/12) : solveur exact à 2 os, sans saut ; IK=blender : anciennes contraintes IK.
# Blender -b --factory-startup -P sabots_sol.py -- <entrée.blend> <sortie.blend>   env : ACTIONS, PASSES (2), MARGE (0 m), DEGAGE (0 ; ex. 0.025 m = dégagement du sabot au lever/poser),
#       GLISSE=1 (sabot posé verrouillé : il recule exactement à la vitesse commune du sol pendant l'appui), LEVE=0 (pas de levée), JAMBES (AVG,ARD…)
import bpy, sys, os, numpy as np
from mathutils import Matrix, Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]; pb = arm.pose.bones
for p in pb: p.rotation_mode = 'QUATERNION'
MARGE = float(os.environ.get('MARGE', 0.0)); DEGAGE = float(os.environ.get('DEGAGE', 0)); GLISSE = os.environ.get('GLISSE') == '1'; LEVE = os.environ.get('LEVE', '1') == '1'
JAMBES_ENV = [j for j in os.environ.get('JAMBES', '').split(',') if j]; PASSES = int(os.environ.get('PASSES', 2))
JAMBE = {'AVG': ('LeftFrontFoot', 'LeftFrontToeBase', 3), 'AVD': ('RightFrontFoot', 'RightFrontToeBase', 3), 'ARG': ('LeftHindFoot', 'LeftHindToeBase', 2), 'ARD': ('RightHindFoot', 'RightHindToeBase', 2)}
V = len(ob.data.vertices); R0 = np.array([v.co for v in ob.data.vertices]); SOL = R0[:, 2].min()
ven = np.zeros(V * 4, np.float32); ob.data.color_attributes['ventData'].data.foreach_get('color', ven); crin = ven.reshape(V, 4)[:, 0] > 0.01
nom = {g.index: g.name for g in ob.vertex_groups}
CORNE = {k: np.array([v.index for v in ob.data.vertices if not crin[v.index] and any(nom[g.group] == j[1] and g.weight > 0.5 for g in v.groups)]) for k, j in JAMBE.items()}
mw = np.array(ob.matrix_world)
def bas_corne():
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P = co.reshape(V, 3)
    P = (mw @ np.c_[P, np.ones(V)].T).T[:, :3]
    return {k: P[idx, 2].min() - SOL for k, idx in CORNE.items()}
ordre = []
def visite(b): ordre.append(b.name); [visite(c) for c in b.children]
[visite(b) for b in arm.data.bones if b.parent is None]
for act in os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(','):
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); F = list(range(f0, f1 + 1)); n = len(F)
    for passe in range(PASSES):
        z = {k: [] for k in JAMBE}; tete = {k: [] for k in JAMBE}; rot = {k: [] for k in JAMBE}
        for f in F:
            sc.frame_set(f); b = bas_corne()
            for k, (ik, sab, ch) in JAMBE.items():
                z[k].append(b[k]); tete[k].append((arm.matrix_world @ pb[sab].head).copy()); rot[k].append((arm.matrix_world @ pb[sab].matrix).to_quaternion())
        lev = {}
        for k in JAMBE:
            d = np.maximum(0, MARGE - np.array(z[k]))
            # levée = enfoncement mesuré, à peine adoucie aux bords
            d = np.maximum(d, (np.roll(d, 1) + np.roll(d, -1)) / 2 * 0.8)      # pas d'élargissement : un sabot relevé hors appui raserait le sol en avançant (= glissement)
            if DEGAGE > 0:
                # DÉGAGEMENT : hors appui (sabot > 4 mm du sol), le sabot quitte le sol tout de suite : au moins DEGAGE/2 à 1 image de l'appui,
                # DEGAGE à 2 images et plus (un vrai sabot se lève net ; sinon il rase le sol en avançant)
                zz = np.array(z[k]); app = zz < 0.004; dist = np.full(n, 99)
                for i in np.where(app)[0]:
                    for s_ in range(-3, 4): dist[(i + s_) % n] = min(dist[(i + s_) % n], abs(s_))
                hmin = np.where(app, -9, np.minimum(DEGAGE, DEGAGE * dist / 2.0))
                d = np.maximum(d, np.maximum(0, hmin - zz))
            lev[k] = d if LEVE else np.zeros(n)
        # GLISSE : pendant chaque appui (articulation du sabot au plus bas), le sabot suit une ligne droite à la vitesse commune du sol,
        # ancrée au milieu de l'appui ; raccord sur 2 images aux bords (pas de saut)
        dy = {k: np.zeros(n) for k in JAMBE}
        if GLISSE:
            fpsA = sc.render.fps / sc.render.fps_base; app = {}; vs = []
            for k in JAMBE:
                Y = np.array([t_.y for t_ in tete[k]]); Z = np.array([t_.z for t_ in tete[k]]); app[k] = Z < np.percentile(Z, 3) + 0.006
                v = (np.roll(Y, -1) - Y) * fpsA; vs += list(v[app[k] & np.roll(app[k], -1)])
            vg = float(np.median(vs)) if vs else 0.0
            for k in JAMBE:
                if JAMBES_ENV and k not in JAMBES_ENV: continue
                Y = np.array([t_.y for t_ in tete[k]]); a_ = app[k]
                if a_.all() or not a_.any(): continue
                i0 = int(np.argmin(a_)); seg = []                     # segments d'appui contigus (cycle fermé)
                for j in range(n):
                    i = (i0 + j) % n
                    if a_[i] and (not seg or seg[-1][-1] != (i - 1) % n): seg.append([i])
                    elif a_[i]: seg[-1].append(i)
                for sg in seg:
                    m = sg[len(sg) // 2]
                    for r, i in enumerate(sg):
                        bord = min(r, len(sg) - 1 - r); w = min(1.0, (bord + 1) / 3.0)
                        dy[k][i] = w * (Y[m] + vg * ((r - len(sg) // 2) / fpsA) - Y[i])
            print('[%s] glissement : vitesse du sol %.2f m/s, correction max %s cm' % (act, vg, {k: round(100 * np.abs(v).max(), 1) for k, v in dy.items()}))
        print('[%s] passe %d : enfoncement max %s cm' % (act, passe + 1, {k: round(-100 * min(v), 1) for k, v in z.items()}))
        if max(v.max() for v in lev.values()) < 0.001 and max(np.abs(v).max() for v in dy.values()) < 0.001: break
        if os.environ.get('IK', 'analytique') == 'analytique':
            # IK ANALYTIQUE à 2 os (avant-bras+canon / jambe+canon) : solution exacte, articulation du milieu gardée dans le plan de la pose
            # d'origine (pas de changement de solution d'une image à l'autre -> ni saut de coude, ni glissement entre les images) ;
            # le sabot garde son orientation d'origine dans le monde.
            DEUX = {'AVG': ('LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'), 'AVD': ('RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'),
                    'ARG': ('LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'), 'ARD': ('RightLeg', 'RightHindFoot', 'RightHindToeBase')}
            mw_ = arm.matrix_world; mi_ = mw_.inverted(); cuit = []
            for i, f in enumerate(F):
                sc.frame_set(f)
                for k, (b1, b2, b3) in DEUX.items():
                    p1, p2, p3 = pb[b1], pb[b2], pb[b3]
                    A = mw_ @ p1.head; J = mw_ @ p2.head; C = mw_ @ p3.head
                    cible = tete[k][i] + Vector((0, dy[k][i], lev[k][i]))
                    if (cible - C).length < 1e-5: continue
                    la, lb = (J - A).length, (C - J).length; d = min((cible - A).length, (la + lb) * 0.999); ax = (cible - A).normalized()
                    # plan : celui de la pose d'origine (A, J, C) ; normale stable
                    nrm = (J - A).cross(C - A)
                    if nrm.length < 1e-6: nrm = Vector((1, 0, 0))
                    nrm.normalize(); perp = nrm.cross(ax).normalized()
                    if perp.dot(J - A) < 0: perp = -perp
                    x_ = (la * la - lb * lb + d * d) / (2 * d); y_ = max(la * la - x_ * x_, 0) ** 0.5
                    Jn = A + ax * x_ + perp * y_; Cn = A + ax * d
                    rot_sab = (mw_ @ p3.matrix).to_quaternion()
                    q1 = (J - A).rotation_difference(Jn - A); M1 = Matrix.Translation(A) @ q1.to_matrix().to_4x4() @ Matrix.Translation(-A)
                    p1.matrix = mi_ @ M1 @ mw_ @ p1.matrix; bpy.context.view_layer.update()
                    J2 = mw_ @ p2.head; C2 = mw_ @ p3.head
                    q2 = (C2 - J2).rotation_difference(Cn - J2); M2 = Matrix.Translation(J2) @ q2.to_matrix().to_4x4() @ Matrix.Translation(-J2)
                    p2.matrix = mi_ @ M2 @ mw_ @ p2.matrix; bpy.context.view_layer.update()
                    M3 = mw_.inverted() @ (Matrix.Translation(mw_ @ p3.head) @ rot_sab.to_matrix().to_4x4()); p3.matrix = Matrix.Translation(M3.to_translation()) @ (mi_.to_quaternion() @ rot_sab).to_matrix().to_4x4() if False else p3.matrix
                    # sabot : même orientation monde qu'à l'origine
                    cur = (mw_ @ p3.matrix).to_quaternion(); dq = rot_sab @ cur.inverted(); h3 = mw_ @ p3.head
                    M3 = Matrix.Translation(h3) @ dq.to_matrix().to_4x4() @ Matrix.Translation(-h3); p3.matrix = mi_ @ M3 @ mw_ @ p3.matrix; bpy.context.view_layer.update()
                for nm in ('LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase', 'RightLeg', 'RightHindFoot', 'RightHindToeBase'):
                    pb[nm].keyframe_insert('rotation_quaternion', frame=f)
            continue
        cons = []
        for k, (ik, sab, ch) in JAMBE.items():
            e = bpy.data.objects.new('cib_' + k, None); sc.collection.objects.link(e)
            r = bpy.data.objects.new('rot_' + k, None); sc.collection.objects.link(r); r.rotation_mode = 'QUATERNION'
            for i, f in enumerate(F):
                e.location = tete[k][i] + Vector((0, dy[k][i], lev[k][i])); e.keyframe_insert('location', frame=f)
                r.rotation_quaternion = rot[k][i]; r.keyframe_insert('rotation_quaternion', frame=f)
            c = pb[ik].constraints.new('IK'); c.target = e; c.use_tail = True; c.use_stretch = False; c.chain_count = ch
            cr = pb[sab].constraints.new('COPY_ROTATION'); cr.target = r; cr.target_space = cr.owner_space = 'WORLD'
            cons.append((ik, c, e, sab, cr, r))
        cuit = []
        for f in F: sc.frame_set(f); cuit.append({nm: pb[nm].matrix.copy() for nm in ordre})
        for ik, c, e, sab, cr, r in cons: pb[ik].constraints.remove(c); pb[sab].constraints.remove(cr); bpy.data.objects.remove(e); bpy.data.objects.remove(r)
        for i, f in enumerate(F):
            for nm in ordre:
                M = cuit[i][nm]; pb[nm].matrix = Matrix.Translation(M.to_translation()) @ M.to_quaternion().to_matrix().to_4x4(); bpy.context.view_layer.update()
            for nm in ordre:
                pb[nm].keyframe_insert('rotation_quaternion', frame=f)
                if nm == 'Hips': pb[nm].keyframe_insert('location', frame=f)
    sc.frame_set(f0); b = bas_corne()
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

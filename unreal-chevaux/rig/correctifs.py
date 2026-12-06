# Formes correctives de la chair (méthode des studios) : aux articulations des jambes, la peau à poids partagés entre deux os s'écrase
# quand l'articulation plie (pli « papier de bonbon »). Pour chaque articulation :
#  1) pose de flexion maximale trouvée dans les allures ;
#  2) dans cette pose, chaque sommet proche de l'articulation est comparé au repos : distance à l'axe de son os principal ; s'il s'est
#     rapproché de l'axe (chair écrasée), il est repoussé vers l'extérieur de ce qui manque ;
#  3) ce déplacement est ramené dans l'espace de repos (inverse du skinning du sommet), lissé, et enregistré comme forme « corr_<os> » ;
#  4) pilote Blender : poids de la forme = angle actuel de l'articulation rapporté à l'angle de flexion maximale (0 au repos, 1 au pli max).
#     Le jeu fait le même calcul (angle entre os parent et os enfant) pour doser la forme (morph target).
# Blender -b --factory-startup -P correctifs.py -- <entrée.blend> <sortie.blend>   env : FORCE (1.0), SEUIL (0.95), LISSE (6)
import bpy, sys, os, math, json, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]; pb = arm.pose.bones
FORCE = float(os.environ.get('FORCE', 1.0)); SEUIL = float(os.environ.get('SEUIL', 0.95)); NL = int(os.environ.get('LISSE', 6))
ARTIC = [('LeftArm', 'LeftForeArm'), ('RightArm', 'RightForeArm'), ('LeftForeArm', 'LeftFrontFoot'), ('RightForeArm', 'RightFrontFoot'),
         ('LeftUpLeg', 'LeftLeg'), ('RightUpLeg', 'RightLeg'), ('LeftLeg', 'LeftHindFoot'), ('RightLeg', 'RightHindFoot')]
V = len(ob.data.vertices); mw = np.array(ob.matrix_world)
R0 = np.array([ob.matrix_world @ v.co for v in ob.data.vertices]); E = np.array([e.vertices for e in ob.data.edges])
deg = np.zeros(V); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
nom = {g.index: g.name for g in ob.vertex_groups}
W = {}
for v in ob.data.vertices: W[v.index] = {nom[g.group]: g.weight for g in v.groups if g.weight > 1e-4}
if not ob.data.shape_keys: ob.shape_key_add(name='Basis', from_mix=False)
def axe_dist(P, h, t):
    ab = t - h; tt = np.clip(((P - h) @ ab) / max(ab @ ab, 1e-9), 0, 1); return np.linalg.norm(P - (h + tt[:, None] * ab), axis=1)
def angle(par, enf):
    d1 = (pb[par].tail - pb[par].head).normalized(); d2 = (pb[enf].tail - pb[enf].head).normalized(); return d1.angle(d2)
arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); ANG0 = {enf: angle(par, enf) for par, enf in ARTIC}; arm.data.pose_position = 'POSE'
resume = {}
for par, enf in ARTIC:
    # 1) flexion maximale dans les allures
    best = (0, None, None)
    for act in ('Walk', 'Trot', 'Canter', 'Gallop'):
        ac = bpy.data.actions.get(act)
        if not ac: continue
        arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range)
        for f in range(f0, f1, 2):
            sc.frame_set(f); d = abs(angle(par, enf) - ANG0[enf])
            if d > best[0]: best = (d, act, f)
    dmax, act, f = best
    if act is None or dmax < math.radians(12): continue
    arm.animation_data.action = bpy.data.actions[act]; sc.frame_set(f)
    # sommets concernés : poids partagés entre les deux os (articulation) ou fort poids sur l'un et proches de la tête de l'enfant
    idx = np.array([i for i in range(V) if W[i].get(par, 0) + W[i].get(enf, 0) > 0.5 and min(W[i].get(par, 0), W[i].get(enf, 0)) > 0.03])
    if len(idx) < 20: continue
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co)
    P = (mw @ np.c_[co.reshape(-1, 3), np.ones(V)].T).T[:, :3]
    # axe : os principal de chaque sommet (parent ou enfant) au repos et posé
    rest = {b: (np.array((arm.matrix_world @ arm.data.bones[b].head_local)[:]), np.array((arm.matrix_world @ arm.data.bones[b].tail_local)[:])) for b in (par, enf)}
    pose = {b: (np.array((arm.matrix_world @ pb[b].head)[:]), np.array((arm.matrix_world @ pb[b].tail)[:])) for b in (par, enf)}
    off = np.zeros((V, 3)); n_ec = 0
    for b in (par, enf):
        sel = np.array([i for i in idx if W[i].get(b, 0) >= W[i].get(par if b == enf else enf, 0)])
        if not len(sel): continue
        d0 = axe_dist(R0[sel], *rest[b]); d1 = axe_dist(P[sel], *pose[b])
        h, t = pose[b]; ab = t - h; tt = np.clip(((P[sel] - h) @ ab) / max(ab @ ab, 1e-9), 0, 1); foot = h + tt[:, None] * ab
        dirn = P[sel] - foot; dirn /= np.maximum(np.linalg.norm(dirn, axis=1, keepdims=True), 1e-9)
        manque = np.where(d1 < SEUIL * d0, d0 - d1, 0); n_ec += int((manque > 0).sum())
        off[sel] = dirn * manque[:, None] * FORCE
    # 3) espace de repos : inverse de la partie linéaire du skinning du sommet
    Mb = {b.name: (arm.matrix_world @ pb[b.name].matrix @ b.matrix_local.inverted() @ arm.matrix_world.inverted()).to_3x3() for b in arm.data.bones}
    D = np.zeros((V, 3)); act_ = np.where(np.linalg.norm(off, axis=1) > 1e-5)[0]
    for i in act_:
        M = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0))); tw = 0
        for b, w in W[i].items():
            if b in Mb: M = M + Mb[b] * w; tw += w
        if tw > 0: D[i] = np.array((M * (1 / tw)).inverted_safe() @ Vector(off[i]))
    for _ in range(NL):                                    # lissage du déplacement (pas de bosse)
        acc = np.zeros_like(D); np.add.at(acc, E[:, 0], D[E[:, 1]]); np.add.at(acc, E[:, 1], D[E[:, 0]]); m = np.linalg.norm(D, axis=1) > 0
        voisin = np.zeros(V, bool); voisin[E[m[E[:, 0]], 1]] = True; voisin[E[m[E[:, 1]], 0]] = True; z = m | voisin
        D[z] = 0.5 * D[z] + 0.5 * acc[z] / np.maximum(deg[z], 1)[:, None]
    nomk = 'corr_' + enf; kb = ob.data.shape_keys.key_blocks.get(nomk) or ob.shape_key_add(name=nomk, from_mix=False)
    base = np.array([v.co[:] for v in ob.data.vertices]); mwi = np.array(ob.matrix_world.inverted().to_3x3())
    kb.data.foreach_set('co', (base + (mwi @ D.T).T).astype(np.float32).ravel()); kb.slider_min = 0; kb.slider_max = 1
    # 4) pilote : (angle - angle repos) / (angle max - angle repos), borné 0..1
    kb.driver_remove('value'); fc = kb.driver_add('value'); drv = fc.driver; drv.type = 'SCRIPTED'
    var = drv.variables.new(); var.name = 'a'; var.type = 'ROTATION_DIFF'; var.targets[0].id = arm; var.targets[0].bone_target = par; var.targets[1].id = arm; var.targets[1].bone_target = enf
    a0 = ANG0[enf]; a1 = a0 + dmax
    drv.expression = 'min(max((abs(a - %.4f)) / %.4f, 0), 1)' % (a0, max(a1 - a0, 1e-3))
    ob['correctif_' + enf] = json.dumps({'parent': par, 'enfant': enf, 'angle_repos': a0, 'angle_max': a1})
    resume[enf] = {'pli_max_deg': round(math.degrees(dmax), 1), 'allure': act, 'sommets_ecrases': n_ec, 'deplacement_max_cm': round(100 * float(np.linalg.norm(D, axis=1).max()), 2)}
    print('[correctif] %s : pli max %.0f° (%s), %d sommets écrasés, déplacement max %.1f cm' % (enf, math.degrees(dmax), act, n_ec, 100 * np.linalg.norm(D, axis=1).max()))
ob['correctifs'] = json.dumps(resume)
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

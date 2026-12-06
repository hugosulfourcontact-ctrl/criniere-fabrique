# Transfert des allures du cheval BlendSwap « Horse Rigged All Gaits » (CC0, Rigify) sur le squelette Rodin de Perle.
# Principe : pour chaque segment (humérus, avant-bras, canon, paturon...), on prend la rotation du segment source
# par rapport à sa pose de repos et on l'applique au segment Rodin correspondant (les proportions de Perle sont gardées).
# Blender -b --factory-startup -P retarget_allures.py -- <perle.blend> <allures_blendswap.npz>
import bpy, sys, numpy as np
from mathutils import Vector, Matrix, Quaternion
a = sys.argv[sys.argv.index('--') + 1:]; BL, NPZ = a[0], a[1]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']
D = np.load(NPZ, allow_pickle=True); noms = list(D['names']); I = {n: i for i, n in enumerate(noms)}
def H(fr, n): return Vector(fr[I[n]][:3])
def T(fr, n): return Vector(fr[I[n]][3:])
# segments source : (départ, arrivée) ; une arrivée 'X:tail' = queue de l'os X
def seg(fr, s):
    a_, b_ = s
    pa = H(fr, a_); pb = T(fr, b_[:-5]) if b_.endswith(':tail') else H(fr, b_)
    return (pb - pa)
src = {}
for c in 'LR':
    src['%sShoulder' % ('Left' if c == 'L' else 'Right')] = ('DEF-upper_arm.%s' % c, 'DEF-forearm.%s' % c)
    src['%sArm' % ('Left' if c == 'L' else 'Right')] = ('DEF-forearm.%s' % c, 'DEF-forefoot.%s' % c)
    src['%sForeArm' % ('Left' if c == 'L' else 'Right')] = ('DEF-forefoot.%s' % c, 'DEF-f_toe.%s' % c)
    src['%sFrontFoot' % ('Left' if c == 'L' else 'Right')] = ('DEF-f_toe.%s' % c, 'DEF-f_hoof.%s' % c)
    src['%sFrontToeBase' % ('Left' if c == 'L' else 'Right')] = ('DEF-f_hoof.%s' % c, 'DEF-f_hoof.%s:tail' % c)
    src['%sUpLeg' % ('Left' if c == 'L' else 'Right')] = ('DEF-thigh.%s' % c, 'DEF-lower_leg.%s' % c)
    src['%sLeg' % ('Left' if c == 'L' else 'Right')] = ('DEF-lower_leg.%s' % c, 'DEF-hind_foot.%s' % c)
    src['%sHindFoot' % ('Left' if c == 'L' else 'Right')] = ('DEF-hind_foot.%s' % c, 'DEF-r_toe.%s' % c)
    src['%sHindToeBase' % ('Left' if c == 'L' else 'Right')] = ('DEF-r_toe.%s' % c, 'DEF-r_hoof.%s:tail' % c)
# colonne, cou, tête, queue : on associe chaque os Rodin au segment source le plus proche le long du corps
rest = D['rest']
corps_src = ['DEF-spine.00%d' % i for i in range(1, 7)] + ['DEF-neck.00%d' % i for i in range(1, 5)] + ['DEF-head']
queue_src = ['DEF-tail.00%d' % i for i in range(1, 6)]
mw = arm.matrix_world
def tete_r(n): return arm.data.bones[n].head_local.copy()
corps_tgt = [n for n in ('Spine', 'Spine1', 'Spine2', 'Spine3', 'Neck', 'Neck1', 'Head') if n in arm.data.bones]
# orientation : la tête du cheval source et de Perle doivent pointer du même côté (y)
s_dir = H(rest, 'DEF-head').y - H(rest, 'DEF-tail.001').y
t_dir = tete_r('Head').y - tete_r('Tail1').y
flip = Matrix.Diagonal((-1, -1, 1)) if s_dir * t_dir < 0 else Matrix.Identity(3)
def param(points):
    p = np.array([v[:] for v in points]); y = p[:, 1]; return (y - y.min()) / max(np.ptp(y), 1e-6)
ps = param([flip @ H(rest, n) for n in corps_src]); pt = param([tete_r(n) for n in corps_tgt])
for n, t in zip(corps_tgt, pt):
    k = int(np.argmin(np.abs(ps - t))); src[n] = (corps_src[k], corps_src[k] + ':tail')
qt = [n for n in ('Tail1', 'Tail2', 'Tail3', 'Tail4', 'Tail5', 'Tail6') if n in arm.data.bones]
for i, n in enumerate(qt): src[n] = (queue_src[min(i * len(queue_src) // len(qt), len(queue_src) - 1)],) * 2
for n in qt: src[n] = (src[n][0], src[n][0] + ':tail')
print('[correspondances]', {k: v[0] for k, v in src.items()})
# hauteur du bassin : rebond source rapporté à la taille de Perle
h_s = H(rest, 'DEF-spine.001').z; h_t = tete_r('Hips').z
k_h = h_t / max(h_s, 1e-6)
ordre = [b.name for b in arm.data.bones]   # parents avant enfants
for pb in arm.pose.bones: pb.rotation_mode = 'QUATERNION'
NOM = {'walk': 'Walk', 'trot': 'Trot', 'canter': 'Canter', 'gallop': 'Gallop'}
for cle, nom in NOM.items():
    FR = D[cle]
    old = bpy.data.actions.get(nom)
    if old: bpy.data.actions.remove(old)
    act = bpy.data.actions.new(nom); act.use_fake_user = True
    arm.animation_data_create(); arm.animation_data.action = act
    y0 = np.mean([H(fr, 'DEF-spine.001').y for fr in FR])
    for f, fr in enumerate(FR):
        for pb in arm.pose.bones: pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0)
        hp = H(fr, 'DEF-spine.001'); hr = H(rest, 'DEF-spine.001')
        dz = (hp.z - hr.z) * k_h
        arm.pose.bones['Hips'].location = arm.pose.bones['Hips'].bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, dz))
        bpy.context.view_layer.update()
        for n in ordre:
            if n not in src: continue
            s = src[n]
            v0 = flip @ seg(rest, s); v1 = flip @ seg(fr, s)
            if v0.length < 1e-6 or v1.length < 1e-6: continue
            dq = v0.normalized().rotation_difference(v1.normalized())          # rotation du segment source depuis le repos
            pb = arm.pose.bones[n]; b = pb.bone
            want = dq @ (b.tail_local - b.head_local).normalized()               # direction voulue pour l'os de Perle
            cur = (pb.tail - pb.head).normalized()
            q = cur.rotation_difference(want)
            M = pb.matrix.copy(); t = M.to_translation()
            Mn = Matrix.Translation(t) @ q.to_matrix().to_4x4() @ Matrix.Translation(-t) @ M; pb.matrix = Matrix.Translation(Mn.to_translation()) @ Mn.to_quaternion().to_matrix().to_4x4(); pb.scale = (1, 1, 1)  # jamais d'échelle (sinon cisaillement des jambes)
            bpy.context.view_layer.update()
        for pb in arm.pose.bones:
            pb.keyframe_insert('rotation_quaternion', frame=f)
            if pb.name == 'Hips': pb.keyframe_insert('location', frame=f)
    # boucle propre : la dernière image reprend la première
    n_ = len(FR)
    for fc in act.fcurves:
        if len(fc.keyframe_points): fc.keyframe_points.insert(n_, fc.keyframe_points[0].co[1])
    print('[allure]', nom, n_, 'images')
arm.animation_data.action = bpy.data.actions.get('Idle')
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] allures BlendSwap transférées')

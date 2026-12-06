# Applique un BVH sorti de MoCapAnything (vidéo de vrai cheval -> squelette de Perle) sur Perle.
# Le BVH porte les mêmes noms d'os que Perle. Pour chaque os : on aligne sa direction monde sur celle de l'os du BVH
# (alignement global calculé au repos par Kabsch), parents d'abord. Le bassin garde seulement son rebond vertical
# (animation sur place). Remplace/crée l'action <Nom>.
# Blender -b --factory-startup -P bvh_vers_perle.py -- <perle.blend> <clip.bvh> <Nom> [debut fin]
import bpy, sys, math, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--') + 1:]; BL, BVH, NOM = a[0], a[1], a[2]
deb = int(a[3]) if len(a) > 3 else None; fin = int(a[4]) if len(a) > 4 else None
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']
bpy.ops.import_anim.bvh(filepath=BVH, axis_forward='-Z', axis_up='Y', rotate_mode='NATIVE', update_scene_fps=False, update_scene_duration=True)
src = [o for o in sc.objects if o.type == 'ARMATURE' and o != arm][0]
act_s = src.animation_data.action; f0, f1 = map(int, act_s.frame_range)
import os, re
POSE = os.environ.get('POSE')
if POSE:
    PP = np.load(POSE); NJ = re.findall(r'(?:ROOT|JOINT)\s+(\S+)', open(BVH).read().split('MOTION')[0])
    PJ = {n: i for i, n in enumerate(NJ)}; f0, f1 = 0, len(PP)
if deb is not None: f0, f1 = f0 + deb, f0 + fin

noms = [b.name for b in arm.data.bones if b.name in src.data.bones]
enf = {n: [c.name for c in arm.data.bones[n].children if c.name in src.data.bones and not (n == 'Hips' and c.name.startswith('Tail'))] for n in noms}
if 'Tail1' in noms and 'Hips' in noms: enf['Hips_q'] = ['Tail1']
print('[os communs]', len(noms), 'sur', len(arm.data.bones))
def tetes_src():
    return {n: src.matrix_world @ src.pose.bones[n].head for n in noms}
def vecs(T, n): return [T[c] - T[n] for c in enf[n]]
def kabsch(P, Q):   # rotation qui amène les vecteurs P sur Q
    P = np.array([p[:] for p in P]); Q = np.array([q[:] for q in Q])
    if len(P) == 1:
        return Vector(P[0]).rotation_difference(Vector(Q[0])).to_matrix()
    U, S, Vt = np.linalg.svd(P.T @ Q); d = np.sign(np.linalg.det(Vt.T @ U.T))
    return Matrix((Vt.T @ np.diag([1, 1, d]) @ U.T).tolist())
src.data.pose_position = 'REST'; arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
Ts = tetes_src(); Tt = {n: arm.matrix_world @ arm.data.bones[n].head_local for n in noms}
P = sum((vecs(Ts, n) for n in noms), []); Q = sum((vecs(Tt, n) for n in noms), [])
P = [p.normalized() for p in P]; Q = [q.normalized() for q in Q]
R = Matrix.Identity(3) if POSE else kabsch(P, Q)
err = np.degrees(np.arccos(np.clip([(R @ p).dot(q) for p, q in zip(P, Q)], -1, 1)))
print('[alignement repos] écart moyen %.1f°, max %.1f°' % (err.mean(), err.max()))
src.data.pose_position = 'POSE'; arm.data.pose_position = 'POSE'
hz_s = (src.matrix_world @ src.data.bones['Hips'].head_local).z
hz_t = (arm.matrix_world @ arm.data.bones['Hips'].head_local).z
for p in arm.pose.bones: p.rotation_mode = 'QUATERNION'
ordre = [b.name for b in arm.data.bones]
old = bpy.data.actions.get(NOM)
if old: bpy.data.actions.remove(old)
OUT = bpy.data.actions.new(NOM); OUT.use_fake_user = True
arm.animation_data_create(); arm.animation_data.action = OUT
keys = []; hz = []
for f in range(f0, f1):
    if POSE:
        Ts = {n: Vector(PP[f][PJ[n]].tolist()) for n in noms}
        # orientation du corps : axe de la colonne + largeur du bassin et des épaules (la queue ne compte pas)
        cle = lambda T: [T['Spine3'] - T['Hips'], T['LeftUpLeg'] - T['RightUpLeg'], T['LeftArm'] - T['RightArm']]
        Rf = kabsch([v.normalized() for v in cle(Ts)], [v.normalized() for v in cle(Tt)])
        o = Ts['Hips']; Ts = {n: o + Rf @ (v - o) for n, v in Ts.items()}
    else:
      sc.frame_set(f); Ts = tetes_src()
    # on retire l'orientation globale du bassin vue par la caméra : le cheval reste droit, sur place
    if not POSE:
      Rc = (src.matrix_world @ src.pose.bones['Hips'].matrix).to_3x3().normalized()
      Rr = (src.matrix_world @ src.data.bones['Hips'].matrix_local).to_3x3().normalized()
      C = Rr @ Rc.inverted(); o = Ts['Hips']
      Ts = {n: o + C @ (v - o) for n, v in Ts.items()}
    hz.append(Ts['Hips'].z)
    for p in arm.pose.bones: p.rotation_quaternion = (1, 0, 0, 0); p.location = (0, 0, 0)
    bpy.context.view_layer.update()
    for n in ordre:
        if n not in enf or not enf[n]: continue
        pb = arm.pose.bones[n]
        Tc = {m: arm.matrix_world @ arm.pose.bones[m].head for m in [n] + enf[n]}
        Va = vecs(Tc, n); Vb = vecs(Ts, n)
        if min(v.length for v in Va + Vb) < 1e-9: continue
        Rb = kabsch([v.normalized() for v in Va], [(R @ v).normalized() for v in Vb])
        if any(math.isnan(x) for row in Rb for x in row): continue
        M = pb.matrix.copy(); t = M.to_translation()
        qa = arm.matrix_world.inverted().to_3x3() @ Rb @ arm.matrix_world.to_3x3()
        Mn = Matrix.Translation(t) @ qa.to_4x4() @ Matrix.Translation(-t) @ M; pb.matrix = Matrix.Translation(Mn.to_translation()) @ Mn.to_quaternion().to_matrix().to_4x4(); pb.scale = (1, 1, 1)  # jamais d'échelle
        bpy.context.view_layer.update()
    keys.append({p.name: p.rotation_quaternion.copy() for p in arm.pose.bones})
hz = np.array(hz); bob = (hz - hz.mean()) * hz_t / max(hz_s, 1e-6)
hp = arm.pose.bones['Hips']; Mi = hp.bone.matrix_local.to_3x3().inverted()
# sol : à chaque image, le bassin descend/monte pour que le sabot le plus bas touche le sol (niveau du repos)
PIEDS = ['LeftFrontToeBase', 'RightFrontToeBase', 'LeftHindToeBase', 'RightHindToeBase']
zrep = min((arm.matrix_world @ arm.data.bones[n].tail_local).z for n in PIEDS)
for j, k in enumerate(keys):
    for p in arm.pose.bones:
        p.rotation_quaternion = k[p.name]; p.keyframe_insert('rotation_quaternion', frame=j)
    hp.location = (0, 0, 0); bpy.context.view_layer.update()
    zmin = min((arm.matrix_world @ arm.pose.bones[n].tail).z for n in PIEDS)
    hp.location = Mi @ Vector((0, 0, zrep - zmin)); hp.keyframe_insert('location', frame=j)
bpy.data.objects.remove(src)
arm.animation_data.action = bpy.data.actions.get('Idle')
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok]', NOM, len(keys), 'images, rebond bassin %.1f%% H' % (100 * np.ptp(bob) / hz_t))

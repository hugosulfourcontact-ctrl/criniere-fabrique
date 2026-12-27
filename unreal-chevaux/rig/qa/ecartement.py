# écartement latéral des sabots (x) pendant chaque allure, et position au repos ; un sabot gauche qui passe à droite = jambes croisées
import bpy, sys, numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; pb = arm.pose.bones
S = ['LeftFrontToeBase', 'RightFrontToeBase', 'LeftHindToeBase', 'RightHindToeBase', 'LeftArm', 'RightArm', 'LeftUpLeg', 'RightUpLeg']
arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
print('[repos] x', {n: round((arm.matrix_world @ pb[n].head).x, 3) for n in S})
arm.data.pose_position = 'POSE'
for act in ('Walk', 'Trot', 'Canter', 'Gallop'):
    ac = bpy.data.actions[act]; arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); X = {n: [] for n in S}; Z = {n: [] for n in S}
    for f in range(f0, f1):
        sc.frame_set(f)
        for n in S: p = arm.matrix_world @ pb[n].head; X[n].append(p.x); Z[n].append(p.z)
    out = {}
    for n in S[:4]:
        x = np.array(X[n]); z = np.array(Z[n]); ap = z < z.min() + 0.15 * (z.max() - z.min())
        out[n] = 'x %.3f..%.3f (appui %.3f..%.3f)' % (x.min(), x.max(), x[ap].min(), x[ap].max())
    print('[%s]' % act, out)

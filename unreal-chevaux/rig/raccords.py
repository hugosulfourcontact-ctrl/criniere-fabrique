# Coutures dans les allures : une jambe dont la pose saute d'une image à la suivante (ex. décalage cyclique d'une jambe qui laisse une couture :
# le sabot arrière du pas sautait de 13 cm entre deux images). Pour chaque allure : on repère les sauts (accélération d'une tête d'os de jambe
# > SEUIL m et > 15 x sa médiane), puis on RECOUD : sur une fenêtre de ±W images, le saut est réparti en douceur (fondu en S) sur les clés de
# rotation des os de la jambe concernée, seulement sur les images où le sabot est en l'air (l'appui ne bouge pas : pas de glissement).
# Blender -b --factory-startup -P raccords.py -- <entrée.blend> <sortie.blend>   env : ACTIONS, SEUIL (0.02 m), W (6 images), FACTEUR (15 x la médiane)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; pb = arm.pose.bones
SEUIL = float(os.environ.get('SEUIL', 0.02)); W = int(os.environ.get('W', 6))
CH = {'AVG': ['LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightShoulder', 'RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
      'ARG': ['LeftUpLeg', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightUpLeg', 'RightLeg', 'RightHindFoot', 'RightHindToeBase']}
s_ = lambda u: u * u * (3 - 2 * u)
total = 0
for act in os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(','):
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); F = list(range(f0, f1)); n = len(F)
    X = {k: [] for k in CH}
    for f in F:
        sc.frame_set(f)
        for k, ch in CH.items(): X[k].append([(arm.matrix_world @ pb[b].head)[:] for b in ch[1:]])
    for k, ch in CH.items():
        P = np.array(X[k]); acc = np.linalg.norm(np.roll(P, -1, 0) - 2 * P + np.roll(P, 1, 0), axis=2).max(1)
        zs = P[:, -1, 2]; appui = zs < np.percentile(zs, 3) + 0.006     # sabot posé : on n'y touche pas (sinon il glisse)
        md = np.median(acc) + 1e-5; sauts = [i for i in range(n) if acc[i] > SEUIL and acc[i] > float(os.environ.get('FACTEUR', 15)) * md and acc[i] >= acc[(i - 1) % n] and acc[i] >= acc[(i + 1) % n]]
        # un saut entre i-1 et i donne deux pics (i-1 et i) : on garde le premier indice de la couture
        coutures = sorted(set(i if np.linalg.norm(P[i] - P[(i - 1) % n], axis=1).max() > np.linalg.norm(P[(i + 1) % n] - P[i], axis=1).max() else (i + 1) % n for i in sauts))
        if not coutures: continue
        print('[%s %s] coutures aux images %s (saut %s cm)' % (act, k, [F[i] for i in coutures], [round(100 * float(np.linalg.norm(P[i] - P[(i - 1) % n], axis=1).max()), 1) for i in coutures]))
        for fc in ac.fcurves:
            if 'rotation_quaternion' not in fc.data_path or not any('"%s"' % b in fc.data_path for b in ch): continue
            kp = sorted(fc.keyframe_points, key=lambda q: q.co[0]); idx = {int(round(q.co[0])): q for q in kp}
            v = np.array([idx[f].co[1] if f in idx else fc.evaluate(f) for f in F])
            for i in coutures:
                pente = ((v[(i - 1) % n] - v[(i - 2) % n]) + (v[(i + 1) % n] - v[i])) / 2
                d = v[i] - v[(i - 1) % n] - pente          # le saut, sans la pente normale
                # répartition en S sur les images EN VOL autour de la couture (les images d'appui sont sautées, la fenêtre s'allonge d'autant)
                av = [j for j in ((i - r) % n for r in range(1, 3 * W)) if not appui[j]][:W]; ap = [j for j in ((i + r) % n for r in range(0, 3 * W)) if not appui[j]][:W]
                cote = 0.5 if av and ap else 1.0
                for r, j in enumerate(av): v[j] += cote * d * (1 - s_((r + 1) / (W + 1)))
                for r, j in enumerate(ap): v[j] -= cote * d * (1 - s_((r + 1) / (W + 1)))
            for j, f in enumerate(F):
                if f in idx: q = idx[f]; q.co[1] = v[j]; q.handle_left[1] = v[j]; q.handle_right[1] = v[j]
            fc.update()
        total += len(coutures)
# boucle fermée : dernière clé = première
for act in os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(','):
    ac = bpy.data.actions.get(act)
    if not ac: continue
    f0, f1 = map(int, ac.frame_range)
    for fc in ac.fcurves:
        k0 = [q for q in fc.keyframe_points if int(round(q.co[0])) == f0]; k1 = [q for q in fc.keyframe_points if int(round(q.co[0])) == f1]
        if k0 and k1: k1[0].co[1] = k0[0].co[1]; k1[0].handle_left[1] = k1[0].handle_right[1] = k0[0].co[1]
        fc.update()
print('[raccords] %d coutures recousues' % total)
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

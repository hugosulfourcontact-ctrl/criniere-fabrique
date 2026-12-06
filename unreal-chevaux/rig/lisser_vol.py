# À-coups pendant le vol d'une jambe (pas une couture nette : une suite d'images qui accélèrent trop) : lissage temporel des clés de rotation
# des os de la jambe, SEULEMENT pendant le vol (sabot en l'air), gaussienne cyclique de SIGMA images, raccord doux de 3 images avec l'appui.
# L'appui ne bouge pas (pas de glissement ajouté). OS=haut TOUT=1 : haut de jambe lissé partout (coude/grasset qui sautent pendant l'appui à cause de l'IK) ;
# il faut ensuite reposer les sabots (sabots_sol.py), ce que fait la boucle.
# Blender -b --factory-startup -P lisser_vol.py -- <entrée.blend> <sortie.blend>   env : ACTIONS, JAMBES, SIGMA (1.5 image)
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; pb = arm.pose.bones; SIG = float(os.environ.get('SIGMA', 1.5))
CH = {'AVG': ['LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
      'ARG': ['LeftUpLeg', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightUpLeg', 'RightLeg', 'RightHindFoot', 'RightHindToeBase']}
JS = [j for j in os.environ.get('JAMBES', '').split(',') if j] or list(CH)
HAUT = os.environ.get('OS') == 'haut'; TOUT = os.environ.get('TOUT') == '1'   # haut de jambe seulement (épaule/bras, cuisse/jambe), partout (appui compris)
for act in os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(','):
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); F = list(range(f0, f1)); n = len(F)
    Z = {k: [] for k in JS}
    for f in F:
        sc.frame_set(f)
        for k in JS: Z[k].append((arm.matrix_world @ pb[CH[k][-1]].head).z)
    r = int(np.ceil(3 * SIG)); ker = np.exp(-0.5 * (np.arange(-r, r + 1) / SIG) ** 2); ker /= ker.sum()
    for k in JS:
        z = np.array(Z[k]); appui = z < np.percentile(z, 3) + 0.006
        # poids du lissage : 0 en appui et 2 images autour, 1 en plein vol, rampe de 3 images
        d = np.full(n, 99)
        for i in np.where(appui)[0]:
            for s_ in range(-6, 7): d[(i + s_) % n] = min(d[(i + s_) % n], abs(s_))
        w = np.ones(n) if TOUT else np.clip((d - 2) / 3.0, 0, 1)
        if os.environ.get('INSTANTS_MS'):
            # seulement autour des instants signalés par le LiDAR (ms), fenêtre gaussienne de ±4 images
            fps_ = sc.render.fps / sc.render.fps_base; loc = np.zeros(n)
            for ms in [float(x) for x in os.environ['INSTANTS_MS'].split(',') if x]:
                c = int(round(ms / 1000 * fps_)) % n
                for s_ in range(-4, 5): loc[(c + s_) % n] = max(loc[(c + s_) % n], np.exp(-0.5 * (s_ / 2.0) ** 2))
            w = loc if TOUT else w * loc
        for fc in ac.fcurves:
            if 'rotation_quaternion' not in fc.data_path or not any('"%s"' % b in fc.data_path for b in (CH[k][:2] if HAUT else CH[k])): continue
            kp = {int(round(q.co[0])): q for q in fc.keyframe_points}
            v = np.array([kp[f].co[1] if f in kp else fc.evaluate(f) for f in F])
            vl = np.array([sum(ker[t] * v[(i + t - r) % n] for t in range(len(ker))) for i in range(n)])
            v2 = (1 - w) * v + w * vl
            for j, f in enumerate(F):
                if f in kp: q = kp[f]; q.co[1] = v2[j]; q.handle_left[1] = v2[j]; q.handle_right[1] = v2[j]
            fc.update()
        print('[lisser vol] %s %s : %d images de vol lissées (sigma %.1f)' % (act, k, int((w > 0).sum()), SIG))
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

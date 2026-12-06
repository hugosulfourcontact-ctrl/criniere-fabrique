# ESSAI SANS GAIN (02/12) : les à-coups restants sont au poser/lever du sabot (impact réel) ; les lisser fait glisser les sabots (trot max 78 -> 1424 cm/s), les éviter ne retire presque rien. Gardé pour mesurer.
# À-coups des jambes : repère les images où un os de jambe accélère brusquement (accélération > SEUIL x médiane locale,
# même règle que le banc navigateur), et avec CORRIGE=1 les adoucit localement : les clés de rotation des os de la jambe
# de l'image fautive (jambe par jambe, jamais pendant l'appui de son sabot) sont remplacées par la moyenne pondérée de leurs voisines (cycle fermé),
# sur des passes successives, en gardant les images d'appui stables (sabot au sol) sauf si l'à-coup y est.
# Blender -b --factory-startup -P acoups.py -- <entrée.blend> [<sortie.blend>]   env : CORRIGE (0), SEUIL (4), PASSES (6), ACTIONS
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; src = a[0]; dst = a[1] if len(a) > 1 else None
bpy.ops.wm.open_mainfile(filepath=src); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; pb = arm.pose.bones
CORR = os.environ.get('CORRIGE') == '1'; SEUIL = float(os.environ.get('SEUIL', 4)); PASSES = int(os.environ.get('PASSES', 6))
ACTS = os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(',')
JAMBES = {'AVG': ['LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightShoulder', 'RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
          'ARG': ['LeftUpLeg', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightUpLeg', 'RightLeg', 'RightHindFoot', 'RightHindToeBase']}
OSM = [j[k] for j in JAMBES.values() for k in range(1, len(j))]
def positions(ac):
    arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); F = list(range(f0, f1))
    X = np.zeros((len(F), len(OSM), 3))
    for i, f in enumerate(F):
        sc.frame_set(f)
        for j, n in enumerate(OSM): X[i, j] = (arm.matrix_world @ pb[n].head)[:]
    return F, X
def spikes(X):
    A = np.linalg.norm(np.roll(X, -1, 0) - 2 * X + np.roll(X, 1, 0), axis=2)      # (images, os), cycle fermé
    n = len(A); W = 4; S = np.zeros_like(A, bool)
    for i in range(n):
        idx = [(i + d) % n for d in range(-W, W + 1) if d]; md = np.median(A[idx], 0)
        S[i] = (A[i] > SEUIL * np.maximum(md, 1e-6)) & (A[i] > 2e-4)
    return A, S
def adoucir(ac, par_jambe):
    # par_jambe = {jambe: [images]} ; on ne lisse que les rotations des os de CETTE jambe (pas le bassin : il bouge les 4 sabots)
    for fc in ac.fcurves:
        dp = fc.data_path
        if 'rotation' not in dp: continue
        j = next((k for k, l in JAMBES.items() if any('"%s"' % n in dp for n in l)), None)
        if not j or not par_jambe.get(j): continue
        kp = sorted(fc.keyframe_points, key=lambda k: k.co[0]); v = np.array([k.co[1] for k in kp]); n = len(v)
        if n < 5: continue
        v2 = v.copy()
        for i in par_jambe[j]:
            if i < n: v2[i] = (v[(i - 2) % n] + 4 * v[(i - 1) % n] + 6 * v[i] + 4 * v[(i + 1) % n] + v[(i + 2) % n]) / 16
        for k, x in zip(kp, v2): k.co[1] = x; k.handle_left[1] = x; k.handle_right[1] = x
        fc.update()
def appuis(X):
    # sabot (dernier os de chaque jambe) dans les 15 % les plus bas de sa course -> en appui (on n'y touche pas)
    ap = {}
    for j, l in JAMBES.items():
        z = X[:, OSM.index(l[-1]), 2]; lo, hi = z.min(), z.max(); ap[j] = z < lo + 0.15 * (hi - lo)
    return ap
for nm in ACTS:
    ac = bpy.data.actions.get(nm)
    if not ac: continue
    F, X = positions(ac); A, S = spikes(X); dt = 1 / 96.0
    print('[%s] %d images, à-coups %d (images %s), pire %.0f m/s²' % (nm, len(F), S.sum(), sorted(set(np.where(S)[0].tolist()))[:20], A.max() / dt / dt))
    if CORR:
        for p in range(PASSES):
            ap = appuis(X); n = len(F); pj = {}
            for j, l in JAMBES.items():
                cols = [OSM.index(x) for x in l[1:]]
                im = set(i % n for i0 in np.where(S[:, cols].any(1))[0] for i in (i0 - 1, i0, i0 + 1))
                pj[j] = sorted(i for i in im if not ap[j][i] and not ap[j][(i - 1) % n] and not ap[j][(i + 1) % n])
            if not any(pj.values()): break
            adoucir(ac, pj); F, X = positions(ac); A, S = spikes(X)
            print('   passe %d : à-coups %d, pire %.0f m/s²' % (p + 1, S.sum(), A.max() / dt / dt))
if CORR and dst: bpy.ops.wm.save_as_mainfile(filepath=dst); print('[écrit]', dst)

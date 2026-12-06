# Écartement des jambes : les allures transférées (cheval BlendSwap plus fin) posent les sabots presque sous la ligne du milieu
# (x ≈ ±0,02 à ±0,09 m au lieu de ±0,16 devant / ±0,28 derrière au repos) : le cheval marche jambes serrées, comme croisées.
# Pour chaque allure et chaque jambe : rotation CONSTANTE autour de l'axe du corps (y), au départ de la jambe (Arm / UpLeg),
# calculée pour amener le sabot en appui à la largeur cible ; le sabot est contre-tourné pour rester à plat. Angle constant
# sur tout le cycle = pas de glissement latéral ajouté.
# Blender -b --factory-startup -P largeur_jambes.py -- <entrée.blend> <sortie.blend>  env : AV (0.12 m), AR (0.14 m), ACTIONS
import bpy, sys, os, math, numpy as np
from mathutils import Matrix, Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; pb = arm.pose.bones
AV = float(os.environ.get('AV', 0.12)); AR = float(os.environ.get('AR', 0.14))
JAMBES = {'AVG': ('LeftArm', 'LeftFrontToeBase', +AV), 'AVD': ('RightArm', 'RightFrontToeBase', -AV), 'ARG': ('LeftUpLeg', 'LeftHindToeBase', +AR), 'ARD': ('RightUpLeg', 'RightHindToeBase', -AR)}
for p in pb: p.rotation_mode = 'QUATERNION'
for act in os.environ.get('ACTIONS', 'Walk,Trot,Canter,Gallop').split(','):
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); F = list(range(f0, f1 + 1))
    # angle par jambe : sabot en appui (15 % les plus bas) -> écart moyen à la cible
    ang = {}
    for k, (haut, sab, cible) in JAMBES.items():
        X, Z, H = [], [], []
        for f in F:
            sc.frame_set(f); X.append((arm.matrix_world @ pb[sab].head).x); Z.append((arm.matrix_world @ pb[sab].head).z); H.append((arm.matrix_world @ pb[haut].head).z)
        X, Z, H = map(np.array, (X, Z, H)); ap = Z < Z.min() + 0.15 * (Z.max() - Z.min())
        dx = cible - X[ap].mean(); L = (H - Z)[ap].mean(); ang[k] = math.atan2(-dx, L)
    print('[%s] angles (deg) %s' % (act, {k: round(math.degrees(v), 1) for k, v in ang.items()}))
    # application image par image : M' = T(tête) R_y T(-tête) M pour l'os haut, puis sabot contre-tourné
    for f in F:
        sc.frame_set(f)
        for k, (haut, sab, cible) in JAMBES.items():
            R = Matrix.Rotation(ang[k], 4, 'Y'); b = pb[haut]; h = b.head.copy()
            b.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ b.matrix
            bpy.context.view_layer.update()
            s = pb[sab]; hs = s.head.copy(); Ri = Matrix.Rotation(-ang[k], 4, 'Y')
            s.matrix = Matrix.Translation(hs) @ Ri @ Matrix.Translation(-hs) @ s.matrix
            bpy.context.view_layer.update()
            b.keyframe_insert('rotation_quaternion', frame=f, group=haut); s.keyframe_insert('rotation_quaternion', frame=f, group=sab)
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

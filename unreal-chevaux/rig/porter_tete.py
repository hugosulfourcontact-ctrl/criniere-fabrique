# Port de tête d'une allure : relève (ou baisse) l'encolure d'un angle CONSTANT (le hochement d'origine est gardé), réparti
# 60 % sur Neck et 40 % sur Neck1, autour de l'axe latéral ; angle cherché pour que la nuque (tête de l'os Head) atteigne
# une hauteur moyenne cible. Au pas, la tête de Perle pendait (nuque 1,46 m, contre 1,62 au trot) : cible 1,57.
# Blender -b --factory-startup -P porter_tete.py -- <entrée.blend> <sortie.blend>   env : ACTION (Walk), CIBLE (1.57)
import bpy, sys, os, numpy as np
from mathutils import Matrix
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; pb = arm.pose.bones
for p in pb: p.rotation_mode = 'QUATERNION'
ACT = os.environ.get('ACTION', 'Walk'); CIBLE = float(os.environ.get('CIBLE', 1.57))
ac = bpy.data.actions[ACT]; arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); F = list(range(f0, f1 + 1))
base = {}
for f in F: sc.frame_set(f); base[f] = {n: pb[n].matrix.copy() for n in ('Neck', 'Neck1', 'Head')}
def poser(f, th):
    for n, part in (('Neck', 0.6), ('Neck1', 0.4)):
        b = pb[n]; b.matrix = base[f][n] if n == 'Neck' else b.matrix; bpy.context.view_layer.update()
        h = b.head.copy(); b.matrix = Matrix.Translation(h) @ Matrix.Rotation(th * part, 4, 'X') @ Matrix.Translation(-h) @ b.matrix; bpy.context.view_layer.update()
def hauteur(th):
    zs = []
    for f in F[::4]:
        sc.frame_set(f); pb['Neck1'].matrix_basis = pb['Neck1'].matrix_basis; poser(f, th); zs.append((arm.matrix_world @ pb['Head'].head).z)
    # remettre la pose d'origine (clés) pour la mesure suivante
    return float(np.mean(zs))
# recherche de l'angle (sécante) ; le signe de X est trouvé par la mesure
t0, t1 = 0.0, 0.15; z0 = hauteur(t0); z1 = hauteur(t1)
for _ in range(6):
    if abs(z1 - z0) < 1e-6: break
    t2 = t1 + (CIBLE - z1) * (t1 - t0) / (z1 - z0); t0, z0 = t1, z1; t1 = t2; z1 = hauteur(t1)
print('[%s] angle %.1f° -> nuque moyenne %.3f m (cible %.2f)' % (ACT, np.degrees(t1), z1, CIBLE))
for f in F:
    sc.frame_set(f); poser(f, t1)
    for n in ('Neck', 'Neck1'): pb[n].keyframe_insert('rotation_quaternion', frame=f, group=n)
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('[écrit]', a[1])

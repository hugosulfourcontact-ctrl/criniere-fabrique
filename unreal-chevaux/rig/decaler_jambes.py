# Recale le RYTHME d'une allure sur une référence réelle : chaque jambe garde son propre mouvement, mais il est décalé dans le temps
# (décalage cyclique de ses courbes) pour que les sabots se posent dans l'ordre et aux instants mesurés sur une vraie vidéo.
# L'action est aussi rééchantillonnée sur NB images (plus d'images = mouvement plus fin). Aucune rotation n'est inventée ni modifiée à la main.
# Blender -b --factory-startup -P decaler_jambes.py -- <cheval.blend> <ActionSource> <ActionSortie> <NB images> "ARD=-0.21,AVD=-0.10"
#   décalage en fraction de foulée ; négatif = la jambe fait tout plus tôt.
import bpy, sys, math, os
from mathutils import Quaternion
a = sys.argv[sys.argv.index('--') + 1:]; BL, SRC, OUT, NB = a[0], a[1], a[2], int(a[3])
DEC = dict((k, float(v)) for k, v in (x.split('=') for x in a[4].split(','))) if len(a) > 4 and a[4] else {}
bpy.ops.wm.open_mainfile(filepath=BL)
arm = bpy.data.objects['Cheval_Rig']; src = bpy.data.actions[SRC]; f0, f1 = src.frame_range; N = f1 - f0
JAMBES = {'AVG': ['LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftFrontFoot', 'LeftFrontToeBase'], 'AVD': ['RightShoulder', 'RightArm', 'RightForeArm', 'RightFrontFoot', 'RightFrontToeBase'],
          'ARG': ['LeftUpLeg', 'LeftLeg', 'LeftHindFoot', 'LeftHindToeBase'], 'ARD': ['RightUpLeg', 'RightLeg', 'RightHindFoot', 'RightHindToeBase']}
dec_os = {b: DEC.get(k, 0.0) for k, bs in JAMBES.items() for b in bs}
for fc in src.fcurves:                                   # interpolation lisse entre les poses clés de la source
    for kp in fc.keyframe_points: kp.interpolation = 'BEZIER'; kp.handle_left_type = kp.handle_right_type = 'AUTO_CLAMPED'
    fc.update()
old = bpy.data.actions.get(OUT)
if old: bpy.data.actions.remove(old)
out = bpy.data.actions.new(OUT); out.use_fake_user = True
groupes = {}
for fc in src.fcurves: groupes.setdefault(fc.data_path, {})[fc.array_index] = fc
def val(fc, t):                                          # lecture cyclique
    return fc.evaluate(f0 + (t - f0) % N)
for dp, fcs in groupes.items():
    os_ = dp.split('"')[1] if '"' in dp else ''; s = dec_os.get(os_, 0.0)
    idx = sorted(fcs); nouv = [out.fcurves.new(dp, index=i, action_group=os_ or 'objet') for i in idx]
    prec = None
    for j in range(NB + 1):
        t = f0 + (j / NB) * N - s * N                    # s < 0 : on lit plus loin dans la foulée = la jambe est en avance
        v = [val(fcs[i], t) for i in idx]
        if dp.endswith('rotation_quaternion') and len(v) == 4:
            q = Quaternion(v).normalized()
            if prec is not None and q.dot(prec) < 0: q.negate()      # même hémisphère : pas de saut d'interpolation
            prec = q.copy(); v = list(q)
        for c, x in zip(nouv, v): c.keyframe_points.insert(j, x, options={'FAST'})
    for c in nouv: c.update()
if os.environ.get('FPS'): bpy.context.scene.render.fps = int(os.environ['FPS'])     # cadence de la scène = cadence des nouvelles images
bpy.ops.wm.save_mainfile(); print('[rythme recalé]', SRC, '->', OUT, NB, 'images, décalages', DEC)

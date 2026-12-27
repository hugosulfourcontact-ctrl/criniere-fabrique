# Gros plan d'une zone (centre x,y,z ; taille) sous plusieurs angles, au repos et à des images d'une action.
# Blender -b --factory-startup -P qa/rendu_zone.py -- <blend> <dossier> <x,y,z> <taille> <Action> <img,...>
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'
sc.display.shading.single_color = (0.85, 0.8, 0.75); sc.display.shading.show_cavity = True
sc.render.resolution_x = 800; sc.render.resolution_y = 600
c = Vector([float(v) for v in a[2].split(',')]); T = float(a[3])
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = T
vues = {'cote': Vector((3, 0, 0)), 'cote_bas': Vector((2.5, 0, -1.4)), 'arriere34': Vector((2.2, 2.0, -0.6))}
for nm, fs in [('REPOS', [0]), (a[4], [int(x) for x in a[5].split(',')])]:
    for f in fs:
        if nm == 'REPOS': arm.data.pose_position = 'REST'
        else: arm.data.pose_position = 'POSE'; arm.animation_data.action = bpy.data.actions[nm]; sc.frame_set(f)
        for v, d in vues.items():
            cam.location = c + d; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = '%s/%s-%s-%02d.png' % (a[1], v, nm, f); bpy.ops.render.render(write_still=True)

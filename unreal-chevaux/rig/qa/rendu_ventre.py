# Gros plan du ventre (profil gauche + 3/4 dessous), au repos et à quelques images d'une action.
# Blender -b --factory-startup -P qa/rendu_ventre.py -- <cheval.blend> <dossier> <Action> <img1,img2,...>
import bpy, sys, math, bmesh
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'
sc.display.shading.single_color = (0.85, 0.8, 0.75); sc.display.shading.show_cavity = True
sc.render.resolution_x = 900; sc.render.resolution_y = 600
hip = arm.matrix_world @ arm.data.bones['Hips'].head_local; sp = arm.matrix_world @ arm.data.bones['Spine2'].head_local
c = (hip + sp) / 2; c.z *= 0.75
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.6
vues = {'profil': (Vector((4, 0, 0)), (90, 0, 90)), 'dessous34': (Vector((3, -0.8, -1.6)), None)}
def pose(nm, f):
    if nm == 'REPOS': arm.data.pose_position = 'REST'
    else: arm.data.pose_position = 'POSE'; arm.animation_data.action = bpy.data.actions[nm]; sc.frame_set(f)
for nm, fs in [('REPOS', [0]), (a[2], [int(x) for x in a[3].split(',')])]:
    for f in fs:
        pose(nm, f)
        for v, (d, rot) in vues.items():
            cam.location = c + d
            cam.rotation_euler = (math.radians(rot[0]), 0, math.radians(rot[2])) if rot else (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = '%s/%s-%s-%02d.png' % (a[1], v, nm, f); bpy.ops.render.render(write_still=True)

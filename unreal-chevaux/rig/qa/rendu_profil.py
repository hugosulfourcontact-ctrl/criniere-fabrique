# Rendu de profil (Workbench, caméra ortho) d'une action de Perle, image par image.
# Blender -b --factory-startup -P qa/rendu_profil.py -- <cheval.blend> <dossier_sortie> <Action> [pas]
import bpy, sys, math, bmesh
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
act = bpy.data.actions[a[2]]; pas = int(a[3]) if len(a) > 3 else 1
arm = bpy.data.objects['Cheval_Rig']; arm.animation_data.action = act
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.render.resolution_x = 640; sc.render.resolution_y = 420
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 3.4; cam.location = (8, 0, 0.9); cam.rotation_euler = (math.radians(90), 0, math.radians(90))
pl = bpy.data.objects.new('sol', bpy.data.meshes.new('sol')); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=5); bm.to_mesh(pl.data); sc.collection.objects.link(pl)
f0, f1 = map(int, act.frame_range)
for f in range(f0, f1, pas):
    sc.frame_set(f); sc.render.filepath = a[1] + '/p%03d.png' % f; bpy.ops.render.render(write_still=True)

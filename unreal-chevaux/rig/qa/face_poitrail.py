# rendu de face du poitrail (Workbench) : Blender -b -P qa/face_poitrail.py -- <blend> <png>
import bpy, sys
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
bpy.data.objects['Cheval_Rig'].data.pose_position = 'REST'
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.single_color = (0.85, 0.8, 0.72)
sc.render.resolution_x = 800; sc.render.resolution_y = 800
cam = bpy.data.objects.new('camF', bpy.data.cameras.new('camF')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.9
c = Vector((0, -0.6, 1.1)); cam.location = c + Vector((0.25, -3, 0.1)); cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
sc.render.filepath = a[1]; bpy.ops.render.render(write_still=True)

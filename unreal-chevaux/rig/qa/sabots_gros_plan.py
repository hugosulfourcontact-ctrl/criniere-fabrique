# gros plan de profil sur les sabots avant (sol visible), N images d'un cycle : Blender -b -P qa/sabots_gros_plan.py -- <blend> <dossier> <action> [N]
import bpy, sys, os
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene; out = a[1]; act = a[2]; N = int(a[3]) if len(a) > 3 else 12
os.makedirs(out, exist_ok=True); arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
import numpy as np; sol = min(v.co.z for v in ob.data.vertices)
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, sol))
sc.render.engine = 'BLENDER_WORKBENCH'; sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.86, 0.8, 0.72); sh.show_cavity = True
sc.render.resolution_x = 360; sc.render.resolution_y = 260
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.9
ac = bpy.data.actions[act]; arm.animation_data.action = ac; f0, f1 = ac.frame_range
for k in range(N):
    f = f0 + (f1 - f0) * k / N; sc.frame_set(int(f), subframe=f - int(f))
    c = Vector((0, -0.55, sol + 0.2)); cam.location = c + Vector((3, 0, 0.12)); cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(out, '%s_%02d.png' % (act, k)); bpy.ops.render.render(write_still=True)

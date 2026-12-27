# Carte d'étirement de la peau (rouge = allongée, bleu = comprimée) sur une image d'une action, rendue sous 2 angles.
# Blender -b --factory-startup -P qa/carte_etirement.py -- <blend> <sortie_prefixe> <Action> <image> [x,y,z centre] [taille]
import bpy, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; me = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
V = len(me.data.vertices); R = np.array([v.co for v in me.data.vertices]); E = np.array([e.vertices for e in me.data.edges]); L0 = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)
arm.animation_data.action = bpy.data.actions[a[2]]; sc.frame_set(int(a[3]))
ev = me.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P = co.reshape(V, 3)
r = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1) / L0 - 1
mx = np.full(V, -9.); np.maximum.at(mx, E[:, 0], r); np.maximum.at(mx, E[:, 1], r)
mn = np.full(V, 9.); np.minimum.at(mn, E[:, 0], r); np.minimum.at(mn, E[:, 1], r)
s = np.where(mx > -mn, mx, mn)
print('[étirement] allongement p99 %.2f  max %.2f | compression p1 %.2f' % (np.percentile(mx, 99), mx.max(), np.percentile(mn, 1)))
ca = me.data.color_attributes.new('etir', 'FLOAT_COLOR', 'POINT'); c = np.zeros((V, 4)); c[:, 3] = 1
t = np.clip(s / 0.5, -1, 1); c[:, 0] = 0.8 + 0.2 * (t > 0) - 0.8 * np.clip(-t, 0, 1); c[:, 1] = 0.8 - 0.8 * np.abs(t); c[:, 2] = 0.8 + 0.2 * (t < 0) - 0.8 * np.clip(t, 0, 1)
ca.data.foreach_set('color', c.ravel()); me.data.color_attributes.active_color = ca
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'VERTEX'
sc.render.resolution_x = 900; sc.render.resolution_y = 700
cen = Vector([float(x) for x in a[4].split(',')]) if len(a) > 4 else Vector((0, -0.4, 0.8)); T = float(a[5]) if len(a) > 5 else 1.4
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = T
for nom, d in {'gauche': Vector((3, 0, 0)), 'avant34': Vector((2, -2.2, -0.3))}.items():
    cam.location = cen + d; cam.rotation_euler = (cen - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = '%s_%s.png' % (a[1], nom); bpy.ops.render.render(write_still=True)

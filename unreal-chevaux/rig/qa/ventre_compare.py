# compare l'étirement de la peau du tronc (entre coude et grasset) sur les allures + rendu de profil
# Blender -b -P qa/ventre_compare.py -- <blend> <tag> <dossier_rendu>
import bpy, sys, os, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene; tag = a[1]; dr = a[2]; os.makedirs(dr, exist_ok=True)
arm = bpy.data.objects['Cheval_Rig']; me = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
V = len(me.data.vertices); R = np.array([v.co for v in me.data.vertices]); E = np.array([e.vertices for e in me.data.edges]); L0 = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)
zone = (R[:, 1] > -0.3) & (R[:, 1] < 0.5) & (R[:, 2] > 0.6) & (R[:, 2] < 1.3); ez = zone[E[:, 0]] & zone[E[:, 1]]
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.single_color = (0.85, 0.8, 0.72)
sc.render.resolution_x = 900; sc.render.resolution_y = 700
cam = bpy.data.objects.new('camV', bpy.data.cameras.new('camV')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2.4
for act in ('Trot', 'Canter', 'Gallop'):
    ac = bpy.data.actions[act]; arm.animation_data.action = ac; f0, f1 = map(int, ac.frame_range); vals = []
    for f in range(f0, f1 + 1, max(1, (f1 - f0) // 8)):
        sc.frame_set(f); ev = me.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); P = co.reshape(V, 3)
        r = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1) / L0 - 1; vals.append(np.percentile(np.abs(r[ez]), 99))
    print('[%s] %s tronc |étirement| p99 moyen %.3f pire %.3f' % (tag, act, np.mean(vals), np.max(vals)))
    if act in ('Gallop', 'Canter'):
        for k, f in enumerate((f0, (f0 + f1) // 3, 2 * (f0 + f1) // 3)):
            sc.frame_set(f); hp = arm.matrix_world @ arm.pose.bones['Spine1'].head; c = Vector((hp.x, hp.y, hp.z - 0.2))
            cam.location = c + Vector((3, 0, -0.35)); cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = os.path.join(dr, '%s_%s_%d.png' % (tag, act, k)); bpy.ops.render.render(write_still=True)

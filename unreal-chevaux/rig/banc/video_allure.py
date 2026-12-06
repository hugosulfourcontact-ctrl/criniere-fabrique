# Vidéo MP4 texturée (EEVEE) d'une allure en boucle, vue 3/4 avant fixe, sol, lumière studio — pour revue sur téléphone.
# Blender -b --factory-startup -P banc/video_allure.py -- <cheval.blend> <Action> <sortie.mp4> [boucles=3] [vue=34|profil]
import bpy, sys, math, bmesh
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; BL, ACT, OUT = a[0], a[1], a[2]
BOUCLES = int(a[3]) if len(a) > 3 else 0; VUE = a[4] if len(a) > 4 else '34'
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
act = bpy.data.actions[ACT]; ad = arm.animation_data
for tr in list(ad.nla_tracks): ad.nla_tracks.remove(tr)
ad.action = None
f0, f1 = map(int, act.frame_range); N = f1 - f0
import os
FPS0 = sc.render.fps; FPS = int(os.environ.get('FPS', '60')); K = FPS / FPS0          # FPS=60 : images intermédiaires interpolées (courbes de Bézier) -> mouvement fluide
RAL = float(os.environ.get('RALENTI', '1'))                                             # RALENTI=2 : deux fois plus lent
for fc in act.fcurves:
    for kp in fc.keyframe_points: kp.interpolation = 'BEZIER'; kp.handle_left_type = kp.handle_right_type = 'AUTO_CLAMPED'
    fc.update()
BOUCLES = BOUCLES or max(2, math.ceil(4 * FPS0 / (N * RAL)))   # ~4 s par défaut
tr = ad.nla_tracks.new(); st = tr.strips.new(ACT, 1, act); st.scale = K * RAL; st.repeat = BOUCLES
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = int(N * BOUCLES * K * RAL)
sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y = 720, 540
sc.render.image_settings.file_format = 'FFMPEG'; sc.render.ffmpeg.format = 'MPEG4'; sc.render.ffmpeg.codec = 'H264'
sc.render.ffmpeg.constant_rate_factor = 'MEDIUM'; sc.render.filepath = OUT
try: sc.eevee.taa_render_samples = 16
except Exception: pass
# monde + lumières
w = sc.world or bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.32, 0.30, 0.29, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 0.9
def lum(nom, typ, e, rot, col=(1, 1, 1)):
    l = bpy.data.lights.new(nom, typ); l.energy = e; l.color = col; o = bpy.data.objects.new(nom, l); o.rotation_euler = [math.radians(x) for x in rot]; sc.collection.objects.link(o); return o
lum('cle', 'SUN', 3.2, (50, 0, -40), (1, 0.96, 0.9)); lum('contre', 'SUN', 1.6, (60, 0, 150), (0.85, 0.9, 1)); lum('dessous', 'SUN', 0.5, (120, 0, 20))
# sol
P = [ob.matrix_world @ v.co for v in ob.data.vertices]; zmin = min(p.z for p in P); ymin = min(p.y for p in P); ymax = max(p.y for p in P); zmax = max(p.z for p in P)
H = zmax - zmin; L = ymax - ymin; cy = (ymin + ymax) / 2
sol = bpy.data.objects.new('sol', bpy.data.meshes.new('sol')); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60); bm.to_mesh(sol.data); bm.free()
sol.location.z = zmin + 0.004; sc.collection.objects.link(sol)
m = bpy.data.materials.new('sol'); m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.42, 0.37, 0.31, 1)
m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9; sol.data.materials.append(m)
# caméra fixe
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 50; c = Vector((0, cy, zmin + 0.5 * H))
d = Vector((5.2, -4.4, 1.0)) if VUE == '34' else Vector((7.0, 0, 0.6))
cam.location = c + d * (max(L, H) / 2.9); cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
bpy.ops.render.render(animation=True)
print('[video]', OUT, sc.frame_end, 'images')

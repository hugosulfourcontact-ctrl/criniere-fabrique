# Robe nette : la texture générée par l'IA contient des ombres grises « cuites » (taches sales).
# On mesure la luminosité de la robe sommet par sommet, on la lisse sur le maillage (basse fréquence = ombres cuites),
# puis on rebake la texture en éclaircissant ces zones. Les détails fins (selle, broderies, poil) sont gardés.
# Blender -b --factory-startup -P robe_nette.py -- <crins.blend> [force 0..1]
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; BL = a[0]; K = float(a[1]) if len(a) > 1 else 0.85
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
body = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]; me = body.data
mat = me.materials[0]; nt = mat.node_tree
tex = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name == 'sRGB'][0]
img = tex.image; W, H_ = img.size
px = np.array(img.pixels[:], np.float32).reshape(H_, W, 4)
li = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', li)
uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
xs = np.clip((uv[:, 0] % 1) * W, 0, W - 1).astype(int); ys = np.clip((uv[:, 1] % 1) * H_, 0, H_ - 1).astype(int)
nv = len(me.vertices); col = np.zeros((nv, 3)); cnt = np.zeros(nv)
np.add.at(col, li, px[ys, xs, :3]); np.add.at(cnt, li, 1); col /= np.maximum(cnt, 1)[:, None]
L = col @ np.array([0.2126, 0.7152, 0.0722])
E = np.array([e.vertices[:] for e in me.edges]); deg = np.bincount(E.ravel(), minlength=nv) + 1e-6
Ls = L.copy()
for _ in range(120):
    S = np.zeros(nv); np.add.at(S, E[:, 0], Ls[E[:, 1]]); np.add.at(S, E[:, 1], Ls[E[:, 0]]); Ls = 0.5 * Ls + 0.5 * S / deg
T = np.percentile(Ls, 88)
f = np.clip((T / np.maximum(Ls, 1e-3)) ** K, 1.0, 1.65)
FM = float(f.max()); g = f / FM
print('[robe] cible %.3f  facteur moyen %.2f max %.2f' % (T, f.mean(), FM))
# couleur de sommet = facteur / FM, puis bake émission (texture × facteur) dans une nouvelle image
ca = me.color_attributes.new('Nette', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.c_[g, g, g, np.ones(nv)].astype(np.float32).ravel())
new = bpy.data.images.new(img.name + '_nette', W, H_, alpha=True, float_buffer=False); new.colorspace_settings.name = 'sRGB'
bm = nt.nodes.new('ShaderNodeEmission'); va = nt.nodes.new('ShaderNodeVertexColor'); va.layer_name = 'Nette'
mu = nt.nodes.new('ShaderNodeMix'); mu.data_type = 'RGBA'; mu.blend_type = 'MULTIPLY'; mu.inputs[0].default_value = 1.0
nt.links.new(tex.outputs['Color'], mu.inputs[6]); nt.links.new(va.outputs['Color'], mu.inputs[7])
nt.links.new(mu.outputs[2], bm.inputs['Color']); bm.inputs['Strength'].default_value = FM
out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]; old = out.inputs['Surface'].links[0].from_socket
nt.links.new(bm.outputs[0], out.inputs['Surface'])
tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = new; nt.nodes.active = tn
sc.render.engine = 'CYCLES'; sc.cycles.samples = 1; sc.cycles.device = 'CPU'
sc.render.bake.margin = 8; sc.render.bake.use_clear = True
for o in sc.objects: o.select_set(False)
body.select_set(True); bpy.context.view_layer.objects.active = body
arm = bpy.data.objects.get('Cheval_Rig'); pp = arm.data.pose_position; arm.data.pose_position = 'REST'
bpy.ops.object.bake(type='EMIT')
arm.data.pose_position = pp
nt.links.new(old, out.inputs['Surface'])
for n in (bm, va, mu, tn): nt.nodes.remove(n)
me.color_attributes.remove(me.color_attributes['Nette'])
new.pack(); tex.image = new
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] robe nette')

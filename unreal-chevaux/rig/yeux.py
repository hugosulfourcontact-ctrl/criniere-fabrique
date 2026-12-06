# Yeux expressifs : cornée brillante bombée + iris profond + double reflet de lumière, posés sur l'œil peint par TRELLIS.
# Repère l'œil peint dans la texture (zone plus claire/chaude sur le côté de la tête), le symétrise, ajoute des globes attachés à l'os de la tête.
# Blender -b --factory-startup -P yeux.py -- <rig.blend> [r,g,b iris]
import bpy, sys, os, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
BL = a[0]; IRIS = [float(v) for v in a[1].split(',')] if len(a) > 1 else [0.16, 0.08, 0.04]
MAIN = [float(v) for v in a[2].split(',')] if (len(a) > 2 and a[2] != 'auto') else None   # œil repéré à la main : côté,y,z
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; arm.data.pose_position = 'REST'
body = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
for o in [o for o in sc.objects if o.name.startswith('Oeil')]: bpy.data.objects.remove(o)
me = body.data
P = np.array([v.co[:] for v in me.vertices]); H = P[:, 2].max() - P[:, 2].min()
poll = arm.matrix_world @ arm.data.bones['Head'].head_local
# couleur de chaque sommet depuis la texture
img = None
for m in me.materials:
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name == 'sRGB': img = n.image
W_, H_ = img.size; px = np.array(img.pixels[:], np.float32).reshape(H_, W_, 4)
uv = me.uv_layers.active.data
col = np.zeros((len(P), 3)); cnt = np.zeros(len(P))
li = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', li)
uvs = np.zeros(len(me.loops) * 2); uv.foreach_get('uv', uvs); uvs = uvs.reshape(-1, 2)
xs = np.clip((uvs[:, 0] % 1) * W_, 0, W_ - 1).astype(int); ys = np.clip((uvs[:, 1] % 1) * H_, 0, H_ - 1).astype(int)
np.add.at(col, li, px[ys, xs, :3]); np.add.at(cnt, li, 1); col /= np.maximum(cnt, 1)[:, None]
# tête = devant la nuque ; œil = ~30 % du chemin nuque -> bout du nez, sur le côté
head = P[(P[:, 1] < poll.y + 0.02 * H) & (P[:, 2] > poll.z - 0.28 * H)]
muz = head[np.argmin(head[:, 1])]
guess = np.array(poll[:]) + (muz - np.array(poll[:])) * 0.3
res = {}
for s in (1, -1):
    sel = (np.sign(P[:, 0]) == s) & (np.linalg.norm(P[:, 1:] - guess[1:], axis=1) < 0.06 * H) & (np.abs(P[:, 0]) > 0.02 * H)
    if sel.sum() < 5: continue
    c = col[sel]; lum = c.mean(1); warm = c[:, 0] - c[:, 2]
    # l'œil peint : plus lumineux / plus chaud que le pelage autour
    score = (lum - np.median(lum)) + 0.6 * (warm - np.median(warm))
    top = np.argsort(-score)[:max(6, int(sel.sum() * 0.04))]
    res[s] = P[sel][top].mean(0); print('[œil peint]', s, res[s].round(3), 'score', score[top].mean().round(3))
dg = bpy.context.evaluated_depsgraph_get(); bvh = BVHTree.FromObject(body, dg)
# plan médian de la tête (elle est tournée) : milieux entre les surfaces gauche/droite sur des tranches de la tête
mids = []
for yy in np.linspace(poll.y - 0.02 * H, muz[1] + 0.03 * H, 10):
    for zz in np.linspace(muz[2], poll.z, 8):
        a_ = bvh.ray_cast(Vector((0.5 * H, yy, zz)), Vector((-1, 0, 0))); b_ = bvh.ray_cast(Vector((-0.5 * H, yy, zz)), Vector((1, 0, 0)))
        if a_[0] is not None and b_[0] is not None and a_[0].x - b_[0].x < 0.2 * H: mids.append(((a_[0].x + b_[0].x) / 2, yy, zz))
mids = np.array(mids); A_ = np.c_[mids[:, 1], mids[:, 2], np.ones(len(mids))]
coef = np.linalg.lstsq(A_, mids[:, 0], rcond=None)[0]          # x = a*y + b*z + c
nrm_pl = np.array([1, -coef[0], -coef[1]]); nrm_pl /= np.linalg.norm(nrm_pl)
def miroir(p):
    d = (p[0] - (coef[0] * p[1] + coef[1] * p[2] + coef[2])) * nrm_pl[0]
    return p - 2 * d * nrm_pl
best = max(res, key=lambda k: 0) if res else None
sc_ = {k: v for k, v in res.items()}
s0 = 1 if 1 in res else -1
eyeA = res[s0]
if MAIN:
    s0 = int(MAIN[0]); h_ = bvh.ray_cast(Vector((s0 * 0.5 * H, MAIN[1], MAIN[2])), Vector((-s0, 0, 0)))
    eyeA = np.array(h_[0][:]); print('[œil main]', eyeA.round(3))
eyeB = miroir(eyeA)
print('[plan tête]', coef.round(3), '[œil miroir]', eyeB.round(3))
EYES = {s0: eyeA, -s0: eyeB}
R = 0.0115 * H
def mat(nom, base, rough, coat=0.0, emis=None, strength=1.0):
    m = bpy.data.materials.new(nom); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*base, 1); b.inputs['Roughness'].default_value = rough
    if 'Coat Weight' in b.inputs: b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.03
    if emis: b.inputs['Emission Color'].default_value = (*emis, 1); b.inputs['Emission Strength'].default_value = strength
    return m
# œil comme sur l'image de référence : à fleur de tête, iris ambre-miel bien visible, pupille sombre, petit reflet doux, paupières en amande
m_globe = mat('Oeil_globe', (0.035, 0.022, 0.015), 0.12, coat=0.5)
# texture d'œil (UV de la sphère : pôle avant = regard) : iris ambre strié, anneau sombre, pupille ovale horizontale
TW_, TH_ = 1024, 512
uu, vv = np.meshgrid((np.arange(TW_) + 0.5) / TW_, (np.arange(TH_) + 0.5) / TH_)
th = vv * math.pi                                 # angle depuis le pôle avant (v=0 -> avant pour la sphère UV de Blender)
ph_ = uu * 2 * math.pi
x_, y_ = np.sin(th) * np.cos(ph_), np.sin(th) * np.sin(ph_)
r_ = np.sin(th) * (np.cos(th) > 0)               # rayon vu de face (0 au centre)
IR = np.array(IRIS); fonce = IR * 0.35; clair = np.minimum(IR * 1.6, 1)
rn = r_ / 0.62
stries = 0.5 + 0.5 * np.sin(ph_ * 47 + np.sin(ph_ * 13) * 2) * np.sin(rn * 9)
col = clair[None, None] * (1 - rn[..., None]) ** 0.6 * 0.7 + IR[None, None] * 0.6 + (stries[..., None] - 0.5) * IR * 0.5
col = np.clip(col, 0, 1)
col = np.where((rn > 0.85)[..., None], fonce[None, None] * 0.6, col)                         # anneau du limbe
col = np.where((rn > 1.0)[..., None] | (np.cos(th) <= 0)[..., None], np.array((0.03, 0.02, 0.015))[None, None], col)
pup = (x_ / 0.30) ** 2 + (y_ / 0.17) ** 2 < 1
col = np.where((pup & (np.cos(th) > 0))[..., None], np.array((0.006, 0.005, 0.005))[None, None], col)
img_ = bpy.data.images.new('Oeil_tex', TW_, TH_)
img_.pixels.foreach_set(np.concatenate([col, np.ones((TH_, TW_, 1))], 2).astype(np.float32).ravel()); img_.pack()
nt_ = m_globe.node_tree; ti_ = nt_.nodes.new('ShaderNodeTexImage'); ti_.image = img_
nt_.links.new(ti_.outputs['Color'], nt_.nodes['Principled BSDF'].inputs['Base Color'])
m_iris = mat('Oeil_iris', IRIS, 0.25, coat=1.0)
m_anneau = mat('Oeil_anneau', (0.06, 0.03, 0.012), 0.25, coat=1.0)
m_pup = mat('Oeil_pupille', (0.004, 0.003, 0.003), 0.1, coat=1.0)
m_lid = mat('Oeil_paupiere', (0.02, 0.016, 0.014), 0.6)
m_ref = mat('Oeil_reflet', (1, 0.98, 0.95), 0.0, emis=(1, 0.97, 0.92), strength=0.9)
from mathutils import Matrix
import bmesh as _b
made = []
def sphere(nom, rad, loc, m_, scale, rot, seg=40):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=rad, segments=seg, ring_count=seg // 2, location=loc)
    o = bpy.context.object; o.name = nom; o.data.materials.append(m_); bpy.ops.object.shade_smooth()
    o.scale = scale; o.rotation_euler = rot.to_euler(); made.append(o); return o
def calotte(nom, rad, ctr, m_, garder, rot):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=rad, segments=40, ring_count=20, location=ctr)
    o = bpy.context.object; o.name = nom; o.data.materials.append(m_)
    bm_ = _b.new(); bm_.from_mesh(o.data)
    _b.ops.delete(bm_, geom=[v for v in bm_.verts if not garder(v.co)], context='VERTS'); bm_.to_mesh(o.data); bm_.free()
    sol = o.modifiers.new('ep', 'SOLIDIFY'); sol.thickness = rad * 0.1
    bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier='ep'); bpy.ops.object.shade_smooth()
    made.append(o); return o
PEINT = os.environ.get('PEINT')
if PEINT:
    # œil peint posé comme une décalcomanie sur la peau (épouse la tête, suit ses mouvements), miroir de l'autre côté
    A_OEIL = float(os.environ.get('TAILLE_OEIL', '0.017')) * H; EXT = 2.4 * A_OEIL
    im_ = bpy.data.images.load(PEINT); im_.pack()
    m_dec = bpy.data.materials.new('Oeil_decal'); m_dec.use_nodes = True; nt_ = m_dec.node_tree; b_ = nt_.nodes['Principled BSDF']
    ti_ = nt_.nodes.new('ShaderNodeTexImage'); ti_.image = im_
    nt_.links.new(ti_.outputs['Color'], b_.inputs['Base Color']); nt_.links.new(ti_.outputs['Alpha'], b_.inputs['Alpha'])
    b_.inputs['Roughness'].default_value = 0.55
    if 'Specular IOR Level' in b_.inputs: b_.inputs['Specular IOR Level'].default_value = 0.3
    try: m_dec.surface_render_method = 'BLENDED'
    except Exception: pass
    bmesh_ = __import__('bmesh')
    BV = np.array([v.co[:] for v in body.data.vertices]); BVn = np.array([v.normal[:] for v in body.data.vertices])
    gnames = {g.index: g.name for g in body.vertex_groups}
    for s in (1, -1):
        out = Vector((float(nrm_pl[0]) * s, float(nrm_pl[1]) * s, float(nrm_pl[2]) * s))
        e = Vector(EYES[s]); hit = bvh.ray_cast(e + out * 0.1 * H, -out)
        if hit[0] is None: continue
        p = np.array(hit[0][:]); n = np.array(hit[1].normalized()[:])
        up_ = np.array((0, 0, 1.0)); up_ = up_ - n * up_.dot(n); up_ /= np.linalg.norm(up_)
        nez = np.array(muz) - p; nez = nez - n * nez.dot(n) - up_ * nez.dot(up_); nez /= np.linalg.norm(nez)
        d_ = np.linalg.norm(BV - p, axis=1)
        sel = set(np.where((d_ < EXT * 1.2) & (BVn @ np.array(out[:]) > -0.2))[0].tolist())
        faces = [pl for pl in body.data.polygons if all(v in sel for v in pl.vertices)]
        used = sorted({v for pl in faces for v in pl.vertices}); idx = {v: i for i, v in enumerate(used)}
        co = BV[used] + BVn[used] * 0.0007 * H
        me2 = bpy.data.meshes.new('Oeil_decal'); me2.from_pydata([tuple(c) for c in co], [], [tuple(idx[v] for v in pl.vertices) for pl in faces])
        uvl = me2.uv_layers.new(name='UVMap'); li2 = np.zeros(len(me2.loops), int); me2.loops.foreach_get('vertex_index', li2)
        rel = co - p; uv = np.stack([(rel @ nez) / (2 * EXT) + 0.5, (rel @ up_) / (2 * EXT) + 0.5], 1)
        uvl.data.foreach_set('uv', uv[li2].astype(np.float32).ravel())
        for pl in me2.polygons: pl.use_smooth = True
        od = bpy.data.objects.new('Oeil_decal', me2); sc.collection.objects.link(od); od.data.materials.append(m_dec)
        for vi in used:
            for ge in body.data.vertices[vi].groups:
                g_ = od.vertex_groups.get(gnames[ge.group]) or od.vertex_groups.new(name=gnames[ge.group]); g_.add([idx[vi]], ge.weight, 'REPLACE')
        md_ = od.modifiers.new('arm', 'ARMATURE'); md_.object = arm; od.parent = arm
        print('[œil peint posé]', s, len(faces), 'faces')
    arm.data.pose_position = 'POSE'
    bpy.ops.wm.save_as_mainfile(filepath=BL); print('[ok] yeux'); raise SystemExit
for s in (1, -1):
    e = Vector(EYES[s]); out = Vector((float(nrm_pl[0]) * s, float(nrm_pl[1]) * s, float(nrm_pl[2]) * s))
    hit = bvh.ray_cast(e + out * 0.1 * H, -out)
    if hit[0] is None: continue
    p, n = hit[0], hit[1].normalized()
    n = (n + out * 0.6).normalized()                       # regard un peu vers l'avant-côté, pas en biais
    up = Vector((0, 0, 1)); up = (up - n * up.dot(n)).normalized(); fw = n.cross(up).normalized()
    rot = Matrix((fw, up, n)).transposed().to_4x4()
    ctr = p - n * R * 0.78                                 # enfoncé : seule la cornée affleure
    g_ = sphere('Oeil_globe', R, ctr, m_globe, (1.18, 0.95, 1.0), rot, seg=64)
    sphere('Oeil_reflet', R * 0.085, ctr + n * R * 0.99 + up * R * 0.25 - fw * R * 0.22, m_ref, (1.3, 1.0, 0.4), rot, seg=12)
    # paupières en amande : la supérieure couvre le haut (douce), l'inférieure borde le bas
    calotte('Oeil_paupiere', R * 1.06, ctr, m_lid, lambda c: c.dot(up) > R * 0.34 and c.dot(n) > -R * 0.1, rot)
    calotte('Oeil_paupiere', R * 1.05, ctr, m_lid, lambda c: c.dot(up) < -R * 0.5 and c.dot(n) > -R * 0.1, rot)
    # cils fins et longs sur la paupière supérieure, recourbés vers le haut
    for k in range(15):
        t = (k / 14 - 0.5) * 1.7
        base = ctr + n * R * 0.93 * math.cos(t * 0.55) + fw * R * 1.1 * math.sin(t * 0.8) + up * R * 0.38
        mid = base + n * R * 0.35 + up * R * 0.05
        tip = mid + n * R * 0.2 + up * R * 0.22 + fw * R * 0.08 * t
        for a_, b_ in ((base, mid), (mid, tip)):
            bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=R * 0.018, radius2=R * 0.006, depth=(b_ - a_).length, location=(a_ + b_) / 2)
            c_ = bpy.context.object; c_.rotation_euler = (b_ - a_).to_track_quat('Z', 'Y').to_euler(); c_.name = 'Oeil_cil'; c_.data.materials.append(m_lid)
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False); made.append(c_)
    print('[œil posé]', s, tuple(round(v, 3) for v in ctr))
# attacher à l'os de la tête
for o in made:
    vg = o.vertex_groups.new(name='Head'); vg.add(list(range(len(o.data.vertices))), 1.0, 'REPLACE')
    md = o.modifiers.new('arm', 'ARMATURE'); md.object = arm
if made:
    bpy.ops.object.select_all(action='DESELECT')
    for o in made: o.select_set(True)
    bpy.context.view_layer.objects.active = made[0]; bpy.ops.object.join(); made[0].name = 'Oeil_' + body.name
    made[0].parent = arm
arm.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] yeux')

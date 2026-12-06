# Yeux en relief, animables : globe brillant (iris détaillé), paupières en volume qui clignent, cils en vrais poils,
# os dédiés (Oeil.G/D pour le regard, Paup.G/D pour le clignement), peau autour peinte (plis, muscles) avec une ouverture pour l'œil.
# Blender -b --factory-startup -P yeux3d.py -- <rig.blend> <r,g,b iris> <côté,y,z œil> <peau.png>
import bpy, sys, os, math
import numpy as np
from mathutils import Vector, Matrix
# reprend le repérage des yeux et le plan de la tête de yeux.py
src = open(os.path.join(os.path.dirname(__file__), 'yeux.py')).read()
exec(src[:src.index("PEINT = os.environ.get('PEINT')")])
PEAU = sys.argv[sys.argv.index('--') + 1:][3]
for o in [o for o in sc.objects if o.name.startswith('Oeil')]: bpy.data.objects.remove(o)
A = 0.017 * H                      # demi-largeur de l'ouverture de l'œil
RG = 0.95 * A                      # rayon du globe
def mat(nom, base, rough, coat=0.0, emis=None, strength=1.0):
    m = bpy.data.materials.new(nom); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*base, 1); b.inputs['Roughness'].default_value = rough
    if 'Coat Weight' in b.inputs: b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.02
    if emis: b.inputs['Emission Color'].default_value = (*emis, 1); b.inputs['Emission Strength'].default_value = strength
    return m
# ---- texture du globe (UV de sphère : v=0 au pôle avant) : iris brun profond granuleux, limbe, pupille ovale, granules ----
TW_, TH_ = 2048, 1024
uu, vv = np.meshgrid((np.arange(TW_) + 0.5) / TW_, (np.arange(TH_) + 0.5) / TH_)
th = vv * math.pi; ph_ = uu * 2 * math.pi
x_, y_ = np.sin(th) * np.cos(ph_), np.sin(th) * np.sin(ph_); devant = np.cos(th) > 0
r_ = np.where(devant, np.sin(th), 2.0); rn = r_ / 0.78
rng = np.random.default_rng(2)
IR = np.array(IRIS)
gr = np.kron(rng.normal(0, 1, (TH_ // 16, TW_ // 16)), np.ones((16, 16)))[:TH_, :TW_]
fib = 0.88 + 0.08 * np.sin(np.arctan2(y_, x_) * 90 + np.sin(np.arctan2(y_, x_) * 11) * 4) * np.sin(rn * 16) + 0.05 * gr
col = IR[None, None] * fib[..., None] * (0.7 + 0.5 * np.clip(-y_ / 0.7, 0, 1))[..., None]          # plus clair en bas (lumière traversante)
col = np.where((rn > 0.82)[..., None], IR[None, None] * 0.3, col)                                     # limbe sombre
col = np.where((rn > 1.0)[..., None], np.array((0.06, 0.04, 0.03))[None, None], col)                   # coin de l'œil (peu de blanc)
pup = (x_ / 0.34) ** 2 + (y_ / 0.17) ** 2 < 1
col = np.where((pup & devant)[..., None], np.array((0.004, 0.003, 0.003))[None, None], col)
for gx in (-0.14, 0.0, 0.13):                                                                          # granules (corpora nigra)
    g = ((x_ - gx) / 0.075) ** 2 + ((y_ - 0.17) / 0.05) ** 2 < 1
    col = np.where((g & devant)[..., None], np.array((0.02, 0.012, 0.01))[None, None], col)
img_ = bpy.data.images.new('Oeil_iris_tex', TW_, TH_)
img_.pixels.foreach_set(np.concatenate([np.clip(col, 0, 1), np.ones((TH_, TW_, 1))], 2).astype(np.float32).ravel()); img_.pack()
m_globe = mat('Oeil_globe', (0.05, 0.03, 0.02), 0.03, coat=1.0)
nt_ = m_globe.node_tree; ti_ = nt_.nodes.new('ShaderNodeTexImage'); ti_.image = img_
nt_.links.new(ti_.outputs['Color'], nt_.nodes['Principled BSDF'].inputs['Base Color'])
m_lid = mat('Oeil_paupiere', (0.02, 0.016, 0.014), 0.5)
m_bord = mat('Oeil_bord', (0.008, 0.006, 0.006), 0.25)
m_cil = mat('Oeil_cil', (0.01, 0.008, 0.007), 0.4)
import bmesh
pieces = {}   # nom d'os -> liste d'objets
def sphere(nom, rad, loc, m_, scale, rot, seg=48):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=rad, segments=seg, ring_count=seg // 2, location=loc)
    o = bpy.context.object; o.name = nom; o.data.materials.append(m_); bpy.ops.object.shade_smooth()
    o.scale = scale; o.rotation_euler = rot.to_euler(); bpy.ops.object.transform_apply(location=False, rotation=True, scale=True); return o
def calotte(nom, rad, ctr, m_, garder, ep):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=rad, segments=64, ring_count=32, location=ctr)
    o = bpy.context.object; o.name = nom; o.data.materials.append(m_)
    bm_ = bmesh.new(); bm_.from_mesh(o.data)
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not garder(v.co)], context='VERTS'); bm_.to_mesh(o.data); bm_.free()
    sol = o.modifiers.new('ep', 'SOLIDIFY'); sol.thickness = ep; sol.offset = 0.0; sol.use_rim = True
    bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier='ep')
    sub = o.modifiers.new('sub', 'SUBSURF'); sub.levels = 1; bpy.ops.object.modifier_apply(modifier='sub'); bpy.ops.object.shade_smooth()
    return o
infos = {}
for s in (1, -1):
    tag = 'G' if s > 0 else 'D'
    out = Vector((float(nrm_pl[0]) * s, float(nrm_pl[1]) * s, float(nrm_pl[2]) * s))
    e = Vector(EYES[s]); hit = bvh.ray_cast(e + out * 0.1 * H, -out)
    if hit[0] is None: continue
    p, n = hit[0], hit[1].normalized(); n = (n + out * 0.5).normalized()
    up = Vector((0, 0, 1)); up = (up - n * up.dot(n)).normalized()
    nez = Vector(muz) - p; nez = (nez - n * nez.dot(n) - up * nez.dot(up)).normalized()
    fw = n.cross(up).normalized()
    rot = Matrix((fw, up, n)).transposed().to_4x4()
    ctr = p - n * RG * 0.55                                   # globe en relief : la cornée ressort un peu
    infos[tag] = (ctr, n, up, fw, nez)
    g = sphere('Oeil_globe_' + tag, RG, ctr, m_globe, (1.15, 0.95, 1.0), rot, seg=64)
    pieces.setdefault('Oeil.' + tag, []).append(g)
    # paupière supérieure (en volume, bord épais sombre) et inférieure ; amande : plus large que haute
    def loc(c): return Vector(c) - ctr
    up_lid = calotte('Oeil_paup_haut_' + tag, RG * 1.05, ctr, m_lid, lambda c: (Vector(c)).dot(up) > RG * (0.42 - 0.18 * ((Vector(c).dot(fw)) / RG) ** 2) and Vector(c).dot(n) > -RG * 0.25, RG * 0.09)
    up_lid.scale = (1, 1, 1)
    pieces.setdefault('Paup.' + tag, []).append(up_lid)
    lo_lid = calotte('Oeil_paup_bas_' + tag, RG * 1.03, ctr, m_lid, lambda c: (Vector(c)).dot(up) < -RG * (0.6 - 0.12 * ((Vector(c).dot(fw)) / RG) ** 2) and Vector(c).dot(n) > RG * 0.15, RG * 0.05)
    pieces.setdefault('Head', []).append(lo_lid)
    # cils : vrais poils (rubans fins), plus longs vers l'extérieur, recourbés vers le haut
    verts, faces = [], []
    rs = np.random.default_rng(7 + s)
    for k in range(70):
        t = rs.uniform(-0.95, 0.95)
        ang = t * 1.15
        base = ctr + n * RG * 1.08 * math.cos(ang) * 0.92 + fw * RG * 1.12 * math.sin(ang) + up * RG * (0.42 - 0.18 * math.sin(ang) ** 2) * 1.12
        cote_ext = max(0.0, -(fw * math.sin(ang)).dot(nez) / max(1e-6, abs(math.sin(ang))) if abs(math.sin(ang)) > 1e-3 else 0)
        L = RG * (0.55 + 0.45 * rs.random()) * (0.8 + 0.6 * ((1 - (fw * math.sin(ang)).dot(nez)) / 2))
        pts = []
        for j in range(8):
            f = j / 7
            d = (n * (1 - f) * 0.9 + up * (0.35 + 1.2 * f) + fw * math.sin(ang) * 0.35).normalized()
            pts.append(base + d * L * f)
        b0 = len(verts)
        for j, q in enumerate(pts):
            w = RG * 0.018 * (1 - 0.8 * j / 7)
            verts += [q - fw * w, q + fw * w]
            if j: faces.append((b0 + 2 * j - 2, b0 + 2 * j - 1, b0 + 2 * j + 1, b0 + 2 * j))
    mc = bpy.data.meshes.new('Oeil_cils_' + tag); mc.from_pydata([tuple(v) for v in verts], [], faces)
    oc = bpy.data.objects.new('Oeil_cils_' + tag, mc); sc.collection.objects.link(oc); oc.data.materials.append(m_cil)
    pieces['Paup.' + tag].append(oc)
# ---- os : Oeil.G/D (regard) et Paup.G/D (clignement), enfants de la tête ----
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones
for tag, (ctr, n, up, fw, nez) in infos.items():
    for nom in ('Oeil.' + tag, 'Paup.' + tag):
        if nom in eb: eb.remove(eb[nom])
        b = eb.new(nom); b.head = ctr; b.tail = ctr + fw * RG * 1.5; b.parent = eb['Head']; b.use_deform = True
bpy.ops.object.mode_set(mode='OBJECT')
# ---- tout attacher ----
allp = []
for bone, objs in pieces.items():
    for o in objs:
        o.vertex_groups.clear(); vg = o.vertex_groups.new(name=bone); vg.add(list(range(len(o.data.vertices))), 1.0, 'REPLACE')
        md = o.modifiers.new('arm', 'ARMATURE'); md.object = arm; allp.append(o)
bpy.ops.object.select_all(action='DESELECT')
for o in allp: o.select_set(True)
bpy.context.view_layer.objects.active = allp[0]; bpy.ops.object.join(); allp[0].name = 'Oeil_relief'; allp[0].parent = arm
# ---- peau autour : plis et muscles peints, ouverture transparente pour l'œil ----
im_ = bpy.data.images.load(PEAU); im_.pack()
m_dec = bpy.data.materials.new('Oeil_decal'); m_dec.use_nodes = True; ntd = m_dec.node_tree; bd = ntd.nodes['Principled BSDF']
tid = ntd.nodes.new('ShaderNodeTexImage'); tid.image = im_
ntd.links.new(tid.outputs['Color'], bd.inputs['Base Color']); ntd.links.new(tid.outputs['Alpha'], bd.inputs['Alpha'])
bd.inputs['Roughness'].default_value = 0.55
try: m_dec.surface_render_method = 'BLENDED'
except Exception: pass
EXT = 2.4 * A
BV = np.array([v.co[:] for v in body.data.vertices]); BVn = np.array([v.normal[:] for v in body.data.vertices])
gnames = {g.index: g.name for g in body.vertex_groups}
for tag, (ctr, n, up, fw, nez) in infos.items():
    p = np.array((ctr + n * RG * 0.55)[:]); nn = np.array(n[:]); upn = np.array(up[:]); nz = np.array(nez[:])
    d_ = np.linalg.norm(BV - p, axis=1)
    sel = set(np.where((d_ < EXT * 1.2) & (BVn @ nn > -0.2))[0].tolist())
    faces = [pl for pl in body.data.polygons if all(v in sel for v in pl.vertices)]
    used = sorted({v for pl in faces for v in pl.vertices}); idx = {v: i for i, v in enumerate(used)}
    co = BV[used] + BVn[used] * 0.0007 * H
    me2 = bpy.data.meshes.new('Oeil_decal'); me2.from_pydata([tuple(c) for c in co], [], [tuple(idx[v] for v in pl.vertices) for pl in faces])
    uvl = me2.uv_layers.new(name='UVMap'); li2 = np.zeros(len(me2.loops), int); me2.loops.foreach_get('vertex_index', li2)
    rel = co - p; uv = np.stack([(rel @ nz) / (2 * EXT) + 0.5, (rel @ upn) / (2 * EXT) + 0.5], 1)
    uvl.data.foreach_set('uv', uv[li2].astype(np.float32).ravel())
    for pl in me2.polygons: pl.use_smooth = True
    od = bpy.data.objects.new('Oeil_decal_' + tag, me2); sc.collection.objects.link(od); od.data.materials.append(m_dec)
    for vi in used:
        for ge in body.data.vertices[vi].groups:
            g_ = od.vertex_groups.get(gnames[ge.group]) or od.vertex_groups.new(name=gnames[ge.group]); g_.add([idx[vi]], ge.weight, 'REPLACE')
    md_ = od.modifiers.new('arm', 'ARMATURE'); md_.object = arm; od.parent = arm
arm.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] yeux en relief', list(infos))

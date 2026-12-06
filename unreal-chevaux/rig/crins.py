# Vrais crins en mèches (cartes de poils à transparence) : crinière, toupet, queue, fanons.
# Les mèches suivent les volumes de la crinière sculptée par TRELLIS puis pendent librement, ondulent en S, s'affinent.
# Couleur sommet COLOR_0 : R = position le long de la mèche (0 racine -> 1 pointe), G = zone (0 crinière, 0.33 toupet, 0.66 queue, 1 fanons)
# -> sert au vent et au balancement dans le jeu.
# Blender -b --factory-startup -P crins.py -- <rig.blend> <nom> <r,g,b crins> [r,g,b fanons]
import bpy, sys, os, math, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
a = sys.argv[sys.argv.index('--') + 1:]
BL, NOM = a[0], a[1]
AUTO = a[2] == 'auto'
TINT = [0.05, 0.04, 0.035] if AUTO else [float(v) for v in a[2].split(',')]
TINT_F = [float(v) for v in a[3].split(',')] if (len(a) > 3 and a[3] != 'auto') else TINT
OUTD = os.path.dirname(BL)
random.seed(7); np.random.seed(7)
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; arm.data.pose_position = 'REST'
body = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
dg = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(body, dg)
BV = np.array([v.co[:] for v in body.data.vertices])
kd = KDTree(len(BV))
for i, c in enumerate(BV): kd.insert(c, i)
kd.balance()
mn, mx = BV.min(0), BV.max(0); H = float(mx[2] - mn[2]); G = float(mn[2])
B = {b.name: (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local) for b in arm.data.bones}

strands = []   # (points Nx3, width0, zone, rootpos)
def ground_clip(p): return max(p, G + 0.004 * H)

# ---------- mèches guidées par la surface ----------
def trace(root, length, side, step, wave_amp, wave_n, phase, hug=0.035, off=0.004, push=None):
    pts = [Vector(root)]; p = Vector(root); d = Vector((0, 0, -1)); n_steps = max(4, int(length / step))
    for k in range(n_steps):
        u = (k + 1) / n_steps
        g = Vector((0, 0, -1))
        if push is not None: g = (g + push * (1 - u) ).normalized()
        q, nrm, _, dist = bvh.find_nearest(p + g * step)
        p = p + g * step
        if q is not None and dist < hug:
            out = (p - q)
            if out.length < 1e-6 or out.dot(nrm) < 0: out = nrm
            p = q + out.normalized() * (off + 0.002 * H * u)
        # ondulation en S, de plus en plus ample vers la pointe
        lat = Vector((0, 1, 0)) * math.sin(phase + u * wave_n * 2 * math.pi) * wave_amp * (0.3 + u)
        lat2 = Vector((side, 0, 0)) * math.cos(phase * 1.3 + u * wave_n * 2 * math.pi) * wave_amp * 0.5 * u
        pp = p + lat + lat2
        pp.z = ground_clip(pp.z)
        pts.append(pp)
    return pts

POILS_BLENDER = bool(os.environ.get('POILS_BLENDER'))
GUIDES = {}
def clump(guide, n, spread, w0, zone, tight=0.65, evase=False):
    if POILS_BLENDER:                       # on garde la mèche comme guide ; les poils viennent du système de poils de Blender
        GUIDES.setdefault(zone, []).append(np.array([v[:] for v in guide])); return
    _clump(guide, n, spread, w0, zone, tight, evase)
def _clump(guide, n, spread, w0, zone, tight=0.65, evase=False):
    g = np.array([v[:] for v in guide])
    m = len(g)
    t = np.gradient(g, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    for _ in range(n):
        o = np.random.normal(0, spread, 3)
        jitter = np.random.normal(0, spread * 0.15, (m, 3)).cumsum(0) / math.sqrt(m)
        u = np.linspace(0, 1, m)[:, None]
        pts = g + (o * (0.2 + 0.8 * u) if evase else o * (1 - tight * u)) + jitter * u
        cut = random.randint(int(m * 0.75), m)      # longueurs inégales : pointes effilées
        pts = pts[:cut]
        if len(pts) >= 3: strands.append((pts, w0 * random.uniform(0.7, 1.3), zone, g[0]))

# ---------- crinière ----------
poll = B['Head'][0]; wh = B['Neck1'][0]
def crest(t):
    y = poll.y + (wh.y - poll.y) * t; z0 = poll.z + (wh.z - poll.z) * t + 0.25 * H
    hit = bvh.ray_cast(Vector((0, y, z0)), Vector((0, 0, -1)))
    return hit[0] if hit[0] is not None else Vector((0, y, poll.z + (wh.z - poll.z) * t))
# côté où retombe la crinière sculptée
neck = BV[(BV[:, 1] > poll.y) & (BV[:, 1] < wh.y) & (BV[:, 2] > wh.z - 0.05 * H)]
SIDE = 1.0 if (neck[:, 0] > 0.03 * H).sum() >= (neck[:, 0] < -0.03 * H).sum() else -1.0
print('[crinière] côté', SIDE)
NL = 170
for i in range(NL):
    t = (i + random.random()) / NL
    side = SIDE if (random.random() < 0.78 or t < 0.22) else -SIDE
    r = crest(t) + Vector((side * random.uniform(0.0, 0.012) * H, 0, -0.004 * H))
    L = (0.20 + 0.30 * t) * H * random.uniform(0.85, 1.15)
    gd = trace(r, L, side, 0.012 * H, 0.022 * H, random.uniform(1.6, 2.6), random.uniform(0, 6.28),
               push=Vector((side * 0.9, 0, 0)))
    clump(gd, 26, 0.007 * H, 0.0045 * H, 0.0)
# ---------- toupet ----------
fore = poll + Vector((0, -0.03 * H, -0.01 * H))
for i in range(0 if os.environ.get('SANS_TOUPET') else 26):
    side = random.uniform(-1, 1)
    r = fore + Vector((side * 0.02 * H, random.uniform(-0.01, 0.01) * H, 0))
    gd = trace(r, random.uniform(0.12, 0.2) * H, 1 if side > 0 else -1, 0.01 * H, 0.012 * H, 1.5, random.uniform(0, 6.28),
               push=Vector((side * 0.06, -0.3, -1.0)))
    clump(gd, 14, 0.004 * H, 0.004 * H, 0.33)
# ---------- queue ----------
troot = B['Tail1'][0] + Vector((0, -0.04 * H, -0.04 * H))
tail_len = (troot.z - G) * 0.97
for i in range(0 if os.environ.get('SANS_QUEUE') else 190):
    # racines réparties le long du tronçon de queue (sort de la croupe, pas d'un seul point)
    td = random.random() ** 0.7
    ang = random.uniform(0, 2 * math.pi); rad = random.uniform(0.5, 1.0) * 0.03 * H * (1 - 0.4 * td)
    base = troot + Vector((0, 0.05 * H * td, -0.16 * H * td))
    r = base + Vector((math.cos(ang) * rad, math.sin(ang) * rad * 0.7, 0))
    side = 1 if math.cos(ang) > 0 else -1
    pts = []; p = Vector(r); d = Vector((0, 0.7, 0.1 * (1 - td))).normalized(); n = 34
    flare = random.uniform(0.05, 0.12) * H; ph = random.uniform(0, 6.28); wn = random.uniform(1.8, 2.8)
    L = (r.z - G) * random.uniform(0.92, 1.1)
    for k in range(n + 1):
        u = k / n
        dd = (d * (1 - u) ** 7 + Vector((0, 0.06, -1)) * (1 - (1 - u) ** 7)).normalized()
        p = p + dd * (L / n)
        q = p + Vector((math.cos(ang) * flare * u, math.sin(ang) * flare * 0.5 * u, 0)) \
              + Vector((math.sin(ph + u * wn * 6.28) * 0.035 * H * (0.2 + u), math.cos(ph + u * wn * 6.28) * 0.03 * H * u, 0))
        q.z = ground_clip(q.z); pts.append(q)
    clump(pts, 18, 0.009 * H, 0.005 * H, 0.66, evase=True)
# ---------- fanons ----------
for leg, pb in (('L', 'Pastern'), ('R', 'Pastern'), ('L', 'PasternB'), ('R', 'PasternB')):
    hd = B[pb + '.' + leg][0]; cn = B[('Cannon' if pb == 'Pastern' else 'MetaT') + '.' + leg][0]
    cx, cy = hd.x, hd.y
    for i in range(260 if POILS_BLENDER else 620):
        ang = random.uniform(0, 2 * math.pi)
        arr = max(0.0, math.sin(ang))            # côté arrière (+y) : plus fourni et plus long
        if math.sin(ang) < -0.5 and random.random() < 0.6: continue
        zr = hd.z + random.uniform(0.0, 0.15) * H
        dirv = Vector((math.cos(ang), math.sin(ang), 0))
        hit = bvh.ray_cast(Vector((cx, cy, zr)) + dirv * 0.2 * H, -dirv)
        r = hit[0] - dirv * 0.004 * H if hit[0] is not None else Vector((cx, cy, zr)) + dirv * 0.03 * H
        n = 16; pts = []; p = Vector(r)
        flare = random.uniform(0.02, 0.05) * H * (1 + 0.7 * arr)
        L = (r.z - G) * random.uniform(1.0, 1.2) + arr * 0.03 * H
        ph = random.uniform(0, 6.28)
        for k in range(n + 1):
            u = k / n
            bell = math.sin(min(1.0, u * 1.25) * math.pi / 2) ** 1.3       # cloche : s'écarte tôt puis tombe
            q = p + Vector((0, 0, -L * u)) + dirv * flare * bell \
                  + Vector((math.sin(ph + u * 6) * 0.01 * H * u, math.cos(ph + u * 5) * 0.008 * H * u, 0))
            if q.z < G + 0.004 * H:                                         # la pointe se couche sur le sol
                q = q + dirv * (G + 0.004 * H - q.z) * 0.8; q.z = G + 0.004 * H
            pts.append(q)
        clump(pts, 3, 0.004 * H, 0.0035 * H, 1.0, tight=0.25)
# ---------- système de poils de Blender : des milliers de poils autour des guides ----------
if POILS_BLENDER:
    HA = os.path.join(bpy.utils.resource_path('LOCAL'), 'datafiles', 'assets', 'geometry_nodes', 'procedural_hair_node_assets.blend')
    with bpy.data.libraries.load(HA) as (src, dst): dst.node_groups = [n for n in src.node_groups if n in ('Duplicate Hair Curves', 'Curl Hair Curves', 'Frizz Hair Curves', 'Hair Curves Noise', 'Trim Hair Curves', 'Smooth Hair Curves')]
    REG = {0.0: dict(n=34, r=0.0075, curl=0.0035, fr=5.0, w=0.0030),     # crinière
           0.33: dict(n=24, r=0.005, curl=0.003, fr=4.0, w=0.0026),     # toupet
           1.0: dict(n=11, r=0.0045, curl=0.0025, fr=3.0, w=0.0017)}       # fanons
    def densifier(zone, guides):
        cfg = REG[zone]; NP = 24
        rs = []
        for g in guides:
            d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(g, axis=0), axis=1))]
            if d[-1] < 1e-6: continue
            tt = np.linspace(0, d[-1], NP); rs.append(np.stack([np.interp(tt, d, g[:, k]) for k in range(3)], 1))
        hc = bpy.data.hair_curves.new('Guides'); hc.add_curves([NP] * len(rs))
        hc.position_data.foreach_set('vector', np.concatenate(rs).astype(np.float32).ravel())
        go = bpy.data.objects.new('Guides', hc); sc.collection.objects.link(go)
        def gn(nom, reg):
            m = go.modifiers.new(nom, 'NODES'); ng = bpy.data.node_groups[nom]; m.node_group = ng
            ids = {i.name: i.identifier for i in ng.interface.items_tree if getattr(i, 'in_out', '') == 'INPUT'}
            for k, v in reg.items(): m[ids[k]] = v
        gn('Duplicate Hair Curves', {'Amount': cfg['n'], 'Viewport Amount': 1.0, 'Radius': cfg['r'] * H, 'Distribution Shape': 0.3, 'Tip Roundness': 0.4, 'Seed': 3})
        gn('Hair Curves Noise', {'Factor': 1.0, 'Distance': 0.0035 * H, 'Shape': 0.6, 'Scale': 14.0, 'Scale along Curve': 2.0, 'Offset per Curve': 0.6, 'Seed': 5})
        gn('Curl Hair Curves', {'Factor': 0.6, 'Subdivision': 0, 'Curl Start': 0.2, 'Radius': cfg['curl'] * H, 'Factor Start': 0.0, 'Factor End': 0.7, 'Frequency': cfg['fr'], 'Random Offset': 1.0, 'Seed': 7})
        gn('Frizz Hair Curves', {'Factor': 0.25, 'Distance': 0.0025 * H, 'Shape': 0.7, 'Seed': 9})
        gn('Smooth Hair Curves', {'Amount': 0.2, 'Iterations': 2, 'Lock Tips': False, 'Preserve Length': True})
        ev = go.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        pos = np.zeros(len(ev.points) * 3, np.float32); ev.position_data.foreach_get('vector', pos); pos = pos.reshape(-1, 3)
        offs = np.zeros(len(ev.curves) + 1, np.int32); ev.curve_offset_data.foreach_get('value', offs)
        for c in range(len(ev.curves)):
            pts = pos[offs[c]:offs[c + 1]]
            pts = pts[:max(3, int(len(pts) * random.uniform(0.8, 1.0)))]      # pointes effilées, longueurs inégales
            if len(pts) >= 3: strands.append((pts, cfg['w'] * H * random.uniform(0.7, 1.3), zone, pts[0].copy()))
        L_ = [np.linalg.norm(np.diff(pos[offs[c]:offs[c+1]],axis=0),axis=1).sum() for c in range(len(ev.curves))]
        Lg = [np.linalg.norm(np.diff(g,axis=0),axis=1).sum() for g in rs]
        print('[poils Blender] zone', zone, 'guides', len(rs), '-> poils', len(ev.curves), 'long guides max %.3f poils max %.3f p99 %.3f' % (max(Lg), max(L_), np.percentile(L_,99)), 'pts', len(pos), 'zéro', int((np.abs(pos).sum(1)<1e-6).sum()))
        bpy.data.objects.remove(go)
    for z, gl in GUIDES.items():
        if z in REG: densifier(z, gl)
print('[mèches]', len(strands))

# ---------- couleurs automatiques : on lit la couleur de la crinière et des fanons sculptés dans la texture du cheval ----------
if AUTO:
    import json
    me_ = body.data; img_ = None
    for m_ in me_.materials:
        for n_ in m_.node_tree.nodes:
            if n_.type == 'TEX_IMAGE' and n_.image and n_.image.colorspace_settings.name == 'sRGB': img_ = n_.image
    W_, H_ = img_.size; px_ = np.array(img_.pixels[:], np.float32).reshape(H_, W_, 4)
    li_ = np.zeros(len(me_.loops), int); me_.loops.foreach_get('vertex_index', li_)
    uv_ = np.zeros(len(me_.loops) * 2); me_.uv_layers.active.data.foreach_get('uv', uv_); uv_ = uv_.reshape(-1, 2)
    xs_ = np.clip((uv_[:, 0] % 1) * W_, 0, W_ - 1).astype(int); ys_ = np.clip((uv_[:, 1] % 1) * H_, 0, H_ - 1).astype(int)
    col_ = np.zeros((len(BV), 3)); cnt_ = np.zeros(len(BV)); np.add.at(col_, li_, px_[ys_, xs_, :3]); np.add.at(cnt_, li_, 1); col_ /= np.maximum(cnt_, 1)[:, None]
    def couleur(zone):
        rs_ = [st[3] for st in strands if abs(st[2] - zone) < 0.01]
        if not rs_: return None
        ids_ = [kd.find(Vector(r_))[1] for r_ in rs_[::max(1, len(rs_) // 400)]]
        c_ = col_[ids_]; lum_ = c_.mean(1); keep_ = (lum_ > np.percentile(lum_, 15)) & (lum_ < np.percentile(lum_, 85))
        return np.median(c_[keep_], 0)
    c_cr = couleur(0.0); c_fa = couleur(1.0)
    if c_cr is not None: c_cr = np.clip(c_cr * min(1.6, 0.92 / max(1e-3, c_cr.max())), 0, 1)
    if c_fa is not None: c_fa = np.clip(c_fa * min(1.6, 0.92 / max(1e-3, c_fa.max())), 0, 1)
    if c_cr is None: c_cr = couleur(0.66)
    if c_fa is None: c_fa = c_cr
    TINT = [float(v) ** 2.2 for v in c_cr]; TINT_F = [float(v) ** 2.2 for v in c_fa]
    json.dump({'crins_srgb': [round(float(v), 3) for v in c_cr], 'fanons_srgb': [round(float(v), 3) for v in c_fa],
               'crins_lin': [round(v, 4) for v in TINT], 'fanons_lin': [round(v, 4) for v in TINT_F]}, open(os.path.join(OUTD, NOM + '-teintes.json'), 'w'))
    print('[teinte auto] crins', np.round(c_cr, 3), 'fanons', np.round(c_fa, 3))
# ---------- géométrie : rubans ----------
verts, faces, uvs, cols, roots = [], [], [], [], []
for pts, w0, zone, root in strands:
    pts = np.asarray(pts); m = len(pts)
    t = np.gradient(pts, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    base = len(verts)
    for j in range(m):
        u = j / (m - 1)
        q, nrm, _, _ = bvh.find_nearest(Vector(pts[j]))
        out = np.array((Vector(pts[j]) - q)[:]) if q is not None else np.array((1.0, 0, 0))
        if np.linalg.norm(out) < 1e-6: out = np.array(nrm[:]) if nrm is not None else np.array((1.0, 0, 0))
        sv = np.cross(t[j], out); nv = np.linalg.norm(sv)
        sv = sv / nv if nv > 1e-6 else np.array((0, 1.0, 0))
        w = w0 * (1 - 0.75 * u ** 1.5)
        verts += [pts[j] - sv * w, pts[j] + sv * w]
        uvs += [(0.0, u), (1.0, u)]
        cols += [(u, zone, 0, 1)] * 2
        roots += [root, root]
        if j: faces.append((base + 2 * j - 2, base + 2 * j - 1, base + 2 * j + 1, base + 2 * j))
me = bpy.data.meshes.new('Crins_' + NOM); me.from_pydata([tuple(v) for v in verts], [], faces)
uvl = me.uv_layers.new(name='UVMap')
for poly in me.polygons:
    for li in poly.loop_indices:
        uvl.data[li].uv = uvs[me.loops[li].vertex_index]
ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.array(cols, np.float32).ravel())
for poly in me.polygons: poly.use_smooth = True
cr = bpy.data.objects.new('Crins_' + NOM, me); sc.collection.objects.link(cr)
# poids : mèches de crinière/toupet/fanons = poids du point du corps le plus proche de la racine ; queue = os de la queue
tail_bones = [b for b in arm.data.bones if b.name.startswith('Tail')]
groups = {}
def vg(name):
    if name not in groups: groups[name] = cr.vertex_groups.new(name=name)
    return groups[name]
gidx = {g.index: g.name for g in body.vertex_groups}
cache = {}
for i, (c, root) in enumerate(zip(cols, roots)):
    zone = c[1]
    if abs(zone - 0.66) < 0.01:
        p = np.array(verts[i]); ds = []
        for b in tail_bones:
            A_ = np.array((arm.matrix_world @ b.head_local)[:]); Bb = np.array((arm.matrix_world @ b.tail_local)[:])
            ab = Bb - A_; tt = np.clip(np.dot(p - A_, ab) / np.dot(ab, ab), 0, 1); ds.append(np.linalg.norm(p - (A_ + tt * ab)))
        o = np.argsort(ds)[:2]; wv = np.exp(-np.array(ds)[o] / (0.05 * H)); wv /= wv.sum()
        for j, wj in zip(o, wv): vg(tail_bones[j].name).add([i], float(wj), 'REPLACE')
    else:
        key = tuple(np.round(root, 5))
        if key not in cache:
            _, vi, _ = kd.find(Vector(root)); cache[key] = [(gidx[g.group], g.weight) for g in body.data.vertices[vi].groups]
        for gname, wgt in cache[key]: vg(gname).add([i], wgt, 'REPLACE')
mo = cr.modifiers.new('arm', 'ARMATURE'); mo.object = arm; cr.parent = arm

# ---------- texture de poils (alpha) ----------
TW, TH = 256, 1024
rng = np.random.default_rng(3)
alpha = np.zeros((TH, TW), np.float32); shade = np.zeros((TH, TW), np.float32)
xs = np.arange(TW)
for _ in range(70):
    cx = rng.uniform(0, TW); wd = rng.uniform(1.2, 3.2); length = rng.uniform(0.7, 1.0)
    wob = rng.uniform(0, 6.28); br = rng.uniform(0.6, 1.4)
    for yy in range(TH):
        v = yy / TH
        if v > length: break
        c = cx + math.sin(wob + v * 9) * 2.0
        prof = np.clip(1 - np.abs(xs - c) / wd, 0, 1) * (1 - (v / length) ** 6)
        alpha[yy] = np.maximum(alpha[yy], prof)
        shade[yy] = np.where(prof > 0.05, br, shade[yy])
img = bpy.data.images.new('Poils_' + NOM, TW, TH, alpha=True)
px = np.zeros((TH, TW, 4), np.float32)
px[..., 0] = px[..., 1] = px[..., 2] = np.where(alpha > 0.05, np.clip(shade, 0.5, 1.4) / 1.4, 0.82)   # creux entre brins : ton clair (poils opaques)
px[..., 3] = np.clip(alpha * 1.3, 0, 1)
img.pixels.foreach_set(px.ravel()); img.filepath_raw = os.path.join(OUTD, 'poils.png'); img.file_format = 'PNG'; img.save(); img.pack()

mat = bpy.data.materials.new('Crins'); mat.use_nodes = True; nt = mat.node_tree; bs = nt.nodes['Principled BSDF']
ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = img
vc = nt.nodes.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'
sepc = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(vc.outputs['Color'], sepc.inputs['Color'])
# couleur : base -> pointes un peu plus claires ; fanons possibles d'une autre couleur
c1 = nt.nodes.new('ShaderNodeMix'); c1.data_type = 'RGBA'; c1.inputs[6].default_value = (*TINT, 1); c1.inputs[7].default_value = (*TINT_F, 1)
gz = nt.nodes.new('ShaderNodeMath'); gz.operation = 'GREATER_THAN'; gz.inputs[1].default_value = 0.9
nt.links.new(sepc.outputs['Green'], gz.inputs[0]); nt.links.new(gz.outputs[0], c1.inputs[0])
tip = nt.nodes.new('ShaderNodeMix'); tip.data_type = 'RGBA'; tip.blend_type = 'SCREEN'
nt.links.new(sepc.outputs['Red'], tip.inputs[0]); nt.links.new(c1.outputs[2], tip.inputs[6]); tip.inputs[7].default_value = (0.025, 0.018, 0.015, 1)
mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 1
nt.links.new(tip.outputs[2], mul.inputs[6]); nt.links.new(ti.outputs['Color'], mul.inputs[7])
nt.links.new(mul.outputs[2], bs.inputs['Base Color']); nt.links.new(ti.outputs['Alpha'], bs.inputs['Alpha'])
bs.inputs['Roughness'].default_value = 0.38
if 'Sheen Weight' in bs.inputs: bs.inputs['Sheen Weight'].default_value = 0.3
mat.blend_method = 'HASHED' if hasattr(mat, 'blend_method') else None
try: mat.surface_render_method = 'DITHERED'
except Exception: pass
mat.use_backface_culling = False
if POILS_BLENDER:
    mat.name = 'CrinsFin'
    for l in list(bs.inputs['Alpha'].links): nt.links.remove(l)
    bs.inputs['Alpha'].default_value = 1.0
cr.data.materials.append(mat)
arm.data.pose_position = 'POSE'
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUTD, NOM + '-crins.blend'))
print('[ok]', len(verts), 'sommets de crins')

# Banc de comparaison des galops (méthodes A / B / C) — mêmes caméras, mêmes phases, mêmes critères.
# Mesure sur le MAILLAGE ÉVALUÉ et les os de Perle : portes 1 (ordre), 2 (durées), 3 (contact), 4-5 (angles des jambes),
# 7 (peau ventre/jambes), 9 (continuité, longueurs d'os), cadrage. Rend 3 vues fixes x 8 phases (calées sur le 1er appui postérieur).
# Blender -b --factory-startup -P banc/banc_galop.py -- <cheval.blend> <Action> <dossier_sortie> [etiquette]
import bpy, sys, os, json, math, hashlib, bmesh, numpy as np
from mathutils import Vector
VERSION = 'banc_galop v1 (2026-11-30)'
a = sys.argv[sys.argv.index('--') + 1:]; BL, ACT, OUT = a[0], a[1], a[2]; ETQ = a[3] if len(a) > 3 else ACT
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
act = bpy.data.actions[ACT]; arm.animation_data.action = act
f0, f1 = map(int, act.frame_range); N = f1 - f0
FPS = sc.render.fps / sc.render.fps_base
nom = {g.index: g.name for g in ob.vertex_groups}
W = {}  # poids par os
for v in ob.data.vertices:
    for g in v.groups: W.setdefault(nom[g.group], {})[v.index] = g.weight
def grp(prefixes, seuil=0.5):
    s = set()
    for n, d in W.items():
        if any(n.startswith(p) or n == p for p in prefixes): s |= {i for i, w in d.items() if w > seuil}
    return np.array(sorted(s))
def co():
    dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); m = e.to_mesh()
    nv = len(m.vertices); c = np.zeros(nv * 3, np.float32); m.vertices.foreach_get('co', c); e.to_mesh_clear()
    return (np.array(ob.matrix_world) @ np.c_[c.reshape(-1, 3), np.ones(nv)].T).T[:, :3]
E = np.zeros(len(ob.data.edges) * 2, np.int64); ob.data.edges.foreach_get('vertices', E); E = E.reshape(-1, 2)
PIEDS = {'ARG': 'LeftHindToeBase', 'ARD': 'RightHindToeBase', 'AVG': 'LeftFrontToeBase', 'AVD': 'RightFrontToeBase'}
sem = {k: grp([b]) for k, b in PIEDS.items()}
JOINTS = {  # articulation : (os amont, os aval)
    'épaule G': ('LeftShoulder', 'LeftArm'), 'coude G': ('LeftArm', 'LeftForeArm'), 'carpe G': ('LeftForeArm', 'LeftFrontFoot'), 'boulet AV G': ('LeftFrontFoot', 'LeftFrontToeBase'),
    'épaule D': ('RightShoulder', 'RightArm'), 'coude D': ('RightArm', 'RightForeArm'), 'carpe D': ('RightForeArm', 'RightFrontFoot'), 'boulet AV D': ('RightFrontFoot', 'RightFrontToeBase'),
    'grasset G': ('LeftUpLeg', 'LeftLeg'), 'jarret G': ('LeftLeg', 'LeftHindFoot'), 'boulet AR G': ('LeftHindFoot', 'LeftHindToeBase'),
    'grasset D': ('RightUpLeg', 'RightLeg'), 'jarret D': ('RightLeg', 'RightHindFoot'), 'boulet AR D': ('RightHindFoot', 'RightHindToeBase')}
JOINTS = {k: v for k, v in JOINTS.items() if all(b in arm.pose.bones for b in v)}
OS_JAMBES = sorted({b for v in JOINTS.values() for b in v})
def segs():
    M = arm.matrix_world; return {b: (np.array((M @ arm.pose.bones[b].head)[:]), np.array((M @ arm.pose.bones[b].tail)[:])) for b in OS_JAMBES}
def angle(s, j):
    u, d = JOINTS[j]; a_ = s[u][1] - s[u][0]; b_ = s[d][1] - s[d][0]
    return math.degrees(math.acos(np.clip(a_ @ b_ / (np.linalg.norm(a_) * np.linalg.norm(b_)), -1, 1)))
def signe(s, j):  # sens de flexion dans le plan sagittal (x = côté) : signe du produit vectoriel projeté sur l'axe latéral
    u, d = JOINTS[j]; a_ = s[u][1] - s[u][0]; b_ = s[d][1] - s[d][0]; return float(np.sign(np.cross(a_, b_)[0]))
# ---- repos
arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); C0 = co(); S0 = segs()
H = float(np.ptp(C0[:, 2])); L = float(np.ptp(C0[:, 1]))
sol = min(float(np.percentile(C0[sem[k], 2], 10)) for k in PIEDS)
len0 = np.linalg.norm(C0[E[:, 0]] - C0[E[:, 1]], axis=1)
ventre = grp(['Spine', 'Hips'], 0.6); zv = np.zeros(len(C0), bool); zv[ventre] = True
zv &= C0[:, 2] < np.percentile(C0[ventre, 2], 45) if len(ventre) else zv          # moitié basse du tronc
ev = zv[E[:, 0]] & zv[E[:, 1]]
jamb = grp([b for b in OS_JAMBES], 0.6); zj = np.zeros(len(C0), bool); zj[jamb] = True; ej = zj[E[:, 0]] & zj[E[:, 1]]
oslen0 = {b: np.linalg.norm(S0[b][1] - S0[b][0]) for b in OS_JAMBES}
arm.data.pose_position = 'POSE'
# ---- cycle
Z = {k: [] for k in PIEDS}; Y = {k: [] for k in PIEDS}; ANG = {j: [] for j in JOINTS}; SG = {j: [] for j in JOINTS}
dv, dj, oslen_err, OSERR = [], [], 0.0, {}; bbmin = np.full(3, 1e9); bbmax = -bbmin
for f in range(f0, f1):
    sc.frame_set(f); C = co(); s = segs()
    bbmin = np.minimum(bbmin, C.min(0)); bbmax = np.maximum(bbmax, C.max(0))
    for k in PIEDS:
        low = C[sem[k]]; low = low[low[:, 2] <= np.percentile(low[:, 2], 10)]
        Z[k].append(float(low[:, 2].mean())); Y[k].append(float(low[:, 1].mean()))
    for j in JOINTS:
        an = angle(s, j); ANG[j].append(an); SG[j].append(signe(s, j) if an > 8 else 0.0)   # sens ignoré près de l'alignement
    r = np.linalg.norm(C[E[:, 0]] - C[E[:, 1]], axis=1) / np.maximum(len0, 1e-7) - 1
    dv.append(np.abs(r[ev])); dj.append(np.abs(r[ej]))
    for b in OS_JAMBES:
        e_ = abs(np.linalg.norm(s[b][1] - s[b][0]) / oslen0[b] - 1); oslen_err = max(oslen_err, e_); OSERR[b] = max(OSERR.get(b, 0), e_)
eps = 0.012 * H
R = {'version': VERSION, 'etiquette': ETQ, 'action': ACT, 'blend': os.path.basename(BL),
     'blend_sha256_16': hashlib.sha256(open(BL, 'rb').read()).hexdigest()[:16], 'images': N, 'fps': FPS,
     'hauteur_m': round(H, 3), 'longueur_m': round(L, 3), 'pieds': {}, 'articulations': {}, 'portes': {}}
cont = {}
for k in PIEDS:
    z = np.array(Z[k]) - sol; c = z < eps; cont[k] = c; y = np.array(Y[k]); gl = 0.0
    # glissement : écart à un recul rectiligne, mesuré séparément sur chaque appui (suite circulaire d'images, la boucle est dépliée)
    for d0 in [i for i in range(N) if c[i] and not c[i - 1]]:
        ii = []; i = d0
        while c[i % N] and len(ii) < N: ii.append(i); i += 1
        if len(ii) >= 3:
            ii = np.array(ii); p = np.polyfit(ii, y[ii % N], 1); gl = max(gl, float(np.abs(y[ii % N] - np.polyval(p, ii)).max()))
    deb = [int(i) for i in range(N) if c[i] and not c[i - 1]]
    R['pieds'][k] = {'appui_%': round(100 * c.mean(), 1), 'debuts': deb, 'nb_appuis': len(deb),
                     'penetration_%L': round(100 * max(0, -z.min()) / L, 2), 'glissement_%L': round(100 * gl / L, 2)}
nb = sum(cont[k].astype(int) for k in PIEDS); R['suspension_%'] = round(100 * (nb == 0).mean(), 1)
R['appuis_par_image'] = nb.tolist()
ordre = sorted((R['pieds'][k]['debuts'][0] if R['pieds'][k]['debuts'] else 999, k) for k in PIEDS); R['ordre'] = [k for _, k in ordre]
deb = {k: (R['pieds'][k]['debuts'][0] if R['pieds'][k]['debuts'] else None) for k in PIEDS}
for j in JOINTS:
    A = np.array(ANG[j]); d = np.abs(np.diff(np.r_[A, A[0]])) * (FPS / 30.0)
    nz = [x for x in SG[j] if x != 0]; ref = (1.0 if sum(nz) >= 0 else -1.0)
    inv = int(sum(1 for x in nz if x != ref)) if len(nz) >= 3 else 0
    R['articulations'][j] = {'min°': round(float(A.min()), 1), 'max°': round(float(A.max()), 1), 'amplitude°': round(float(np.ptp(A)), 1),
                             'pic_variation_°/img30': round(float(d.max()), 1), 'images_flexion_inversée': inv}
dv = np.concatenate(dv) if dv else np.zeros(1); dj = np.concatenate(dj) if dj else np.zeros(1)
R['peau_ventre'] = {'p95': round(float(np.percentile(dv, 95)), 3), 'p99': round(float(np.percentile(dv, 99)), 3), 'frac>20%': round(float((dv > 0.2).mean()), 4)}
R['peau_jambes'] = {'p95': round(float(np.percentile(dj, 95)), 3), 'p99': round(float(np.percentile(dj, 99)), 3), 'frac>20%': round(float((dj > 0.2).mean()), 4)}
R['longueur_os_erreur_max_%'] = round(100 * oslen_err, 2)
R['longueur_os_par_os_%'] = {b: round(100 * e_, 2) for b, e_ in sorted(OSERR.items(), key=lambda x: -x[1]) if e_ > 0.01}
# ---- portes (PASS / FAIL / NON MESURÉ) — seuils = VALIDATION-ANIMATION.md
P = R['portes']
quatre = all(R['pieds'][k]['nb_appuis'] == 1 for k in PIEDS)
d_ = [deb[k] for k in PIEDS]
if quatre:
    t = sorted(d_); ecarts = [(t[(i + 1) % 4] - t[i]) % N for i in range(4)]
    transverse = R['ordre'][:2] in (['ARG', 'ARD'], ['ARD', 'ARG']) and R['ordre'][2:] in (['AVG', 'AVD'], ['AVD', 'AVG'])
    lat_ok = (R['ordre'][1][2] == R['ordre'][3][2])  # directeur postérieur et antérieur du même côté (transverse)
    P['1_ordre'] = 'PASS' if transverse and lat_ok and min(ecarts[:3]) >= 1 and R['suspension_%'] > 0 else 'FAIL'
    P['1_detail'] = {'ordre': R['ordre'], 'ecarts_images': ecarts}
else:
    P['1_ordre'] = 'FAIL'; P['1_detail'] = 'un sabot a 0 ou plusieurs appuis par foulée'
duty = [R['pieds'][k]['appui_%'] for k in PIEDS]
P['2_durees'] = 'PASS' if all(18 <= x <= 45 for x in duty) and 5 <= R['suspension_%'] <= 35 else 'FAIL'
P['2_detail'] = {'appui_%': duty, 'suspension_%': R['suspension_%'], 'cible': 'appui 18-45 %, suspension 5-35 % (galop de travail à course)'}
P['3_contact'] = 'PASS' if all(R['pieds'][k]['penetration_%L'] <= 1 and R['pieds'][k]['glissement_%L'] <= 2 for k in PIEDS) else 'FAIL'
av = [j for j in JOINTS if 'AV' in j or j.startswith(('épaule', 'coude', 'carpe'))]; ar = [j for j in JOINTS if j not in av]
def jambe_ok(js): return all(R['articulations'][j]['images_flexion_inversée'] == 0 and R['articulations'][j]['pic_variation_°/img30'] <= 20 for j in js)
P['4_anterieurs'] = ('PASS*' if jambe_ok(av) else 'FAIL'); P['5_posterieurs'] = ('PASS*' if jambe_ok(ar) else 'FAIL')
P['4_5_note'] = 'PASS* = aucune flexion inversée ni saut >20°/image ; la comparaison angulaire à une vidéo annotée reste NON MESURÉE'
P['6_dos_encolure'] = 'NON MESURÉ'
P['7_peau'] = 'PASS*' if R['peau_ventre']['p95'] <= 0.10 and R['peau_ventre']['p99'] <= 0.20 and R['peau_ventre']['frac>20%'] <= 0.01 else 'FAIL'
P['8_crins'] = 'NON MESURÉ (visuel)'
P['9_continuite'] = 'PASS' if R['longueur_os_erreur_max_%'] <= 1 and all(R['articulations'][j]['pic_variation_°/img30'] <= 20 for j in JOINTS) else 'FAIL'
P['10_rendu'] = 'NON MESURÉ (revue Hugo)'
# ---- rendus : 3 vues fixes (calées sur le repos, identiques pour tous les candidats), 8 phases depuis le 1er appui postérieur
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.render.resolution_x = 480; sc.render.resolution_y = 340; sc.render.film_transparent = False
cx, cy, cz = 0.0, float((C0[:, 1].min() + C0[:, 1].max()) / 2), float(sol + H * 0.48)
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.45 * max(L, H)
pl = bpy.data.objects.new('sol', bpy.data.meshes.new('sol')); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=10, y_segments=10, size=4); bm.to_mesh(pl.data); bm.free()
pl.location.z = sol; sc.collection.objects.link(pl)
VUES = {'profil': Vector((9, 0, 0)), 'trois_quarts_avant': Vector((6.5, -6.5, 1.8)), 'trois_quarts_arriere': Vector((6.5, 6.5, 1.8))}
c = Vector((cx, cy, cz)); depart = min(x for x in (deb['ARG'], deb['ARD']) if x is not None) if any(deb[k] is not None for k in ('ARG', 'ARD')) else 0
phases = [(depart + round(i * N / 8)) % N for i in range(8)]; R['phases_rendues'] = phases
for v, d in VUES.items():
    cam.location = c + d; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    for i, p in enumerate(phases):
        sc.frame_set(f0 + p); sc.render.filepath = os.path.join(OUT, '%s_%d.png' % (v, i)); bpy.ops.render.render(write_still=True)
json.dump(R, open(os.path.join(OUT, 'banc.json'), 'w'), indent=1, ensure_ascii=False)
print('[banc]', ETQ, json.dumps({k: v for k, v in P.items() if not k.endswith(('detail', 'note'))}, ensure_ascii=False))

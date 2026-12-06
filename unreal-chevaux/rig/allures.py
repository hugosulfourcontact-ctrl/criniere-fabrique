# Allures réalistes recalculées (pas, trot, galop) d'après la locomotion réelle du cheval (Muybridge, biomécanique équine) :
# - chaque sabot reste PLANTÉ au sol pendant l'appui (il recule à la vitesse du sol, sans glisser),
#   puis suit en l'air une vraie trajectoire (genou du frison très relevé, jarret qui fléchit) ;
# - ordre et durée des appuis réels : pas 4 temps latéral, trot diagonal avec suspension, galop 3 temps + suspension ;
# - jambes résolues par cinématique inverse dans le plan du corps (coude vers l'arrière, grasset vers l'avant, genou verrouillé à l'appui) ;
# - le corps suit : rebond, bascule du galop, hochement d'encolure, ondulation du dos.
# Blender -b --factory-startup -P allures.py -- <rig.blend>
import bpy, sys, math
import numpy as np
from mathutils import Vector, Matrix, Quaternion
BL = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; body = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
P = np.array([v.co[:] for v in body.data.vertices]); G = float(P[:, 2].min()); H = float(P[:, 2].max() - G)
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones; db = arm.data.bones
def rest(n): return db[n].head_local.copy(), db[n].tail_local.copy()
def lerp(a, b, t): return a + (b - a) * t
def ease(t): return t * t * (3 - 2 * t)
def courbe(cles, u):
    # interpolation douce (Catmull-Rom périodique) d'une suite de (phase, valeur) sur [0,1)
    ks = sorted(cles); n = len(ks); u %= 1.0
    for i in range(n):
        u0, v0 = ks[i]; u1, v1 = ks[(i + 1) % n]
        if u1 <= u0: u1 += 1.0
        uu = u if u >= u0 else u + 1.0
        if u0 <= uu < u1:
            t = (uu - u0) / (u1 - u0)
            vm = ks[i - 1][1]; vp = ks[(i + 2) % n][1]
            return 0.5 * ((2 * v0) + (-vm + v1) * t + (2 * vm - 5 * v0 + 4 * v1 - vp) * t * t + (-vm + 3 * v0 - 3 * v1 + vp) * t ** 3)
    return ks[0][1]
def dirv(angle_deg):
    # direction dans le plan du corps : 0° = vers le bas, + = vers l'avant (tête vers -y)
    a = math.radians(angle_deg); return Vector((0.0, -math.sin(a), -math.cos(a)))
def ik2(A, C, l1, l2, coude_avant):
    # deux segments A->B->C dans le plan (y,z) ; coude_avant : le genou/coude pointe vers l'avant (-y) ou l'arrière
    d = (C - A); dl = d.length; dl = min(dl, (l1 + l2) * 0.999); dl = max(dl, abs(l1 - l2) * 1.001)
    dn = d.normalized() if d.length > 1e-9 else Vector((0, 0, -1))
    ca = (l1 * l1 + dl * dl - l2 * l2) / (2 * l1 * dl); ca = max(-1, min(1, ca)); a = math.acos(ca)
    perp = Vector((0, -dn.z, dn.y))           # perpendiculaire dans le plan
    if (perp.y < 0) != coude_avant: perp = -perp
    return A + dn * (l1 * math.cos(a)) + perp * (l1 * math.sin(a))
def viser(nom, cible):
    # oriente l'os pour que sa queue pointe vers la cible (rotation minimale depuis l'orientation de repos)
    b = db[nom]; h0, t0 = b.head_local, b.tail_local
    head = pb[nom].head.copy()
    r = (t0 - h0); c = (cible - head)
    delta = math.atan2(c.z, c.y) - math.atan2(r.z, r.y)            # angle dans le plan du corps seulement
    q = Quaternion(Vector((1, 0, 0)), delta)
    m = (q.to_matrix() @ b.matrix_local.to_3x3()).to_4x4(); m.translation = head
    pb[nom].matrix = m; bpy.context.view_layer.update()
def tourner(nom, angle_deg, pivot=None):
    # bascule l'os dans le plan du corps (autour de l'axe latéral) depuis son orientation de repos
    b = db[nom]; head = pb[nom].head.copy()
    q = Quaternion(Vector((1, 0, 0)), math.radians(angle_deg))
    m = (q.to_matrix() @ b.matrix_local.to_3x3()).to_4x4(); m.translation = head
    pb[nom].matrix = m; bpy.context.view_layer.update()

JAMBES = {
  'AG': ('L', 'avant'), 'AD': ('R', 'avant'), 'PG': ('L', 'arriere'), 'PD': ('R', 'arriere')}
def chaine(cote, typ):
    return (['Humerus', 'Forearm', 'Cannon', 'Pastern'] if typ == 'avant' else ['Femur', 'Tibia', 'MetaT', 'PasternB'])
L = {}
for k, (c, typ) in JAMBES.items():
    noms = [n + '.' + c for n in chaine(c, typ)]
    L[k] = [db[n].length for n in noms]
TOE0 = {k: db[(chaine(c, t)[-1]) + '.' + c].tail_local.copy() for k, (c, t) in JAMBES.items()}

# ---------- définition des allures (phases de poser des sabots, durée d'appui, foulée, profils d'angles) ----------
ALL = {
  'Walk':   dict(n=32, foulee=0.82, appui={'AG': 0.64, 'AD': 0.64, 'PG': 0.62, 'PD': 0.62},
                 depart={'PG': 0.0, 'AG': 0.25, 'PD': 0.5, 'AD': 0.75}, lever={'avant': 0.08, 'arriere': 0.06},
                 plie_genou=-50, plie_jarret=30, rebond=0.004, rebonds=2, tangage=0.6, nuque=3.0, dos=0.8),
  'Trot':   dict(n=24, foulee=1.29, appui={'AG': 0.42, 'AD': 0.42, 'PG': 0.42, 'PD': 0.42},
                 depart={'AG': 0.0, 'PD': 0.0, 'AD': 0.5, 'PG': 0.5}, lever={'avant': 0.27, 'arriere': 0.13},
                 plie_genou=-22, plie_jarret=45, rebond=0.014, rebonds=2, tangage=0.8, nuque=1.2, dos=0.6),
  # petit galop (canter) : 3 temps, la diagonale se pose ensemble, rassemblé, genoux hauts, fort balancement
  'Canter': dict(n=22, foulee=1.80, appui={'AG': 0.33, 'AD': 0.33, 'PG': 0.35, 'PD': 0.35},
                 depart={'PG': 0.0, 'PD': 0.2, 'AG': 0.2, 'AD': 0.4}, lever={'avant': 0.2, 'arriere': 0.12},
                 plie_genou=-95, plie_jarret=50, rebond=0.018, rebonds=1, tangage=4.0, nuque=5.5, dos=2.5),
  # grand galop : 3 temps étendu, antérieurs lancés loin devant, corps long, grande suspension
  'Gallop': dict(n=20, foulee=2.44, appui={'AG': 0.24, 'AD': 0.24, 'PG': 0.27, 'PD': 0.27},
                 depart={'PG': 0.0, 'PD': 0.1, 'AG': 0.25, 'AD': 0.35}, lever={'avant': 0.12, 'arriere': 0.12},
                 plie_genou=-85, plie_jarret=55, rebond=0.02, rebonds=1, tangage=3.2, nuque=8.0, dos=3.5),
}
def pose_jambe(k, a, s):
    c, typ = JAMBES[k]; av = typ == 'avant'
    d = a['appui'][k]; u = (s - a['depart'][k]) % 1.0
    course = a['foulee'] * H * d                           # distance parcourue par le sol pendant l'appui
    t0 = TOE0[k]; gz = t0.z
    if u < d:                                              # APPUI : sabot planté, recule à la vitesse du sol
        p = u / d
        y = t0.y - course / 2 + course * p
        z = gz
        ang_p = courbe([(0, 18), (0.5, 34 if av else 30), (0.85, 48), (1.0, 62)], p * 0.999)      # le boulet descend sous le poids
        ang_c = lerp(10, -18, p) if av else lerp(6, -22, p)                                        # canon / métatarse
        appui = True
    else:                                                  # EN L'AIR : vraie trajectoire de sabot
        w = (u - d) / (1 - d)
        y = lerp(t0.y + course / 2, t0.y - course / 2, ease(w))
        z = gz + a['lever'][typ] * H * math.sin(math.pi * min(1, w * 1.05)) ** 1.3
        if av: ang_c = courbe([(0.0, -18), (0.32, a['plie_genou']), (0.62, -25), (0.86, 18), (0.999, 10)], w)
        else:  ang_c = courbe([(0.0, -22), (0.35, -5 + a['plie_jarret'] * 0.2), (0.6, a['plie_jarret'] * 0.55), (0.88, 14), (0.999, 6)], w)
        ang_p = courbe([(0.0, 62), (0.25, -35), (0.6, -10), (0.9, 25), (0.999, 18)], w)
        appui = False
    T = Vector((t0.x, y, z))
    F = T - dirv(ang_p) * L[k][3]                          # boulet
    J = F - dirv(ang_c) * L[k][2]                          # genou (avant) / jarret (arrière)
    return T, F, J, appui

def poser(a, s):
    for b in pb: b.matrix_basis = Matrix()
    bpy.context.view_layer.update()
    ph = 2 * math.pi * s
    # corps : rebond, bascule (tangage), dos, encolure
    reb = a['rebond'] * H * (0.5 - 0.5 * math.cos(ph * a['rebonds'] - (0.6 if a['rebonds'] == 1 else 0)))
    tg = a['tangage'] * math.sin(ph + 0.9)
    m = Matrix.Translation(Vector((0, 0, -reb))) @ Matrix.Translation(db['Hips'].head_local) @ Matrix.Rotation(math.radians(tg), 4, 'X') @ Matrix.Translation(-db['Hips'].head_local) @ db['Hips'].matrix_local
    pb['Hips'].matrix = m; bpy.context.view_layer.update()
    tourner('Spine1', tg * 0.2 - a['dos'] * math.sin(ph + 2.0) * 0.5)
    tourner('Spine2', tg * 0.3 + a['dos'] * math.sin(ph + 2.0))
    nq = a['nuque'] * math.sin(ph * (2 if a is ALL['Walk'] else 1) + (2.4 if a['rebonds'] == 1 else 0.3))
    for n, f in (('Neck1', 0.5), ('Neck2', 0.7), ('Neck3', 0.6), ('Head', -0.4)):
        tourner(n, tg * 0.6 + nq * f)
    # jambes
    for k, (c, typ) in JAMBES.items():
        T, F, J, appui = pose_jambe(k, a, s)
        noms = [n + '.' + c for n in chaine(c, typ)]
        A = pb[noms[0]].head.copy()
        if typ == 'avant':
            E = ik2(A, J, L[k][0], L[k][1], coude_avant=False)          # coude vers l'arrière
        else:
            E = ik2(A, J, L[k][0], L[k][1], coude_avant=True)           # grasset vers l'avant
        viser(noms[0], E); viser(noms[1], J); viser(noms[2], F); viser(noms[3], T)
    # queue : légère ondulation qui suit la foulée
    for i, n in enumerate(['Tail1', 'Tail2', 'Tail3', 'Tail4']):
        if n in pb: tourner(n, (6 + 2 * i) * math.sin(ph - 0.8 - i * 0.5) * (a['tangage'] / 4.5 + 0.3))

for nom, a in ALL.items():
    old = bpy.data.actions.get(nom)
    if old: bpy.data.actions.remove(old)
    act = bpy.data.actions.new(nom); act.use_fake_user = True
    arm.animation_data.action = act
    os_cles = ['Hips', 'Spine1', 'Spine2', 'Neck1', 'Neck2', 'Neck3', 'Head', 'Tail1', 'Tail2', 'Tail3', 'Tail4'] + \
              [n + '.' + c for k, (c, t) in JAMBES.items() for n in chaine(c, t)]
    for f in range(a['n'] + 1):
        poser(a, (f % a['n']) / a['n'])
        for n in os_cles:
            pb[n].keyframe_insert('rotation_quaternion', frame=f, group=n)
            if n == 'Hips': pb[n].keyframe_insert('location', frame=f, group=n)
    print('[allure]', nom, a['n'], 'images')
for b in pb: b.matrix_basis = Matrix()
arm.animation_data.action = None
# remettre les pistes NLA à jour
ad = arm.animation_data
for tr in list(ad.nla_tracks): ad.nla_tracks.remove(tr)
for act in bpy.data.actions:
    tr = ad.nla_tracks.new(); tr.name = act.name; tr.strips.new(act.name, 0, act); tr.mute = True
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] allures')

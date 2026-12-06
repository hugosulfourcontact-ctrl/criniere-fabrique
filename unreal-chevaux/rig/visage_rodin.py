# Visage expressif pour un modèle Rodin, SANS remplacer ses yeux modélisés :
# - Paup.G/D : la peau de la paupière supérieure (et un peu du sourcil) glisse sur l'œil peint -> clignements, regard doux/ouvert
# - Ear.L/R : les os des oreilles sont replacés dans les vraies oreilles du modèle et la peau des oreilles leur est confiée
# Blender -b --factory-startup -P visage_rodin.py -- <rig.blend> <côté,y,z œil (point sur la peau)>
import bpy, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; BL = a[0]; s0, ey, ez = [float(v) for v in a[1].split(',')]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
P = np.array([v.co[:] for v in ob.data.vertices]); H = P[:, 2].max() - P[:, 2].min()
# l'œil donné à la main : on retrouve le point de peau le plus proche, puis l'œil symétrique (de l'autre côté de la tête)
def peau(p):
    d = np.linalg.norm(P - p, axis=1); return P[d.argmin()]
x0 = P[np.argmin(np.linalg.norm(P[:, 1:] - [ey, ez], axis=1) + 10 * (np.sign(P[:, 0]) != np.sign(s0)))][0]
oeil = {('G' if s0 > 0 else 'D'): peau(np.array([x0, ey, ez]))}
autre = 'D' if s0 > 0 else 'G'; q = oeil['G' if s0 > 0 else 'D'].copy(); q[0] = -q[0]
cand = P[(np.sign(P[:, 0]) == -np.sign(s0)) & (np.abs(P[:, 1] - q[1]) < 0.02 * H) & (np.abs(P[:, 2] - q[2]) < 0.02 * H)]
oeil[autre] = cand[np.argmin(np.linalg.norm(cand - q, axis=1))] if len(cand) else q
A = 0.013 * H                                   # demi-ouverture de l'œil
infos = {}
for tag, p in oeil.items():
    s = 1 if tag == 'G' else -1
    n = Vector((s, -0.25, 0.1)).normalized(); up = Vector((0, 0, 1)); up = (up - n * up.dot(n)).normalized()
    fw = n.cross(up).normalized(); ctr = Vector(p) - n * A * 0.9
    infos[tag] = (ctr, n, up, fw)
    print('[œil]', tag, np.round(p, 3))
# ---- os ----
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode='EDIT'); eb = arm.data.edit_bones
for tag, (ctr, n, up, fw) in infos.items():
    nom = 'Paup.' + tag
    if nom in eb: eb.remove(eb[nom])
    b = eb.new(nom); b.head = ctr; b.tail = ctr - fw * A * 1.5; b.parent = eb['Head']; b.use_deform = True
# oreilles : pointe = sommet de la tête de chaque côté, base un peu plus bas
hz = eb['Head'].head
tete = P[(P[:, 1] < hz.y + 0.12 * H) & (P[:, 1] > hz.y - 0.2 * H) & (P[:, 2] > ez)]
pointes = {}
for side, nom in ((1, 'Ear.L'), (-1, 'Ear.R')):
    S = tete[np.sign(tete[:, 0]) == side]
    tip = S[S[:, 2].argmax()]; base = tip - np.array([0, -0.01 * H, 0.09 * H]) * 1.0
    base = np.array([tip[0] * 0.8, tip[1] + 0.01 * H, tip[2] - 0.09 * H])
    b_ = eb[nom] if nom in eb else eb.new(nom)
    b_.head = Vector(base); b_.tail = Vector(tip); b_.parent = eb['Head']; b_.use_deform = True
    pointes[nom] = (base, tip); print('[oreille]', nom, np.round(tip, 3))
bpy.ops.object.mode_set(mode='OBJECT')
# ---- poids ----
def groupe(nom): return ob.vertex_groups.get(nom) or ob.vertex_groups.new(name=nom)
hg = groupe('Head')
def donner(nom, idx, w):
    g = groupe(nom)
    for i, wi in zip(idx, w):
        if wi < 0.01: continue
        # la part donnée à la paupière/oreille est retirée proportionnellement aux autres os
        tot = sum(ge.weight for ge in ob.data.vertices[i].groups)
        for ge in ob.data.vertices[i].groups:
            if ge.group != g.index: ob.vertex_groups[ge.group].add([int(i)], ge.weight * (1 - wi) / max(tot, 1e-6) * tot, 'REPLACE')
        g.add([int(i)], float(wi), 'REPLACE')
for tag, (ctr, n, up, fw) in infos.items():
    c = np.array(ctr[:]); d = P - c
    du = d @ np.array(up[:]); df = d @ np.array(fw[:]); dn = d @ np.array(n[:])
    r = np.sqrt(du ** 2 + df ** 2)
    # paupière supérieure : tout ce qui est au-dessus du milieu de l'œil, fondu vers le sourcil ; dessous de l'œil immobile
    w = np.clip((du + 0.15 * A) / (0.9 * A), 0, 1) * np.clip(1 - (r - 1.3 * A) / (1.6 * A), 0, 1) * (np.abs(dn) < 2.5 * A)
    w *= np.clip(1 - np.maximum(du - 1.4 * A, 0) / (1.5 * A), 0.25, 1)          # le sourcil suit, mais moins
    idx = np.where(w > 0.01)[0]; donner('Paup.' + tag, idx, w[idx])
    print('[paupière]', tag, len(idx), 'sommets')
for nom, (base, tip) in pointes.items():
    L = np.linalg.norm(tip - base); ax = (tip - base) / L
    d = P - base; t = d @ ax; rad = np.linalg.norm(d - np.outer(t, ax), axis=1)
    w = np.clip(t / (0.25 * L), 0, 1) * (rad < 0.55 * L) * (t < 1.2 * L)
    idx = np.where(w > 0.01)[0]; donner(nom, idx, w[idx]); print('[oreille poids]', nom, len(idx))
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('[ok] visage Rodin : paupières + oreilles')

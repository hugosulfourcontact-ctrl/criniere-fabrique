# Planches de contrôle d'une allure : 5 angles x N instants d'un cycle (Workbench, sol visible), + mesures toutes les 3 ms.
# Blender -b --factory-startup -P qa/planches.py -- <blend> <dossier> [actions] ; env N (8 instants par planche), MESURE (1), PAS_MS (3)
import bpy, sys, os, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); sc = bpy.context.scene; out = a[1]; os.makedirs(out, exist_ok=True)
ACTS = (a[2] if len(a) > 2 else 'Walk,Trot,Canter,Gallop').split(','); N = int(os.environ.get('N', 8)); PAS = float(os.environ.get('PAS_MS', 3)) / 1000
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
for o in sc.objects:
    if o.type == 'MESH' and o != ob: o.hide_render = True
V = len(ob.data.vertices); R = np.array([v.co for v in ob.data.vertices]); sol = R[:, 2].min()
E = np.array([e.vertices for e in ob.data.edges]); L0 = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)
nom = {g.index: g.name for g in ob.vertex_groups}
SAB = {k: np.array([v.index for v in ob.data.vertices if any(nom[g.group] == k and g.weight > 0.5 for g in v.groups)]) for k in ('LeftFrontToeBase', 'RightFrontToeBase', 'LeftHindToeBase', 'RightHindToeBase')}
pl = bpy.data.objects.get('solQA')
if not pl:
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, sol)); pl = bpy.context.active_object; pl.name = 'solQA'
sc.render.engine = 'BLENDER_WORKBENCH'; sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.86, 0.8, 0.72)
sh.show_cavity = True; sh.cavity_type = 'BOTH'; sh.show_shadows = True; sc.display.shadow_shift = 0.1
sc.render.resolution_x = 420; sc.render.resolution_y = 340; sc.render.film_transparent = False
cam = bpy.data.objects.get('camQA') or bpy.data.objects.new('camQA', bpy.data.cameras.new('camQA'))
if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2.9
ANG = {'profil_g': Vector((3, 0, 0.15)), 'profil_d': Vector((-3, 0, 0.15)), 'avant34': Vector((2.1, -2.3, 0.35)), 'arriere34': Vector((2.1, 2.3, 0.35)), 'ventre': None}
fps = sc.render.fps / sc.render.fps_base
def evalP():
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.zeros(V * 3); ev.data.vertices.foreach_get('co', co); return co.reshape(V, 3)
rapport = {}
for act in ACTS:
    ac = bpy.data.actions.get(act)
    if not ac: continue
    arm.animation_data.action = ac; f0, f1 = ac.frame_range; dur = (f1 - f0) / fps
    # planches : N instants x 5 angles
    for k in range(N):
        f = f0 + (f1 - f0) * k / N; sc.frame_set(int(f), subframe=f - int(f))
        hp = arm.matrix_world @ arm.pose.bones['Spine1'].head; c = Vector((hp.x, hp.y, (hp.z + sol) / 2 + 0.15))
        for nm, d in ANG.items():
            pl.hide_render = d is None
            if d is None: d = Vector((2.4, -0.3, sol + 0.12 - c.z))      # ventre : caméra au ras du sol, regarde le dessous du corps
            cam.location = c + d; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = os.path.join(out, '%s_%s_%02d.png' % (act, nm, k)); bpy.ops.render.render(write_still=True)
    if os.environ.get('MESURE', '1') != '1': continue
    # mesures toutes les PAS secondes sur un cycle : sabots (sous le sol / au-dessus pendant l'appui), étirement max de la peau
    T = np.arange(0, dur, PAS); bas = {k: [] for k in SAB}; etir = []; pires = []
    for t in T:
        f = f0 + t * fps; sc.frame_set(int(f), subframe=f - int(f)); P = evalP()
        for k, idx in SAB.items(): bas[k].append(P[idx, 2].min() - sol)
        r = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1) / L0; i = int(np.argmax(r)); etir.append(float(r[i])); pires.append(int(E[i, 0]))
    res = {'duree_s': round(dur, 3), 'echantillons': len(T), 'pas_ms': PAS * 1000}
    for k, z in bas.items():
        z = np.array(z) * 100; res[k] = {'plus_bas_cm': round(float(z.min()), 2), 'appui_haut_cm': round(float(np.percentile(z, 15)), 2), 'max_cm': round(float(z.max()), 1)}
    etir = np.array(etir); res['etirement_max'] = round(float(etir.max()), 2); res['etirement_p90_des_images'] = round(float(np.percentile(etir, 90)), 2)
    gi = int(np.argmax(etir)); v = ob.data.vertices[pires[gi]]; res['pire_sommet'] = {'t_ms': round(T[gi] * 1000), 'os': max(v.groups, key=lambda g: g.weight) and nom[max(v.groups, key=lambda g: g.weight).group], 'co': [round(x, 2) for x in R[pires[gi]]]}
    rapport[act] = res; print('[mesure]', act, res)
import json; json.dump(rapport, open(os.path.join(out, 'mesures.json'), 'w'), indent=1, ensure_ascii=False)

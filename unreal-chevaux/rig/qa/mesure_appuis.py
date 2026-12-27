# Mesure des appuis d'une allure de Perle (ordre, durée, suspension, glissement, pénétration).
# Sabot = sommets portés à >50 % par l'os du sabot (ToeBase) ; sol = niveau des sabots au repos (sol du jeu), pas le minimum du cycle.
# Blender -b --factory-startup -P mesure_appuis.py -- <cheval.blend> <Action> <sortie.json>
import bpy, sys, json, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; BL, ACT, OUT = a[0], a[1], a[2]
bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
arm = bpy.data.objects['Cheval_Rig']; ob = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith('Corps')][0]
act = bpy.data.actions[ACT]; arm.animation_data.action = act
f0, f1 = map(int, act.frame_range); N = f1 - f0
nom = {g.index: g.name for g in ob.vertex_groups}
pieds = {'AVG': 'LeftFrontToeBase', 'AVD': 'RightFrontToeBase', 'ARG': 'LeftHindToeBase', 'ARD': 'RightHindToeBase'}
idx = {k: [] for k in pieds}
for v in ob.data.vertices:
    for g in v.groups:
        for k, b in pieds.items():
            if nom[g.group] == b and g.weight > 0.5: idx[k].append(v.index)
idx = {k: np.array(v) for k, v in idx.items()}
def co():
    dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); m = e.to_mesh()
    nv = len(m.vertices); c = np.zeros(nv * 3, np.float32); m.vertices.foreach_get('co', c); e.to_mesh_clear()
    return (np.array(ob.matrix_world) @ np.c_[c.reshape(-1, 3), np.ones(nv)].T).T[:, :3]
arm.data.pose_position = 'REST'; bpy.context.view_layer.update(); C0 = co()
sol_repos = []
for k in pieds:
    s0 = C0[idx[k]]; sol_repos.append(float(s0[s0[:, 2] <= np.percentile(s0[:, 2], 10)][:, 2].mean()))
arm.data.pose_position = 'POSE'
Z = {k: [] for k in pieds}; Y = {k: [] for k in pieds}
for f in range(f0, f1):
    sc.frame_set(f); C = co()
    for k in pieds:
        s = C[idx[k]]; low = s[s[:, 2] <= np.percentile(s[:, 2], 10)]
        Z[k].append(float(low[:, 2].mean())); Y[k].append(float(low[:, 1].mean()))
sol = min(sol_repos)
H = float(np.ptp(np.array([v.co.z for v in ob.data.vertices])))
eps = 0.012 * H                                   # tolérance de contact : 1,2 % de la hauteur
res = {'action': ACT, 'images': N, 'sol': sol, 'hauteur': H, 'pieds': {}}
contact = {}
for k in pieds:
    z = np.array(Z[k]) - sol; c = z < eps; contact[k] = c
    # glissement : pendant l'appui, le sabot doit reculer à vitesse constante (animation sur place) -> écart à une droite
    y = np.array(Y[k]); gl = 0.0
    if c.sum() >= 3:
        ii = np.where(c)[0]; p = np.polyfit(ii, y[ii], 1); gl = float(np.abs(y[ii] - np.polyval(p, ii)).max() / H)
    debut = [int(i) for i in range(N) if c[i] and not c[i - 1]]
    res['pieds'][k] = {'appui_%': round(100 * c.mean(), 1), 'debuts': debut, 'penetration_%H': round(100 * max(0, -z.min()) / H, 2),
                       'glissement_max_%H': round(100 * gl, 2), 'hauteur_max_%H': round(100 * z.max() / H, 1)}
nb = sum(contact[k].astype(int) for k in pieds)
res['suspension_%'] = round(100 * (nb == 0).mean(), 1)
res['nb_appuis_par_image'] = nb.tolist()
ordre = sorted(((res['pieds'][k]['debuts'][0] if res['pieds'][k]['debuts'] else 999), k) for k in pieds)
res['ordre_poses'] = [k for _, k in ordre]
json.dump(res, open(OUT, 'w'), indent=1, ensure_ascii=False)
print(json.dumps({k: res[k] for k in ('images', 'suspension_%', 'ordre_poses', 'nb_appuis_par_image')}, ensure_ascii=False))
for k in pieds: print(k, res['pieds'][k])

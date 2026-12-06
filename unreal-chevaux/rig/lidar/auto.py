# Corrections automatiques guidées par le LiDAR de contrôle — sans retouche à la main.
#   scan -> défaut le plus grave qui a une correction -> correction sur une copie -> nouveau scan -> gardée seulement si la
#   pénalité totale baisse -> recommence, jusqu'à ce que plus rien ne dépasse les seuils (ou plus de correction à essayer).
#   À la fin : scan fin (3 ms), planches avant/après (5 angles), vues LiDAR, rapport.html + rapport.json.
# python lidar/auto.py <entree.blend> <dossier> [<sortie.blend>]     (Python du venv : outils/mca-venv/bin/python)
# env : MAX (8 corrections), PAS_BOUCLE (10 ms), PAS_FINAL (3 ms)
import os, sys, json, shutil, subprocess, time, html
ICI = os.path.dirname(os.path.abspath(__file__)); RIG = os.path.dirname(ICI); RACINE = os.path.dirname(os.path.dirname(RIG))
BL = os.environ.get('BLENDER') or os.path.join(RACINE, 'outils', 'Blender.app', 'Contents', 'MacOS', 'Blender')
src, D = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); dst = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else os.path.join(D, 'cheval-lidar.blend')
os.makedirs(D, exist_ok=True); MAX = int(os.environ.get('MAX', 8))
JOURNAL = open(os.path.join(D, 'journal.txt'), 'a')
def log(*x): s = ' '.join(str(y) for y in x); print(s, flush=True); JOURNAL.write(s + '\n'); JOURNAL.flush()
def blender(script, *args, env=None):
    cmd = [BL, '-b', '--factory-startup', '--python-exit-code', '1', '-P', os.path.join(RIG, script), '--'] + [str(a) for a in args]
    p = subprocess.run(cmd, cwd=RIG, env=dict(os.environ, **(env or {})), capture_output=True, text=True)
    lignes = [l for l in p.stdout.splitlines() if l.startswith('[') or 'Traceback' in l or 'Error:' in l]
    for l in lignes: log('   ', l[:300])
    if p.returncode: raise RuntimeError('%s a échoué : %s' % (script, (p.stdout + p.stderr)[-800:]))
def scan(blend, d, pas, lidar=True):
    blender(os.path.join('lidar', 'scan.py'), blend, d, env={'PAS_MS': str(pas), 'RAYONS': '1' if lidar else '0', 'IMAGES_LIDAR': '12' if lidar else '4', 'GRILLE': '72x56' if lidar else '40x30'})
    return json.load(open(os.path.join(d, 'scan.json')))
# corrections connues : type de défaut -> (script, réglages)
def correction(defaut, S):
    t = defaut['type']; rx = S['repos']['x_sabots']
    if t in ('jambes_serrees', 'jambes_croisees'):
        av = 0.75 * (rx['AVG'] + rx['AVD']) / 2; ar = min(0.75 * (rx['ARG'] + rx['ARD']) / 2, 1.2 * av)
        return 'largeur', 'largeur_jambes.py', {'AV': '%.3f' % av, 'AR': '%.3f' % ar}, 'jambes écartées à la largeur d\'un vrai cheval (±%.0f cm devant, ±%.0f cm derrière)' % (100 * av, 100 * ar)
    if t == 'enfoncement':
        return 'sol', 'sabots_sol.py', {'DEGAGE': '0.025', 'PASSES': '3'}, 'sabots posés sur le sol (IK de la jambe, sabot à plat) et dégagés net au lever/poser'
    if t == 'tete_basse':
        return 'tete_' + defaut['allure'], 'porter_tete.py', {'ACTION': defaut['allure'], 'CIBLE': str(defaut['cible'])}, 'encolure relevée au %s (nuque à %.2f m)' % (defaut['allure'], defaut['cible'])
    if t == 'saut_pose' and 'vol_%s_%s' % (defaut['allure'], defaut['jambe']) not in essayes:
        return 'vol_%s_%s' % (defaut['allure'], defaut['jambe']), 'lisser_vol.py', {'ACTIONS': defaut['allure'], 'JAMBES': defaut['jambe'], 'SIGMA': '1.5'}, \
               'à-coups lissés pendant le vol de la jambe %s au %s (appui intact)' % (defaut['jambe'], defaut['allure'])
    if t == 'saut_pose' and 'coude_%s_%s' % (defaut['allure'], defaut['jambe']) not in essayes:
        inst_ = ','.join(str(x) for x in S['allures'].get(defaut['allure'], {}).get('instants', {}).get('saut_pose', {}).get(defaut['jambe'], [])[:12])
        return 'coude_%s_%s' % (defaut['allure'], defaut['jambe']), [('lisser_vol.py', {'ACTIONS': defaut['allure'], 'JAMBES': defaut['jambe'], 'OS': 'haut', 'TOUT': '1', 'SIGMA': '2', 'INSTANTS_MS': inst_}),
               ('sabots_sol.py', {'GLISSE': '1', 'DEGAGE': '0.025', 'PASSES': '2', 'ACTIONS': defaut['allure']})], {'etapes': '2'}, \
               'haut de la jambe %s lissé au %s (coude/grasset qui sautaient pendant l\'appui), puis sabots reposés' % (defaut['jambe'], defaut['allure'])
    if t == 'saut_pose':
        return 'raccords_%d' % len([x for x in essayes if x.startswith('raccords')]), 'raccords.py', {'FACTEUR': '5' if defaut['allure'] != 'Walk' else '15', 'SEUIL': '0.025'}, \
               'coutures de l\'animation recousues (saut de pose réparti en douceur sur ±6 images)'
    if t in ('chair_articulation', 'chair_ecrasee'):
        return 'correctifs', 'correctifs.py', {'FORCE': '1.0'}, 'formes correctives de la chair aux articulations (dosées selon l\'angle, comme dans le jeu)'
    if t == 'collision_jambes':
        av = 0.75 * (rx['AVG'] + rx['AVD']) / 2; ar = min(0.8 * (rx['ARG'] + rx['ARD']) / 2, 1.4 * av)
        return 'collision_%s' % defaut['allure'], 'largeur_jambes.py', {'ACTIONS': defaut['allure'], 'AV': '%.3f' % av, 'AR': '%.3f' % ar}, \
               'postérieurs un peu plus écartés au %s pour ne plus toucher les antérieurs (±%.0f cm)' % (defaut['allure'], 100 * ar)
    if t == 'peau':
        n_ = len([x for x in essayes if x.startswith('peau')])
        return 'peau_%d' % n_, 'lisser_poids.py', {'SEUIL': ['2.5', '2.0', '3.5'][n_ % 3], 'ITER': '12'}, 'poids de peau lissés là où la peau s\'étire (seuil x%s)' % ['2,5', '2', '3,5'][n_ % 3]
    if t == 'glissement':
        return 'glisse_%s' % defaut['allure'], 'sabots_sol.py', {'GLISSE': '1', 'LEVE': '0', 'PASSES': '2', 'ACTIONS': defaut['allure']}, \
               'les 4 sabots verrouillés au sol pendant l\'appui au %s (reculent à la vitesse du sol), 2 passes' % defaut['allure']
    if t == 'ventre':
        return 'ventre', 'poids_ventre_fin.py', {'FORCE': '0.6'}, 'poids de peau du ventre recalculés finement (membrane lisse entre jambes et colonne, force 0,6)'
    return None
NON_AUTO = {}
DIRECT = os.environ.get('DIRECT', '1') == '1'          # publie chaque essai dans la page en direct (menu-chevaux/public/direct.html)
def direct(blend, titre, texte, mes=''):
    if not DIRECT: return
    try: subprocess.run([sys.executable, os.path.join(ICI, 'direct.py'), blend, titre, texte, mes], check=True, capture_output=True, timeout=600)
    except Exception as x: log('   (page en direct non mise à jour : %s)' % x)
def resume(S): return 'pénalité %.2f · %s' % (S['penalite'], ', '.join('%s %s %s' % (d['type'], d['allure'], d.get('jambe', '')) for d in S['defauts'][:4]) or 'aucun défaut')
BANC = os.environ.get('BANC_JEU', '1') == '1'     # 2e juge : le moteur du jeu, à la milliseconde (le LiDAR ne voit que les images clés)
def banc_jeu(blend, nom):
    if not BANC: return None
    g = os.path.join(D, nom + '.glb'); o = os.path.join(D, nom + '-banc.json')
    try:
        blender('export.py', blend, g, env={'DRACO': '0', 'INFLUENCES': '8', 'CADENCE': '96', 'CADENCE_DEJA': 'Walk,Trot,Canter,Gallop', 'COULEUR': 'ACTIVE'})
        subprocess.run(['node', os.path.join(RACINE, 'lidar-galop', 'banc', 'lancer.mjs'), '--glb', os.path.relpath(g, RACINE), '--actions', 'Walk,Trot,Canter,Gallop', '--out', o],
                       cwd=RACINE, check=True, capture_output=True, timeout=600)
        R = json.load(open(o)); os.remove(g)
        return {a: {'gm': R[a]['sabots']['glissement_moyen_cm_s'], 'gx': R[a]['sabots']['glissement_max_cm_s'], 'ac': R[a]['os']['pire_m_s2'], 'p': R[a]['peau']['etirement_p999']} for a in R if isinstance(R[a], dict) and 'sabots' in R[a]}
    except Exception as x: log('   (banc du jeu impossible : %s)' % x); return None
def banc_pire(B2, B):
    # refuse si, dans le moteur du jeu, une allure glisse nettement plus (moyenne +25 % et +1 cm/s, ou pointe x1,5 et +30 cm/s) ou a des à-coups pires (+25 %)
    if not B2 or not B: return None
    for a in B:
        if a not in B2: continue
        x, y = B[a], B2[a]
        PLAF = {'Walk': (3.0, 250), 'Trot': (5.0, 300), 'Canter': (4.0, 300), 'Gallop': (12.0, 400)}.get(a, (5.0, 300))   # plafonds de qualité (cm/s moyen, pointe)
        if (y['gm'] > x['gm'] * 1.25 + 1 and y['gm'] > PLAF[0]) or (y['gx'] > x['gx'] * 1.5 + 30 and y['gx'] > PLAF[1]): return '%s : glissement %.1f -> %.1f cm/s (pointe %.0f -> %.0f)' % (a, x['gm'], y['gm'], x['gx'], y['gx'])
        if y['ac'] > x['ac'] * 1.25 + 50: return '%s : à-coups %.0f -> %.0f' % (a, x['ac'], y['ac'])
    return None
def peau_pire(S2, S):
    # garde-fou : une correction qui étire la peau de plus de 8 % (p99,9) sur une allure ET la fait passer au-dessus du seuil de réalisme (2,2)
    # est refusée, même si le reste va mieux (un ventre qui suit le corps demande forcément un peu d'étirement à la jonction)
    r = 1.0
    for a in S['allures']:
        if a not in S2['allures']: continue
        p0, p1 = S['allures'][a]['peau']['p999_pire'], S2['allures'][a]['peau']['p999_pire']
        if p1 > max(2.2, p0): r = max(r, p1 / p0)
    return r
t0 = time.time(); log('== LiDAR auto', time.strftime('%H:%M'), os.path.basename(src))
travail = os.path.join(D, 'travail.blend'); shutil.copy(src, travail)
direct('-', 'Boucle automatique', 'Scan LiDAR du point de départ…')
S0 = scan(travail, os.path.join(D, 'scan-00'), os.environ.get('PAS_BOUCLE', 10), lidar=True); S = S0
B0 = banc_jeu(travail, 'banc-00'); BJ = B0
if B0: log('   banc du jeu au départ : ' + ', '.join('%s %.1f cm/s' % (a, v['gm']) for a, v in B0.items()))
direct('-', 'Boucle automatique', 'Départ : ' + resume(S0))
historique = []; essayes = set(); deja = set()
for it in range(1, MAX + 1):
    cand = [(d, correction(d, S)) for d in S['defauts']]; cand = [(d, c) for d, c in cand if c and c[0] not in essayes and not (c[0].startswith('raccords') and len([x for x in essayes if x.startswith('raccords')]) >= 4) and not (c[0].startswith('peau') and len([x for x in essayes if x.startswith('peau')]) >= 3)]
    if not cand: break
    d, (cle, script, env, quoi) = cand[0]; essayes.add(cle)
    sig_ = (str(script), tuple(sorted(env.items())) if isinstance(env, dict) else str(env))
    if sig_ in deja: log('   (déjà essayé avec ces réglages : sauté)'); continue
    deja.add(sig_)
    log('-- tour %d : défaut %s %s %s (score %.1f) -> %s' % (it, d['type'], d['allure'], d.get('jambe', ''), d['score'], quoi))
    direct('-', 'Tour %d : %s' % (it, quoi), 'Blender calcule la correction : %s (défaut %s %s %s)…' % (quoi, d['type'], d['allure'], d.get('jambe', '')))
    copie = os.path.join(D, 'essai.blend')
    try:
        if isinstance(script, list):
            src_ = travail
            for sc_, env_ in script: blender(sc_, src_, copie, env=env_); src_ = copie
        else: blender(script, travail, copie, env=env)
    except RuntimeError as x: log('   correction impossible :', x); historique.append({'tour': it, 'defaut': d, 'correction': quoi, 'garde': False, 'raison': 'échec du script'}); continue
    direct(copie, 'Tour %d : %s' % (it, quoi), 'Essai affiché à droite — le LiDAR le scanne…')
    S2 = scan(copie, os.path.join(D, 'scan-%02d' % it), os.environ.get('PAS_BOUCLE', 10), lidar=True)
    pp = peau_pire(S2, S); garde = S2['penalite'] < S['penalite'] - 0.05 and pp < 1.08
    B2 = banc_jeu(copie, 'banc-%02d' % it) if garde else None; pb_ = banc_pire(B2, BJ)
    if pb_: garde = False; log('   moteur du jeu : %s : refusée' % pb_)
    if pp >= 1.08: log('   peau étirée de %+.0f %% : refusée' % (100 * (pp - 1)))
    log('   pénalité %.2f -> %.2f : %s' % (S['penalite'], S2['penalite'], 'GARDÉE' if garde else 'rejetée'))
    historique.append({'tour': it, 'defaut': d, 'correction': quoi, 'avant': S['penalite'], 'apres': S2['penalite'], 'garde': garde})
    direct('-', 'Tour %d : %s' % (it, quoi), '%s : pénalité %.2f → %.2f' % ('GARDÉE' if garde else 'rejetée', S['penalite'], S2['penalite']), resume(S2))
    if garde:
        shutil.move(copie, travail); S = S2
        if B2: BJ = B2
    else: os.remove(copie)
shutil.copy(travail, dst); os.remove(travail)
log('== scan final (pas %s ms)' % os.environ.get('PAS_FINAL', 3))
SF = scan(dst, os.path.join(D, 'scan-final'), os.environ.get('PAS_FINAL', 3), lidar=True)
# planches avant / après et vues LiDAR
for nom, b in ((('avant', src), ('apres', dst)) if os.environ.get('PLANCHES', '1') == '1' else ()):
    blender(os.path.join('qa', 'planches.py'), b, os.path.join(D, 'planches', nom), env={'N': '6', 'MESURE': '0'})
    # vidéos sous 5 angles (24 instants par foulée)
    blender(os.path.join('qa', 'planches.py'), b, os.path.join(D, 'images24', nom), env={'N': '24', 'MESURE': '0'})
    subprocess.run([sys.executable, os.path.join(ICI, 'videos.py'), os.path.join(D, 'images24', nom), os.path.join(D, 'videos'), nom], check=True)
    shutil.rmtree(os.path.join(D, 'images24', nom), ignore_errors=True)
subprocess.run([sys.executable, os.path.join(ICI, 'videos.py'), '--nuages', os.path.join(D, 'scan-final'), os.path.join(D, 'nuages')], check=True)
try:
    from PIL import Image, ImageDraw
    import numpy as np, glob
    angs = ['profil_g', 'profil_d', 'avant34', 'arriere34', 'ventre']
    for act in ('Walk', 'Trot', 'Canter', 'Gallop'):
        rows = []
        for nom in ('avant', 'apres'):
            fs = [[os.path.join(D, 'planches', nom, '%s_%s_%02d.png' % (act, a_, k)) for k in range(6)] for a_ in ('profil_g', 'avant34', 'ventre')]
            if all(os.path.exists(f) for r in fs for f in r): rows += [[Image.open(f).convert('RGB') for f in r] for r in fs]
        if rows:
            w, h = rows[0][0].size; o = Image.new('RGB', (w * 6, h * len(rows)), 'white')
            for i, r in enumerate(rows):
                for j, im in enumerate(r): o.paste(im, (j * w, i * h))
            o.resize((w * 6 // 2, h * len(rows) // 2)).save(os.path.join(D, 'planche_%s.jpg' % act), quality=85)
        f = os.path.join(D, 'scan-final', 'lidar_%s.npz' % act)
        if os.path.exists(f):
            z = np.load(f); ims = []
            for k in list(z.files)[:6]:
                p = z[k].astype(np.float32); im = Image.new('RGB', (360, 300), (8, 14, 18)); dr = ImageDraw.Draw(im)
                if len(p):
                    y, zz = p[:, 1], p[:, 2]; s = 260 / max(np.ptp(y), np.ptp(zz), 1e-3)
                    for (x_, y_, z_, c, *_r) in p[::2]:
                        col = [(70, 240, 220), (90, 200, 255), (150, 255, 160), (255, 220, 120), (255, 120, 160)][int(c) % 5]
                        u = 180 + (y_ - y.mean()) * s; v = 290 - (z_ - zz.min()) * s; dr.point((u, v), fill=col)
                ims.append(im)
            o = Image.new('RGB', (360 * len(ims), 300)); [o.paste(im, (i * 360, 0)) for i, im in enumerate(ims)]
            o.save(os.path.join(D, 'lidar_%s.jpg' % act), quality=85)
except Exception as x: log('images :', x)
# rapport
def ligne(d): return '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%.1f</td></tr>' % (html.escape(d['texte']), d['allure'], d.get('jambe', ''), d['valeur'], d['score'])
R = {'entree': src, 'sortie': dst, 'duree_s': round(time.time() - t0), 'penalite_avant': S0['penalite'], 'penalite_apres': SF['penalite'],
     'defauts_avant': S0['defauts'], 'defauts_apres': SF['defauts'], 'corrections': historique,
     'a_surveiller': [d for d in SF['defauts'] if d['type'] in NON_AUTO]}
json.dump(R, open(os.path.join(D, 'rapport.json'), 'w'), ensure_ascii=False, indent=1)
H = ['<!doctype html><meta charset="utf-8"><title>LiDAR de contrôle</title><style>body{font:15px system-ui;margin:24px;max-width:1200px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}img{max-width:100%}.ok{color:#080}.non{color:#a00}</style>',
     '<h1>LiDAR de contrôle — corrections automatiques</h1><p>Pénalité (somme des dépassements de seuil) : <b>%.2f → %.2f</b> · %d corrections gardées · %d s</p>' % (R['penalite_avant'], R['penalite_apres'], sum(h['garde'] for h in historique), R['duree_s']),
     '<h2>Corrections essayées</h2><table><tr><th>Tour</th><th>Défaut</th><th>Correction</th><th>Pénalité</th><th></th></tr>']
for h in historique:
    H.append('<tr><td>%d</td><td>%s %s %s</td><td>%s</td><td>%s → %s</td><td class="%s">%s</td></tr>' % (h['tour'], h['defaut']['type'], h['defaut']['allure'], h['defaut'].get('jambe', ''), html.escape(h['correction']), h.get('avant', ''), h.get('apres', ''), 'ok' if h['garde'] else 'non', 'gardée' if h['garde'] else 'rejetée'))
H.append('</table><h2>Défauts restants</h2><table><tr><th>Mesure</th><th>Allure</th><th>Jambe</th><th>Valeur</th><th>Score</th></tr>' + ''.join(ligne(d) for d in SF['defauts']) + '</table>')
H.append('<h2>Défauts au départ</h2><table><tr><th>Mesure</th><th>Allure</th><th>Jambe</th><th>Valeur</th><th>Score</th></tr>' + ''.join(ligne(d) for d in S0['defauts']) + '</table>')
for act in ('Walk', 'Trot', 'Canter', 'Gallop'):
    if os.path.exists(os.path.join(D, 'planche_%s.jpg' % act)): H.append('<h2>%s — avant (3 rangées du haut) / après (3 du bas)</h2><img src="planche_%s.jpg">' % (act, act))
    if os.path.exists(os.path.join(D, 'lidar_%s.jpg' % act)): H.append('<h3>%s — nuages LiDAR (5 capteurs)</h3><img src="lidar_%s.jpg">' % (act, act))
open(os.path.join(D, 'rapport.html'), 'w').write('\n'.join(H))
log('== fini : pénalité %.2f -> %.2f, %d corrections gardées, %d défauts restants (%s)' % (R['penalite_avant'], R['penalite_apres'], sum(h['garde'] for h in historique), len(SF['defauts']), ', '.join(sorted(set(d['type'] for d in SF['defauts'])))))

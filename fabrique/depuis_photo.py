# Photo -> cheval animé et contrôlé, ENTIÈREMENT GRATUIT (pas de Rodin) : cheval modèle réglé (Perle) recalé sur la photo.
#   python fabrique/depuis_photo.py --photo <image|URL> --nom Etoile [--modele perle.blend] [--sortie dossier]
# Étapes : profondeur/détourage (Depth Anything, local) -> angle + recalage par la silhouette -> crinière lissée -> robe projetée ->
#          LiDAR de contrôle + corrections automatiques (+ moteur du jeu si Node/Playwright présents) -> fichier du jeu (.glb) + rapport.
# Marche sur le Mac comme sur un serveur Linux (variable BLENDER = chemin de Blender, PYTHON_IA = Python avec torch+transformers).
import os, sys, json, time, shutil, argparse, subprocess, urllib.request
ICI = os.path.dirname(os.path.abspath(__file__)); RACINE = os.path.dirname(ICI); RIG = os.path.join(RACINE, 'unreal-chevaux', 'rig')
BL = os.environ.get('BLENDER') or os.path.join(RACINE, 'outils', 'Blender.app', 'Contents', 'MacOS', 'Blender')
PYIA = os.environ.get('PYTHON_IA') or (os.path.join(RACINE, 'outils', 'mca-venv', 'bin', 'python') if os.path.exists(os.path.join(RACINE, 'outils', 'mca-venv', 'bin', 'python')) else sys.executable)
ap = argparse.ArgumentParser(); ap.add_argument('--photo', required=True); ap.add_argument('--nom', default='Cheval')
ap.add_argument('--modele', default=os.environ.get('MODELE_CHEVAL', os.path.join(RIG, 'perle-b24.blend'))); ap.add_argument('--sortie')
a = ap.parse_args()
slug = ''.join(c if c.isalnum() else '-' for c in a.nom.lower()).strip('-')[:40] or 'cheval'
D = os.path.abspath(a.sortie or os.path.join(ICI, 'travaux', time.strftime('%Y%m%d-%H%M%S-') + slug + '-photo')); os.makedirs(D, exist_ok=True)
J = open(os.path.join(D, 'journal.txt'), 'a')
def log(*x): s = ' '.join(map(str, x)); print(s, flush=True); J.write(s + '\n'); J.flush()
def blender(script, *args, env=None):
    cmd = [BL, '-b', '--factory-startup', '--python-exit-code', '1', '-P', os.path.join(RIG, script), '--'] + [str(x) for x in args]
    p = subprocess.run(cmd, cwd=RIG, env=dict(os.environ, **(env or {})), capture_output=True, text=True)
    for l in p.stdout.splitlines():
        if l.startswith('['): log('   ', l[:240])
    if p.returncode: raise SystemExit('%s a échoué :\n%s' % (script, (p.stdout + p.stderr)[-1500:]))
t0 = time.time(); log('== photo -> cheval', a.nom, time.strftime('%Y-%m-%d %H:%M'))
photo = os.path.join(D, 'photo' + (os.path.splitext(a.photo.split('?')[0])[1] or '.png'))
if a.photo.startswith('http'): urllib.request.urlretrieve(a.photo, photo)
else: shutil.copy(a.photo, photo)
log('1/6 détourage + profondeur'); r = subprocess.run([PYIA, os.path.join(RIG, 'photo', 'profondeur.py'), photo, os.path.join(D, 'photo.npz')], capture_output=True, text=True)
log('   ', (r.stdout.strip().splitlines() or ['?'])[-1]);
if r.returncode: raise SystemExit('profondeur.py a échoué : ' + r.stderr[-1500:])
log('2/6 angle + recalage par la silhouette'); blender(os.path.join('photo', 'recaler_photo.py'), a.modele, os.path.join(D, 'photo.npz'), os.path.join(D, 'recale.blend'), os.path.join(D, 'recalage'))
log('3/6 crinière lissée'); blender(os.path.join('photo', 'sans_tresses.py'), os.path.join(D, 'recale.blend'), os.path.join(D, 'lisse.blend'), env={'ITER': '250'})
log('4/6 robe depuis la photo'); blender(os.path.join('photo', 'robe_photo.py'), os.path.join(D, 'lisse.blend'), os.path.join(D, 'photo.npz'), os.path.join(D, 'recalage', 'recalage.json'), os.path.join(D, 'cheval-photo.blend'))
log('5/6 LiDAR de contrôle + corrections automatiques')
banc = '1' if shutil.which('node') and os.path.exists(os.path.join(RACINE, 'outils', 'playwright')) or os.environ.get('BANC_JEU') == '1' else '0'
r = subprocess.run([sys.executable, os.path.join(RIG, 'lidar', 'auto.py'), os.path.join(D, 'cheval-photo.blend'), os.path.join(D, 'lidar'), os.path.join(D, 'cheval.blend')],
                   env=dict(os.environ, BLENDER=BL, MAX=os.environ.get('MAX', '12'), DIRECT='0', BANC_JEU=banc), capture_output=True, text=True)
for l in r.stdout.splitlines():
    if l.startswith('--') or l.startswith('==') or 'GARD' in l or 'rejet' in l: log('   ', l[:200])
if r.returncode: raise SystemExit('LiDAR a échoué : ' + (r.stdout + r.stderr)[-1500:])
log('6/6 fichier du jeu'); blender('export.py', os.path.join(D, 'cheval.blend'), os.path.join(D, 'cheval.glb'), env={'DRACO': '0', 'INFLUENCES': '8', 'CADENCE': '96', 'CADENCE_DEJA': 'Walk,Trot,Canter,Gallop', 'COULEUR': 'ACTIVE'})
rec = json.load(open(os.path.join(D, 'recalage', 'recalage.json'))); lid = json.load(open(os.path.join(D, 'lidar', 'rapport.json')))
res = {'nom': a.nom, 'dossier': D, 'glb': os.path.join(D, 'cheval.glb'), 'silhouette_photo_pct': round(100 * rec['iou_apres'], 1), 'lidar_penalite': [lid['penalite_avant'], lid['penalite_apres']],
       'corrige_seul': [c['correction'] for c in lid['corrections'] if c['garde']], 'reste': sorted(set(d['type'] for d in lid['defauts_apres'])), 'minutes': round((time.time() - t0) / 60, 1)}
json.dump(res, open(os.path.join(D, 'resultat.json'), 'w'), ensure_ascii=False, indent=1)
for f in ('recale.blend', 'lisse.blend', 'cheval-photo.blend', 'photo.npz'):
    if os.path.exists(os.path.join(D, f)) and os.environ.get('GARDER') != '1': os.remove(os.path.join(D, f))
log('== fini en %.1f min' % res['minutes']); print(json.dumps(res, ensure_ascii=False))

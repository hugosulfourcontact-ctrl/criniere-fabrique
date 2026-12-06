# Chaîne complète en une commande (sans interface, sans serveur) : Rodin (+ photo) -> cheval préparé, animé, scanné au LiDAR,
# corrigé tout seul, exporté pour le jeu et contrôlé dans le moteur du jeu. Utilisable par une IA locale, un cron ou un serveur.
#   outils/mca-venv/bin/python fabrique/chaine.py --rodin <rodin.zip|.glb> [--photo <image>] [--nom Perle]
#   outils/mca-venv/bin/python fabrique/chaine.py --photo <image> [--nom Perle]     (photo seule : Rodin par l'API, clé dans outils/rodin_api_key.txt)
#   outils/mca-venv/bin/python fabrique/chaine.py --reprendre <id_du_travail>          (reprend là où ça s'est arrêté)
#   outils/mca-venv/bin/python fabrique/chaine.py --blend <cheval.blend> --depuis lidar  (part d'un cheval déjà préparé)
# Sortie : fabrique/travaux/<id>/ (etat.json, cheval.glb, lidar/rapport.html…) ; code de retour 0 si tout est fait, 1 sinon.
# Le résumé final (JSON sur la dernière ligne) dit ce qui a été corrigé seul et ce qui reste : c'est ce que lit une IA superviseuse.
import os, sys, json, time, shutil, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import etapes
ap = argparse.ArgumentParser(); ap.add_argument('--rodin'); ap.add_argument('--photo'); ap.add_argument('--nom', default='Cheval')
ap.add_argument('--reprendre'); ap.add_argument('--blend'); ap.add_argument('--depuis'); ap.add_argument('--jusqua')
a = ap.parse_args(); T = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'travaux')
if a.reprendre: t = etapes.Travail(os.path.join(T, a.reprendre))
else:
    slug = ''.join(c if c.isalnum() else '-' for c in a.nom.lower()).strip('-')[:40] or 'cheval'
    tid = time.strftime('%Y%m%d-%H%M%S-') + slug
    t = etapes.Travail(os.path.join(T, tid)); os.makedirs(t.chemin('entree'), exist_ok=True); t.creer(a.nom, 'cheval')
    if a.photo: shutil.copy(a.photo, t.chemin('entree', 'photo' + os.path.splitext(a.photo)[1].lower()))
    if a.rodin: shutil.copy(a.rodin, t.chemin('entree', 'rodin' + os.path.splitext(a.rodin)[1].lower()))
    elif a.photo and not a.blend:
        # mode « photo seule » (validé par Hugo le 02/12 : API Rodin « si il le faut ») : Rodin par l'API officielle (fabrique/rodin_api.py) ;
        # le modèle obtenu n'a pas de squelette : l'étape « modèle » lui pose celui de Perle automatiquement (unreal-chevaux/rig/squelette_auto.py)
        import subprocess
        print('[chaîne] photo seule : génération Rodin par l\'API…', flush=True)
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rodin_api.py'), a.photo, t.chemin('entree', 'rodin.glb')])
        if r.returncode:
            print(json.dumps({'travail': os.path.basename(t.dossier), 'statut': 'arrêté', 'echec': {'etape': 'rodin', 'message': 'génération Rodin par l\'API impossible (voir le message au-dessus)'}}, ensure_ascii=False)); sys.exit(1)
    if a.blend:
        shutil.copy(a.blend, t.chemin('cheval.blend')); t.etat['blend'] = t.chemin('cheval.blend')
    if a.depuis:
        for e in t.etat['etapes']:
            if e['id'] == a.depuis: break
            e['statut'] = 'fait'; e['resume'] = 'sauté (--depuis %s)' % a.depuis
    t.sauver()
if a.jusqua:
    apres = False
    for e in t.etat['etapes']:
        if apres and e['statut'] != 'fait': e['statut'] = 'fait'; e['resume'] = 'non lancé (--jusqua %s)' % a.jusqua
        if e['id'] == a.jusqua: apres = True
    t.sauver()
print('[chaîne]', os.path.basename(t.dossier), flush=True)
import threading
fin = threading.Event()
def suivre():
    vu = {}
    while not fin.is_set():
        try:
            et = json.load(open(t.f))
            for e in et['etapes']:
                if vu.get(e['id']) != e['statut']:
                    vu[e['id']] = e['statut']; print('[%s] %s%s' % (e['statut'], e['titre'], (' — ' + e['resume']) if e['statut'] in ('fait', 'échec') and e['resume'] else ''), flush=True)
        except Exception: pass
        fin.wait(3)
th = threading.Thread(target=suivre, daemon=True); th.start()
etapes.Travail(t.dossier).lancer(); time.sleep(3.5); fin.set()
et = json.load(open(t.f)); ok = et['statut'] == 'terminé'
res = {'travail': os.path.basename(t.dossier), 'statut': et['statut'], 'etapes': {e['id']: e['statut'] for e in et['etapes']},
       'echec': next(({'etape': e['id'], 'message': e['resume']} for e in et['etapes'] if e['statut'] == 'échec'), None),
       'lidar': et.get('lidar') and {'penalite_avant': et['lidar']['penalite_avant'], 'penalite_apres': et['lidar']['penalite_apres'],
                                     'corrige_seul': [c['correction'] for c in et['lidar']['corrections'] if c['garde']],
                                     'reste': sorted(set(d['type'] for d in et['lidar']['defauts_apres']))},
       'glb': t.chemin('cheval.glb') if os.path.exists(t.chemin('cheval.glb')) else None}
print(json.dumps(res, ensure_ascii=False)); sys.exit(0 if ok else 1)

# Publie un essai dans la page « en direct » (menu-chevaux/public/direct.html) : exporte le .blend en chevaux/essai.glb (8 os, sans Draco)
# et écrit chevaux/direct.json (texte, mesures, version) ; la page recharge l'essai toute seule.
# python lidar/direct.py <essai.blend|-> "<titre>" "<ce que je fais>" ["<mesures essai>"] ["<mesures jeu>"]   ("-" = texte seul, sans export)
import os, sys, json, time, subprocess
ICI = os.path.dirname(os.path.abspath(__file__)); RIG = os.path.dirname(ICI); RACINE = os.path.dirname(os.path.dirname(RIG))
CH = os.path.join(RACINE, 'menu-chevaux', 'public', 'chevaux'); BL = os.environ.get('BLENDER') or os.path.join(RACINE, 'outils', 'Blender.app', 'Contents', 'MacOS', 'Blender')
b, titre, texte = sys.argv[1], sys.argv[2], sys.argv[3]; me = sys.argv[4] if len(sys.argv) > 4 else ''; mj = sys.argv[5] if len(sys.argv) > 5 else None
f = os.path.join(CH, 'direct.json'); d = json.load(open(f)) if os.path.exists(f) else {}
if b != '-':
    tmp = os.path.join(CH, 'essai.tmp.glb')
    subprocess.run([BL, '-b', '--factory-startup', '-P', os.path.join(RIG, 'export.py'), '--', b, tmp], cwd=RIG, check=True, capture_output=True,
                   env=dict(os.environ, DRACO='0', INFLUENCES='8', CADENCE='96', CADENCE_DEJA='Walk,Trot,Canter,Gallop', COULEUR='ACTIVE'))
    os.replace(tmp, os.path.join(CH, 'essai.glb')); d['version'] = time.time(); d['fichier'] = 'essai.glb'
d.update({'titre_essai': titre, 'texte': texte, 'mesures_essai': me}); d['maj'] = time.strftime('%H:%M:%S')
if mj is not None: d['mesures_jeu'] = mj
json.dump(d, open(f, 'w'), ensure_ascii=False, indent=1); print('[direct]', titre, '|', texte)

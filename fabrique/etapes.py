# Fabrique — les étapes de la chaîne « photo → cheval animé et vérifié ».
# Chaque étape décrit CE QUI EST FAIT et AVEC QUOI, puis appelle les vrais scripts de unreal-chevaux/rig/ (Blender sans interface).
import os, re, json, glob, shutil, struct, subprocess, time, zipfile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RIG = os.path.join(RACINE, 'unreal-chevaux', 'rig')
BL = os.environ.get('BLENDER') or os.path.join(RACINE, 'outils', 'Blender.app', 'Contents', 'MacOS', 'Blender')   # serveur Linux : BLENDER=/chemin/blender
PY = os.path.join(RACINE, 'outils', 'mca-venv', 'bin', 'python')
MUYBRIDGE = os.path.join(RACINE, 'outils', 'kaggle-mocap', 'videos-src', 'muybridge.webm')
ALLURES = [('Walk', 'Pas', 0.65, '', 'vitesse', 0.05), ('Trot', 'Trot', 0.48, 'AVG+ARD,AVD+ARG', 'vitesse', 0.05),
           ('Canter', 'Petit galop', 0.42, '', 'hauteur', 0.0), ('Gallop', 'Galop', 0.28, '', 'hauteur', 0.0)]
RODIN_NOMS = {'000003': 'Idle', '000014': 'Idle2', '000023': 'Idle3', '000013': 'Walk', '000010': 'Trot', '000009': 'TrotStop',
              '000005': 'Canter', '000004': 'RunStop', '000021': 'Gallop', '000007': 'TossHead'}

# (identifiant, titre, avec quoi, ce qui est fait)
ETAPES = [
    ('photo', 'Photo de référence', 'Ta photo',
     "La photo sert de référence visuelle : on la garde à côté du résultat pour vérifier que le cheval lui ressemble."),
    ('modele', 'Modèle 3D + squelette', 'Rodin Gen-2.5 (hyper3d.ai) : squelette Quadruped + animations Heavy Hooved',
     "Rodin transforme la photo en cheval 3D texturé, lui pose un squelette de quadrupède (37 os) et ajoute ses animations de base. "
     "Ici on lit le fichier exporté par Rodin et on vérifie qu'il contient bien un squelette et des animations."),
    ('prep', 'Préparation du modèle', 'Blender 4.2 + rodin_prep.py',
     "Soudure du maillage, allègement à 200 000 faces (les poids de peau suivent), séparation des fanons gauche/droite, "
     "renommage des animations (Repos, Pas, Trot, Galop…). Aucune correction d'angle à la main."),
    ('allures', 'Allures réalistes', 'Bibliothèque BlendSwap « Horse Rigged All Gaits » (CC0) + retarget_allures.py',
     "Les allures de Rodin cassent les jambes des chevaux lourds : on les remplace par celles de la bibliothèque, transférées os par os "
     "(rotation de chaque segment, longueur des os jamais modifiée)."),
    ('visage', 'Visage expressif', 'trouver_oeil.py + visage_rodin.py',
     "L'œil est repéré tout seul (zone la plus sombre de la texture sur la tête), puis on ajoute les os des paupières (clignements) "
     "et des oreilles, en gardant les yeux sculptés par Rodin."),
    ('vent', 'Crinière et queue dans le vent', 'masque_vent.py',
     "On marque, d'après les os qui portent la peau, les sommets de la crinière et de la queue qui ondulent dans le jeu. "
     "Aucun sommet des jambes n'est touché (sinon la peau des jambes se déforme)."),
    ('rythme', 'Rythme du vrai galop + 96 images/s', 'Vidéo de Muybridge (vrai cheval, domaine public) + decaler_jambes.py',
     "Chaque jambe garde son mouvement, mais il est décalé dans le temps pour que les sabots se posent dans l'ordre mesuré sur un vrai cheval : "
     "les deux postérieurs, puis les deux antérieurs, puis la suspension. Toutes les allures sont rééchantillonnées à 96 positions par seconde "
     "(le jeu relie les positions en ligne droite : plus il y en a, moins les sabots dérivent)."),
    ('sol', 'Sabots posés au sol', 'nettoyage_appuis.py (IK Blender + boucle fermée sur le maillage)',
     "Pour chaque allure : repérage des appuis, sabot posé exactement au sol et tenu À PLAT pendant tout l'appui (seul le boulet plie), "
     "le sol défile à la même vitesse sous les 4 sabots, raccord continu entre l'appui et le vol, arc minimal en l'air, "
     "diagonales du trot posées ensemble. L'IK vise l'articulation du sabot (précision au millimètre). Queue adoucie au galop."),
    ('lidar', 'LiDAR de contrôle + corrections automatiques', 'lidar/scan.py (5 capteurs, rayons sur le maillage déformé, mesures toutes les 3 ms) + lidar/auto.py',
     "Le cheval animé est scanné par 5 capteurs LiDAR virtuels (profils, 3/4 avant et arrière, dessous) à chaque instant des 4 allures. "
     "Le logiciel mesure seul ce qui fait faux (sabots dans le sol, jambes serrées ou croisées, tête qui pend, ventre aspiré, peau étirée, sabots qui glissent), "
     "applique la correction qui va avec (jambes écartées, sabots posés et dégagés, sabot verrouillé pendant l'appui, tête relevée, peau du ventre rattachée à la colonne), rescanne, et ne garde une correction que si le cheval va mieux sans étirer la peau. Il s'arrête quand plus rien ne dépasse les seuils. "
     "Rapport avec planches avant/après et nuages LiDAR."),
    ('banc', 'Contrôle automatique', 'banc_galop.py (grille de 10 critères de VALIDATION-ANIMATION.md)',
     "Mesures sur le maillage réellement déformé : ordre et durée des appuis, temps de suspension, glissement et enfoncement des sabots, "
     "longueur des os, angles des 14 articulations des jambes, étirement de la peau du ventre et des jambes."),
    ('analyse', 'Analyse image par image', 'Rendus Blender + images de la vidéo Muybridge',
     "Le galop est découpé en 8 phases calées sur le premier appui postérieur et mis face aux mêmes phases d'un vrai cheval, "
     "puis chaque image de la foulée est rendue de profil pour la revue."),
    ('videos', 'Vidéos 60 images/s', 'Blender EEVEE + video_allure.py + ffmpeg',
     "Rendu texturé de chaque allure, images intermédiaires interpolées (60 i/s), puis un ralenti ×4 du galop."),
    ('export', 'Fichier du jeu', 'export.py (glTF Draco, textures WebP, 96 i/s)',
     "Export du cheval pour le jeu navigateur, avec les durées réelles des foulées. Le jeu n'est pas modifié : le fichier est prêt à installer."),
    ('banc_jeu', 'Contrôle dans le moteur du jeu', 'banc_anim.js (Babylon, comme le jeu) lancé par lancer.mjs dans Chrome sans fenêtre',
     "Le fichier du jeu est rejoué milliseconde par milliseconde dans le même moteur que le jeu : glissement des sabots posés (cm/s), "
     "à-coups des os, étirement et vibration de la peau, avec les pires instants. C'est ce que verra vraiment le joueur."),
    ('rendu', 'Rendu réaliste et comparaison avec ta photo', 'Page de rendu lidar-galop (poils, mèches, lumière sous la peau, ombres fines) + rendu_final.mjs + comparer_photo.py',
     "Le cheval fabriqué est ouvert dans la page de rendu réaliste et filmé image par image (pas, trot, petit galop, galop, 30 i/s). "
     "Puis il est photographié tout autour, seul sur fond clair, et la vue la plus proche de ta photo est mise à côté avec deux notes : "
     "ressemblance de la silhouette et des couleurs."),
]

def glb_json(chemin):
    with open(chemin, 'rb') as f:
        f.read(12); l, _ = struct.unpack('<II', f.read(8)); return json.loads(f.read(l))

class Travail:
    def __init__(self, dossier):
        self.dossier = dossier; self.f = os.path.join(dossier, 'etat.json')
        self.etat = json.load(open(self.f)) if os.path.exists(self.f) else None

    def creer(self, nom, famille):
        self.etat = {'nom': nom, 'famille': famille, 'cree': time.time(), 'statut': 'nouveau', 'etapes': [
            {'id': i, 'titre': t, 'outil': o, 'description': d, 'statut': 'en attente', 'debut': None, 'fin': None, 'journal': '', 'sorties': [], 'resume': ''}
            for i, t, o, d in ETAPES]}
        self.sauver()

    def sauver(self):
        tmp = self.f + '.tmp'; json.dump(self.etat, open(tmp, 'w'), ensure_ascii=False, indent=1); os.replace(tmp, self.f)

    def etape(self, i): return [e for e in self.etat['etapes'] if e['id'] == i][0]

    def chemin(self, *p): return os.path.join(self.dossier, *p)

    def log(self, e, txt):
        e['journal'] = (e['journal'] + txt)[-6000:]; self.sauver()

    def blender(self, e, script, *args, env=None):
        cmd = [BL, '-b', '--factory-startup', '--python-exit-code', '1', '-P', os.path.join(RIG, script), '--'] + [str(a) for a in args]
        envf = dict(os.environ, **(env or {}))
        self.log(e, '$ blender %s %s\n' % (script, ' '.join(os.path.basename(str(a)) for a in args)))
        p = subprocess.Popen(cmd, cwd=RIG, env=envf, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        utile = []
        for ligne in p.stdout:
            if ligne.startswith('[') or 'Traceback' in ligne or 'Error' in ligne and 'Vertex not in group' not in ligne:
                utile.append(ligne); self.log(e, ligne)
        p.wait()
        if p.returncode: raise RuntimeError('%s a échoué (code %d)' % (script, p.returncode))
        return ''.join(utile)

    def sortie(self, e, chemin, legende):
        e['sorties'].append({'fichier': os.path.relpath(chemin, self.dossier), 'legende': legende}); self.sauver()

    # ------------------------------------------------------------------ étapes
    def e_photo(self, e):
        photos = glob.glob(self.chemin('entree', 'photo.*'))
        if photos: self.sortie(e, photos[0], 'Photo de référence'); e['resume'] = 'Photo reçue.'
        else: e['resume'] = "Pas de photo : on continue sans référence visuelle."

    def e_modele(self, e):
        src = (glob.glob(self.chemin('entree', 'rodin.*')) or [None])[0]
        if not src:
            raise RuntimeError("Il manque le fichier Rodin. Génère le cheval sur hyper3d.ai depuis ta photo (Gen-2.5 High), onglet squelette : "
                               "Quadruped, animations Heavy Hooved (Idle, Walk, Run, Gallop, Idle 2, Idle 3, Run Stop, Toss Head, Trot, Trot Stop), "
                               "export .glb, Download, puis dépose le .zip ici.")
        glb = src
        if src.endswith('.zip'):
            d = self.chemin('rodin'); os.makedirs(d, exist_ok=True)
            with zipfile.ZipFile(src) as z: z.extractall(d)
            cand = glob.glob(os.path.join(d, '**', '*pbr*.glb'), recursive=True) or glob.glob(os.path.join(d, '**', '*.glb'), recursive=True)
            if not cand: raise RuntimeError('Aucun .glb dans le zip Rodin.')
            glb = cand[0]
        j = glb_json(glb); anims = [a.get('name', '') for a in j.get('animations', [])]
        if not j.get('skins'):
            # pas de squelette (API Rodin, générateur local…) : pose automatique du squelette, des poids et des animations de Perle
            modele = os.environ.get('MODELE_SQUELETTE', os.path.join(RIG, 'perle-b18.blend'))
            self.etat['blend'] = self.chemin('cheval.blend'); self.sauver()
            out = self.blender(e, 'squelette_auto.py', modele, glb, self.etat['blend'])
            self.etat['squelette_auto'] = True; self.sauver()
            e['resume'] = 'Modèle sans squelette : squelette, poids de peau et animations de Perle posés automatiquement. ' + ' '.join(l for l in out.splitlines() if l.startswith('[peau]') or l.startswith('[jambes]'))
            return
        nums = [re.findall(r'(\d{6})', a)[0] for a in anims if re.findall(r'(\d{6})', a)]
        carte = {n: RODIN_NOMS[n] for n in nums if n in RODIN_NOMS}
        if 'Gallop' not in carte.values(): raise RuntimeError("Le fichier Rodin n'a pas l'animation de galop (Heavy Hooved 000021).")
        nv = sum(j['accessors'][p['attributes']['POSITION']]['count'] for m in j['meshes'] for p in m['primitives'])
        self.etat['glb'] = glb; self.etat['carte'] = ','.join('%s=%s' % kv for kv in carte.items()); self.sauver()
        e['resume'] = '%d sommets, squelette présent, %d animations Rodin reconnues : %s.' % (nv, len(carte), ', '.join(carte.values()))

    def e_prep(self, e):
        if self.etat.get('squelette_auto'): e['resume'] = 'déjà fait par la pose automatique du squelette (repris de Perle)'; return
        self.etat['blend'] = self.chemin('cheval.blend'); self.sauver()
        out = self.blender(e, 'rodin_prep.py', self.etat['glb'], self.etat['blend'], 'Cheval', self.etat['carte'], env={'PLIE': '1', 'BRAS': '1', 'LISSE_ART': '0'})
        m = re.search(r'\[maillage\] (\d+) sommets (\d+) faces', out); e['resume'] = ('%s sommets, %s faces après allègement.' % m.groups()) if m else 'Préparé.'

    def e_allures(self, e):
        if self.etat.get('squelette_auto'): e['resume'] = 'déjà fait par la pose automatique du squelette (repris de Perle)'; return
        self.blender(e, 'retarget_allures.py', self.etat['blend'], 'allures_blendswap.npz'); e['resume'] = 'Pas, trot, petit galop et galop transférés sans échelle d\'os.'

    def e_visage(self, e):
        if self.etat.get('squelette_auto'): e['resume'] = 'déjà fait par la pose automatique du squelette (repris de Perle)'; return
        f = self.chemin('oeil.txt'); self.blender(e, 'trouver_oeil.py', self.etat['blend'], f); oeil = open(f).read().strip()
        out = self.blender(e, 'visage_rodin.py', self.etat['blend'], oeil)
        e['resume'] = 'Œil trouvé en (%s) ; paupières et oreilles ajoutées.' % oeil

    def e_vent(self, e):
        if self.etat.get('squelette_auto'): e['resume'] = 'déjà fait par la pose automatique du squelette (repris de Perle)'; return
        out = self.blender(e, 'masque_vent.py', self.etat['blend']); m = re.search(r'crinière (\d+) queue (\d+) sommets de jambe actifs (\d+)', out)
        e['resume'] = ('Crinière %s sommets, queue %s, jambes %s.' % m.groups()) if m else 'Masque calculé.'
        if m and m.group(3) != '0': raise RuntimeError('Des sommets de jambe sont dans le vent : refusé.')

    def e_rythme(self, e):
        if self.etat.get('squelette_auto'): e['resume'] = 'déjà fait par la pose automatique du squelette (repris de Perle)'; return
        for act, nb, dec in (('Walk', 160, ''), ('Trot', 80, ''), ('Canter', 68, ''), ('Gallop', 40, 'ARD=-0.07,AVG=0.03,AVD=-0.10')):
            self.blender(e, 'decaler_jambes.py', self.etat['blend'], act, act + '96', nb, dec, env={'FPS': '96'})
            self.blender(e, 'renommer_action.py', self.etat['blend'], act + '96', act)
        e['resume'] = 'Galop recalé (postérieurs, antérieurs, suspension) ; les 4 allures passent à 96 positions par seconde (galop : 40 par foulée).'

    def e_sol(self, e):
        if self.etat.get('squelette_auto'): e['resume'] = 'déjà fait par la pose automatique du squelette (repris de Perle)'; return
        res = []
        for act, nom, am, sync, det, leve in ALLURES:
            out = self.blender(e, 'nettoyage_appuis.py', self.etat['blend'], act, act + 'Sol', env={'APPUI_MAX': str(am), 'SYNC': sync, 'DETECT': det, 'LEVE': str(leve)})
            self.blender(e, 'renommer_action.py', self.etat['blend'], act + 'Sol', act)
            m = re.search(r'\[meilleur\] erreur max ([\d.]+)', out); res.append('%s %s %%H' % (nom, m.group(1) if m else '?'))
        self.blender(e, 'queue_douce.py', self.etat['blend'], 'Gallop', 0.35)
        e['resume'] = 'Écart max sabot/cible : ' + ', '.join(res) + '.'

    def e_lidar(self, e):
        d = self.chemin('lidar'); fin = self.chemin('cheval-lidar.blend')
        self.log(e, '$ python lidar/auto.py cheval.blend lidar/\n')
        p = subprocess.Popen([PY, os.path.join(RIG, 'lidar', 'auto.py'), self.etat['blend'], d, fin], cwd=RIG, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, MAX=os.environ.get('MAX', '16'), DIRECT='0'))
        for ligne in p.stdout:
            if not ligne.startswith('    [scan]'): self.log(e, ligne)
        p.wait()
        if p.returncode: raise RuntimeError('Le LiDAR de contrôle a échoué (code %d).' % p.returncode)
        shutil.copy(fin, self.etat['blend'])
        R = json.load(open(os.path.join(d, 'rapport.json')))
        self.sortie(e, os.path.join(d, 'rapport.html'), 'Rapport du LiDAR : corrections, défauts restants, planches avant/après, nuages de points')
        self.etat['lidar'] = {'corrections': R['corrections'], 'defauts_apres': R['defauts_apres'], 'penalite_avant': R['penalite_avant'], 'penalite_apres': R['penalite_apres']}; self.sauver()
        noms = {'Walk': 'pas', 'Trot': 'trot', 'Canter': 'petit galop', 'Gallop': 'galop'}
        for act in ('Gallop', 'Canter', 'Trot', 'Walk'):
            for quand in ('avant', 'apres'):
                f = os.path.join(d, 'videos', '%s-%s.mp4' % (act, quand))
                if os.path.exists(f): self.sortie(e, f, 'Vidéo 5 angles, %s, %s correction' % (noms[act], 'avant' if quand == 'avant' else 'après'))
            f = os.path.join(d, 'nuages', 'lidar_%s.json' % act)
            if os.path.exists(f): self.sortie(e, f, 'Nuage LiDAR animé (%s)' % noms[act])
        gardees = [h['correction'] for h in R['corrections'] if h['garde']]
        reste = sorted(set(x['type'] for x in R['defauts_apres']))
        e['resume'] = 'Pénalité %.1f → %.1f. Corrigé seul : %s. Reste à surveiller : %s.' % (R['penalite_avant'], R['penalite_apres'], '; '.join(gardees) or 'rien', ', '.join(reste) or 'rien')

    def e_banc(self, e):
        lignes, ok_total = [], 0
        for act, nom, *_ in ALLURES:
            d = self.chemin('banc', act); self.blender(e, os.path.join('banc', 'banc_galop.py'), self.etat['blend'], act, d, nom)
            R = json.load(open(os.path.join(d, 'banc.json'))); P = R['portes']
            ok = sum(1 for k, v in P.items() if isinstance(v, str) and v.startswith('PASS'))
            gl = max(v['glissement_%L'] for v in R['pieds'].values())
            lignes.append({'allure': nom, 'portes_ok': ok, 'ordre': R['ordre'], 'appui_%': {k: v['appui_%'] for k, v in R['pieds'].items()},
                           'suspension_%': R['suspension_%'], 'glissement_max_%L': gl, 'os_etires_%': R['longueur_os_erreur_max_%'],
                           'peau_ventre_p99': R['peau_ventre']['p99'], 'peau_jambes_p99': R['peau_jambes']['p99']})
        self.etat['mesures'] = lignes; self.sauver()
        json.dump(lignes, open(self.chemin('mesures.json'), 'w'), ensure_ascii=False, indent=1); self.sortie(e, self.chemin('mesures.json'), 'Fiche de mesures')
        e['resume'] = ' · '.join('%s : %d/10, susp. %s %%, gliss. %s %%L, os %s %%' % (l['allure'], l['portes_ok'], l['suspension_%'], l['glissement_max_%L'], l['os_etires_%']) for l in lignes)

    def e_analyse(self, e):
        d = self.chemin('analyse'); os.makedirs(d, exist_ok=True)
        if os.path.exists(MUYBRIDGE):
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', MUYBRIDGE, '-vf', 'fps=15', os.path.join(d, 'm%03d.png')], check=True)
        self.blender(e, os.path.join('banc', 'rendu_profil.py') if os.path.exists(os.path.join(RIG, 'banc', 'rendu_profil.py')) else os.path.join('qa', 'rendu_profil.py'),
                     self.etat['blend'], os.path.join(d, 'foulee'), 'Gallop', 1)
        out = os.path.join(d, 'galop-vs-vrai-cheval.jpg')
        subprocess.run([PY, os.path.join(RACINE, 'fabrique', 'planche_reference.py'), self.chemin('banc', 'Gallop'), d, out], check=True)
        self.sortie(e, out, 'Galop face au vrai cheval (mêmes phases)')
        fl = os.path.join(d, 'foulee-complete.jpg')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-pattern_type', 'glob', '-i', os.path.join(d, 'foulee', 'p*.png'), '-vf', 'scale=320:-1,tile=5x4', '-frames:v', '1', '-update', '1', fl], check=True)
        self.sortie(e, fl, 'Toutes les images de la foulée de galop (profil)')
        e['resume'] = 'Planche de comparaison et foulée complète prêtes pour la revue.'

    def e_videos(self, e):
        d = self.chemin('videos'); os.makedirs(d, exist_ok=True); liste = []
        for act, nom, *_ in ALLURES:
            f = os.path.join(d, act + '.mp4'); self.blender(e, os.path.join('banc', 'video_allure.py'), self.etat['blend'], act, f, env={'FPS': '60'}); liste.append(f)
        f = os.path.join(d, 'Gallop-ralenti.mp4'); self.blender(e, os.path.join('banc', 'video_allure.py'), self.etat['blend'], 'Gallop', f, 2, 'profil', env={'RALENTI': '4'}); liste.append(f)
        lst = os.path.join(d, 'liste.txt'); open(lst, 'w').write(''.join("file '%s'\n" % os.path.basename(x) for x in liste))
        tout = os.path.join(d, 'toutes-les-allures.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', tout], check=True, cwd=d)
        self.sortie(e, tout, 'Pas, trot, petit galop, galop, puis ralenti du galop (60 i/s)')
        e['resume'] = '%d vidéos rendues.' % len(liste)

    def e_export(self, e):
        f = self.chemin('cheval.glb')
        self.blender(e, 'export.py', self.etat['blend'], f, env={'COULEUR': 'ACTIVE', 'CADENCE': '96', 'CADENCE_DEJA': 'Walk,Trot,Canter,Gallop', 'INFLUENCES': '8', 'DRACO': '0'})   # 8 os par sommet (sinon la peau du poitrail s'étire), sans Draco (Babylon y perd les 8 os)
        self.sortie(e, f, 'Cheval pour le jeu (.glb)'); e['resume'] = 'Fichier du jeu : %.1f Mo.' % (os.path.getsize(f) / 1e6)

    def e_banc_jeu(self, e):
        out = os.path.abspath(self.chemin('banc-jeu.json'))
        cmd = ['node', os.path.join(RACINE, 'lidar-galop', 'banc', 'lancer.mjs'), '--glb', os.path.relpath(os.path.abspath(self.chemin('cheval.glb')), RACINE),
               '--actions', 'Walk,Trot,Canter,Gallop', '--out', out]
        self.log(e, '$ node lancer.mjs --glb cheval.glb --actions Walk,Trot,Canter,Gallop\n')
        r = subprocess.run(cmd, cwd=RACINE, capture_output=True, text=True, timeout=600); self.log(e, (r.stdout + r.stderr)[-2000:])
        if r.returncode or not os.path.exists(out): raise RuntimeError('Le contrôle navigateur a échoué (code %d).' % r.returncode)
        R = json.load(open(out)); noms = dict((a, n) for a, n, *_ in ALLURES); lignes = []
        for act, rap in R.items():
            if not isinstance(rap, dict) or 'sabots' not in rap: continue
            lignes.append({'allure': noms.get(act, act), 'glissement_moyen_cm_s': rap['sabots']['glissement_moyen_cm_s'], 'glissement_max_cm_s': rap['sabots']['glissement_max_cm_s'],
                           'acoups': rap['os']['acoups'], 'peau_p999': rap['peau'].get('etirement_p999'), 'verdict': rap.get('verdict', [])})
        self.etat['mesures_jeu'] = lignes; self.sauver(); self.sortie(e, out, 'Rapport du contrôle dans le moteur du jeu (JSON)')
        e['resume'] = ' · '.join('%s : sabots %s cm/s, %s à-coups, peau ×%s' % (l['allure'], l['glissement_moyen_cm_s'], l['acoups'], l['peau_p999']) for l in lignes)

    def e_rendu(self, e):
        d = os.path.abspath(self.chemin('rendu')); os.makedirs(d, exist_ok=True)
        cmd = ['node', os.path.join(RACINE, 'fabrique', 'rendu_final.mjs'), '--glb', os.path.relpath(os.path.abspath(self.chemin('cheval.glb')), RACINE), '--out', d]
        self.log(e, '$ node rendu_final.mjs --glb cheval.glb\n')
        r = subprocess.run(cmd, cwd=RACINE, capture_output=True, text=True, timeout=1800); self.log(e, (r.stdout + r.stderr)[-1500:])
        if r.returncode: raise RuntimeError('Le rendu final a échoué (code %d).' % r.returncode)
        video = os.path.join(d, 'rendu.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', os.path.join(d, 'images', 'i%04d.jpg'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-vf', 'scale=1280:-2', video], check=True)
        self.sortie(e, video, 'Rendu réaliste : pas, trot, petit galop, galop (30 i/s)')
        photos = glob.glob(self.chemin('entree', 'photo.*'))
        if photos:
            cj = os.path.join(d, 'comparaison.jpg'); js = os.path.join(d, 'comparaison.json')
            subprocess.run([PY, os.path.join(RACINE, 'fabrique', 'comparer_photo.py'), os.path.abspath(photos[0]), d, cj, js], check=True)
            m = json.load(open(js))['meilleure']
            jr = os.path.join(d, 'apparence.json')
            r2 = subprocess.run([PY, os.path.join(RACINE, 'fabrique', 'ressemblance.py'), os.path.abspath(photos[0]), d, jr], capture_output=True, text=True)
            if r2.returncode == 0 and os.path.exists(jr): m['apparence'] = json.load(open(jr))['meilleure']['apparence']
            self.etat['ressemblance'] = m; self.sauver()
            self.sortie(e, cj, 'Ta photo et la vue du rendu la plus proche')
            e['resume'] = ('Rendu filmé. Ressemblance avec ta photo : silhouette %d %%, couleurs %d %%%s (vue %s). Indicateurs seulement : '
                           "ils se trompent encore d'angle sur une photo stylisée, le jugement reste visuel.") % (100 * m['silhouette'], 100 * m['couleurs'],
                           (', apparence (DINOv2) %d %%' % (100 * m['apparence'])) if 'apparence' in m else '', m['vue'])
        else: e['resume'] = 'Rendu filmé (pas de photo : comparaison sautée).'

    def lancer(self):
        self.etat['statut'] = 'en cours'; self.sauver()
        for e in self.etat['etapes']:
            if e['statut'] == 'fait': continue
            e['statut'] = 'en cours'; e['debut'] = time.time(); e['journal'] = ''; e['sorties'] = []; self.sauver()
            try:
                getattr(self, 'e_' + e['id'])(e); e['statut'] = 'fait'
            except Exception as x:
                e['statut'] = 'échec'; e['resume'] = str(x); e['fin'] = time.time(); self.etat['statut'] = 'arrêté'; self.sauver(); return
            e['fin'] = time.time(); self.sauver()
        self.etat['statut'] = 'terminé'; self.sauver()

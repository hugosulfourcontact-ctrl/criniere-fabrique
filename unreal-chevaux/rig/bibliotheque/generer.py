# Bibliothèque d'animations : une fiche par allure (source, licence, traitement, mesures du banc, verdicts).
# python3 bibliotheque/generer.py <prefixe_banc>   (ex. perle5 -> lit banc/sorties/perle5_<Allure>/banc.json)
import json, sys, os
pre = sys.argv[1] if len(sys.argv) > 1 else 'perle5'
SRC = {'Walk': ('Pas', 0.65, 'vitesse'), 'Trot': ('Trot', 0.48, 'vitesse + diagonales synchronisées'), 'Canter': ('Petit galop', 0.42, 'hauteur'), 'Gallop': ('Galop', 0.36, 'hauteur')}
lib = {'squelette': 'Rodin Quadruped (37 os) + Paup.G/D, Ear.L/R', 'cheval_de_reference': 'Perle (Rodin 6cce50dd)', 'chaine': 'unreal-chevaux/rig/chaine_cheval.sh', 'animations': []}
for act, (nom, am, det) in SRC.items():
    p = f'banc/sorties/{pre}_{act}/banc.json'
    if not os.path.exists(p): continue
    R = json.load(open(p))
    lib['animations'].append({
        'action': act, 'nom': nom, 'images': R['images'], 'fps': R['fps'],
        'source': 'BlendSwap #28627 « Horse Rigged All Gaits »', 'licence': 'CC0',
        'traitement': f'retarget_allures.py (rotations par segment, sans échelle) + nettoyage_appuis.py (appui max {am}, détection {det})',
        'mesures': {'ordre_des_poses': R['ordre'], 'appui_%': {k: v['appui_%'] for k, v in R['pieds'].items()}, 'suspension_%': R['suspension_%'],
                    'glissement_max_%L': max(v['glissement_%L'] for v in R['pieds'].values()), 'enfoncement_max_%L': max(v['penetration_%L'] for v in R['pieds'].values()),
                    'os_etires_max_%': R['longueur_os_erreur_max_%'], 'peau_ventre_p99': R['peau_ventre']['p99'], 'peau_jambes_p99': R['peau_jambes']['p99']},
        'portes': {k: v for k, v in R['portes'].items() if isinstance(v, str)},
        'validation_visuelle_hugo': 'EN ATTENTE'})
for a in [('Idle', 'Repos'), ('Idle2', 'Repos 2'), ('Idle3', 'Repos 3'), ('TossHead', 'Secoue la tête'), ('TrotStop', 'Arrêt du trot'), ('RunStop', 'Arrêt du galop')]:
    lib['animations'].append({'action': a[0], 'nom': a[1], 'source': 'Rodin Heavy Hooved', 'licence': 'compte Rodin Creator de Hugo', 'traitement': 'aucun (brut)', 'validation_visuelle_hugo': 'EN ATTENTE'})
json.dump(lib, open('bibliotheque/animations.json', 'w'), indent=1, ensure_ascii=False); print(len(lib['animations']), 'animations')

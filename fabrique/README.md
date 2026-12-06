# Fabrique — photo → cheval animé et vérifié

**Lancer** : `outils/mca-venv/bin/python fabrique/serveur.py` puis ouvrir http://localhost:8790 (ou preview « fabrique » dans l'app Claude).

**Utiliser** : nom du cheval → dépose la photo → dépose le .zip exporté par Rodin (squelette Quadruped + animations Heavy Hooved) → **Fabriquer**.
Chaque étape s'affiche avec : ce qui est fait, avec quel outil, la durée, le résultat, les images/vidéos et le journal technique.

**Étapes (famille cheval)** : photo · modèle Rodin vérifié · préparation (rodin_prep) · allures BlendSwap CC0 · visage (œil repéré tout seul) ·
vent crinière/queue · rythme du vrai galop (Muybridge) · sabots au sol · contrôle automatique (banc, 10 critères) · analyse image par image
face au vrai cheval · vidéos 60 i/s · fichier du jeu (.glb, 48 i/s).

**Durée mesurée** (Perle, 01/12/2026) : 5 min 15 s, dont 4 min 20 de vidéos.

**Limites honnêtes**
- L'étape Rodin se fait encore à la main sur hyper3d.ai (2 min). Automatique avec une clé API Rodin (payante, accord de Hugo requis).
- Seule la famille « cheval » est prête. Une nouvelle famille = squelette standard + bibliothèque de mouvements (une seule fois).
- Le fichier produit n'est pas installé dans le jeu automatiquement.
- Les fabrications sont dans `fabrique/travaux/` (hors git).

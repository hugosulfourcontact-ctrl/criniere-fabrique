# Crinière d'Or — Fabrique

Photo d'un cheval → cheval 3D animé (pas, trot, petit galop, galop), contrôlé par un « LiDAR » virtuel qui corrige seul les défauts.
Tout tourne gratuitement sur les ordinateurs de GitHub (dépôt public = minutes illimitées).

**Lancer** : déposer la photo sur le site https://criniere-fabrique.hugosulfour-contact.workers.dev (relevé toutes les 5 min, aucun secret : preuve OIDC GitHub), ou déposer `commandes/<id>.json` = `{"photo": "commandes/photos/<fichier>", "nom": "<Nom>"}`, ou Actions → « Fabrique photo -> cheval » → Run workflow.
**Résultat** : release `fabrication-<id>` (cheval.glb, rapport LiDAR, planches, journal).

Outils : Blender 4.2 (sans écran), Depth Anything V2 (profondeur), scripts Python de ce dépôt. Allures sources : « Horse Rigged All Gaits » (BlendSwap, CC0).

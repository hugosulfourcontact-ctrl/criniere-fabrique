# Vidéos de contrôle sous 5 angles + nuages LiDAR pour le visualiseur web.
#  - lit les images de qa/planches.py (N instants x 5 angles par allure) et fait une vidéo mosaïque par allure (3 x 2, étiquettes),
#    2 cycles bouclés à 12 i/s (ralenti : on voit chaque instant) ;
#  - convertit les nuages lidar_<allure>.npz en lidar_<allure>.json (allégés) pour la page de la Fabrique.
# python lidar/videos.py <dossier_planches> <dossier_sortie> [suffixe]   puis   python lidar/videos.py --nuages <dossier_scan> <dossier_sortie>
import os, sys, glob, json, subprocess, tempfile
from PIL import Image, ImageDraw
ANG = [('profil_g', 'profil gauche'), ('profil_d', 'profil droit'), ('avant34', '3/4 avant'), ('arriere34', '3/4 arrière'), ('ventre', 'ventre (ras du sol)')]
NOMS = {'Walk': 'Pas', 'Trot': 'Trot', 'Canter': 'Petit galop', 'Gallop': 'Galop'}
if sys.argv[1] == '--nuages':
    import numpy as np
    src, out = sys.argv[2], sys.argv[3]; os.makedirs(out, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, 'lidar_*.npz'))):
        z = np.load(f); images = []
        for k in z.files:
            p = z[k].astype(float); p = p[::2]
            images.append([[round(float(a), 3), round(float(b), 3), round(float(c), 3), int(d)] for a, b, c, d, *_ in p])
        json.dump({'capteurs': [a[1] for a in ANG[:4]] + ['dessous'], 'images': images}, open(os.path.join(out, os.path.basename(f).replace('.npz', '.json')), 'w'))
        print('[nuage]', os.path.basename(f), len(images), 'images', sum(len(i) for i in images) // max(1, len(images)), 'points/image')
    sys.exit()
src, out = sys.argv[1], sys.argv[2]; suf = sys.argv[3] if len(sys.argv) > 3 else ''; os.makedirs(out, exist_ok=True)
for act, nom in NOMS.items():
    fs = sorted(glob.glob(os.path.join(src, '%s_profil_g_*.png' % act)))
    if not fs: continue
    n = len(fs); tmp = tempfile.mkdtemp()
    for k in range(n):
        ims = [Image.open(os.path.join(src, '%s_%s_%02d.png' % (act, a, k))).convert('RGB') for a, _ in ANG]
        w, h = ims[0].size; o = Image.new('RGB', (w * 3, h * 2), (24, 20, 16)); d = ImageDraw.Draw(o)
        for i, (im, (_, lab)) in enumerate(zip(ims, ANG)):
            x, y = (i % 3) * w, (i // 3) * h; o.paste(im, (x, y)); d.text((x + 8, y + 6), lab, fill=(40, 30, 20))
        x, y = 2 * w, h; d.text((x + 20, y + 30), '%s%s' % (nom, (' — ' + suf) if suf else ''), fill=(230, 200, 140))
        d.text((x + 20, y + 55), 'instant %d / %d de la foulée' % (k + 1, n), fill=(200, 190, 170))
        o.save(os.path.join(tmp, 'i%04d.png' % k))
        o.save(os.path.join(tmp, 'i%04d.png' % (k + n)))
    v = os.path.join(out, '%s%s.mp4' % (act, ('-' + suf) if suf else ''))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '12', '-i', os.path.join(tmp, 'i%04d.png'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2', v], check=True)
    print('[vidéo]', v)

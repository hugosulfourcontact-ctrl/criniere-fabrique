# Planche « vrai cheval / notre galop » : 8 phases calées (images de la vidéo Muybridge vs rendus de profil du banc).
# python planche_reference.py <dossier_banc_Gallop> <dossier_analyse_avec_m###.png> <sortie.jpg>
import sys, os, glob
from PIL import Image, ImageDraw, ImageFont, ImageOps
banc, ana, out = sys.argv[1:4]
F = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 16)
W, H = 300, 212; lignes = []
m = sorted(glob.glob(os.path.join(ana, 'm*.png')))
if len(m) > 100: lignes.append(('Vrai cheval (Muybridge, une foulée)', [m[75 + 3 * i] for i in range(8)], True))
lignes.append(('Notre galop (mêmes phases)', [os.path.join(banc, 'profil_%d.png' % i) for i in range(8)], False))
sh = Image.new('RGB', (W * 8, (H + 24) * len(lignes)), 'white'); d = ImageDraw.Draw(sh)
for r, (t, fs, vrai) in enumerate(lignes):
    y = r * (H + 24); d.text((6, y + 3), t, font=F, fill='black')
    for i, f in enumerate(fs):
        im = Image.open(f).convert('RGB')
        im = im.crop((0, 60, im.width, im.height - 40)) if vrai else ImageOps.mirror(im)
        sh.paste(im.resize((W, H)), (i * W, y + 24))
sh.save(out, quality=88)

# Planche comparative du banc : une ligne par candidat, 8 phases calées, même vue.
# python planche_banc.py <vue> <sortie.jpg> <dossier_candidat1> [<dossier_candidat2> ...]   (python avec Pillow)
import sys, os, json
from PIL import Image, ImageDraw, ImageFont
F = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 15)
vue, out, ds = sys.argv[1], sys.argv[2], sys.argv[3:]
s = 0.42; rows = []
for d in ds:
    R = json.load(open(os.path.join(d, 'banc.json'))); ims = [Image.open(os.path.join(d, '%s_%d.png' % (vue, i))).convert('RGB') for i in range(8)]
    w, h = int(ims[0].width * s), int(ims[0].height * s); r = Image.new('RGB', (w * 8, h + 22), 'white')
    for i, im in enumerate(ims): r.paste(im.resize((w, h)), (i * w, 22))
    P = R['portes']; ok = sum(1 for k, v in P.items() if isinstance(v, str) and v.startswith('PASS'))
    ImageDraw.Draw(r).text((6, 5), '%s  |  portes PASS : %d/10  |  suspension %s %%  |  os étirés max %s %%' % (R['etiquette'], ok, R['suspension_%'], R['longueur_os_erreur_max_%']), fill='black', font=F)
    rows.append(r)
sh = Image.new('RGB', (rows[0].width, sum(r.height for r in rows)), 'white'); y = 0
for r in rows: sh.paste(r, (0, y)); y += r.height
sh.save(out, quality=88); print(out, sh.size)

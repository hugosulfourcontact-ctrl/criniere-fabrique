# Comparaison rendu / photo : parmi les vues du rendu final, trouve celle dont la silhouette ressemble le plus à la photo
# (cheval détouré : pixels différents du fond, mis à la même taille), et compare aussi les couleurs du cheval.
# Sortie : planche côte à côte + scores (silhouette IoU 0..1, couleurs 0..1).
# python comparer_photo.py <photo> <dossier_vues> <sortie.jpg> <sortie.json>
import sys, glob, json, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
photo, dvues, out, outj = sys.argv[1:5]
def masque(im):
    a = np.asarray(im.convert('RGB')).astype(np.float32)
    # fond = couleur lissée à grande échelle (supporte un léger dégradé) ; cheval = pixels qui s'en écartent nettement
    from PIL import ImageFilter
    flou = np.asarray(im.convert('RGB').resize((16, 9)).resize((im.width, im.height), Image.BILINEAR)).astype(np.float32)
    bord = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)])
    fond_c = np.median(bord, 0)
    d1 = np.linalg.norm(a - fond_c, axis=2); d2 = np.linalg.norm(a - flou, axis=2)
    m = (d1 > 38) & (d2 > 22)
    # garde le plus grand amas (le cheval)
    try:
        from scipy import ndimage
        lab, n = ndimage.label(m)
        if n > 1: m = lab == (np.bincount(lab.ravel())[1:].argmax() + 1)
    except Exception: pass
    ys, xs = np.where(m)
    if len(xs) < 50: return None, None
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    return m[y0:y1 + 1, x0:x1 + 1], a[y0:y1 + 1, x0:x1 + 1]
def norm(m, rgb, S=160):
    h, w = m.shape; k = S / max(h, w); W, H = max(1, int(w * k)), max(1, int(h * k))
    mm = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((W, H))) > 127
    cc = np.asarray(Image.fromarray(rgb.astype(np.uint8)).resize((W, H))).astype(np.float32)
    M = np.zeros((S, S), bool); C = np.zeros((S, S, 3)); oy, ox = (S - H) // 2, (S - W) // 2
    M[oy:oy + H, ox:ox + W] = mm; C[oy:oy + H, ox:ox + W] = cc; return M, C
def hist(M, C):
    px = C[M]; h, _ = np.histogramdd(px, bins=(8, 8, 8), range=((0, 256),) * 3); h = h.ravel(); return h / max(h.sum(), 1)
mp, cp = masque(Image.open(photo)); Mp, Cp = norm(mp, cp); Hp = hist(Mp, Cp)
res = []
for f in sorted(glob.glob(os.path.join(dvues, 'vue_*.png'))):
    m, c = masque(Image.open(f))
    if m is None: continue
    best = 0
    for flip in (False, True):
        M, C = norm(m[:, ::-1] if flip else m, c[:, ::-1] if flip else c)
        iou = (M & Mp).sum() / max((M | Mp).sum(), 1); best = max(best, iou)
    col = float(np.minimum(hist(*norm(m, c)), Hp).sum())
    res.append({'vue': os.path.basename(f), 'silhouette': round(float(best), 3), 'couleurs': round(col, 3)})
res.sort(key=lambda r: -(r['silhouette'] * 0.7 + r['couleurs'] * 0.3)); top = res[0]
F = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 22)
a = Image.open(photo).convert('RGB'); b = Image.open(os.path.join(dvues, top['vue'])).convert('RGB')
H = 520; a = a.resize((int(a.width * H / a.height), H)); b = b.resize((int(b.width * H / b.height), H))
sh = Image.new('RGB', (a.width + b.width, H + 40), 'white'); sh.paste(a, (0, 40)); sh.paste(b, (a.width, 40)); d = ImageDraw.Draw(sh)
d.text((10, 8), 'Ta photo', font=F, fill='black')
d.text((a.width + 10, 8), 'Rendu (vue la plus proche) — silhouette %.0f %%, couleurs %.0f %%' % (100 * top['silhouette'], 100 * top['couleurs']), font=F, fill='black')
sh.save(out, quality=88); json.dump({'meilleure': top, 'toutes': res}, open(outj, 'w'), ensure_ascii=False, indent=1)
print('[comparaison]', top)

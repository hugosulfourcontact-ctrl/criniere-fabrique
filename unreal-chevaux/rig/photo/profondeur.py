# Photo -> détourage + profondeur (Depth Anything V2, local, déjà en cache) -> photo/<sortie>.npz {masque, disparite, couleur}
#   outils/mca-venv/bin/python unreal-chevaux/rig/photo/profondeur.py <photo> <sortie.npz>
import sys, numpy as np, torch
from PIL import Image
from transformers import pipeline
from scipy import ndimage
src, out = sys.argv[1], sys.argv[2]
im0 = Image.open(src); alpha = np.asarray(im0.convert('RGBA'))[:, :, 3] if 'A' in im0.getbands() else None
im = im0.convert('RGB'); a = np.asarray(im).astype(np.float32) / 255
# fond = couleur médiane des bords ; cheval = pixels qui s'en écartent, plus grande composante, trous bouchés
bord = np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)]); fond = np.median(bord, 0)
ecart = np.linalg.norm(a - fond, axis=2); m = ecart > 0.06
m = ndimage.binary_opening(m, iterations=2); lab, nb = ndimage.label(m)
if nb: tailles = ndimage.sum(m, lab, range(1, nb + 1)); m = lab == (1 + int(np.argmax(tailles)))
m = ndimage.binary_fill_holes(ndimage.binary_closing(m, iterations=3))
if alpha is not None and (alpha < 128).mean() > 0.05: m = ndimage.binary_fill_holes(alpha > 128)      # image détourée (transparence) : on la prend telle quelle
pipe = pipeline('depth-estimation', model='depth-anything/Depth-Anything-V2-Small-hf', device='mps' if torch.backends.mps.is_available() else 'cpu')
d = np.asarray(pipe(im)['predicted_depth'], dtype=np.float32)
if d.shape != m.shape: d = np.asarray(Image.fromarray(d).resize(im.size, Image.BILINEAR), dtype=np.float32)
d = (d - d[m].min()) / max(np.ptp(d[m]), 1e-6)          # disparité relative (grand = proche)
np.savez_compressed(out, masque=m, disparite=d, couleur=(a * 255).astype(np.uint8))
Image.fromarray((np.where(m, d, 0) * 255).astype(np.uint8)).save(out.replace('.npz', '_profondeur.png'))
print('[photo] %dx%d, cheval %.0f %% de l\'image, disparité %.2f..%.2f' % (im.size[0], im.size[1], 100 * m.mean(), d[m].min(), d[m].max()))

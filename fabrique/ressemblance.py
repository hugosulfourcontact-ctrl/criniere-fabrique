# Ressemblance d'apparence rendu / photo avec un réseau de vision (DINO ViT-B/16, facebook/dinov2-small, en cache local) :
# chaque image est réduite à une « empreinte » (vecteur de caractéristiques), comparée par similarité cosinus (0..1).
# Le cheval est d'abord détouré et centré sur fond uni (même traitement pour la photo et le rendu).
# python ressemblance.py <photo> <dossier_vues> <sortie.json>
import sys, os, glob, json, numpy as np, torch
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transformers import AutoModel as ViTModel
photo, dvues, outj = sys.argv[1:4]
def detoure(path):
    im = Image.open(path).convert('RGB'); a = np.asarray(im).astype(np.float32)
    bord = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)]); f = np.median(bord, 0)
    m = np.linalg.norm(a - f, axis=2) > 30; ys, xs = np.where(m)
    if len(xs) < 50: return im
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max(); c = a[y0:y1 + 1, x0:x1 + 1].copy(); mm = m[y0:y1 + 1, x0:x1 + 1]
    c[~mm] = 240; h, w = mm.shape; S = max(h, w); can = np.full((S, S, 3), 240, np.float32); can[(S - h) // 2:(S - h) // 2 + h, (S - w) // 2:(S - w) // 2 + w] = c
    return Image.fromarray(can.astype(np.uint8))
mod = ViTModel.from_pretrained('facebook/dinov2-small', local_files_only=False).eval()
@torch.no_grad()
def emb(im):
    x = np.asarray(im.convert('RGB').resize((224, 224), Image.BICUBIC)).astype(np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]; x = torch.tensor(x, dtype=torch.float32).permute(2, 0, 1)[None]
    o = mod(pixel_values=x); v = torch.cat([o.last_hidden_state[:, 0], o.last_hidden_state[:, 1:].mean(1)], 1)[0]
    return (v / v.norm()).numpy()
ep = emb(detoure(photo)); epf = emb(detoure(photo).transpose(Image.FLIP_LEFT_RIGHT))
res = []
for f in sorted(glob.glob(os.path.join(dvues, 'vue_*.png'))):
    e = emb(detoure(f)); s = max(float(e @ ep), float(e @ epf)); res.append({'vue': os.path.basename(f), 'apparence': round(s, 3)})
res.sort(key=lambda r: -r['apparence'])
json.dump({'meilleure': res[0], 'toutes': res}, open(outj, 'w'), ensure_ascii=False, indent=1); print('[ressemblance]', res[:3])

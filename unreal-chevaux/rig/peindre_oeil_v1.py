# Peint un œil de cheval en haute résolution, dans le style de l'image de référence (peinture douce, regard tendre).
# Repère : x vers le nez (coin interne), y vers le haut ; demi-largeur de l'ouverture = 1 ; l'image couvre [-E, E].
# python3 peindre_oeil.py <sortie.png> <r,g,b robe sRGB> <r,g,b iris sRGB>
import sys, math, zlib, struct
import numpy as np
A_ = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
OUT = A_[0]
ROBE = np.array([float(v) for v in A_[1].split(',')]) if len(A_) > 1 else np.array((0.07, 0.055, 0.05))
IRIS = np.array([float(v) for v in A_[2].split(',')]) if len(A_) > 2 else np.array((0.62, 0.36, 0.12))
N = 1024; E = 2.4
ax = np.linspace(-E, E, N)
X, Y = np.meshgrid(ax, -ax)                      # ligne 0 = haut de l'image
rng = np.random.default_rng(4)
def ss(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def blend(base, col, a): return base * (1 - a[..., None]) + np.asarray(col)[None, None] * a[..., None] if np.ndim(col) == 1 else base * (1 - a[..., None]) + col * a[..., None]

# ---- forme en amande : coin interne (x>0) plus bas et pointu, coin externe arrondi ----
xc = np.clip(X, -1, 1)
haut = 0.47 * (1 - xc ** 2) ** 0.75 + 0.05 * xc + 0.0          # paupière supérieure
bas = -0.30 * (1 - xc ** 2) ** 1.2 - 0.08 * xc                    # paupière inférieure
dedans = (np.abs(X) < 1) & (Y < haut) & (Y > bas)
dist_bord = np.minimum(haut - Y, Y - bas)                          # distance verticale au bord (dans l'ouverture)

# ---- peau autour : robe + doux modelé (orbite, pli, pommette) ----
R = np.hypot(X / 1.15, Y / 1.0)
img = np.zeros((N, N, 3)) + ROBE
lum = 1.0
lum += 0.25 * np.exp(-((Y - haut - 0.55) ** 2) / 0.06) * ss(1.45, 0.8, np.abs(X))          # arcade éclairée
lum -= 0.30 * np.exp(-((Y - haut - 0.22) ** 2) / 0.006) * ss(1.25, 0.6, np.abs(X))  # pli de paupière (creux)
lum += 0.20 * np.exp(-((Y - haut - 0.30) ** 2) / 0.01) * ss(1.2, 0.5, np.abs(X))    # bourrelet au-dessus du pli
lum += 0.18 * np.exp(-((Y - bas + 0.22) ** 2) / 0.015) * ss(1.2, 0.4, np.abs(X))    # coussinet sous l'œil
lum -= 0.22 * np.exp(-((R - 1.55) ** 2) / 0.05)                                       # contour d'orbite
lum += 0.06 * rng.normal(0, 1, (N, N)).cumsum(1)[:, ::-1][:, :N] * 0 + 0.012 * np.sin(Y * 55 + X * 9) * ss(1.9, 1.2, R)  # grain de poil
img = img * lum[..., None] + (ROBE * 1.5)[None, None] * np.clip(lum - 1, 0, None)[..., None] * 2.0
# poils courts orientés (texture de robe)
for _ in range(2500):
    x0, y0 = rng.uniform(-E, E, 2)
    if np.hypot(x0, y0) < 0.9: continue
    L = rng.uniform(0.05, 0.14); a_ = math.atan2(y0, x0) * 0.2 - 2.6 + rng.normal(0, 0.15)
    for k in range(10):
        px = int((x0 + math.cos(a_) * L * k / 10 + E) / (2 * E) * N); py = int((E - (y0 + math.sin(a_) * L * k / 10)) / (2 * E) * N)
        if 0 <= px < N and 0 <= py < N: img[py, px] *= 1.25 if rng.random() < 0.5 else 0.8

# ---- globe : iris doré qui s'illumine vers le bas, limbe sombre, pupille ovale, ombre de la paupière ----
cx, cy = 0.02, -0.03
ri = np.hypot(X - cx, (Y - cy) * 1.02)
th = np.arctan2(Y - cy, X - cx)
fond = np.array((0.10, 0.06, 0.045))                                   # coins de l'œil (peu de blanc chez le cheval)
oeil = np.zeros_like(img) + fond
iris_r = 0.6
t = np.clip(ri / iris_r, 0, 1)
fibres = 0.85 + 0.15 * np.sin(th * 70 + np.sin(th * 9) * 3) * np.sin(t * 14)
chaud = IRIS[None, None] * (0.55 + 0.65 * ss(0.3, -0.5, Y - cy))[..., None]                   # lumière qui traverse le bas de l'iris
chaud = chaud * fibres[..., None]
chaud = blend(chaud, IRIS * 0.25, ss(0.72, 1.0, t))                  # limbe plus sombre
oeil = blend(oeil, chaud, (ri < iris_r).astype(float))
pup = ((X - cx) / 0.25) ** 2 + ((Y - cy - 0.02) / 0.115) ** 2
oeil = blend(oeil, np.array((0.012, 0.008, 0.008)), ss(1.25, 0.8, pup))
# granules sombres au bord haut de la pupille
for gx in ():
    g = ((X - cx - gx) / 0.08) ** 2 + ((Y - cy - 0.13) / 0.05) ** 2
    oeil = blend(oeil, np.array((0.03, 0.02, 0.015)), ss(1.2, 0.7, g))
# ombre portée de la paupière supérieure + des cils
ombre = ss(0.0, 0.42, haut - Y)
oeil = oeil * (0.25 + 0.75 * ombre)[..., None]
# humidité : reflet principal doux + petit reflet secondaire + liseré humide en bas
for (rx, ry, rr, k) in ((-0.22, 0.17, 0.085, 1.0), (0.26, -0.15, 0.035, 0.55)):
    d = np.hypot(X - rx, (Y - ry) * 1.2) / rr
    oeil = blend(oeil, np.array((1.0, 0.98, 0.95)), k * ss(1.0, 0.55, d))
oeil = blend(oeil, np.array((0.9, 0.85, 0.8)), 0.35 * np.exp(-((Y - bas - 0.035) ** 2) / 0.0004) * ss(0.95, 0.7, np.abs(X)))
img = np.where(dedans[..., None], oeil, img)

# ---- bords de paupières : liseré sombre épais en haut, plus fin en bas, coin interne rosé sombre ----
def ligne(img, yc, ep, col, force=1.0, xmax=1.02):
    a = np.exp(-((Y - yc) ** 2) / (ep ** 2)) * ss(xmax + 0.06, xmax - 0.1, np.abs(X)) * force
    return blend(img, col, np.clip(a, 0, 1))
img = ligne(img, haut + 0.02, 0.045, np.array((0.015, 0.01, 0.01)))
img = ligne(img, bas - 0.01, 0.022, np.array((0.03, 0.02, 0.018)), 0.9)
img = ligne(img, bas - 0.045, 0.018, ROBE * 2.2, 0.5)                 # bord de paupière inférieure éclairé
ci = np.hypot(X - 0.98, (Y + 0.12) * 1.4)
img = blend(img, np.array((0.09, 0.05, 0.045)), 0.7 * ss(0.14, 0.05, ci))   # caroncule

# ---- cils : longs, fins, recourbés vers le haut et l'extérieur ----
cils = np.zeros((N, N))
for k in range(34):
    u = rng.uniform(-0.95, 0.85)
    y0 = 0.47 * (1 - u ** 2) ** 0.75 + 0.05 * u
    L = (0.38 + 0.28 * (1 - abs(u + 0.25))) * rng.uniform(0.8, 1.1)
    ang0 = math.pi / 2 + 0.35 + (-u) * 0.55 + rng.normal(0, 0.06)
    x, y = u, y0 + 0.01
    for s_ in range(40):
        f = s_ / 39
        ang = ang0 - 0.9 * f ** 1.5 * (1 if u > -0.2 else -0.4)
        x += math.cos(ang) * L / 40; y += math.sin(ang) * L / 40
        px = (x + E) / (2 * E) * N; py = (E - y) / (2 * E) * N
        w = 3.6 * (1 - f) + 0.8
        x0, x1 = int(px - w), int(px + w) + 1; y0_, y1 = int(py - w), int(py + w) + 1
        if 0 <= x0 and x1 < N and 0 <= y0_ and y1 < N:
            yy, xx = np.mgrid[y0_:y1, x0:x1]
            cils[y0_:y1, x0:x1] = np.maximum(cils[y0_:y1, x0:x1], np.clip(1 - np.hypot(xx - px, yy - py) / w, 0, 1))
img = blend(img, np.array((0.012, 0.009, 0.008)), cils * 0.95)

# ---- transparence : opaque sur l'œil et autour, fondu doux vers la robe ----
alpha = ss(2.0, 1.35, np.hypot(X / 1.1, (Y - 0.1) / 0.95))
alpha = np.maximum(alpha, cils)
img = np.clip(img, 0, 1)
rgba = (np.concatenate([img, alpha[..., None]], 2) * 255).astype(np.uint8)
def png(path, a):
    h, w, _ = a.shape; raw = b''.join(b'\x00' + a[i].tobytes() for i in range(h))
    def ch(t, d): c = struct.pack('>I', len(d)) + t + d; return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw, 6)) + ch(b'IEND', b''))
png(OUT, rgba)
print('[œil peint]', OUT)

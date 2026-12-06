# Fabrique — serveur local : http://localhost:8790
# Dépose une photo + le fichier Rodin, appuie sur « Fabriquer », suis chaque étape en direct.
# Lancement : outils/mca-venv/bin/python fabrique/serveur.py   (ou preview « fabrique » dans .claude/launch.json)
import os, json, time, threading, re, mimetypes, shutil
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
import etapes

ICI = os.path.dirname(os.path.abspath(__file__))
TRAVAUX = os.path.join(ICI, 'travaux'); os.makedirs(TRAVAUX, exist_ok=True)
VERROU = threading.Lock()          # un seul travail Blender à la fois (la machine a 24 Go)

def slug(s): return re.sub(r'[^a-z0-9-]+', '-', s.lower()).strip('-')[:40] or 'cheval'

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def envoyer(self, code, corps, type_='application/json; charset=utf-8'):
        b = corps if isinstance(corps, bytes) else json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type', type_); self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); p = unquote(u.path)
        if p in ('/', '/index.html'):
            return self.envoyer(200, open(os.path.join(ICI, 'index.html'), 'rb').read(), 'text/html; charset=utf-8')
        if p == '/api/travaux':
            l = []
            for d in sorted(os.listdir(TRAVAUX), reverse=True):
                t = etapes.Travail(os.path.join(TRAVAUX, d))
                if t.etat: l.append({'id': d, 'nom': t.etat['nom'], 'statut': t.etat['statut'], 'cree': t.etat['cree']})
            return self.envoyer(200, l)
        m = re.match(r'^/api/travail/([\w-]+)$', p)
        if m:
            t = etapes.Travail(os.path.join(TRAVAUX, m.group(1)))
            return self.envoyer(200, t.etat) if t.etat else self.envoyer(404, {'erreur': 'inconnu'})
        m = re.match(r'^/travaux/([\w-]+)/(.+)$', p)
        if m:
            f = os.path.realpath(os.path.join(TRAVAUX, m.group(1), m.group(2)))
            if f.startswith(os.path.realpath(TRAVAUX)) and os.path.isfile(f):
                return self.envoi_fichier(f)
        self.envoyer(404, {'erreur': 'introuvable'})

    def envoi_fichier(self, f):
        taille = os.path.getsize(f); t = mimetypes.guess_type(f)[0] or 'application/octet-stream'
        rng = self.headers.get('Range')
        if rng and (m := re.match(r'bytes=(\d+)-(\d*)', rng)):           # lecture vidéo dans le navigateur
            a = int(m.group(1)); b = int(m.group(2) or taille - 1); b = min(b, taille - 1)
            self.send_response(206); self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, taille))
            self.send_header('Content-Type', t); self.send_header('Content-Length', str(b - a + 1)); self.send_header('Accept-Ranges', 'bytes'); self.end_headers()
            with open(f, 'rb') as fh: fh.seek(a); self.wfile.write(fh.read(b - a + 1))
            return
        self.send_response(200); self.send_header('Content-Type', t); self.send_header('Content-Length', str(taille)); self.send_header('Accept-Ranges', 'bytes'); self.end_headers()
        with open(f, 'rb') as fh: shutil.copyfileobj(fh, self.wfile)

    def do_POST(self):
        u = urlparse(self.path); p = u.path; q = parse_qs(u.query)
        n = int(self.headers.get('Content-Length') or 0)
        if p == '/api/nouveau':
            d = json.loads(self.rfile.read(n) or b'{}'); nom = d.get('nom') or 'Cheval'
            tid = time.strftime('%Y%m%d-%H%M%S-') + slug(nom); t = etapes.Travail(os.path.join(TRAVAUX, tid))
            os.makedirs(t.chemin('entree'), exist_ok=True); t.creer(nom, d.get('famille', 'cheval'))
            return self.envoyer(200, {'id': tid})
        m = re.match(r'^/api/televerser/([\w-]+)$', p)
        if m:
            t = etapes.Travail(os.path.join(TRAVAUX, m.group(1)))
            quoi = q.get('quoi', [''])[0]; ext = os.path.splitext(q.get('nom', [''])[0])[1].lower()
            if quoi not in ('photo', 'rodin') or not t.etat: return self.envoyer(400, {'erreur': 'demande invalide'})
            if quoi == 'rodin' and ext not in ('.zip', '.glb'): return self.envoyer(400, {'erreur': 'il faut le .zip ou le .glb exporté par Rodin'})
            f = t.chemin('entree', quoi + ext)
            with open(f, 'wb') as fh:
                reste = n
                while reste > 0:
                    b = self.rfile.read(min(reste, 1 << 20)); fh.write(b); reste -= len(b)
            return self.envoyer(200, {'ok': True, 'taille': os.path.getsize(f)})
        m = re.match(r'^/api/lancer/([\w-]+)$', p)
        if m:
            t = etapes.Travail(os.path.join(TRAVAUX, m.group(1)))
            if not t.etat: return self.envoyer(404, {'erreur': 'inconnu'})
            if t.etat['statut'] == 'en cours': return self.envoyer(200, {'ok': True})
            for e in t.etat['etapes']:
                if e['statut'] == 'échec': e['statut'] = 'en attente'
            t.etat['statut'] = 'en file'; t.sauver()
            def tourner():
                with VERROU: etapes.Travail(t.dossier).lancer()
            threading.Thread(target=tourner, daemon=True).start()
            return self.envoyer(200, {'ok': True})
        self.envoyer(404, {'erreur': 'introuvable'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8790'))
    print('Fabrique : http://localhost:%d' % port, flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), H).serve_forever()

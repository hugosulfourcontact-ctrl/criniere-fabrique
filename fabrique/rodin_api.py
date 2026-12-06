# Utilisé seulement si besoin (Hugo, 02/12 : « utilise api rodin si il le faut »).
# Rodin par l'API officielle (docs.hyper3d.ai, lue le 02/12/2026) : photo -> modèle 3D (.glb), sans navigateur.
#   python fabrique/rodin_api.py <photo> <sortie.glb>     env : RODIN_TIER (Gen-2.5-High), RODIN_QUALITE (high)
# Clé : variable RODIN_API_KEY, ou fichier outils/rodin_api_key.txt (hors git). Hugo la crée sur https://hyper3d.ai/workspace/api-dashboard ;
# ce script ne l'affiche jamais. Coût annoncé : 0,5 crédit (Gen-2.5). Accès « Basic » (offre Creator) : seulement Gen-2.5-Low / Extreme-Low ;
# « Full » (Business, Unlimited) pour Medium et plus. Squelette Quadruped et animations Heavy Hooved : PAS d'API documentée -> le .glb
# obtenu n'a pas de squelette ; la Fabrique le signale (prochaine étape : poser le squelette de Perle automatiquement).
import os, sys, json, time, mimetypes, uuid, urllib.request, urllib.error
API = 'https://api.hyper3d.com/api/v2'
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def cle():
    k = os.environ.get('RODIN_API_KEY')
    f = os.path.join(RACINE, 'outils', 'rodin_api_key.txt')
    if not k and os.path.exists(f): k = open(f).read().strip()
    if not k: raise SystemExit("Pas de clé API Rodin : Hugo doit en créer une sur https://hyper3d.ai/workspace/api-dashboard et la coller dans "
                               "outils/rodin_api_key.txt (fichier hors git), ou la mettre dans la variable RODIN_API_KEY.")
    return k
def requete(chemin, corps=None, multipart=None):
    h = {'Authorization': 'Bearer ' + cle()}
    if multipart:
        b = uuid.uuid4().hex; morceaux = []
        for nom, val in multipart:
            if isinstance(val, tuple):
                fn, data = val; morceaux.append(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (b, nom, fn, mimetypes.guess_type(fn)[0] or 'application/octet-stream')).encode() + data + b'\r\n')
            else: morceaux.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, nom, val)).encode())
        data = b''.join(morceaux) + ('--%s--\r\n' % b).encode(); h['Content-Type'] = 'multipart/form-data; boundary=' + b
    else: data = json.dumps(corps or {}).encode(); h['Content-Type'] = 'application/json'
    r = urllib.request.Request(API + chemin, data=data, headers=h, method='POST')
    try:
        with urllib.request.urlopen(r, timeout=120) as rep: return json.loads(rep.read())
    except urllib.error.HTTPError as e: return {'error': 'HTTP %d' % e.code, 'message': e.read()[:300].decode('utf-8', 'replace'), 'retry': e.headers.get('Retry-After')}
if __name__ == '__main__':
    photo, sortie = sys.argv[1], sys.argv[2]
    tier = os.environ.get('RODIN_TIER', 'Gen-2.5-High')
    R = requete('/rodin', multipart=[('images', (os.path.basename(photo), open(photo, 'rb').read())), ('tier', tier), ('geometry_file_format', 'glb'),
                                     ('quality', os.environ.get('RODIN_QUALITE', 'high'))])
    if R.get('error') or not R.get('uuid'):
        msg = '%s %s' % (R.get('error', ''), R.get('message', ''))
        if 'PLAN_TOO_LOW' in msg: msg += " — l'offre de Hugo ne permet pas %s par l'API : essayer RODIN_TIER=Gen-2.5-Low, ou passer à un accès « Full »." % tier
        raise SystemExit('Rodin a refusé la demande : ' + msg)
    print('[rodin] envoyé, tâche %s, crédits %s' % (R['uuid'], R.get('consumed')), flush=True)
    cle_suivi = R['jobs']['subscription_key']; t0 = time.time(); attente = 5
    while True:
        time.sleep(attente); attente = min(30, attente * 1.5)
        S = requete('/status', {'subscription_key': cle_suivi}); etats = [j.get('status') for j in S.get('jobs', [])]
        print('[rodin] %s (%d s)' % (','.join(map(str, etats)) or S.get('error'), time.time() - t0), flush=True)
        if etats and all(e == 'Done' for e in etats): break
        if 'Failed' in etats: raise SystemExit('Rodin : génération échouée.')
        if time.time() - t0 > 1200: raise SystemExit('Rodin : pas de résultat après 20 min.')
    L = requete('/download', {'task_uuid': R['uuid']}).get('list', [])
    glb = [x for x in L if x.get('name', '').endswith('.glb')]
    if not glb: raise SystemExit('Rodin : pas de .glb dans le résultat (%s).' % [x.get('name') for x in L])
    urllib.request.urlretrieve(glb[0]['url'], sortie); print('[rodin] modèle téléchargé :', sortie, os.path.getsize(sortie), 'octets')

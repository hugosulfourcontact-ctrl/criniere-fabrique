// Rendu final d'un cheval fabriqué dans la page de rendu réaliste (lidar-galop/index.html?glb=...) :
//  - vidéo des allures (Chrome sans fenêtre, enregistrement de la page) ;
//  - 72 vues autour du cheval au repos (24 angles x 3 hauteurs), pour la comparaison avec la photo (faite ensuite par comparer_photo.py).
// node fabrique/rendu_final.mjs --glb <chemin relatif au projet> --out <dossier>
import fs from 'node:fs'; import path from 'node:path';
import { ouvrir } from '../lidar-galop/banc/lancer.mjs';
const arg = n => { const i = process.argv.indexOf('--' + n); return i > 0 ? process.argv[i + 1] : null; };
const glb = arg('glb'), out = path.resolve(arg('out') || '.'); fs.mkdirSync(out, { recursive: true });
const ctx = await ouvrir();
try {
  const context = await ctx.nav.newContext({ viewport: { width: 1280, height: 720 } });
  const page = await context.newPage(); const erreurs = []; page.on('pageerror', e => erreurs.push(String(e)));
  await page.goto(`${ctx.base}/lidar-galop/index.html?glb=/${glb.replace(/^\//, '')}`);
  await page.waitForFunction(() => window.__perle && window.__perle.cam && window.__perle.body, null, { timeout: 240000 });
  await page.waitForTimeout(4000);
  await page.evaluate(() => { const s = document.getElementById('suivi'); if (s && s.checked) s.click(); });
  // vidéo IMAGE PAR IMAGE : la page est mise en temps fixe (1/30 s par image), on calcule une image puis on la photographie.
  // La vitesse du mouvement est donc exacte, même si la capture est lente.
  await page.evaluate(() => { const e = BABYLON.EngineStore.LastCreatedEngine; e.stopRenderLoop(); e.getDeltaTime = () => 1000 / 30;
    window.__image = n => { for (let i = 0; i < n; i++) window.__perle.scene.render(); }; });
  const dimg = path.join(out, 'images'); fs.mkdirSync(dimg, { recursive: true }); let n = 0;
  const canvas = await page.$('canvas');
  const PLAN = [['Walk', 60], ['Trot', 60], ['Canter', 60], ['Gallop', 90]];
  for (const [g, nb] of PLAN) {
    await page.click('#g-' + g); await page.evaluate(() => window.__image(60));        // 2 s de mise en régime
    for (let i = 0; i < nb; i++) { await page.evaluate(() => window.__image(1)); await canvas.screenshot({ path: path.join(dimg, `i${String(n++).padStart(4, '0')}.jpg`), type: 'jpeg', quality: 88 }); }
  }
  // vues fixes au repos, tout autour du cheval
  await page.click('#g-Idle'); await page.evaluate(() => window.__image(90));
  // studio pour la comparaison : la page est rechargée avec ?studio=1 (fond uni, sans décor, ni brouillard, ni vignette, ni étiquettes)
  await page.goto(`${ctx.base}/lidar-galop/index.html?studio=1&glb=/${glb.replace(/^\//, '')}`);
  await page.waitForFunction(() => window.__perle && window.__perle.cam && window.__perle.body, null, { timeout: 240000 });
  await page.waitForTimeout(3000);
  await page.evaluate(() => { const e = BABYLON.EngineStore.LastCreatedEngine; e.stopRenderLoop(); e.getDeltaTime = () => 1000 / 30;
    window.__image = n => { for (let i = 0; i < n; i++) window.__perle.scene.render(); }; });
  await page.click('#g-Idle'); await page.evaluate(() => window.__image(90));
  await page.evaluate(() => { const P = window.__perle, body = P.body; body.refreshBoundingInfo(true);
    const bb = body.getBoundingInfo().boundingBox; P.cam.target = bb.centerWorld.clone(); P.cam.radius = bb.extendSizeWorld.length() * 2.3; P.cam.beta = 1.42; window.__image(3); });
  const canvas2 = await page.$('canvas');
  const a0 = await page.evaluate(() => window.__perle.cam.alpha);
  const vues = [];
  // recherche d'angle fine : tous les 15° autour du cheval, à 3 hauteurs de caméra (72 vues)
  let k = 0;
  for (const beta of [1.25, 1.42, 1.6]) for (let i = 0; i < 24; i++) {
    const a = a0 + i * Math.PI / 12;
    await page.evaluate(([x, b]) => { window.__perle.cam.alpha = x; window.__perle.cam.beta = b; window.__image(2); }, [a, beta]);
    const f = path.join(out, `vue_${String(k++).padStart(2, '0')}.png`);
    await canvas2.screenshot({ path: f }); vues.push(f);
  }
  await context.close();
  fs.writeFileSync(path.join(out, 'rendu.json'), JSON.stringify({ glb, vues: vues.map(v => path.basename(v)), images: n, images_par_s: 30, plan: PLAN, erreurs }, null, 1));
  console.log('[rendu final]', vues.length, 'vues,', n, 'images vidéo (30 i/s), erreurs page :', erreurs.length);
} finally { await ctx.fermer(); }

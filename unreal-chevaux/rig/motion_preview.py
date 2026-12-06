"""Read-only motion inspection. Blender:
Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P motion_preview.py -- input.blend output_dir
Optional action names after output_dir (defaults Walk Trot Canter Gallop).
No writes to source, no export or deployment of game assets.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

HTML = r'''<!doctype html>
<html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crinière d'Or — aperçu des mouvements</title>
<style>
*{box-sizing:border-box}body{font:15px system-ui;background:#172027;color:#e5edf0;margin:0;padding:16px}main{max-width:1100px;margin:auto}h1{font-size:23px;margin:0 0 8px}p{color:#bacbd2}label{display:inline-block;margin:8px 10px 8px 0}button,select{background:#263a43;color:#fff;border:1px solid #68808c;padding:8px;border-radius:6px}input[type=range]{width:100%;accent-color:#e4b46c}canvas{width:100%;height:auto;background:#10181d;border:1px solid #344952;border-radius:8px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}small{color:#b4c3ce}.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px}.panel h2{font-size:14px;margin:8px 0}.legend{color:#b4c3ce;font-size:13px}</style>
<main><h1>Crinière d'Or — laboratoire de mouvement</h1>
<p>Positions évaluées par Blender, sans approximation anatomique. Chaque vue utilise les mêmes données 3D.</p>
<div id="meta"></div><label>Action <select id="action"></select></label><button id="play">Lecture</button>
<label>Vitesse <select id="speed"><option value="1">1×</option><option value=".5">0,5×</option><option value=".25">0,25×</option></select></label>
<label>Os <select id="bone"></select></label><label><input id="names" type="checkbox"> Noms</label>
<input id="frame" type="range" min="0" value="0" step="1"><div id="time"></div>
<div class="panels"><div class="panel"><h2>Profil — Y / Z</h2><canvas id="side" width="600" height="420"></canvas></div>
<div class="panel"><h2>Face — X / Z</h2><canvas id="front" width="600" height="420"></canvas></div>
<div class="panel"><h2>Dessus — X / Y</h2><canvas id="top" width="600" height="420"></canvas></div></div>
<p class="legend">Bleu : côté gauche • Orange : côté droit • Gris : autres os • Jaune : os sélectionné. Les projections sont orthographiques et gardent la même échelle pendant l'action.</p>
<pre id="details"></pre><small id="hash"></small></main>
<script id="data" type="application/json">__MOTION_JSON__</script>
<script>
"use strict";
const D=JSON.parse(document.getElementById("data").textContent), $=id=>document.getElementById(id);
const select=$("action"), bone=$("bone"), slider=$("frame"), play=$("play");
for(const a of D.actions) select.add(new Option(a.name,a.name));
bone.add(new Option("Aucun","")); for(const b of D.bones) bone.add(new Option(b.name,b.name));
$("meta").textContent=D.source+" · "+D.armature+" · "+D.fps.toFixed(3)+" images/s · "+D.bones.length+" os"+(D.demo?" · DONNÉES FICTIVES":"");
$("hash").textContent="SHA-256 du fichier source : "+D.source_sha256;
let a, idx=0, running=false, started=0, base=0, bounds=[], generation=0;
const views=[["side",1,2],["front",0,2],["top",0,1]];
function reset(){
 a=D.actions.find(x=>x.name===select.value);idx=0;running=false;generation++;play.textContent="Lecture";
 slider.max=a.frames.length-1;slider.value=0;
 bounds=views.map(([,u,v])=>{
  let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
  for(const f of a.frames) for(const b of f.bones) for(const p of [b.slice(0,3),b.slice(3,6)]) {
   xmin=Math.min(xmin,p[u]);xmax=Math.max(xmax,p[u]);ymin=Math.min(ymin,p[v]);ymax=Math.max(ymax,p[v]);
  }return [xmin,xmax,ymin,ymax];
 });draw();
}
function draw(){
 const f=a.frames[idx];slider.value=idx;
 $("time").textContent="Image Blender "+f.frame+" · "+((f.frame-a.frames[0].frame)/D.fps).toFixed(3)+" s · "+(idx+1)+"/"+a.frames.length;
 views.forEach(([id,u,v],k)=>{
  const canvas=$(id),ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height;
  const [xmin,xmax,ymin,ymax]=bounds[k], scale=Math.min((w-70)/Math.max(xmax-xmin,.000001),(h-70)/Math.max(ymax-ymin,.000001));
  const map=p=>[w/2+(p[u]-(xmin+xmax)/2)*scale,h/2-(p[v]-(ymin+ymax)/2)*scale];
  ctx.clearRect(0,0,w,h);ctx.lineCap="round";
  f.bones.forEach((b,j)=>{
   const n=D.bones[j].name,p=map(b.slice(0,3)),q=map(b.slice(3,6)),active=bone.value===n;
   ctx.strokeStyle=active?"#ffe17d":/^Left/.test(n)?"#6bc4ff":/^Right/.test(n)?"#ffa45e":"#c3d1d8";
   ctx.lineWidth=active?5:3;ctx.beginPath();ctx.moveTo(...p);ctx.lineTo(...q);ctx.stroke();
   ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(...p,3,0,Math.PI*2);ctx.fill();
   if($("names").checked||active){ctx.font="12px system-ui";ctx.fillText(n,p[0]+5,p[1]-5);}
  });
 });
 const j=D.bones.findIndex(b=>b.name===bone.value);
 $("details").textContent=j<0?"Sélectionner un os pour lire ses coordonnées monde (unités Blender).":
 D.bones[j].name+" | tête XYZ : "+f.bones[j].slice(0,3).join(", ")+" | queue XYZ : "+f.bones[j].slice(3,6).join(", ");
}
function tick(t,g){if(!running||g!==generation)return;const period=a.frames.length;idx=(base+Math.floor((t-started)*D.fps*Number($("speed").value)/1000))%period;draw();requestAnimationFrame(t2=>tick(t2,g));}
play.onclick=()=>{running=!running;generation++;play.textContent=running?"Pause":"Lecture";if(running){base=idx;started=performance.now();const g=generation;requestAnimationFrame(t=>tick(t,g));}};
slider.oninput=()=>{running=false;generation++;play.textContent="Lecture";idx=Number(slider.value);draw();};
select.onchange=reset;bone.onchange=draw;$("names").onchange=draw;
$("speed").onchange=()=>{base=idx;started=performance.now();};
reset();
</script></html>'''

def write_preview(data, out):
    out.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    (out / "motion.json").write_text(raw + "\n", encoding="utf-8")
    (out / "preview.html").write_text(
        HTML.replace("__MOTION_JSON__", raw.replace("<", "\\u003c")),
        encoding="utf-8")
    print("Preview:", out / "preview.html")

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def validate(data):
    assert data["fps"] > 0 and math.isfinite(data["fps"])
    assert data["bones"] and data["actions"]
    for a in data["actions"]:
        assert a["frames"]
        prev = None
        for f in a["frames"]:
            assert prev is None or f["frame"] == prev + 1
            prev = f["frame"]
            assert len(f["bones"]) == len(data["bones"])
            assert all(len(b) == 6 and all(math.isfinite(x) for x in b) for b in f["bones"])
    return data

def extract(source, out, names):
    import bpy
    before = sha256(source)
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    sc = bpy.context.scene
    arm = bpy.data.objects.get("Cheval_Rig")
    if arm is None or arm.type != "ARMATURE":
        raise RuntimeError("Cheval_Rig absent : ne pas deviner le squelette.")
    bones = [{"name": b.name, "parent": b.parent.name if b.parent else None}
             for b in arm.data.bones]
    ad = arm.animation_data_create()
    ad.use_nla = False
    for track in ad.nla_tracks:
        track.mute = True
    fps = sc.render.fps / sc.render.fps_base
    data = {"schema": 1, "source": source.name, "source_sha256": before,
            "armature": arm.name, "blender": bpy.app.version_string,
            "fps": fps, "space": "world", "bones": bones, "actions": []}
    for name in names:
        action = bpy.data.actions.get(name)
        if action is None:
            raise RuntimeError("Action introuvable : " + name)
        ad.action = None
        # Avoid stale unkeyed channels from the previously sampled action.
        for pb in arm.pose.bones:
            pb.matrix_basis.identity()
        ad.action = action
        slots = getattr(action, "slots", None)
        if slots:
            # Blender 4.4+: fail rather than guess if multiple slots are ambiguous.
            if len(slots) == 1:
                ad.action_slot = slots[0]
            elif ad.action_slot is None:
                raise RuntimeError("Action multi-slot ambiguë : " + name)
        start, end = map(float, action.frame_range)
        if abs(start-round(start)) > 1e-6 or abs(end-round(end)) > 1e-6:
            raise RuntimeError("Bornes non entières, échantillonnage explicite requis : "+name)
        start, end = round(start), round(end)
        if not 0 <= end-start <= 10000:
            raise RuntimeError("Plage d'action invalide : " + name)
        entry = {"name": name, "frames": []}
        for frame in range(start, end+1):
            sc.frame_set(frame)
            bpy.context.view_layer.update()
            evaluated = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mw = evaluated.matrix_world
            coords = []
            for b in bones:
                pb = evaluated.pose.bones[b["name"]]
                coords.append([float(x) for x in (mw @ pb.head)] +
                              [float(x) for x in (mw @ pb.tail)])
            entry["frames"].append({"frame": frame, "bones": coords})
        data["actions"].append(entry)
    if sha256(source) != before:
        raise RuntimeError("Le fichier source a changé pendant l'analyse.")
    write_preview(validate(data), out)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("actions", nargs="*", default=["Walk", "Trot", "Canter", "Gallop"])
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    if args.source.suffix.lower() != ".blend":
        parser.error("Une source .blend est requise.")
    extract(args.source.resolve(strict=True), args.output.resolve(), args.actions)

if __name__ == "__main__":
    main()

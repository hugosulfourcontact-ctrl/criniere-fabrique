"""Fetch the public-domain Muybridge horse sequence and create an auditable annotation pack.
No synthetic landmarks, no inferred original capture timestamps."""
import hashlib,json,urllib.request,io
from pathlib import Path
from PIL import Image,ImageDraw
URL="https://nulib-ds.github.io/muybridge/iiif/plate-number-626-annie-g-galloping.json"
OUT=Path(".");OUT.mkdir(exist_ok=True)
def fetch(url):
    import time
    for k in range(6):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"Criniere-dor reference research/1.0"})
            with urllib.request.urlopen(req,timeout=60) as r:
                return r.read(20_000_001)
        except Exception as e:
            print('retry',k,e,flush=True); time.sleep(3)
    raise RuntimeError('fetch failed '+url)
def digest(b):return hashlib.sha256(b).hexdigest()
raw=fetch(URL);m=json.loads(raw);(OUT/"manifest.json").write_bytes(raw)
items=m["items"][0]["items"][0]["items"]
if len(items)!=16:raise ValueError("Unexpected frame count")
frames=[];images=[]
for i,a in enumerate(items):
    body=a["body"];url=body["id"]
    if not url.startswith("https://api.nga.gov/iiif/"):raise ValueError("Unexpected image provider")
    data=fetch(url);im=Image.open(io.BytesIO(data)).convert("RGB")
    if len(data)>20_000_000:raise ValueError("Oversized reference")
    file=f"frame-{i+1:02}.jpg";(OUT/file).write_bytes(data)
    images.append(im)
    frames.append({"frame":i+1,"image":file,"source_url":url,"sha256":digest(data),
        "width":im.width,"height":im.height,"ground_line":None,"body":{"withers":None,"poll":None,"hip":None,"croup":None},
        "limbs":{k:{"visible":None,"contact":None,"points":{p:None for p in (("shoulder","elbow","carpus","fetlock","hoof") if k.endswith("front") else ("hip","stifle","hock","fetlock","hoof"))}} for k in ("left_front","right_front","left_hind","right_hind")}})
    print("Fetched",file,im.size,flush=True)
d={"source":URL,"work":"Muybridge, Annie G. galloping, plate 626 (1887), NGA","manifest_sha256":digest(raw),"capture_interval_s":None,"direction":None,"anatomical_side_verified":False,"cycle_start":None,"cycle_end":None,"frames":frames}
(OUT/"annotations.json").write_text(json.dumps(d,indent=2)+"\n")
sheet=Image.new("RGB",(4*400,4*320),"white");draw=ImageDraw.Draw(sheet)
for i,im in enumerate(images):
    im.thumbnail((400,296));x=i%4*400;y=i//4*320
    sheet.paste(im,(x+(400-im.width)//2,y+20));draw.text((x+8,y+5),str(i+1),fill="black")
sheet.save(OUT/"contact-sheet.jpg",quality=92)
print("Complete reference pack; landmarks intentionally null until verified.")

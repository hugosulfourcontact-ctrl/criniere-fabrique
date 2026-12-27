"""Prepare and validate real-horse reference annotations, without inventing landmarks.
Run on the manifest from Northwestern University Libraries:
https://nulib-ds.github.io/muybridge/iiif/plate-number-626-annie-g-galloping.json
The display timestamps in IIIF are NOT original acquisition times.
"""
import argparse,json,math
from pathlib import Path
KEYS=("left_front","right_front","left_hind","right_hind")
FRONT=("shoulder","elbow","carpus","fetlock","hoof")
HIND=("hip","stifle","hock","fetlock","hoof")
def template(m):
    items=m["items"][0]["items"][0]["items"]
    frames=[]
    for i,a in enumerate(items):
        body=a["body"]
        frames.append({"frame":i+1,"image":body["id"],"width":body["width"],"height":body["height"],
            "ground_line":None,"limbs":{k:{"visible":None,"contact":None,
             "points":{p:None for p in (FRONT if k.endswith("front") else HIND)}} for k in KEYS}})
    if len(frames)!=16:raise ValueError("Unexpected plate length")
    return {"source":m["id"],"capture_interval_s":None,"direction":None,
        "anatomical_side_verified":False,"frames":frames}
def angle(a,b,c):
    u=[a[i]-b[i] for i in range(2)];v=[c[i]-b[i] for i in range(2)]
    den=math.hypot(*u)*math.hypot(*v)
    if den<=1e-8:raise ValueError("coincident landmarks")
    return math.degrees(math.acos(max(-1,min(1,sum(x*y for x,y in zip(u,v))/den))))
def audit(d):
    rows=[];missing=0
    for f in d["frames"]:
        row={"frame":f["frame"],"limbs":{}}
        for k in KEYS:
            limb=f["limbs"][k];p=limb["points"];names=FRONT if k.endswith("front") else HIND
            if limb["visible"] is not True:
                missing+=1;row["limbs"][k]={"status":"OCCLUDED_OR_UNANNOTATED"};continue
            for point in p.values():
                if point is not None and (len(point)!=2 or not all(math.isfinite(x) for x in point) or not (0<=point[0]<f["width"] and 0<=point[1]<f["height"])):raise ValueError("Invalid pixel landmark")
            a={}
            for x,y,z in zip(names,names[1:],names[2:]):
                a[y]=angle(p[x],p[y],p[z]) if all(p[t] is not None for t in (x,y,z)) else None
            if any(v is None for v in p.values()) or limb["contact"] not in (True,False):missing+=1
            row["limbs"][k]={"angles_deg":a,"contact":limb["contact"]}
        rows.append(row)
    return {"source":d["source"],"missing_or_occluded_limb_frames":missing,
        "physical_timing_known":bool(d.get("capture_interval_s")),"side_verified":d.get("anatomical_side_verified") is True,
        "frames":rows,"note":"2D projected angles only; no automatic anatomical PASS. Occlusion and unknown time are not inferred."}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("template","audit"));p.add_argument("input");a=p.parse_args()
    d=json.loads(Path(a.input).read_text());print(json.dumps(template(d) if a.mode=="template" else audit(d),indent=2,allow_nan=False))

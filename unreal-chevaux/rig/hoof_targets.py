"""Generate original hoof target trajectories, preview them and optionally keyframe
Blender empties in a NEW separate .blend. Not a rig solver or a finished horse gait.

python3 hoof_targets.py trot_targets.json /tmp/criniere-targets
Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P hoof_targets.py -- trot_targets.json /tmp/criniere-targets --blender
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from motion_preview import validate, write_preview

def generate(s, digest):
    n = s["frames"]
    stance = s["stance_fraction"]
    stride, lift = s["stride_m"], s["lift_m"]
    if not isinstance(n, int) or not 4 <= n <= 10000:
        raise ValueError("Invalid frame count")
    if not 0 < stance < 1 or stride <= 0 or lift <= 0:
        raise ValueError("Invalid gait dimensions")
    if len(s["feet"]) != 4 or len({f["name"] for f in s["feet"]}) != 4:
        raise ValueError("Four distinct hoof targets required")
    data = {"schema": 1, "source": "trot_targets.json (cibles, pas le cheval)",
            "source_sha256": digest, "armature": "Cibles de sabots — dimensions provisoires",
            "fps": s["fps"], "space": "world", "demo": True,
            "bones": [{"name": f["name"], "parent": None} for f in s["feet"]],
            "actions": [{"name": s["name"], "frames": []}]}
    for i in range(n):
        positions = []
        for foot in s["feet"]:
            p = (i/n + foot["offset"]) % 1
            if p < stance:
                y = stride * (.5-p/stance)
                z = 0.0
            else:
                u = (p-stance)/(1-stance)
                y = -.5*stride*math.cos(math.pi*u)
                z = lift*math.sin(math.pi*u)**2
            xyz = [foot["x"], foot["y"]+y, z]
            positions.append(xyz+xyz)
        data["actions"][0]["frames"].append({"frame": i, "bones": positions})
    return validate(data)

def write_blend(data, path):
    import bpy
    if path.exists():
        raise FileExistsError("Refusing to overwrite "+str(path))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = int(data["fps"])
    sc.render.fps_base = sc.render.fps/data["fps"]
    a = data["actions"][0]
    sc.frame_start = 0
    sc.frame_end = len(a["frames"])-1
    for j,b in enumerate(data["bones"]):
        obj = bpy.data.objects.new("TARGET_"+b["name"], None)
        sc.collection.objects.link(obj)
        obj.empty_display_type = "SPHERE"
        obj.empty_display_size = .055
        for f in a["frames"]:
            obj.location = f["bones"][j][:3]
            obj.keyframe_insert(data_path="location", frame=f["frame"])
    # All displayed integer frames must match the JSON after Blender evaluation.
    error = 0.0
    for f in a["frames"]:
        sc.frame_set(f["frame"])
        for j,b in enumerate(data["bones"]):
            obj = bpy.data.objects["TARGET_"+b["name"]]
            error = max(error, *(abs(x-y) for x,y in zip(obj.location,f["bones"][j][:3])))
    if error > 1e-6:
        raise RuntimeError("Blender/JSON mismatch: "+str(error))
    sc.frame_set(0)
    sc["source_sha256"] = data["source_sha256"]
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    (path.parent/"target-verification.json").write_text(json.dumps({
        "max_integer_frame_coordinate_error_m":error,
        "frames":len(a["frames"]),"source_sha256":data["source_sha256"],
        "scope":"empty targets only; horse rig not evaluated"
    },indent=2)+"\n",encoding="utf-8")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--blender",action="store_true")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    raw=args.spec.read_bytes()
    out=args.output.resolve()
    data=generate(json.loads(raw),hashlib.sha256(raw).hexdigest())
    write_preview(data,out)
    if args.blender:
        write_blend(data,out/"trot-targets.blend")
if __name__=="__main__":
    main()

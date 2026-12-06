"""Compare two motion QA reports without confusing numerical proxies with visual acceptance."""
import argparse
import json
from pathlib import Path

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def measures(r):
    b=r.get("belly_worst", {})
    contacts=list(r.get("contacts",{}).values())
    def mx(key):
        return max((c[key] for c in contacts), default=None) if all(key in c for c in contacts) else None
    return {
        "belly_p95":b.get("p95"),
        "belly_p99":b.get("p99"),
        "belly_fraction_over_20pct":b.get("fraction_over_20pct"),
        "joint_step_deg":r.get("max_joint_step_deg"),
        "bone_length_max_rel":r.get("bone_length_max_rel"),
        "stance_height_body":mx("stance_max_abs_height_body"),
        "penetration_body":mx("max_penetration_body"),
        "sliding_body":mx("stance_total_sliding_body"),
    }

def compare(old,new):
    a,b=measures(old),measures(new)
    return {
        "same_source":bool(old.get("source_sha256") and old.get("source_sha256")==new.get("source_sha256")),
        "metrics":{k:{"old":a[k],"new":b[k],
            "relative_reduction":(a[k]-b[k])/a[k] if a[k] is not None and b[k] is not None and a[k]>0 else None}
            for k in a},
        "new_numerical_gates":new.get("gates",{}),
        "skin_ab":new.get("skin_ab"),
        "visual_approval":"REQUIRED; no automatic production approval"
    }

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline");p.add_argument("candidate")
    args=p.parse_args()
    print(json.dumps(compare(read(args.baseline),read(args.candidate)),indent=2,allow_nan=False))

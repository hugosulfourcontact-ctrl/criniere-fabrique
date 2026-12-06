"""Read-only baseline audit of Perle\u0027s existing trot (same mesh metrics as V6).\nBlender -b --factory-startup --disable-autoexec --python-exit-code 1 -P audit_reference_trot.py -- perle.glb output\nNo export or production changes.\n"""
import bpy
import sys
import math
import json
import hashlib
from pathlib import Path
import numpy as np
from mathutils import Vector, Matrix, Quaternion

PI=math.pi
N=24
FPS=30
DUTY=.44
def wrap(x):
    return (x+PI)%(2*PI)-PI

def unit(v):
    if v.length<1e-8: raise RuntimeError("Zero direction")
    return v.normalized()

def fit(segments,target,lo,hi,prior):
    """All segment lengths fixed; bounded, regularized least-squares in sagittal plane."""
    weights=np.linspace(1.8,.7,len(segments))*.00035
    best=None
    def eval_(q):
        t=np.cumsum(q); c=np.cos(t); s=np.sin(t)
        R=np.column_stack((c*segments[:,0]-s*segments[:,1],
                           s*segments[:,0]+c*segments[:,1]))
        pos=R.sum(axis=0)
        err=pos-target
        return float(err@err+np.sum(weights*(q-prior)**2)),R,err
    for initial in (prior,np.zeros(len(lo)),.5*(lo+hi)):
        q=np.clip(initial,lo,hi)
        for _ in range(70):
            score,R,err=eval_(q)
            tail=np.cumsum(R[::-1],axis=0)[::-1]
            J=np.vstack((-tail[:,1],tail[:,0]))
            delta=np.linalg.solve(J.T@J+np.diag(weights+.00005),
                                 -J.T@err-weights*(q-prior))
            improved=False
            for factor in (1,.5,.25,.125,.0625):
                new=np.clip(q+factor*delta,lo,hi)
                if eval_(new)[0]<score-1e-12:
                    q=new; improved=True; break
            if not improved:break
        score,_,err=eval_(q)
        if best is None or score<best[0]:best=(score,q,float(np.linalg.norm(err)))
    return best[1],best[2]

def main():
    source,out=map(Path,sys.argv[sys.argv.index("--")+1:])
    if source.open("rb").read(4)!=b"glTF":raise RuntimeError("Expected binary GLB")
    out.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source.resolve()))
    scene=bpy.context.scene
    rigs=[o for o in scene.objects if o.type=="ARMATURE"]
    if len(rigs)!=1:raise RuntimeError("Expected one armature")
    rig=rigs[0]; pb=rig.pose.bones
    chain={}
    for s in ("Left","Right"):
        chain[s+"Front"]=[s+x for x in ("Shoulder","Arm","ForeArm","FrontFoot","FrontToeBase")]
        chain[s+"Hind"]=[s+x for x in ("UpLeg","Leg","HindFoot","HindToeBase")]
    for names in chain.values():
        for a,b in zip(names,names[1:]):
            if a not in pb or b not in pb or pb[b].parent!=pb[a]:
                raise RuntimeError("Unexpected chain "+str(names))
    for p in pb:
        if p.constraints:raise RuntimeError("Unexpected imported constraint "+p.name)
    ad=rig.animation_data_create()
    ad.use_nla=False
    for track in ad.nla_tracks:track.mute=True
    ad.action=None
    def reset():
        for p in pb:
            p.rotation_mode="QUATERNION";p.matrix_basis.identity()
        bpy.context.view_layer.update()
    reset()
    mw=rig.matrix_world.copy(); inv=mw.inverted()
    head=lambda n:pb[n].head.copy()
    front=(head(chain["LeftFront"][-1])+head(chain["RightFront"][-1]))/2
    hind=(head(chain["LeftHind"][-1])+head(chain["RightHind"][-1]))/2
    # Gravity is Blender world Z, not a tilted plane estimated from toe bones.
    up=unit(inv.to_3x3()@Vector((0,0,1)))
    forward=front-hind; forward=unit(forward-up*forward.dot(up))
    axis=unit(forward.cross(up))
    origin=(front+hind)/2
    length=(front-hind).dot(forward)
    if length<1e-5:raise RuntimeError("Degenerate body length")
    world_length=(mw.to_3x3()@(forward*length)).length
    wf=unit(mw.to_3x3()@forward)
    wl=unit(mw.to_3x3()@axis)
    wu=Vector((0,0,1))
    # Refuse non-uniform rig transforms that invalidate planar calibration.
    stretch=[(mw.to_3x3()@v).length for v in (forward,up,axis)]
    if max(stretch)/min(stretch)>1.01:raise RuntimeError("Non-uniform rig scale")
    scale=stretch[0]
    rest={p.name:p.matrix.copy() for p in pb}
    rests={key:[head(n) for n in names] for key,names in chain.items()}
    def angles(names):
        seg=[head(b)-head(a) for a,b in zip(names,names[1:])]
        absolute=[math.atan2(v.dot(up),v.dot(forward)) for v in seg]
        return np.array([absolute[0]]+[wrap(b-a) for a,b in zip(absolute,absolute[1:])])
    restangles={key:angles(names) for key,names in chain.items()}
    # Existing Trot is an anatomical range reference ONLY. New targets and poses
    # are computed independently; no existing keyframes are copied into V3.
    ref=[a for a in bpy.data.actions if a.name=="Trot" or a.name.startswith("Trot_")]
    compatible=[a for a in ref if any(fc.data_path.startswith("pose.bones[") for fc in a.fcurves)]
    if len(compatible)!=1:
        raise RuntimeError("Cannot identify unique reference Trot: "+str([a.name for a in bpy.data.actions]))
    reference=compatible[0]
    ad.action=reference
    limits={key:[] for key in chain}
    start,end=reference.frame_range
    for t in np.linspace(start,end,48):
        i=math.floor(t);scene.frame_set(i,subframe=float(t-i))
        bpy.context.view_layer.update()
        for key,names in chain.items():
            limits[key].append([wrap(a-b) for a,b in zip(angles(names),restangles[key])])
    ad.action=None;scene.frame_set(0);reset()
    bounds={}
    for key,vals in limits.items():
        a=np.array(vals);lo=np.minimum(a.min(axis=0),0)-.07;hi=np.maximum(a.max(axis=0),0)+.07
        # These are observed reference ranges, not certified biological limits.
        bounds[key]=(lo,hi)
    # Read actual evaluated mesh and skin weights in its original topology.
    meshes=[o for o in scene.objects if o.type=="MESH"]
    if not meshes:raise RuntimeError("No mesh")
    def vertices(o):
        e=o.evaluated_get(bpy.context.evaluated_depsgraph_get());m=e.to_mesh()
        try:
            a=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get("co",a)
            mat=np.array(e.matrix_world,dtype=np.float64)
            return a.reshape(-1,3)@mat[:3,:3].T+mat[:3,3]
        finally:e.to_mesh_clear()
    def snapshot():return {o.name:vertices(o) for o in meshes}
    neutral=snapshot()
    feet={}
    for key,names in chain.items():
        candidates=[]
        for o in meshes:
            P=neutral[o.name]
            if len(P)!=len(o.data.vertices):raise RuntimeError("Topology mismatch "+o.name)
            groups={g.index:g.name for g in o.vertex_groups}
            ids=[v.index for v in o.data.vertices if sum(g.weight for g in v.groups if groups.get(g.group) in names[-2:])>=.55]
            if ids:
                z=P[ids,2]; bottom=float(np.percentile(z,3))
                ids=np.array(ids,dtype=int)[z<=bottom+.012*world_length]
                candidates.append((o.name,ids))
        if not candidates or sum(len(i) for _,i in candidates)<8:
            raise RuntimeError("Insufficient sole candidates for "+key)
        pts=np.concatenate([neutral[n][i] for n,i in candidates])
        # These are low skin-weighted mesh points, not a hand-labelled hoof sole.
        center=pts.mean(axis=0); center[2]=np.percentile(pts[:,2],5)
        feet[key]={"patches":candidates,"center":center,"rest_arm":inv@Vector(center),
                   "z":float(center[2]),"count":len(pts)}
    floor=float(np.median([v["z"] for v in feet.values()]))
    # Add a visual ground plane after selecting the horse mesh (excluded from strain).
    bpy.ops.mesh.primitive_plane_add(size=world_length*12,location=(0,0,floor))
    ground=bpy.context.object;ground.name="QA_ground"
    ground.color=(.24,.27,.25,1)
    # Workbench renders the actual skinning; don't change skin weights or use DQ.
    scene.render.engine="BLENDER_WORKBENCH"
    scene.render.resolution_x=960;scene.render.resolution_y=640;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.fps=FPS
    scene.display.shading.light="STUDIO";scene.display.shading.color_type="TEXTURE"
    scene.display.shading.show_shadows=True;scene.display.shading.show_cavity=True
    scene.display.shading.background_type="WORLD"
    if not scene.world:scene.world=bpy.data.worlds.new("PreviewWorld")
    scene.world.color=(.11,.12,.13)
    # Front and hind diagonals alternate. Use a constant stance velocity with a
    # Hermite swing joining both endpoints at matching horizontal derivatives.
    stride=.26*length;lift=.105*length
    speed=stride/(DUTY*(N/FPS))
    offset={"LeftFront":0.,"RightHind":0.,"RightFront":.5,"LeftHind":.5}
    def path(i,key):
        p=(i/N+offset[key])%1
        if p<DUTY:return stride*(.5-p/DUTY),0.,0.,True
        t=(p-DUTY)/(1-DUTY)
        h00=2*t**3-3*t**2+1;h10=t**3-2*t**2+t
        h01=-2*t**3+3*t**2;h11=t**3-t**2
        m=-stride*(1-DUTY)/DUTY
        y=h00*(-stride/2)+h01*(stride/2)+(h10+h11)*m
        z=lift*math.sin(PI*t)**2
        # Toe pitch varies only while airborne, small because sole is unlabelled.
        pitch=.17*math.sin(2*PI*t)*math.sin(PI*t)**2
        return y,z,pitch,False
    def rotate_joint(n,q):
        p=pb[n]; M=p.matrix.copy(); o=p.head.copy()
        p.matrix=Matrix.Translation(o)@Quaternion(axis,float(q)).to_matrix().to_4x4()@Matrix.Translation(-o)@M
        bpy.context.view_layer.update()
    def orient_toe(n,q):
        p=pb[n];M=Quaternion(axis,float(q)).to_matrix().to_4x4()@rest[n]
        M.translation=p.head.copy();p.matrix=M;bpy.context.view_layer.update()
    # Rest edge lengths and a conservative geometric belly mask.
    edges_info={}
    torso=np.array(mw@origin)
    for o in meshes:
        P=neutral[o.name];E=np.empty(len(o.data.edges)*2,dtype=np.int32)
        o.data.edges.foreach_get("vertices",E);E=E.reshape(-1,2)
        if not len(E):continue
        L=np.linalg.norm(P[E[:,1]]-P[E[:,0]],axis=1)
        mid=(P[E[:,1]]+P[E[:,0]])*.5
        F=(mid-torso)@np.array(wf)/world_length
        U=(mid-torso)[:,2]/world_length
        belly=(np.abs(F)<.32)&(U>.25)&(U<.85)
        edges_info[o.name]=(E,L,L>1e-5*world_length,belly)
    def strain(snap):
        a=[];b=[];worst=None
        for n,(E,L,valid,belly) in edges_info.items():
            P=snap[n];cur=np.linalg.norm(P[E[:,1]]-P[E[:,0]],axis=1)
            change=np.abs(cur[valid]/L[valid]-1);a.extend(change.tolist())
            bv=belly[valid];b.extend(change[bv].tolist())
            if bv.any():
                ids=np.flatnonzero(valid)[bv];j=int(ids[np.argmax(change[bv])])
                score=float(np.max(change[bv]))
                if worst is None or score>worst["strain"]:
                    ob=bpy.data.objects[n];groups={g.index:g.name for g in ob.vertex_groups}
                    worst={"mesh":n,"edge":E[j].tolist(),"strain":score,
                           "weights":[{groups[g.group]:g.weight for g in ob.data.vertices[int(idx)].groups} for idx in E[j]]}
        def stats(v):
            if not v:return None
            return {"edges":len(v),"p95":float(np.percentile(v,95)),"p99":float(np.percentile(v,99)),"fraction_over_20pct":float(np.mean(np.array(v)>.2))}
        return {"all_edges":stats(a),"belly":stats(b),"worst_belly_edge":worst}


    # Separate baseline: evaluate the imported animation itself, never replace it.
    # This tells us whether the belly deformation already exists in the source rig.
    ad.action=reference
    metrics=[];boxes=[]
    camdir=unit(wl+wu*.08+wf*.12)
    rot=(-camdir).to_track_quat("-Z","Y")
    right=np.array(rot.to_matrix().col[0]);vert=np.array(rot.to_matrix().col[1])
    times=np.linspace(start,end,N,endpoint=False)
    for i,t in enumerate(times):
        integer=math.floor(t);scene.frame_set(integer,subframe=float(t-integer))
        bpy.context.view_layer.update()
        snap=snapshot();P=np.concatenate(list(snap.values()))
        x=P@right;y=P@vert
        boxes.append([float(x.min()),float(x.max()),float(y.min()),float(y.max())])
        item={"frame":i,"reference_frame":float(t),"deformation":strain(snap),"feet":{}}
        for key,F in feet.items():
            points=np.concatenate([snap[n][ids] for n,ids in F["patches"]])
            item["feet"][key]={"height_body":float((np.percentile(points[:,2],5)-floor)/world_length),
                "min_height_body":float((points[:,2].min()-floor)/world_length),
                "forward_body":float(points.mean(axis=0)@np.array(wf)/world_length),
                "angles_deg":np.degrees([wrap(a-b) for a,b in zip(angles(chain[key]),restangles[key])]).tolist()}
        metrics.append(item)
    b=np.array(boxes);xmin,xmax,ymin,ymax=b[:,0].min(),b[:,1].max(),b[:,2].min(),b[:,3].max()
    cd=bpy.data.cameras.new("BaselineCamera");cam=bpy.data.objects.new("BaselineCamera",cd);scene.collection.objects.link(cam);scene.camera=cam
    cam.rotation_euler=rot.to_euler();cd.type="ORTHO"
    cam.location=Vector(right*((xmin+xmax)/2)+vert*((ymin+ymax)/2))+camdir*(world_length*5)
    cd.ortho_scale=float(max(xmax-xmin,(ymax-ymin)*scene.render.resolution_x/scene.render.resolution_y)*1.16)
    report={"scope":"reference animation diagnostic only, unmodified GLB and original skin",
        "source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"reference_action":reference.name,
        "reference_frames":[float(start),float(end)],"samples":N,
        "world_body_length":world_length,"ground_world_z":floor,
        "belly_worst":{k:max(f["deformation"]["belly"][k] for f in metrics) for k in ("p95","p99","fraction_over_20pct")},
        "frames":metrics,
        "contact_note":"Raw sole proxy heights; stance and forward speed not inferred for reference.",
        "visual_approval":"REQUIRED"}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    for i,t in enumerate(times):
        integer=math.floor(t);scene.frame_set(integer,subframe=float(t-integer))
        bpy.context.view_layer.update()
        scene.render.filepath=str((out/("frame-%03d.png"%i)).resolve())
        bpy.ops.render.render(write_still=True)
    print("Baseline belly:",report["belly_worst"])
if __name__=="__main__":main()

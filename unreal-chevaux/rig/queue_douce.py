# Blender -b --factory-startup -P queue_douce.py -- <cheval.blend> <Action> <K 0..1>
# adoucit la queue d'une action : rotations des os Tail* ramenées vers le repos (facteur K)
import bpy, sys
from mathutils import Quaternion
a=sys.argv[sys.argv.index('--')+1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); act=bpy.data.actions[a[1]]; K=float(a[2])
n=0
for b in bpy.data.objects['Cheval_Rig'].pose.bones:
    if not b.name.startswith('Tail'): continue
    dp='pose.bones["%s"].rotation_quaternion'%b.name; fc=[act.fcurves.find(dp,index=i) for i in range(4)]
    if not all(fc): continue
    for k in range(len(fc[0].keyframe_points)):
        q=Quaternion([fc[i].keyframe_points[k].co[1] for i in range(4)]).normalized(); q2=Quaternion((1,0,0,0)).slerp(q,K)
        for i in range(4):
            kp=fc[i].keyframe_points[k]; d=q2[i]-kp.co[1]; kp.co[1]=q2[i]; kp.handle_left[1]+=d; kp.handle_right[1]+=d
    n+=1
bpy.ops.wm.save_mainfile(); print('[queue] os adoucis',n,'K',K)

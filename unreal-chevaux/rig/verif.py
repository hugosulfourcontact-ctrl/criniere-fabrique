# Contrôle des coupures : pour chaque animation et chaque image, compare la longueur de chaque arête du corps à sa longueur au repos.
# Une arête étirée > 2,2x = déchirure visible. Affiche le pire cas par animation.
import bpy,sys
import numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1]); sc=bpy.context.scene
arm=bpy.data.objects['Cheval_Rig']
objs=[o for o in sc.objects if o.type=='MESH' and (o.name.startswith('Corps') or o.name.startswith('Oeil'))]
def coords(o):
  dg=bpy.context.evaluated_depsgraph_get(); e=o.evaluated_get(dg); m=e.to_mesh(); c=np.zeros(len(m.vertices)*3); m.vertices.foreach_get('co',c); e.to_mesh_clear(); return c.reshape(-1,3)
arm.data.pose_position='REST'; sc.frame_set(0)
rest={o.name:coords(o) for o in objs}
edges={o.name:np.array([e.vertices[:] for e in o.data.edges]) for o in objs}
L0={n:np.linalg.norm(rest[n][edges[n][:,0]]-rest[n][edges[n][:,1]],axis=1)+1e-7 for n in rest}
arm.data.pose_position='POSE'
pire_global=0
for act in sorted(bpy.data.actions,key=lambda a:a.name):
  arm.animation_data.action=act; f0,f1=map(int,act.frame_range); pire=(0,0,'',0,'')
  for f in range(f0,f1+1):
    sc.frame_set(f)
    for o in objs:
      c=coords(o); L=np.linalg.norm(c[edges[o.name][:,0]]-c[edges[o.name][:,1]],axis=1); r=L/L0[o.name]
      gap=L-L0[o.name]; vis=(r>2.0)&(gap>0.015)          # trou visible : >2x ET >1,5 % de la hauteur
      n=int(vis.sum()); m=float(gap[vis].max()) if n else 0.0
      if n:
        R=rest[o.name]; ce=(R[edges[o.name][vis,0]]+R[edges[o.name][vis,1]])/2; lieu=(ce.mean(0).round(2),ce.min(0).round(2),ce.max(0).round(2))
      else: lieu=''
      if m>pire[0]: pire=(m,f,o.name,n,lieu)
  pire_global=max(pire_global,pire[0])
  print(f'[verif] {act.name:12s} pire trou {pire[0]*100:.1f} % image {pire[1]} {pire[2]} ({pire[3]} arêtes) vers {pire[4]}')
print('[verif] GLOBAL', round(pire_global,2))

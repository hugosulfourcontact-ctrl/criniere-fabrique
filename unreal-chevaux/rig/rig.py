# Pose le squelette (et les 8 animations) du jeu sur un cheval TRELLIS : repères = colonnes des 4 jambes.
# Blender -b --factory-startup -P rig.py -- <cheval.glb> <anime.glb> <sortie_dossier> <nom>
import bpy,sys,os,math
import numpy as np
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; SRC,ANIM,OUT,NOM=a
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene
bpy.ops.import_scene.gltf(filepath=ANIM)
arm=[o for o in sc.objects if o.type=='ARMATURE'][0]; arm.name='Cheval_Rig'
for o in list(sc.objects):
  if o.type!='ARMATURE': bpy.data.objects.remove(o)
arm.animation_data_clear() if False else None
bpy.ops.import_scene.gltf(filepath=SRC)
ms=[o for o in sc.objects if o.type=='MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in ms: o.select_set(True)
bpy.context.view_layer.objects.active=ms[0]
if len(ms)>1: bpy.ops.object.join()
ob=bpy.context.view_layer.objects.active; ob.name='Corps_'+NOM
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM'); bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
for o in list(sc.objects):
  if o.type=='EMPTY': bpy.data.objects.remove(o)
# souder les coutures (le GLB sépare les sommets aux bords des UV -> fentes quand le cheval bouge)
bpy.context.view_layer.objects.active=ob; ob.select_set(True)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.remove_doubles(threshold=0.00002); bpy.ops.object.mode_set(mode='OBJECT')
print('[soudé]',len(ob.data.vertices))
# allège pour le temps réel (garde les UV/texture)
d=ob.modifiers.new('dec','DECIMATE'); d.ratio=min(1.0,int(__import__('os').environ.get('DECIM','90000'))/len(ob.data.polygons)); bpy.ops.object.modifier_apply(modifier='dec')
P=np.array([v.co[:] for v in ob.data.vertices]); mn,mx=P.min(0),P.max(0); H=mx[2]-mn[2]
# colonnes des jambes au niveau du boulet
low=P[(P[:,2]<mn[2]+0.12*H)&(np.abs(P[:,0])>0.03*H)]
c={}
for sx in (1,-1):
  for fr in ('F','B'):
    side=low[(np.sign(low[:,0])==sx)]
    ymid=np.median(low[:,1])
    s=side[side[:,1]<ymid] if fr=='F' else side[side[:,1]>=ymid]
    c[(sx,fr)]=np.median(s[:,:2],0)
print('[jambes]',{k:v.round(3) for k,v in c.items()})
yF=(c[(1,'F')][1]+c[(-1,'F')][1])/2; yB=(c[(1,'B')][1]+c[(-1,'B')][1])/2
xL=(c[(1,'F')][0]+c[(1,'B')][0])/2
# ancien squelette : avant y≈-0.9, arrière y≈1.06, jambes x≈0.245, sol z=0, garrot z≈1.9
oyF,oyB,ox=-0.89,1.07,0.245
ay=(yB-yF)/(oyB-oyF); by=yF-ay*oyF
ax=xL/ox
# hauteur : garrot = haut du corps au-dessus du milieu (y entre jambes)
mid=P[(P[:,1]>yF+0.3*(yB-yF))&(P[:,1]<yF+0.7*(yB-yF))&(np.abs(P[:,0])<0.03)]
back=mid[:,2].max() if len(mid) else mx[2]
az=(back-mn[2])/1.86
print('[echelles]',round(ax,3),round(ay,3),round(az,3))
def T(v): return Vector((v[0]*ax, v[1]*ay+by, v[2]*az+mn[2]))
bpy.context.view_layer.objects.active=arm; bpy.ops.object.select_all(action='DESELECT'); arm.select_set(True)
bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm.data.edit_bones:
  h,t=T(eb.head),T(eb.tail); eb.head,eb.tail=h,t
# tête et encolure : recaler sur le haut de la tête du maillage
eb=arm.data.edit_bones
front=P[P[:,1]<yF-0.02]
top=front[front[:,2]>np.percentile(front[:,2],97)]
hpos=Vector((0,top[:,1].mean(),top[:,2].mean()-0.03*H))
dv=hpos-eb['Head'].head
for n,wgt in (('Neck1',0.25),('Neck2',0.55),('Neck3',0.85),('Head',1.0)):
  b=eb[n]; b.head=b.head+dv*wgt; b.tail=b.tail+dv*min(1.0,wgt+0.3)
for n in ('Ear.L','Ear.R'): eb[n].head+=dv; eb[n].tail+=dv
tl=P[P[:,1]>yB+0.06*H]
if len(tl): eb['Tail5'].tail=Vector((0,np.median(tl[:,1]),tl[:,2].min()+0.05*H))
bpy.ops.object.mode_set(mode='OBJECT')
# poids : distance aux os (segment), lissés
bones=[b for b in arm.data.bones if b.name!='Root']
segs=np.array([[(arm.matrix_world@b.head_local)[:],(arm.matrix_world@b.tail_local)[:]] for b in bones])
A,B=segs[:,0],segs[:,1]; AB=B-A
t=np.clip(((P[:,None,:]-A[None])*AB[None]).sum(2)/(AB*AB).sum(1)[None],0,1)
D=np.linalg.norm(P[:,None,:]-(A[None]+t[...,None]*AB[None]),axis=2)
# empêcher les jambes de capter le côté opposé
for j,b in enumerate(bones):
  if b.name.endswith('.L'): D[P[:,0]<-0.01*H,j]+=1
  if b.name.endswith('.R'): D[P[:,0]>0.01*H,j]+=1
tailz=(P[:,1]>yB+0.03*H)&(np.abs(P[:,0])<0.05*H)&(P[:,2]<back-0.12*H)
legn=('Femur','Tibia','MetaT','PasternB')
for j,b in enumerate(bones):
  if b.name.startswith(legn): D[tailz,j]+=1
  if b.name.startswith('Tail'): D[~tailz,j]+=1
# anatomie : bas de jambe seulement sous le coude/grasset, jambes avant devant, arrière derrière
ymid=(yF+yB)/2
low=('Forearm','Cannon','Pastern','Tibia','MetaT','PasternB'); up=('Humerus','Femur')
for j,b in enumerate(bones):
  hz=max(A[j][2],B[j][2])
  if b.name.startswith(low): D[P[:,2]>hz+0.03*H,j]+=1
  if b.name.startswith(up): D[P[:,2]>hz+0.06*H,j]+=1
  fr=b.name.startswith(('Scapula','Humerus','Forearm','Cannon','Pastern.')); bk=b.name.startswith(('Femur','Tibia','MetaT','PasternB'))
  if fr: D[P[:,1]>ymid,j]+=1
  if bk: D[P[:,1]<ymid,j]+=1
sig=0.022*H
W=np.exp(-(D-D.min(1,keepdims=True))/sig); k=np.argsort(-W,1)[:,:4]
ob.vertex_groups.clear()
vg={b.name:ob.vertex_groups.new(name=b.name) for b in bones}
for i in range(len(P)):
  ws=W[i,k[i]]; ws=ws/ws.sum()
  for j,wv in zip(k[i],ws):
    if wv>0.02: vg[bones[j].name].add([i],float(wv),'REPLACE')
import bmesh
bm=bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table()
ld=np.minimum(np.hypot(P[:,0]-c[(1,'B')][0],P[:,1]-c[(1,'B')][1]),np.hypot(P[:,0]-c[(-1,'B')][0],P[:,1]-c[(-1,'B')][1]))
kill=[bm.verts[i] for i in np.where(((P[:,1]>yB+0.04*H)&(P[:,2]<back-0.1*H)&(ld>0.065*H))|((P[:,1]>yB+0.015*H)&(np.abs(P[:,0])<0.055*H)&(P[:,2]<back-0.1*H))|(tailz&(P[:,1]>yB+0.06*H)))[0]]
RODIN=bool(__import__('os').environ.get('RODIN'))  # modèle Rodin : crins sculptés gardés (queue, crinière)
if RODIN: kill=[]
bmesh.ops.delete(bm,geom=kill,context='VERTS')
# reboucher le trou laissé dans la croupe
bnd=set(e for e in bm.edges if e.is_boundary); boucles=[]
while bnd:
  e0=bnd.pop(); lp=[e0]; st=[e0]
  while st:
    e=st.pop()
    for v in e.verts:
      for e2 in v.link_edges:
        if e2 in bnd: bnd.discard(e2); lp.append(e2); st.append(e2)
  boucles.append(lp)
# morceaux de l'ancienne queue restés détachés derrière les pattes
bm.verts.ensure_lookup_table(); seen=set(); comps=[]
for v in bm.verts:
  if v in seen: continue
  st=[v]; comp=[]; seen.add(v)
  while st:
    x=st.pop(); comp.append(x)
    for e in x.link_edges:
      o=e.other_vert(x)
      if o not in seen: seen.add(o); st.append(o)
  comps.append(comp)
tot=len(bm.verts); drop=[]
for comp in comps:
  cy=np.mean([c.co.y for c in comp])
  if len(comp)<0.02*tot and cy>yB-0.06*H: drop+=comp
bmesh.ops.delete(bm,geom=drop,context='VERTS'); print('[morceaux]',len(comps),'retirés',len(drop))
bnd=set(e for e in bm.edges if e.is_boundary); boucles=[]
while bnd:
  e0=bnd.pop(); lp=[e0]; st=[e0]
  while st:
    e=st.pop()
    for v in e.verts:
      for e2 in v.link_edges:
        if e2 in bnd: bnd.discard(e2); lp.append(e2); st.append(e2)
  boucles.append(lp)
boucles.sort(key=len,reverse=True)
for lp in boucles[:6]:
  cs=np.array([v.co[:] for e in lp for v in e.verts]); print('[bord]',len(lp),cs.mean(0).round(3))
nb=0
for lp in boucles:
  cs=np.array([v.co[:] for e in lp for v in e.verts]); cy,cz=cs[:,1].mean(),cs[:,2].mean()
  if cy>yB-0.04*H and len(lp)>8 and np.ptp(cs[:,0])<0.22*H:
    r_=bmesh.ops.holes_fill(bm,edges=lp,sides=0); nb+=len(r_['faces'])
print('[trous bouchés]',nb,'faces sur',len(boucles),'bords')
# crinière sculptée qui pend entre les antérieurs (sous le coude) : déchirée par les jambes -> retirée (les vrais poils la remplacent)
xin=0.55*min(abs(c[(1,'F')][0]),abs(c[(-1,'F')][0]))
bm.verts.ensure_lookup_table()
entre=[] if RODIN else [v for v in bm.verts if abs(v.co.x)<xin and abs(v.co.y-yF)<0.13*H and v.co.z<mn[2]+0.42*H]
bmesh.ops.delete(bm,geom=entre,context='VERTS'); print('[entre antérieurs retiré]',len(entre))
xinB=0.55*min(abs(c[(1,'B')][0]),abs(c[(-1,'B')][0]))
bm.verts.ensure_lookup_table()
entreB=[] if RODIN else [v for v in bm.verts if abs(v.co.x)<xinB and abs(v.co.y-yB)<0.13*H and v.co.z<mn[2]+0.40*H]
bmesh.ops.delete(bm,geom=entreB,context='VERTS'); print('[entre postérieurs retiré]',len(entreB))
bm.to_mesh(ob.data); bm.free(); ob.data.update()
print('[queue retirée]',len(kill))
# --- poids anatomiques : maillage étanche (remaillage voxel) -> poids automatiques Blender (diffusion de chaleur) -> transfert sur le cheval
try:
  arm.data.bones['Root'].use_deform=False
  bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active=ob
  bpy.ops.object.duplicate(); px=bpy.context.view_layer.objects.active; px.name='Proxy'
  px.vertex_groups.clear(); px.data.materials.clear()
  rm=px.modifiers.new('vox','REMESH'); rm.mode='VOXEL'; rm.voxel_size=H/90; bpy.ops.object.modifier_apply(modifier='vox')
  bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='DESELECT'); bpy.ops.mesh.separate(type='LOOSE') if False else None; bpy.ops.object.mode_set(mode='OBJECT')
  import bmesh as _bm
  b2=_bm.new(); b2.from_mesh(px.data); b2.verts.ensure_lookup_table()
  seen=set(); comps=[]
  for v in b2.verts:
    if v.index in seen: continue
    st=[v]; comp=[]; seen.add(v.index)
    while st:
      x=st.pop(); comp.append(x)
      for e in x.link_edges:
        o=e.other_vert(x)
        if o.index not in seen: seen.add(o.index); st.append(o)
    comps.append(comp)
  comps.sort(key=len,reverse=True); print('[îlots]',[len(c) for c in comps[:5]],len(comps))
  _bm.ops.delete(b2,geom=[v for c in comps[1:] for v in c],context='VERTS'); b2.to_mesh(px.data); b2.free(); px.data.update()
  dc=px.modifiers.new('dec','DECIMATE'); dc.ratio=min(1.0,40000/max(1,len(px.data.polygons))); bpy.ops.object.modifier_apply(modifier='dec')
  print('[proxy]',len(px.data.vertices))
  px.scale=(10,10,10); arm.scale=(10,10,10); bpy.context.view_layer.update()   # la diffusion de chaleur échoue à petite échelle
  bpy.ops.object.select_all(action='DESELECT'); px.select_set(True); arm.select_set(True); bpy.context.view_layer.objects.active=arm
  bpy.ops.object.parent_set(type='ARMATURE_AUTO')
  px.parent=None; px.scale=(1,1,1); arm.scale=(1,1,1); bpy.context.view_layer.update()
  ng=len(px.vertex_groups); nz=sum(1 for v in px.data.vertices if len(v.groups))
  print('[poids auto]',ng,'groupes,',nz,'/',len(px.data.vertices),'sommets pondérés')
  if nz>0.95*len(px.data.vertices) and len(comps[0])>0.5*sum(len(c) for c in comps):
    ob.vertex_groups.clear()
    for g in px.vertex_groups: ob.vertex_groups.new(name=g.name)
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active=ob
    dt=ob.modifiers.new('dt','DATA_TRANSFER'); dt.object=px; dt.use_vert_data=True; dt.data_types_verts={'VGROUP_WEIGHTS'}
    dt.vert_mapping='POLYINTERP_NEAREST'; dt.layers_vgroup_select_src='ALL'; dt.layers_vgroup_select_dst='NAME'
    bpy.ops.object.modifier_apply(modifier='dt')
    print('[poids transférés]')
  bpy.data.objects.remove(px)
except Exception as e: print('[poids auto échec]',e)
mo=ob.modifiers.new('arm','ARMATURE'); mo.object=arm; ob.parent=arm
# lisser les poids
bpy.context.view_layer.objects.active=ob; ob.select_set(True)
bpy.ops.object.mode_set(mode='WEIGHT_PAINT'); bpy.ops.object.vertex_group_smooth(group_select_mode='ALL',factor=float(__import__('os').environ.get('LISSE_F','0.8')),repeat=int(__import__('os').environ.get('LISSE_N','20'))); bpy.ops.object.mode_set(mode='OBJECT')
# peau d'un seul tenant : lissage fort et progressif des poids là où deux jambes tirent en sens opposés
# (entre les cuisses, entre les antérieurs, grasset/flanc) -> la peau s'étire en souplesse au lieu de se fendre
import numpy as _np
Vn=len(ob.data.vertices); gl=list(ob.vertex_groups); Gn=len(gl)
Wm=_np.zeros((Vn,Gn),_np.float32)
for v in ob.data.vertices:
  for ge in v.groups: Wm[v.index,ge.group]=ge.weight
E_=_np.array([e.vertices[:] for e in ob.data.edges])
Pv=_np.array([v.co[:] for v in ob.data.vertices])
def bosse(c,r): return _np.exp(-(((Pv-_np.array(c))/_np.array(r))**2).sum(1))
masque=_np.clip(bosse((0,yB+0.02*H,mn[2]+0.48*H),(0.09*H,0.16*H,0.16*H))*1.4
              +bosse((0,yF-0.02*H,mn[2]+0.5*H),(0.08*H,0.12*H,0.14*H))*1.2
              +bosse((0,(yF+yB)/2,mn[2]+0.36*H),(0.1*H,0.2*H,0.1*H))+bosse((0,yF+0.12*H,mn[2]+0.42*H),(0.16*H,0.1*H,0.12*H))+bosse((0.1*H,yB-0.1*H,mn[2]+0.45*H),(0.08*H,0.12*H,0.12*H))+bosse((-0.1*H,yB-0.1*H,mn[2]+0.45*H),(0.08*H,0.12*H,0.12*H)),0,1)[:,None]*0.85
deg=_np.bincount(E_.ravel(),minlength=Vn).astype(_np.float32)[:,None]+1e-6
for it in range(int(__import__('os').environ.get('LISSE_ZONE','250'))):
  S=_np.zeros_like(Wm); _np.add.at(S,E_[:,0],Wm[E_[:,1]]); _np.add.at(S,E_[:,1],Wm[E_[:,0]])
  Wm=Wm+masque*(S/deg-Wm)
Wm=Wm/_np.maximum(Wm.sum(1,keepdims=True),1e-6)
idx_=_np.where(masque[:,0]>0.01)[0]
for gi,g in enumerate(gl):
  col=Wm[idx_,gi]
  for i,wv in zip(idx_,col):
    if wv>0.002: g.add([int(i)],float(wv),'REPLACE')
    else: g.remove([int(i)])
print('[peau d un seul tenant] sommets lissés',len(idx_))
# ventre/tonneau : au galop, épaules et cuisses s'écartent et fendaient le ventre -> la peau du tonneau suit la colonne
_jamb=('Scapula','Humerus','Forearm','Femur','Tibia')
_gj=[g for g in ob.vertex_groups if g.name.startswith(_jamb)]
_s1=ob.vertex_groups.get('Spine1'); _s2=ob.vertex_groups.get('Spine2')
if _s1 and _s2 and _gj:
  _L=yB-yF; _a,_b=yF+0.38*_L,yB-0.45*_L; _r=0.2*_L; n_=0
  for v in ob.data.vertices:
    y=v.co.y
    f=min(1.0,max(0.0,(y-(_a-_r))/_r),max(0.0,((_b+_r)-y)/_r))
    if f<=0 or v.co.z<mn[2]+0.3*H: continue
    f*=0.7*min(1.0,max(0.0,(v.co.z-(mn[2]+0.3*H))/(0.08*H)))
    tot=0.0
    for g in _gj:
      try: w=g.weight(v.index)
      except RuntimeError: continue
      d=w*f; tot+=d
      if w-d>0.002: g.add([v.index],w-d,'REPLACE')
      else: g.remove([v.index])
    if tot>0:
      t=min(1.0,max(0.0,(y-yF)/_L))  # avant -> Spine2, arrière -> Spine1
      for g,p in ((_s2,1-t),(_s1,t)):
        try: w0=g.weight(v.index)
        except RuntimeError: w0=0.0
        g.add([v.index],w0+tot*p,'REPLACE')
      n_+=1
  print('[ventre -> colonne]',n_)
# Rodin : la queue sculptée suit uniquement les os de la queue (sinon elle reste collée aux jarrets et s'étire)
if RODIN:
  import mathutils as _mu
  _tb=[b for b in arm.data.bones if b.name.startswith('Tail')]
  _mw=ob.matrix_world.inverted()@arm.matrix_world
  _seg=[(b.name,_mw@b.head_local,_mw@b.tail_local) for b in _tb]
  for b in _tb:
    if not ob.vertex_groups.get(b.name): ob.vertex_groups.new(name=b.name)
  _ty=min(min(h.y,t.y) for _,h,t in _seg)
  n_=0
  for v in ob.data.vertices:
    p=v.co
    if p.y<_ty-0.02*H or p.z>_seg[0][1].z+0.05*H: continue
    ds=sorted(((_mu.geometry.intersect_point_line(p,h,t)[0]-p).length if 0<=_mu.geometry.intersect_point_line(p,h,t)[1]<=1 else min((p-h).length,(p-t).length),n) for n,h,t in _seg)
    if ds[0][0]>0.09*H: continue
    for ge in list(v.groups): ob.vertex_groups[ge.group].remove([v.index])
    w1=1.0/(ds[0][0]+1e-4); w2=1.0/(ds[1][0]+1e-4); s_=w1+w2
    ob.vertex_groups[ds[0][1]].add([v.index],w1/s_,'REPLACE'); ob.vertex_groups[ds[1][1]].add([v.index],w2/s_,'REPLACE'); n_+=1
  print('[queue sculptée -> os de la queue]',n_)
# jambes soudées (fanons qui se touchent) : chaque sommet bas suit sa propre jambe, et le pont entre les deux jambes est coupé
_os_j=('Humerus','Forearm','Cannon','Pastern','Femur','Tibia','MetaT','PasternB')
_gPL=ob.vertex_groups.get('Pastern.L'); _xs=[v.co.x for v in ob.data.vertices if any(ge.group==_gPL.index and ge.weight>0.9 for ge in v.groups)]
_sx=1.0 if (sum(_xs)/max(1,len(_xs)))>0 else -1.0; print('[côté gauche] x', round(sum(_xs)/max(1,len(_xs)),3), len(_xs))
_gL={g.index:g for g in ob.vertex_groups if g.name.startswith(_os_j) and g.name.endswith('.L')}
_gR={g.index:g for g in ob.vertex_groups if g.name.startswith(_os_j) and g.name.endswith('.R')}
_nom2g={g.name:g for g in ob.vertex_groups}
_zj=(mn[2]+0.22*H) if __import__('os').environ.get('JAMBES') else -1e9; _cote={}; n_=0
import mathutils as _mu
_mw2=ob.matrix_world.inverted()@arm.matrix_world
_bas={'F':('Forearm','Cannon','Pastern'),'B':('Tibia','MetaT','PasternB')}
for v in ob.data.vertices:
  if v.co.z>_zj: continue
  if any(ob.vertex_groups[ge.group].name.startswith('Tail') and ge.weight>0.05 for ge in v.groups): continue
  # jambe la plus proche (colonnes détectées), puis les 2 os de cette jambe les plus proches
  k=min(c.keys(),key=lambda kk:(v.co.x-c[kk][0])**2+(v.co.y-c[kk][1])**2)
  s_=1 if c[k][0]*_sx>0 else -1; suf='.L' if s_==1 else '.R'; _cote[v.index]=s_
  segs=[]
  for nm in _bas[k[1]]:
    b=arm.data.bones.get(nm+suf)
    if b and ob.vertex_groups.get(nm+suf):
      h=_mw2@b.head_local; t=_mw2@b.tail_local; q,f=_mu.geometry.intersect_point_line(v.co,h,t)
      d=(q-v.co).length if 0<=f<=1 else min((v.co-h).length,(v.co-t).length); segs.append((d,nm+suf))
  if len(segs)<2: continue
  segs.sort()
  for ge in list(v.groups): ob.vertex_groups[ge.group].remove([v.index])
  w1=1/(segs[0][0]+1e-3); w2=1/(segs[1][0]+1e-3)
  _nom2g[segs[0][1]].add([v.index],w1/(w1+w2),'REPLACE'); _nom2g[segs[1][1]].add([v.index],w2/(w1+w2),'REPLACE')
  n_+=1
import bmesh as _bm
_b=_bm.new(); _b.from_mesh(ob.data); _b.verts.ensure_lookup_table()
pont=[f for f in _b.faces if {_cote.get(v.index,0) for v in f.verts}>={1,-1}]
_bm.ops.delete(_b,geom=pont,context='FACES_ONLY'); _b.to_mesh(ob.data); _b.free(); ob.data.update()
print('[jambes séparées] sommets',n_,'faces du pont',len(pont))
# Rodin : fanons et mèches basses = morceaux détachés de la peau. Chaque morceau suit D'UN BLOC la jambe la plus proche
# (sinon les poids mélangent plusieurs jambes et le morceau s'étire en voile entre les sabots)
if RODIN:
  E_=np.array([e.vertices[:] for e in ob.data.edges]); Pv=np.array([v.co[:] for v in ob.data.vertices]); par=np.arange(len(Pv))
  def _f(i):
    r=i
    while par[r]!=r: r=par[r]
    while par[i]!=r: par[i],i=r,par[i]
    return r
  for a_,b_ in E_:
    ra,rb=_f(a_),_f(b_)
    if ra!=rb: par[ra]=rb
  ilots={}
  for i in range(len(Pv)): ilots.setdefault(_f(i),[]).append(i)
  corps_=max(ilots.values(),key=len); n_i=0; n_v=0
  _tg={g.index for g in ob.vertex_groups if g.name.startswith('Tail')}
  for il in ilots.values():
    if il is corps_ or len(il)<3: continue
    Q=Pv[il]
    if Q[:,2].max()>mn[2]+0.45*H: continue                         # morceau haut (crinière) : poids d'origine
    if sum(1 for i in il for ge in ob.data.vertices[i].groups if ge.group in _tg and ge.weight>0.05)>0.3*len(il): continue   # queue
    cx,cy=Q[:,0].mean(),Q[:,1].mean()
    k=min(c.keys(),key=lambda kk:(cx-c[kk][0])**2+(cy-c[kk][1])**2)
    suf='.L' if c[k][0]*_sx>0 else '.R'
    segs=[]
    for nm in _bas[k[1]]:
      b=arm.data.bones.get(nm+suf)
      if b and _nom2g.get(nm+suf): segs.append((nm+suf,_mw2@b.head_local,_mw2@b.tail_local))
    if len(segs)<2: continue
    for i in il:
      v=ob.data.vertices[i]; ds=[]
      for nm,h_,t_ in segs:
        q_,fr=_mu.geometry.intersect_point_line(v.co,h_,t_)
        ds.append(((q_-v.co).length if 0<=fr<=1 else min((v.co-h_).length,(v.co-t_).length),nm))
      ds.sort()
      for ge in list(v.groups): ob.vertex_groups[ge.group].remove([i])
      w1=1/(ds[0][0]+0.02*H); w2=1/(ds[1][0]+0.02*H)
      _nom2g[ds[0][1]].add([i],w1/(w1+w2),'REPLACE'); _nom2g[ds[1][1]].add([i],w2/(w1+w2),'REPLACE')
    n_i+=1; n_v+=len(il)
  print('[morceaux bas -> une jambe]',n_i,'morceaux',n_v,'sommets')
  # démêler les soudures : bas de jambe gauche/droite mêlés, ou bout de queue mêlé à un fanon
  _bas_os=('Cannon','Pastern','MetaT','PasternB') if __import__('os').environ.get('DEMELER') else ()
  def membre(nom):
    if not _bas_os: return None
    if nom.startswith('Tail'): return 'queue'
    for b_ in _bas_os:
      if nom.split('.')[0]==b_: return ('AV' if b_ in ('Cannon','Pastern') else 'AR')+nom[-2:]
    return None
  appart={}; n_d=0
  for v in ob.data.vertices:
    tot={}
    for ge in v.groups:
      m_=membre(ob.vertex_groups[ge.group].name)
      if m_: tot[m_]=tot.get(m_,0)+ge.weight
    if sum(tot.values())<0.3: continue
    if len(tot)<2:
      appart[v.index]=next(iter(tot)); continue
    gagnant=max(tot,key=tot.get); appart[v.index]=gagnant
    for ge in list(v.groups):
      nm=ob.vertex_groups[ge.group].name; m_=membre(nm)
      if m_ and m_!=gagnant:
        w=ge.weight; ob.vertex_groups[ge.group].remove([v.index])
        # le poids perdu va à l'os du même étage du membre gagnant (ou au dernier os de la queue)
        if gagnant=='queue': cible='Tail5'
        else:
          base=nm.split('.')[0]; av=gagnant.startswith('AV'); suf=gagnant[-2:]
          eq={'Cannon':'Cannon','Pastern':'Pastern','MetaT':'Cannon','PasternB':'Pastern'} if av else {'Cannon':'MetaT','Pastern':'PasternB','MetaT':'MetaT','PasternB':'PasternB','Tail1':'PasternB','Tail2':'PasternB','Tail3':'PasternB','Tail4':'PasternB','Tail5':'PasternB'}
          cible=eq.get(base,'Pastern' if av else 'PasternB')+suf
        g2=_nom2g.get(cible)
        if g2:
          try: w0=g2.weight(v.index)
          except RuntimeError: w0=0.0
          g2.add([v.index],w0+w,'REPLACE')
      n_d+=1
  _b=bmesh.new(); _b.from_mesh(ob.data); _b.verts.ensure_lookup_table()
  coupe=[f for f in _b.faces if len({appart[v.index] for v in f.verts if v.index in appart})>1] if _bas_os else []
  bmesh.ops.delete(_b,geom=coupe,context='FACES_ONLY'); _b.to_mesh(ob.data); _b.free(); ob.data.update()
  print('[soudures démêlées] sommets',n_d,'faces coupées',len(coupe))
# le corps ne suit pas les os de la queue (la queue est faite de poils) : leur poids passe au bassin
tg=[] if RODIN else [g for g in ob.vertex_groups if g.name.startswith('Tail')]; hips=ob.vertex_groups.get('Hips') or ob.vertex_groups.new(name='Hips')
ids={g.index for g in tg}; n_=0
for v in ob.data.vertices:
  w=sum(ge.weight for ge in v.groups if ge.group in ids)
  if w>0:
    hw=next((ge.weight for ge in v.groups if ge.group==hips.index),0.0); hips.add([v.index],hw+w,'REPLACE'); n_+=1
for g in tg: ob.vertex_groups.remove(g)
print('[croupe -> bassin]',n_)
# animations : remettre les translations à l'échelle
for act in bpy.data.actions:
  act.name=act.name.replace('_Frison','')
  for fc in act.fcurves:
    if fc.data_path.endswith('location'):
      s=(ax,ay,az)[fc.array_index]
      for kp in fc.keyframe_points: kp.co[1]*=s; kp.handle_left[1]*=s; kp.handle_right[1]*=s
# allure du frison : action des genoux très relevée au trot, foulée ample et fière
from mathutils import Quaternion
AMP={'Trot':{'Humerus':1.35,'Forearm':1.4,'Cannon':1.08,'Tibia':1.12,'MetaT':1.08},
     'Walk':{'Humerus':1.18,'Forearm':1.2,'Tibia':1.06},
     'Gallop':{'Humerus':1.1,'Forearm':1.12}}
for act in bpy.data.actions:
  tab=AMP.get(act.name)
  if not tab: continue
  for b in arm.pose.bones:
    k=next((v for kk,v in tab.items() if b.name.startswith(kk+'.')),None)
    if not k: continue
    fcs=[act.fcurves.find(f'pose.bones["{b.name}"].rotation_quaternion',index=i) for i in range(4)]
    if any(fc is None for fc in fcs) or len({len(fc.keyframe_points) for fc in fcs})!=1: continue
    for j in range(len(fcs[0].keyframe_points)):
      q=Quaternion([fc.keyframe_points[j].co[1] for fc in fcs]); ax,an=q.to_axis_angle()
      q2=Quaternion(ax,an*k)
      for i,fc in enumerate(fcs):
        kp=fc.keyframe_points[j]; d=q2[i]-kp.co[1]; kp.co[1]+=d; kp.handle_left[1]+=d; kp.handle_right[1]+=d
  print('[allure frison]',act.name)
# queue : battements plus doux (les animations d'origine la font fouetter trop fort)
for act in bpy.data.actions:
  for b in arm.pose.bones:
    if not b.name.startswith('Tail'): continue
    fcs=[act.fcurves.find(f'pose.bones["{b.name}"].rotation_quaternion',index=i) for i in range(4)]
    if any(fc is None for fc in fcs) or len({len(fc.keyframe_points) for fc in fcs})!=1: continue
    for j in range(len(fcs[0].keyframe_points)):
      q=Quaternion([fc.keyframe_points[j].co[1] for fc in fcs]); ax,an=q.to_axis_angle(); q2=Quaternion(ax,an*0.45)
      for i,fc in enumerate(fcs):
        kp=fc.keyframe_points[j]; d=q2[i]-kp.co[1]; kp.co[1]+=d; kp.handle_left[1]+=d; kp.handle_right[1]+=d
if not arm.animation_data: arm.animation_data_create()
for act in bpy.data.actions:
  tr=arm.animation_data.nla_tracks.new(); tr.name=act.name; tr.strips.new(act.name,0,act); tr.mute=True
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT,NOM+'-rig.blend'))
print('[ok]',len(P),'sommets')

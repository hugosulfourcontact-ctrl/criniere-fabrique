import bpy,sys,os,math
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; BL,OUT=a[0],a[1]
bpy.ops.wm.open_mainfile(filepath=BL); sc=bpy.context.scene
arm=bpy.data.objects['Cheval_Rig']
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(1,1,1,1); w.node_tree.nodes['Background'].inputs[1].default_value=1.2
sc.render.engine='BLENDER_EEVEE_NEXT'; sc.render.resolution_x=600; sc.render.resolution_y=500
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); cam.data.type='ORTHO'; cam.data.ortho_scale=1.25
import os as _o; v=_o.environ.get('VUE','cote'); cam.location=(2.5,0,0.05) if v=='cote' else (1.2,2.2,0.4); cam.rotation_euler=(math.radians(90),0,math.radians(90)) if v=='cote' else (Vector((0,0,0))-Vector(cam.location)).to_track_quat('-Z','Y').to_euler(); sc.camera=cam
for act,f in (('Idle',0),('Walk',6),('Trot',4),('Gallop',3),('Gallop',9),('Gallop_Jump',8)):
  arm.animation_data.action=bpy.data.actions[act]; sc.frame_set(f)
  sc.render.filepath=os.path.join(OUT,f'pose-{act}-{f}.png'); bpy.ops.render.render(write_still=True)

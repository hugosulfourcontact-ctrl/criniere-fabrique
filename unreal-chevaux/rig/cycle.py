import bpy,sys,os,math
a=sys.argv[sys.argv.index('--')+1:]; BL,OUT,ACT=a[0],a[1],a[2]
bpy.ops.wm.open_mainfile(filepath=BL); sc=bpy.context.scene
arm=bpy.data.objects['Cheval_Rig']; act=bpy.data.actions[ACT]; arm.animation_data.action=act
for o in sc.objects:
  if o.type=='MESH' and not o.name.startswith('Corps'): o.hide_render=True
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(1,1,1,1); w.node_tree.nodes['Background'].inputs[1].default_value=1.2
sc.render.engine='BLENDER_EEVEE_NEXT'; sc.render.resolution_x=600; sc.render.resolution_y=500
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); cam.data.type='ORTHO'; cam.data.ortho_scale=1.35
cam.location=(2.5,0,0.0); cam.rotation_euler=(math.radians(90),0,math.radians(90)); sc.camera=cam
# ligne de sol
bpy.ops.mesh.primitive_plane_add(size=4,location=(0,0,-0.493)); pl=bpy.context.object
n=int(act.frame_range[1]); fr=[round(i*n/6) for i in range(6)]
for i,f in enumerate(fr):
  sc.frame_set(f); sc.render.filepath=os.path.join(OUT,f'cyc-{i}.png'); bpy.ops.render.render(write_still=True)

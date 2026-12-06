# Vues orthographiques de profil de la tête (couleur pure de la texture) pour repérer les yeux à la main.
import bpy,sys,os,math
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; BL,OUT=a
bpy.ops.wm.open_mainfile(filepath=BL); sc=bpy.context.scene
arm=bpy.data.objects['Cheval_Rig']; arm.data.pose_position='REST'
for o in sc.objects:
  if o.type=='MESH' and not o.name.startswith('Corps'): o.hide_render=True
body=[o for o in sc.objects if o.name.startswith('Corps')][0]
for m in body.data.materials:
  nt=m.node_tree; tex=[n for n in nt.nodes if n.type=='TEX_IMAGE' and n.image.colorspace_settings.name=='sRGB'][0]
  out=[n for n in nt.nodes if n.type=='OUTPUT_MATERIAL'][0]; em=nt.nodes.new('ShaderNodeEmission'); nt.links.new(tex.outputs['Color'],em.inputs['Color']); nt.links.new(em.outputs[0],out.inputs['Surface'])
poll=arm.matrix_world@arm.data.bones['Head'].head_local
C=Vector((0,poll.y-0.06,poll.z-0.05)); S=0.32
sc.render.engine='BLENDER_EEVEE_NEXT'; sc.render.resolution_x=sc.render.resolution_y=800
sc.view_settings.view_transform='Standard'
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(0.5,0.7,0.5,1)
for sgn,nom in ((1,'G'),(-1,'D')):
  cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); cam.data.type='ORTHO'; cam.data.ortho_scale=S
  cam.location=C+Vector((sgn*2,0,0)); cam.rotation_euler=(C-cam.location).to_track_quat('-Z','Y').to_euler(); sc.camera=cam
  sc.render.filepath=os.path.join(OUT,f'tete-{nom}.png'); bpy.ops.render.render(write_still=True)
print('[cadre]',tuple(C),S)

# Exporte cheval + crins + squelette + 8 animations en GLB compressé (Draco, textures WebP) pour le menu.
import bpy,sys,os
a=sys.argv[sys.argv.index('--')+1:]; BL,OUT=a
bpy.ops.wm.open_mainfile(filepath=BL); sc=bpy.context.scene
arm=bpy.data.objects['Cheval_Rig']
for p in arm.pose.bones: p.scale=(1,1,1)   # garde-fou : une échelle d'os non animée cisaille les jambes dans le jeu
ad=arm.animation_data
for tr in list(ad.nla_tracks): ad.nla_tracks.remove(tr)
ad.action=None
for act in bpy.data.actions:
  act.use_fake_user=True
  tr=ad.nla_tracks.new(); tr.name=act.name; tr.strips.new(act.name,0,act)
# CADENCE48="Gallop" : export à 48 images/s. Les actions listées sont DÉJÀ à 48 i/s (ex. galop recalé sur 20 images = même durée
# qu'avant sur 10) ; toutes les autres sont étirées ×2 (même durée réelle, deux fois plus d'images intermédiaires = mouvement plus fin).
# CADENCE=96 CADENCE_DEJA="Walk,Trot,Canter,Gallop" : les actions listées sont déjà à 96 i/s, les autres (24 i/s) sont étirées ×4.
if os.environ.get('CADENCE'):
    os.environ['CADENCE48'] = os.environ.get('CADENCE_DEJA', '')
FPS_CIBLE = int(os.environ.get('CADENCE', '48')); BASE = 24
if os.environ.get('CADENCE48') is not None:
    deja = set(x for x in os.environ['CADENCE48'].split(',') if x)
    for act in bpy.data.actions:
        if act.name in deja: continue
        for fc in act.fcurves:
            for kp in fc.keyframe_points: kp.co.x *= FPS_CIBLE / BASE; kp.handle_left.x *= FPS_CIBLE / BASE; kp.handle_right.x *= FPS_CIBLE / BASE
            fc.update()
    for tr in list(ad.nla_tracks): ad.nla_tracks.remove(tr)
    for act in bpy.data.actions:
        tr=ad.nla_tracks.new(); tr.name=act.name; tr.strips.new(act.name,0,act)
    sc.render.fps = FPS_CIBLE
# INFLUENCES=8 : garde jusqu'à 8 os par sommet (glTF JOINTS_0 + JOINTS_1, lus par Babylon). Par défaut l'export n'en garde que 4,
# or Rodin en met jusqu'à 9 : la coupe à 4 étirait la peau (arêtes p99,9 0,79 -> 1,86, sommets déplacés jusqu'à 10 cm au galop).
INFL = int(os.environ.get('INFLUENCES', '4'))
if INFL > 4:
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.vertex_groups:
            bpy.context.view_layer.objects.active = o
            for x in bpy.context.selected_objects: x.select_set(False)
            o.select_set(True)
            bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=INFL)
            bpy.ops.object.vertex_group_normalize_all(group_select_mode='BONE_DEFORM', lock_active=False)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=False, export_animations=True,
  export_animation_mode='NLA_TRACKS', export_skins=True, export_all_influences=INFL > 4, export_draco_mesh_compression_enable=os.environ.get('DRACO','1')=='1',
  export_draco_mesh_compression_level=7, export_image_format='WEBP', export_image_quality=85, export_vertex_color=os.environ.get('COULEUR','MATERIAL'),
  export_yup=True, export_optimize_animation_size=False, export_force_sampling=True, export_frame_step=1,
  # formes correctives (corr_*) : exportées comme morph targets, SANS normales (taille) ni animation (le jeu les dose selon l'angle des articulations) ;
  # les infos de dosage (angles) partent dans les extras du maillage
  export_morph=os.environ.get('MORPH', '1') == '1', export_morph_normal=False, export_morph_animation=False, export_extras=True)
print('[ok]',os.path.getsize(OUT)//1024,'Ko')

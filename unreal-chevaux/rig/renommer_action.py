# Remplace l'action <Ancienne> par <Nouvelle> (l'ancienne est supprimée, la nouvelle prend son nom).
# Blender -b --factory-startup -P renommer_action.py -- <cheval.blend> <Nouvelle> <Ancienne>
import bpy, sys
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0])
new, old = bpy.data.actions[a[1]], bpy.data.actions.get(a[2])
if old: bpy.data.actions.remove(old)
new.name = a[2]; new.use_fake_user = True; bpy.ops.wm.save_mainfile(); print('[renommée]', a[1], '->', a[2])

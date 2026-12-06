import bpy,sys,numpy as np
fs=sys.argv[sys.argv.index('--')+1:]; out=fs.pop(0)
ims=[]
for f in fs:
  im=bpy.data.images.load(f); w,h=im.size; ims.append(np.array(im.pixels[:],np.float32).reshape(h,w,4))
rows=[np.concatenate(ims[i:i+3],1) for i in range(0,len(ims),3)]
g=np.concatenate(rows[::-1],0); h,w=g.shape[:2]
im=bpy.data.images.new('g',w,h); im.pixels.foreach_set(g.ravel()); im.filepath_raw=out; im.file_format='PNG'; im.save()

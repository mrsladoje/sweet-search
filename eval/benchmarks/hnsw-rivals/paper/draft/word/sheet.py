import sys,glob
from PIL import Image
fs=sorted(glob.glob(sys.argv[1]+'/pg-*.jpg'))
n=int(sys.argv[2])
for k in range(0,len(fs),n):
    ims=[Image.open(f) for f in fs[k:k+n]]
    w,h=ims[0].size
    cols=min(n,3); rows=(len(ims)+cols-1)//cols
    S=Image.new('RGB',(w*cols,h*rows),'white')
    for i,im in enumerate(ims): S.paste(im,((i%cols)*w,(i//cols)*h))
    S.save(sys.argv[1]+'/sheet-%02d.jpg'%(k//n),quality=80)

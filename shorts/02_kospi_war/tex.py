"""금속 글자 만들기 → t.png. 이 폴더에서 실행: python tex.py (numpy, scipy, Pillow 필요)"""
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from scipy.ndimage import distance_transform_edt as E,gaussian_filter as G
W,H=1000,420; f=ImageFont.truetype('../../backend/static/fonts/Pretendard-Bold.otf',360)
m=Image.new('L',(W,H)); ImageDraw.Draw(m).text((W/2,H/2),'−7.2%',font=f,fill=255,anchor='mm'); a=np.asarray(m)/255.
z=G(np.minimum(E(a>.5),15).astype(float),1.6); rng=np.random.default_rng(3); br=G(rng.normal(size=(H,W)),(.6,26)); br/=br.std(); z+=br*.10
dy,dx=np.gradient(z); n=np.stack([-dx,-dy,np.full_like(dx,.9)],-1); n/=np.linalg.norm(n,axis=-1,keepdims=True)
ry=2*n[...,2]*n[...,1]; rx=2*n[...,2]*n[...,0]; yy=np.linspace(0,1,H)[:,None]
sky=.34+.42*np.exp(-((ry+.62)/.26)**2)+.5*np.exp(-((rx+ry*.6+.75)/.22)**2)+.26*np.exp(-((yy-.36)/.05)**2)*(abs(ry)<.35)+.10*(1-yy)+.022*br
c=sky[...,None]*np.array([.86,.95,1.10]); c+=np.clip(ry-.3,0,1)[...,None]*np.array([.1,.45,1.1])*.8
Image.fromarray((np.dstack([np.clip(c,0,1),a])*255).astype('uint8')).save('t.png')

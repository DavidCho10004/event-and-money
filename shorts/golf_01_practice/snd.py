"""효과음 + 배경음악 + 목소리 → s.wav. 시각은 cue.json(node r.js 0), 목소리는 say.py. 전부 직접 합성한 소리다."""
import json,wave,numpy as np
sr=44100;C=json.load(open('cue.json'));T=C['total'];n=int(T*sr);o=np.zeros(n);mu=np.zeros(n);vo=np.zeros(n);r=np.random.default_rng(3);U=lambda d:np.arange(int(d*sr))/sr;K=C['CUT'];N=lambda m:440*2**((m-69)/12)
def add(b,s,at,g=1):
    i=int(at*sr);s=s[:max(0,n-i)];b[i:i+len(s)]+=s*g
def lp(x,k):return np.convolve(x,np.ones(k)/k,'same')
def sweep(f):return np.sin(6.283*np.cumsum(f)/sr)
def pluck(f,d=.35,g=.12):   # 통통 튀는 피치카토
    u=U(d);return (np.sin(6.283*f*u)+.5*np.sin(12.566*f*u)*np.exp(-u*14)+.25*np.sin(18.85*f*u)*np.exp(-u*25))*np.exp(-u*11)*np.clip(u/.003,0,1)*g
def pop(f=500,g=.3):
    u=U(.12);return sweep(f*(1+2*u/.12))*np.exp(-u*28)*g
def thud(g=.4):
    u=U(.35);return (sweep(140*np.exp(-u*9)+42)*np.exp(-u*11)+lp(r.normal(size=len(u)),40)*np.exp(-u*22))*g
def whoosh(d=.3,g=.5,k0=30,k1=6):   # 휙: 지나가며 밝아졌다 어두워지는 바람
    u=U(d);w=r.normal(size=len(u));p=u/d;e=np.sin(np.pi*p**.7)**2;m=e;return (lp(w,k0)*(1-m)*2+(lp(w,k1)-lp(w,k0*2))*m*1.6)*e*g
def horn(f,d,g=.12,wah=5):   # 와와 나팔
    u=U(d);x=sum(np.sin(6.283*f*k*u*(1+0))/k*np.exp(-(k-1)*(.55+.4*np.sin(6.283*wah*u))) for k in range(1,9));return x*np.clip(u/.03,0,1)*np.clip((d-u)/.08,0,1)*g
# 음악: 살금살금 피치카토. 점점 빨라지다 '드디어 친다'에서 멈춘다
bass=[45,52,45,52,43,50,43,50];mel=[0,69,0,72,71,69,0,64,0,67,0,71,69,67,0,62]
def music(a,z,b0,b1):
    t=a;k=0
    while t<z:
        add(mu,pluck(N(bass[(k//2)%8]),.4,.17),t) if k%2==0 else add(mu,pluck(N(bass[(k//2)%8]+19),.2,.05),t)
        q=mel[k%16]
        if q:add(mu,pluck(N(q),.3,.1),t);add(mu,pluck(N(q+12),.3,.03),t)
        t+=b0+(b1-b0)*(t-a)/(z-a);k+=1
music(.0,K['lapse'],.2,.2);music(K['lapse'],K['got']-.15,.17,.1)
for i,(a,d) in enumerate(C['SW']):
    if i==C['REAL']:continue
    add(o,whoosh(.32,.75 if i<4 else .55),a+d*.56);add(o,pop(420+35*i,.13),a+d*.6)
# 시간이 휙휙: 똑딱 시계, 새소리, 바람
for k,t in enumerate(np.arange(K['lapse']+.2,K['got']-.4,.21)):add(o,pluck([1900,1500][k%2],.05,.07),t)
u=U(2.2);w=r.normal(size=len(u));add(o,lp(w,50)*np.sin(np.pi*u/2.2)*(1+.4*np.sin(u*9))*.5,9.5)
def chirp(t,g=.06):
    for k in range(3):
        u=U(.08);add(o,sweep(3000+900*np.sin(np.pi*u/.08))*np.sin(np.pi*u/.08)*g,t+k*.11)
for t in(.6,10.9,12.6,13.5):chirp(t)
# 감 잡았어: 반짝
for k,m in enumerate((76,81,85,88,93)):add(o,pluck(N(m),.8,.1),K['got']+k*.05)
# 드디어 친다: 북 굴리기 → 부웅
a,z=K['ready']+.35,C['SW'][C['REAL']][0]+.66;t=a
while t<z:
    u=U(.09);add(o,(lp(r.normal(size=len(u)),5)*.5+np.sin(6.283*185*u)*.5)*np.exp(-u*45)*(.1+.28*((t-a)/(z-a))**1.6),t);t+=.043
add(o,pop(600,.25),K['ready']+.3);add(o,whoosh(.75,1.5,45,5),18.62);u=U(.7);add(o,sweep(300+500*np.exp(-u*3)+90*np.sin(u*42))*.16*np.exp(-u*3)*np.clip(u/.02,0,1),18.8)
# 공: 침묵, 귀뚜라미, 톡
u=U(.05)
for t in(19.8,20.25):
    for k in range(4):add(o,np.sin(6.283*4300*u)*np.sin(np.pi*u/.05)*.045,t+k*.062)
for k in range(3):add(o,pop(330,.12),19.8+k*.22)
add(o,pop(760,.45),C['DROP']+.2);add(o,pluck(N(79),.5,.16),C['DROP']+.24)
# 변명, 단체로 쓰러짐
add(o,pluck(N(52),.7,.2),K['prac']);add(o,pluck(N(51),.7,.2),K['prac']+.09)
for i in range(3):add(o,thud(.6),C['FALL']+.24+i*.07)
u=U(.3);add(o,sweep(900*np.exp(-u*4)+200)*.12*np.exp(-u*4),C['FALL'])
for m,t,d in((62,23.72,.24),(61,23.98,.24),(60,24.24,.24),(59,24.5,.48)):add(o,horn(N(m-5),d,.1),t)
# 목소리
D=json.load(open('voice.json'));v0=D['sr']
for k,t in C['SAY']:
    x=np.load(f'v_{k}.npy');add(vo,np.interp(np.arange(0,int(D[k]['len']*sr))/sr,np.arange(len(x))/v0,x),t,1.0 if k.startswith('what') else 1.3)
e=np.clip(lp((abs(vo)>.02).astype(float),int(.2*sr))*2,0,1);duck=1-.5*lp(e,int(.1*sr))
m=(mu*1.1+o*.8)*duck+vo*1.6;m*=np.clip((T-np.arange(n)/sr)/.15,0,1);m=np.tanh(m*1.45);m*=.72/abs(m).max()
f=wave.open('s.wav','wb');f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes((m*32767).astype('<i2').tobytes())

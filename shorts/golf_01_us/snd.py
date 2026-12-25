"""효과음 + 래그타임 음악 + 목소리 → s.wav. 시각은 cue.json(node r.js 0), 목소리는 say.py. 전부 직접 합성한 소리다."""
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
def xylo(m,g=.16,d=.35):   # 실로폰: 뼈 소리
    u=U(d);f=N(m);return (np.sin(6.283*f*u)*np.exp(-u*14)+.5*np.sin(6.283*3.93*f*u)*np.exp(-u*30)+.2*np.sin(6.283*9.2*f*u)*np.exp(-u*60))*g
def banjo(f,d=.45,g=.11):   # 밴조처럼 짧고 밝은 줄 소리
    u=U(d);return sum(np.sin(6.283*f*k*u*(1+.0004*k*k))/k**.8*np.exp(-u*(6+3.2*k)) for k in range(1,10))*np.clip(u/.002,0,1)*g
# 음악: 쿵짝쿵짝 래그타임(C-A7-D7-G7). 점점 빨라지다 'HERE WE GO'에서 멈춘다
ch=[(36,43,(64,67,72)),(33,40,(61,64,67)),(38,45,(60,66,69)),(31,38,(59,65,67))];mel=[76,0,79,76,81,79,76,0, 73,0,76,73,79,76,73,0, 78,0,81,78,84,81,78,0, 77,79,77,74,71,74,79,0]
def music(a,z,b0,b1):
    t=a;k=0
    while t<z:
        lo,hi,c=ch[(k//8)%4]
        if k%2==0 and k%4==0:add(mu,pluck(N(lo+12),.4,.24),t)
        elif k%4==2:
            add(mu,pluck(N(hi+12),.3,.16),t)
        else:
            for m in c:add(mu,banjo(N(m),.18,.03),t)
        q=mel[k%32]
        if q:add(mu,banjo(N(q-12),.45,.09),t)
        t+=b0+(b1-b0)*(t-a)/(z-a);k+=1
music(.0,K['lapse'],.16,.16);music(K['lapse'],K['got']-.15,.14,.085)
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
add(o,xylo(100,.2,.9),16.25);add(o,xylo(107,.12,.9),16.29);add(o,pop(600,.25),K['ready']+.3);add(o,whoosh(.75,1.5,45,5),18.62);u=U(.7);add(o,sweep(300+500*np.exp(-u*3)+90*np.sin(u*42))*.16*np.exp(-u*3)*np.clip(u/.02,0,1),18.8)
# 공: 침묵, 귀뚜라미, 톡
u=U(.05)
for k in range(5):add(o,xylo(88-3*k,.13),C['BONE']+k*.05)      # 해골로 변함
z1=C['BFLY']-19.6;u=U(z1);add(o,(sweep(205+25*np.sin(u*23)+12*np.sin(u*61))+.6*sweep(410+50*np.sin(u*23)))*.07*np.clip(u/.2,0,1)*np.clip((z1-u)/.04,0,1),19.6)   # 파리
u=U(.5);add(o,(sweep(230+60*u+20*np.sin(u*40))+.6*sweep(460+120*u))*.06*np.exp(-u*5),C['DROP'])
u=U(.05)
for t in(20.3,):
    for k in range(4):add(o,np.sin(6.283*4300*u)*np.sin(np.pi*u/.05)*.045,t+k*.062)
add(o,pop(760,.45),C['DROP']+.2);add(o,pluck(N(79),.5,.16),C['DROP']+.24)
# 변명, 단체로 쓰러짐
add(o,pluck(N(52),.7,.2),K['prac']);add(o,pluck(N(51),.7,.2),K['prac']+.09)
for i in range(3):add(o,thud(.6),C['FALL']+.24+i*.07)
u=U(.3);add(o,sweep(900*np.exp(-u*4)+200)*.12*np.exp(-u*4),C['FALL'])
for k,m in enumerate((84,79,88,76,81,72,77,69,74,67,72)):add(o,xylo(m,.15),C['FALL']+.12+k*.055)     # 뼈 와르르
# 두둥 탁, 칭!
q=C['FALL']+.95
for t,f in((q,165),(q+.16,120)):
    u=U(.25);add(o,(sweep(f*(1+.6*np.exp(-u*40)))*np.exp(-u*13)+lp(r.normal(size=len(u)),6)*np.exp(-u*40)*.5)*.5,t)
u=U(.75);w=r.normal(size=len(u));add(o,(w-lp(w,5))*(np.exp(-u*6)*.22+np.exp(-u*60)*.2),q+.36)
# 목소리
D=json.load(open('voice.json'));v0=D['sr']
for k,t in C['SAY']:
    x=np.load(f'v_{k}.npy');add(vo,np.interp(np.arange(0,int(D[k]['len']*sr))/sr,np.arange(len(x))/v0,x),t,1.0 if k.startswith('what') else 1.3)
e=np.clip(lp((abs(vo)>.02).astype(float),int(.2*sr))*2,0,1);duck=1-.5*lp(e,int(.1*sr))
m=(mu*1.1+o*.8)*duck+vo*1.6;m*=np.clip((T-np.arange(n)/sr)/.15,0,1);m=np.tanh(m*1.45);m*=.72/abs(m).max()
f=wave.open('s.wav','wb');f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes((m*32767).astype('<i2').tobytes())

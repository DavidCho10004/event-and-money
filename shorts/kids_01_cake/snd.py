"""효과음 + 배경음악 + 목소리 → s.wav. 시각은 cue.json(node r.js 0.5), 목소리는 say.py. 전부 직접 합성한 소리다."""
import json,wave,numpy as np
sr=44100;C=json.load(open('cue.json'));T=C['total'];n=int(T*sr);o=np.zeros(n);mu=np.zeros(n);vo=np.zeros(n);r=np.random.default_rng(3);U=lambda d:np.arange(int(d*sr))/sr
def add(b,s,at,g=1):
    i=int(at*sr);s=s[:max(0,n-i)];b[i:i+len(s)]+=s*g
def lp(x,k):return np.convolve(x,np.ones(k)/k,'same')
def sweep(f):return np.sin(6.283*np.cumsum(f)/sr)
def boing(d,f0,g=.35):   # 용수철: 출렁이며 내려가는 음
    u=U(d);f=f0*(1+.55*np.exp(-u*5)*np.sin(6.283*13*u))*(1+.35*np.exp(-u*9));w=sweep(f)+.35*sweep(f*2.01)+.15*sweep(f*3.02);return w*np.exp(-u*3.6/d)*np.clip(u/.004,0,1)*g
def pluck(f,d=.6,g=.12):
    u=U(d);return (np.sin(6.283*f*u)+.45*np.sin(6.283*2*f*u)*np.exp(-u*9)+.2*np.sin(6.283*4*f*u)*np.exp(-u*20))*np.exp(-u*6)*np.clip(u/.003,0,1)*g
def pop(f=500,g=.3):
    u=U(.12);return sweep(f*(1+2.2*u/.12))*np.exp(-u*28)*g
def thud(g=.4):
    u=U(.3);return (sweep(150*np.exp(-u*9)+45)*np.exp(-u*13)+lp(r.normal(size=len(u)),40)*np.exp(-u*25))*g
N=lambda m:440*2**((m-69)/12)
# 음악: 밝은 통통 멜로디. 세 번째 도약에서 멈추고, 케이크를 먹을 때 다시 나온다
b=.3;ch=[(60,64,67),(57,60,64),(65,69,72),(67,71,74)];mel=[72,76,79,76,74,72,76,0,72,76,81,79,76,74,72,0]
def music(a,z):
    k=0
    while a+k*b<z:
        t=a+k*b;c=ch[(k//4)%4];
        if k%2==0:add(mu,pluck(N(c[0]-12),.5,.13),t)
        else:
            for m in c:add(mu,pluck(N(m),.25,.035),t)
        q=mel[k%16]
        if q:add(mu,pluck(N(q),.5,.085),t)
        k+=1
music(0,C['jumps'][2]-1.8);music(C['yum']+.75,T-.3)
# 등장 두 번 튀기
add(o,boing(.45,240),0,.7);add(o,boing(.45,260),.525,.8);add(o,boing(.5,230),1.05,.9)
for k,(c,j) in enumerate(zip(C['counts'],C['jumps'])):
    for i in range(3):
        u=U(.28);add(o,sweep(170-25*i+90*np.sin(u*40)*np.exp(-u*9))*np.exp(-u*9)*.16*(1+.3*k),c+i*C['beat']);add(o,pop(420+130*i,.16),c+i*C['beat'])
    add(o,boing([.7,.95,1.5][k],[250,290,340][k],[.38,.42,.5][k]),j)
for x in C['lands']:add(o,thud(.45),x);add(o,boing(.6,190,.26),x+.02)
add(o,sum(pluck(f,.9,.06) for f in(987,1319)),C['lands'][1]+.1)
for k in range(5):add(o,pluck([1568,1760][k%2],.25,.05),C['lands'][1]+.25+k*.18)     # 어지러움 새소리
for x,m in((6.05,58),(6.3,54)):add(o,pluck(N(m),.5,.13),x)                           # 실망
# 세 번째: 부르르 → 슝 → 조용한 우주 → 휘파람처럼 떨어짐
u=U(1.1);add(o,lp(r.normal(size=len(u)),25)*(1+np.sin(6.283*24*u))*.35*(u/1.1)**1.5,13.7)
u=U(2.0);add(o,(sweep(320+900*(u/2)**.6)*.11+(lambda w:w-lp(w,14))(r.normal(size=len(u)))*.05)*np.exp(-u*1.2)*np.clip(u/.05,0,1),C['jumps'][2]+.1)
for k,m in enumerate((84,88,91,96,91,88)):add(o,pluck(N(m),1.4,.055),16.95+k*.16)
d=C['splat']-C['fall'];u=U(d);add(o,sweep(1750*2**(-2.1*u/d)*(1+.012*np.sin(u*45)))*.17*np.clip(u/.05,0,1)*np.clip((d-u)/.03,0,1),C['fall'])
# 철퍼덕
u=U(.7);w=r.normal(size=len(u));add(o,lp(w,9)*np.exp(-u*9)*1.0+lp(w,60)*np.exp(-u*6)*2.2,C['splat']);add(o,thud(.6),C['splat'])
for k in range(14):add(o,pop(r.uniform(180,420),.1),C['splat']+.12+r.exponential(.25))
add(o,boing(1.0,210,.2),C['splat']+.25);add(o,pop(360,.5),C['pop']);add(o,boing(.5,330,.2),C['pop'])
add(o,pop(700,.1),C['pop']+.55)                                                        # 체리가 머리에 톡
for k,m in enumerate((72,76,79,84)):add(o,pluck(N(m),1.2,.12),T-1.35+k*.11)
# 목소리
D=json.load(open('voice.json'));v0=D['sr'];g=lambda k:np.interp(np.arange(0,int(D[k]['len']*sr))/sr,np.arange(len(np.load(f'v_{k}.npy')))/v0,np.load(f'v_{k}.npy'))
S=[('wow',C['wow']+.95),('uh',C['uh']),('high',C['high']),('yum',C['yum'])]+[('again',x) for x in C['again']]+[('jump',j+.02) for j in C['jumps']]+[(f'n{i+1}',c+i*C['beat']) for c in C['counts'] for i in range(3)]
for k,x in S:add(vo,g(k),x,1.5 if k[0]=='n' or k=='jump' else 1.25)
e=np.clip(lp((abs(vo)>.02).astype(float),int(.2*sr))*2,0,1);duck=1-.55*lp(e,int(.1*sr))
m=(mu*1.25+o*.8)*duck+vo*1.6;m*=np.clip((T-np.arange(n)/sr)/.25,0,1);m=np.tanh(m*1.25);m*=.84/abs(m).max()
f=wave.open('s.wav','wb');f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes((m*32767).astype('<i2').tobytes())

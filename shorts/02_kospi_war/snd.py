"""효과음 합성 + 목소리 섞기 → s.wav. 시각은 arr.json(node r.js 0.5 를 먼저 실행하면 갱신), 목소리는 voice.wav(say.py)"""
import numpy as np,json,wave
sr=44100;C=json.load(open('arr.json'));T=C['total'];n=int(T*sr);o=np.zeros((n,2));r=np.random.default_rng(5);t=np.arange(n)/sr
def add(s,at,pan=.5,g=1):
    i=int(at*sr);s=s[:n-i];o[i:i+len(s),0]+=s*g*(1-pan)*1.4;o[i:i+len(s),1]+=s*g*pan*1.4
def lp(x,k): return np.convolve(x,np.ones(k)/k,'same')
def U(d): return np.arange(int(d*sr))/sr
# 1장면: 금속 조각 + 두 번의 충격
for a in sorted(C['tiles'])[::3]:
    u=U(.09);f=r.uniform(1800,5200);add((np.sin(6.283*f*u)+.6*np.sin(6.283*f*1.47*u)+.5*r.normal(size=len(u))*np.exp(-u*400))*np.exp(-u*r.uniform(45,90)),a,r.uniform(.1,.9),.055)
u=U(1.7);w=r.normal(size=len(u));add((w-lp(w,9))*(u/1.7)**3*.16+lp(w,60)*(u/1.7)**2*1.2,0.05)
def boom(at,g,metal=1,d=2.2):
    u=U(d);w=r.normal(size=len(u));b=np.tanh(np.sin(6.283*(38*u+75/9*(1-np.exp(-u*9))))*np.exp(-u*2.4)*2.2)*.8+lp(w,14)*np.exp(-u*11)*1.8+w*np.exp(-u*60)*.5
    for f in(412,633,941,1377,2210): b+=metal*np.sin(6.283*f*u+f)*np.exp(-u*(2.2+f/700))*.055
    add(b*np.clip((d-u)/.3,0,1),at,.5,g)
boom(1.75,.8);boom(4.3,1.)
# 유리 깨짐: 짧은 파열음 + 흩어지는 유리 조각
a=C['shatter'];u=U(.5);w=r.normal(size=len(u));add((w-lp(w,5))*np.exp(-u*16)*.8,a)
for k in range(110):
    u=U(.25);f=r.uniform(2600,8200);add(np.sin(6.283*f*u)*np.exp(-u*r.uniform(18,50)),a+.02+r.exponential(.32),r.uniform(.05,.95),.05*r.uniform(.4,1.4))
# 전광판: 찰칵찰칵, 마지막 칸은 묵직하게
last={i:max(x for x,j in C['flaps'] if j==i) for i in range(4)}
for x,i in C['flaps']:
    u=U(.05);w=r.normal(size=len(u));add((lp(w,6)*1.6*np.exp(-u*130)+np.sin(6.283*310*u)*np.exp(-u*110)*.5),x,.25+i*.17,.5 if x==last[i] else .2)
u=U(1.6);add(sum(np.sin(6.283*f*u) for f in(523.3,784))*np.exp(-u*3)*.10,last[3])
# 3장면: 오르는 소리 → 전쟁 전 종가를 넘는 순간 밝은 화음
x=C['cross'];d=x-11.2;u=U(d);ph=np.cumsum(180*2**(1.6*(u/d)**2))/sr*6.283;add((np.sin(ph)+.4*np.sin(2*ph))*(u/d)**2*.10*np.clip((d-u)/.03,0,1),11.2)
for k,f in enumerate((523.3,659.3,784,1046.5,1568)): u=U(1.9);add(np.sin(6.283*f*u)*np.exp(-u*2.4)*np.clip(u/.004,0,1)*.11,x+k*.045,.3+k*.1)
# 4장면: 정점까지 오르고 길게 떨어진 뒤, 글자가 하나씩 내려앉는다
u=U(1.05);ph=np.cumsum(260*2**(1.3*u/1.05))/sr*6.283;add(np.sin(ph)*np.sin(np.pi*np.clip(u/1.05,0,1))*.09,C['s4'])
u=U(1.5);ph=np.cumsum(620*2**(-2.6*u/1.5))/sr*6.283;w=lp(r.normal(size=len(u)),24);add((np.sin(ph)*.09+w*.35*(u/1.5))*np.clip(u/.05,0,1)*np.clip((1.5-u)/.05,0,1),16.75)
for k,x in enumerate(C['land']):
    boom(x,.42+.12*k,.4,1.3)
    for _ in range(14): u=U(.12);add(np.sin(6.283*r.uniform(2200,5200)*u)*np.exp(-u*45),x+r.exponential(.1),r.uniform(.2,.8),.03)
u=U(3.6);add(lp(r.normal(size=len(u)),4)*.05*np.clip(u/.6,0,1)*np.clip((3.6-u)/.4,0,1),17.)
# 5장면: 훑는 선은 시계 소리, 끝은 풀리지 않는 화음
a,b=C['scan']
for k,x in enumerate(np.arange(a,b,.25)): u=U(.05);add(np.sin(6.283*(1900 if k%2 else 1500)*u)*np.exp(-u*120),x,.4+.2*(k%2),.22)
for f in(220,261.6,392,493.9): u=U(4.4);add(np.sin(6.283*f*u)*np.clip(u/.5,0,1)*np.clip((4.4-u)/1.2,0,1)*.035,C['s5'])
for f in(55,55.4,82.4): o+=(np.sin(6.283*f*t)*np.clip(t,0,1)*np.clip((T-t)/1.2,0,1)*.045)[:,None]
o=np.tanh(o/abs(o).max()*1.5)*.88
# 목소리가 나오는 동안 효과음을 줄여(최저 38%) 말이 묻히지 않게 한다
q=wave.open('voice.wav');vs=q.getframerate();v=np.frombuffer(q.readframes(q.getnframes()),'<i2')/32768;v=np.interp(t,np.arange(len(v))/vs,v)
env=np.clip(lp((abs(v)>.02).astype(float),int(.25*sr))*2.2,0,1);duck=1-.62*lp(env,int(.12*sr))
m=o*duck[:,None]*.75+v[:,None]*.95;m*=np.clip((T-t)/.35,0,1)[:,None];m=np.tanh(m*1.1);m*=.89/abs(m).max()
f=wave.open('s.wav','wb');f.setnchannels(2);f.setsampwidth(2);f.setframerate(sr);f.writeframes((m*32767).astype('<i2').tobytes())

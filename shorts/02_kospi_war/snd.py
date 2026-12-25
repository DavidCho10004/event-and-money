"""효과음 합성 → s.wav. 조각 도착 시각은 arr.json(node r.js 0.5 를 먼저 실행하면 갱신)"""
import numpy as np,json,wave
sr=44100;n=7*sr;o=np.zeros((n,2));r=np.random.default_rng(5);t=np.arange(n)/sr
def add(s,at,pan=.5,g=1):
    i=int(at*sr);s=s[:n-i];o[i:i+len(s),0]+=s*g*(1-pan)*1.4;o[i:i+len(s),1]+=s*g*pan*1.4
A=sorted(json.load(open('arr.json')))
for k,a in enumerate(A[::3]):
    u=np.arange(int(.09*sr))/sr;f=r.uniform(1800,5200);add((np.sin(6.283*f*u)+.6*np.sin(6.283*f*1.47*u)+.5*r.normal(size=len(u))*np.exp(-u*400))*np.exp(-u*r.uniform(45,90)),a,r.uniform(.1,.9),.055)
def lp(x,k): return np.convolve(x,np.ones(k)/k,'same')
u=np.arange(int(1.7*sr))/sr;w=r.normal(size=len(u));add((w-lp(w,9))*(u/1.7)**3*.16+lp(w,60)*(u/1.7)**2*1.2,0.05)
for at,g in((1.75,.8),(4.3,1.)):
    u=np.arange(int(2.2*sr))/sr;ph=6.283*(38*u+75/9*(1-np.exp(-u*9)));w=r.normal(size=len(u))
    b=np.tanh(np.sin(ph)*np.exp(-u*2.4)*2.2)*.8+lp(w,14)*np.exp(-u*11)*1.8+w*np.exp(-u*60)*.5
    for f in(412,633,941,1377,2210): b+=np.sin(6.283*f*u+f)*np.exp(-u*(2.2+f/700))*.055
    add(b,at,.5,g)
for f in(55,55.4,82.4): o+=(np.sin(6.283*f*t)*np.clip(t/1,0,1)*np.clip((7-t)/1.2,0,1)*.045)[:,None]
o*=np.clip((7-t)/.5,0,1)[:,None];o=np.tanh(o/abs(o).max()*1.5)*.88
f=wave.open('s.wav','wb');f.setnchannels(2);f.setsampwidth(2);f.setframerate(sr);f.writeframes((o*32767).astype('<i2').tobytes())

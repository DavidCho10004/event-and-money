import numpy as np,wave
sr=44100;T=(20+3+62)/30;n=int(T*sr);o=np.zeros(n);r=np.random.default_rng(2);U=lambda d:np.arange(int(d*sr))/sr
def add(s,at,g=1):
    i=int(at*sr);s=s[:n-i];o[i:i+len(s)]+=s*g
lp=lambda x,k:np.convolve(x,np.ones(k)/k,'same');H=22/30
u=U(H);add(lp(r.normal(size=len(u)),30)*.05,0)
u=U(.22);w=r.normal(size=len(u));add((w-lp(w,8))*(u/.22)**4*.5,H-.22)                    # 날아오는 공
u=U(.5);add(np.sin(6.283*np.cumsum(170*np.exp(-u*18)+38)/sr)*np.exp(-u*7)*1.3,H);w=r.normal(size=len(u));add(w*np.exp(-u*70)*.9+lp(w,12)*np.exp(-u*12)*1.6,H)   # 쾅
u=U(2);w=r.normal(size=len(u));add((lp(w,90)*3+np.sin(6.283*42*u)*.25)*np.exp(-u*1.3)*np.clip(u/.1,0,1),H+.05)     # 느린 화면의 낮은 울림
for k in range(45):                                                                        # 젖은 조각 소리
    v=U(.09);f=r.uniform(110,420);add(np.sin(6.283*np.cumsum(f*(1+1.6*v/.09))/sr)*np.exp(-v*38)*r.uniform(.05,.2),min(T-.12,H+.08+r.exponential(.5)))
o*=np.clip((T-np.arange(n)/sr)/.3,0,1);o=np.tanh(o*1.3);o*=.8/abs(o).max();f=wave.open('s.wav','wb');f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes((o*32767).astype('<i2').tobytes())

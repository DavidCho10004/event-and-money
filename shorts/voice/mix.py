import json,wave,numpy as np
sr=json.load(open('dur.json'))['sr']; o=np.zeros(int(39.5*sr),np.float32)
P=[('d_s1_0',.25,5.2),('c_s2_1',5.5,10.8),('c_s3a_0',11.0,15.2),('c_s3b_0',15.3,17.5),('c_s3c_0',17.6,20.6),('c_s4_0',20.9,26.6),('c_s5_0',26.9,33.4),('c_s6_0',33.7,39.5)]
for f,a,b in P:
    w=np.load(f+'.npy'); assert a+len(w)/sr<=b+.05,(f,len(w)/sr); i=int(a*sr); o[i:i+len(w)]+=w
o*=.89/abs(o).max(); f=wave.open('cap.wav','wb'); f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr); f.writeframes((o*32767).astype('<i2').tobytes()); print('ok')

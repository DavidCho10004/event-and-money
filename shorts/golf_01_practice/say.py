"""등장인물 목소리 → voice.json + v_*.npy. 실행: python say.py  (pip install supertonic faster-whisper numpy)
(이름, 대사, 목소리, 높이) 높이가 1보다 작으면 굵어진다. 음성인식 결과를 찍어 발음을 확인한다."""
import json,numpy as np
from supertonic import TTS
from faster_whisper import WhisperModel
m=TTS(model='supertonic-2');sr=m.sample_rate;W=WhisperModel('small',cpu_threads=4,compute_type='int8')
L=[('one',"자, 연습 스윙! 딱 한 번만!",'M2',.94),('more',"한 번만 더!",'M2',.94),('got',"좋아, 감 잡았어!",'M2',.94),('prac',"방금 건, 연습이야!",'M2',.94),('again1',"또요?",'F1',1.05),('what1',"네에?",'F1',1.05),('what2',"네에?",'M1',1.05)]
D={}
for k,s,v,up in L:
    w=np.asarray(m.synthesize(s,m.get_voice_style(v),total_steps=12,speed=1.12,lang='ko')[0]).reshape(-1);i=np.where(abs(w)>.012)[0];w=w[max(0,i[0]-300):i[-1]+2000]
    w=np.interp(np.arange(0,len(w)-1,up),np.arange(len(w)),w);w*=.1/np.sqrt(np.mean(w**2));np.save(f'v_{k}.npy',w.astype('f4'))
    e=np.sqrt(np.convolve(w**2,np.ones(int(.03*sr))/int(.03*sr),'same'));on=e>.035;seg=[];a=None      # 입을 벌릴 구간
    for j in range(0,len(w),220):
        if on[j] and a is None:a=j
        if not on[j] and a is not None:
            if j-a>.05*sr:seg.append((round(a/sr,2),round(j/sr,2)))
            a=None
    W1=w[:min(len(w),sr*2)];S=np.abs(np.fft.rfft(W1*np.hanning(len(W1)),2**17));f=np.fft.rfftfreq(2**17,1/sr);h=sum(np.interp(np.arange(70,350)*n,f,S) for n in(1,2,3,4))
    x=np.interp(np.linspace(0,len(w)-1,int(len(w)*16000/sr)),np.arange(len(w)),w).astype('f4');D[k]={'len':round(len(w)/sr,3),'seg':seg};print(k,D[k]['len'],'높이',70+int(h.argmax()),'Hz |',''.join(q.text for q in W.transcribe(x,language='ko')[0]),flush=True)
json.dump({'sr':sr,**D},open('voice.json','w'))

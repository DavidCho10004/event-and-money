"""통통이 목소리 → voice.json + v_*.npy. 실행: python say.py  (pip install supertonic faster-whisper numpy)
AI 음성을 조금 천천히 만든 뒤 높여서 아이 목소리처럼 들리게 한다. 음성인식 결과를 찍어 발음을 확인한다."""
import json,sys,numpy as np
from supertonic import TTS
from faster_whisper import WhisperModel
m=TTS(model='supertonic-2');sr=m.sample_rate;st=m.get_voice_style(sys.argv[1] if len(sys.argv)>1 else 'F2');W=WhisperModel('small',cpu_threads=4,compute_type='int8')
UP=1.22   # 높이는 정도
L={'wow':"우와! 케이크다!",'n1':"하나.",'n2':"두울.",'n3':"세엣.",'jump':"통통!",'uh':"어? 안 닿네.",'again':"더 높이!",'high':"어? 너무 높다!",'yum':"냠냠! 맛있다!"}
D={}
for k,s in L.items():
    w=np.asarray(m.synthesize(s,st,total_steps=12,speed=.92,lang='ko')[0]).reshape(-1);i=np.where(abs(w)>.012)[0];w=w[max(0,i[0]-300):i[-1]+2000]
    w=np.interp(np.arange(0,len(w)-1,UP),np.arange(len(w)),w);w*=.1/np.sqrt(np.mean(w**2));np.save(f'v_{k}.npy',w.astype('f4'))
    e=np.sqrt(np.convolve(w**2,np.ones(int(.03*sr))/int(.03*sr),'same'));on=e>.018;seg=[];a=None
    for j in range(0,len(w),220):
        if on[j] and a is None:a=j
        if not on[j] and a is not None:
            if j-a>.06*sr:seg.append((round(a/sr,2),round(j/sr,2)))
            a=None
    x=np.interp(np.linspace(0,len(w)-1,int(len(w)*16000/sr)),np.arange(len(w)),w).astype('f4');D[k]={'len':len(w)/sr,'seg':seg};print(k,round(len(w)/sr,2),seg,'|',''.join(q.text for q in W.transcribe(x,language='ko')[0]),flush=True)
# 숫자 셋을 이어서 다시 듣고 확인
c=np.concatenate([np.concatenate([np.load(f'v_{k}.npy'),np.zeros(int(.25*sr),'f4')]) for k in('n1','n2','n3','jump')]);x=np.interp(np.linspace(0,len(c)-1,int(len(c)*16000/sr)),np.arange(len(c)),c).astype('f4');print('이어 듣기 |',''.join(q.text for q in W.transcribe(x,language='ko')[0]))
json.dump({'sr':sr,**D},open('voice.json','w'))

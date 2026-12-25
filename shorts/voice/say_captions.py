"""자막 읽기 음성(1편 예시). pip install supertonic faster-whisper. 만든 뒤 음성인식으로 발음을 확인한다"""
import json,subprocess,wave,numpy as np
from supertonic import TTS
from faster_whisper import WhisperModel
m=TTS(model='supertonic-2'); sr=m.sample_rate; st=m.get_voice_style('F1'); W=WhisperModel('base',cpu_threads=4,compute_type='int8')
def say(s,sp=1.1):
    w=np.asarray(m.synthesize(s,st,total_steps=10,speed=sp,lang='ko')[0]).reshape(-1); i=np.where(abs(w)>.01)[0]; return w[max(0,i[0]-400):i[-1]+2500]
def hear(w):
    n=int(len(w)*16000/sr); x=np.interp(np.linspace(0,len(w)-1,n),np.arange(len(w)),w).astype(np.float32); return ' '.join(s.text for s in W.transcribe(x,language='ko')[0])
C={'s1':["전쟁이 나면, 유가는 뛰고, 주가는 떨어진다? 직접 세어 봤다."],
's2':["구 일일부터 미국 이란 전쟁까지, 큰 사건 스물한 건.","구, 일일부터 미국, 이란 전쟁까지, 큰 사건 스물한 건.","구일일부터, 미국 대 이란 전쟁까지. 큰 사건 스물한 건.","구, 일일부터 미국 이란전쟁까지, 큰 사건 스물한 건."],
's3a':["사건 뒤 사십오 일, 유가와 주가가 반대로 움직인 날."],'s3b':["전쟁, 육십이 퍼센트."],'s3c':["그 밖의 사건, 삼십삼 퍼센트."],
's4':["전쟁은 모두 반대쪽."],'s5':["그런데 첫 거래일은 달랐다. 반대로 간 전쟁은, 다섯 건 중 두 건."],'s6':["전쟁은 다섯 건뿐. 다음에도 그렇다는 보장은 없다."]}
D={}
for k,v in C.items():
    for j,s in enumerate(v):
        w=say(s); np.save(f'c_{k}_{j}.npy',w); D[f'{k}_{j}']=len(w)/sr; print(k,j,round(len(w)/sr,2),'|',hear(w))
json.dump({'sr':sr,**D},open('dur.json','w'))

"""02편 자막 읽기 음성 → voice.wav (25초). 이 폴더에서 실행: python say.py
pip install supertonic faster-whisper numpy
큰 자막을 글자 그대로 읽는다. 만든 뒤 음성인식 결과를 찍으므로 숫자가 맞는지 눈으로 확인한다."""
import wave,numpy as np
from supertonic import TTS
from faster_whisper import WhisperModel
m=TTS(model='supertonic-2'); sr=m.sample_rate; st=m.get_voice_style('F1'); W=WhisperModel('small',cpu_threads=4,compute_type='int8')
# (시작 초, 늦어도 끝나야 하는 초, 읽을 말)
L=[(.10,4.1,"전쟁 첫 거래일 코스피, 마이너스 칠쩜이 퍼센트."),(4.15,7.2,"다음 날, 마이너스 십이쩜일 퍼센트."),
(7.45,11.2,"첫 거래일 에스앤피 오백은, 영쩜영 퍼센트."),(11.55,15.5,"코스피는 오십이 일 뒤, 전쟁 전 종가를 회복."),
(16.1,20.5,"십일월에 다시, 마이너스 이십사쩜팔 퍼센트."),(20.95,24.0,"당신이라면, 언제 팔았을까요?")]
def hear(w):
    x=np.interp(np.linspace(0,len(w)-1,int(len(w)*16000/sr)),np.arange(len(w)),w).astype(np.float32)
    return ' '.join(f"{q.word.strip()}({q.start:.1f})" for s in W.transcribe(x,language='ko',word_timestamps=True)[0] for q in s.words)
o=np.zeros(25*sr,np.float32)
for a,b,s in L:
    w=np.asarray(m.synthesize(s,st,total_steps=10,speed=1.1,lang='ko')[0]).reshape(-1); i=np.where(abs(w)>.01)[0]; w=w[max(0,i[0]-400):i[-1]+2500]
    w=w*(.09/np.sqrt(np.mean(w**2)))   # 문장마다 크기를 맞춘다
    assert a+len(w)/sr<=b,(s,len(w)/sr); n=int(a*sr); o[n:n+len(w)]+=w; print(f'{a:5.2f}~{a+len(w)/sr:5.2f}',s,'→',hear(w),flush=True)
o*=.89/abs(o).max(); f=wave.open('voice.wav','wb'); f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr); f.writeframes((o*32767).astype('<i2').tobytes())

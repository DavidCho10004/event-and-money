# 12 PRACTICE SWINGS (「오늘의 진상」 1편 미국 만화풍, 25.4초)

`../golf_01_practice/`와 같은 이야기를 미국 TV 만화풍과 영어 대사로 다시 그렸다. 기다리던 한 명은 해골이 되고 마지막에 와르르 무너진다.

## 다시 만들기 (이 폴더에서)
1. `npm install` (처음 한 번)
2. `python say.py` → 목소리. 찍힌 음성인식 결과를 눈으로 확인
3. `node r.js 0,8,19` → 미리보기 `p0.png` …, 효과음 시각 `cue.json` 갱신
4. `python snd.py` → `s.wav`
5. `node r.js` → `f/`에 762장
6. `ffmpeg -framerate 30 -i f/%04d.jpg -i s.wav -shortest -c:v libx264 -crf 17 -pix_fmt yuv420p -c:a aac out.mp4`

## 고칠 곳
- 대사와 시각: `scene.js` 맨 위 `SW`(스윙), `SAY`(대사), `CUT`(장면 바뀜). 대사를 바꾸면 `say.py`의 `L`도 같이 바꾼다.
- 사람 생김새: `chars.js`의 `human()`. 다음 편에서도 그대로 쓴다.

## 규칙
- 실제 선수나 사건의 인물을 알아볼 수 있게 그리지 않는다. 흔한 유형을 섞은 가상 인물만 쓴다.
- 목소리가 AI 음성임을 화면에 밝힌다.
- 특정 만화의 캐릭터나 그림체(노란 피부 같은 상징)를 베끼지 않는다.

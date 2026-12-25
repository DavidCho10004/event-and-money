# 골프 개그 쇼츠 인수인계 (2026-12-25)

PC의 클로드가 이어서 작업하기 위한 문서. 자세한 제작 방법은 `PROCESS.md`에 있다.

## 목표
- 실사풍 골프 개그 쇼츠, 세로 9:16, 약 30초. Event & Money와 **다른 채널**에 올린다.
- 해외에서도 통하도록 말이 적은 이야기를 고른다. 수익화가 목표다.
- 첫 편은 **「알까기의 최후」**: 사장님이 몰래 새 공을 떨어뜨리고 "찾았다!" 했는데, 원래 공은 홀인원이었다. 컷표는 `PROCESS.md` 5번.

## 규훈님과 일하는 법
- **답변은 중요한 것만 짧게.** 비전문 개발자이므로 설정은 직접 해 주고, 고르기만 하게 한다.
- 숫자와 사실은 확인하고 출처를 단다. 모르면 모른다고 한다.
- 코드를 바꾸면 파일과 줄 번호를 알려 준다.
- 한꺼번에 많이 만들지 말고 **몇 장 시험 → 확인 → 다음**으로 간다.
- 만들기 전에 이야기를 글로 먼저 보여 준다. 재미는 규훈님이 판단한다.

## 해 본 것과 결론

| 시도 | 결과 |
|---|---|
| 어린이 만화 「통통이」 (`kids_01_cake/`) | 컨셉이 별로라 중단 |
| 골프 만화 「연습 스윙만 12번」 (`golf_01_practice/`) | 완성했지만 재미없음. 제목이 결말을 말하고 반복이 길었다 |
| 같은 이야기 미국 만화풍 (`golf_01_us/`) | 중단 |
| 골프공 vs 수박, 실사 3D (`golf_vs_melon/`) | 사진처럼 나옴. 사람 없는 장면은 이 방식으로 만든다. 실사 개그가 안 되면 이 시리즈로 간다 |

배운 것: 그림체보다 **이야기와 실감**이 문제였다. 반전이 있어야 하고, 몰래 찍은 휴대폰 영상처럼 보여야 한다.

## 정한 방식
- **PC:** 얼굴, 표정, 자세, 배경 사진 (ComfyUI)
- **클로드 코드:** 대본, 사람 없는 실사 3D(Blender), 목소리, 효과음, 자막, 편집
- **Flow:** 완성된 사진을 넣어 사람이 움직이는 컷만 (Veo 3.1 Lite, 시작·끝 사진 가능, 4·6·8초, 10크레딧)
- 크레딧을 쓰기 전에 **사진에 소리와 자막을 입힌 30초**를 만들어 웃긴지 먼저 본다.
- 티샷, 풀숲 뒤지기 같은 장면은 보관해 재사용한다.
- 지금 결제한 것은 클로드뿐이다. Flow는 무료(하루 50크레딧)로 시작한다.
- PC에서 영상 생성은 하지 않는다. RTX 3060으로 4초에 4~12분 걸린다는 기록이 있어 비효율적이다.

## PC 상태
- RTX 3060 12GB, i5-12500, RAM 16GB, C: 여유 250GB
- ComfyUI(`http://127.0.0.1:8188`) 정상. RealVisXL V5.0으로 832×1216, 25스텝에 18초

## 지금 할 일: 시험 사진 10장
기존에 저장된 워크플로는 열지 말고 `golf_base`를 새로 만들어 API로 실행한다. FaceID, LoRA, Ollama는 넣지 않는다. 768×1344, 같은 장면은 같은 시드, 결과는 A/B를 적은 모아보기 1장으로 보여 준다.

- **설정 A:** 25스텝, CFG 6
- **설정 B:** 30스텝, CFG 4, 1.5배로 키우며 다시 그리기(denoise 0.3)

```
공통: candid smartphone photo, natural daylight, realistic skin texture
네거티브: cartoon, 3d render, plastic skin, deformed hands, extra fingers, text

1) close-up of a chubby Korean man in his late 50s, white golf cap, pink polo,
   frozen in shock, eyes wide, mouth slightly open
2) close-up of a man's hand secretly dropping a golf ball beside his trouser leg,
   tall grass
3) full body, the same kind of man bending over and searching through thick bushes
4) edge of a golf fairway beside dense pine trees, no people
5) beautiful Korean woman in her early 30s, professional golf caddie, clear friendly
   eyes, natural light makeup, hair in a low ponytail, white sun visor, neat
   long-sleeved caddie uniform and gloves, holding a flagstick on the green,
   amused half-smile, upper body
```

볼 것: 피부가 플라스틱 같은가, 손가락이 멀쩡한가, 휴대폰 사진 같은가.

## 그다음
1. 설정을 정하고 사장님과 캐디 얼굴을 고른다(사장님 40장, 캐디 10~20장).
2. IP-Adapter Plus Face로 같은 얼굴의 표정과 자세를 뽑는다.
3. 1편 8컷을 사진으로 완성하고, 소리와 자막을 입혀 30초로 만들어 본다.
4. 웃기면 컷 1, 2, 4, 5만 Flow로 영상화하고 편집한다.

## 지킬 것
- 인물은 모두 **가상의 성인**, 평범한 골프복 차림. 실제 인물이나 유명인을 닮게 하지 않는다. 노출 사진은 만들지 않는다.
- FaceID는 연구용이라 쓰지 않는다. FLUX는 이용 조건을 확인하기 전까지 쓰지 않는다.
- 실사처럼 보이는 AI 영상은 올릴 때 AI 사용 표시를 켠다. Flow 워터마크는 지우지 않는다.
- 결제 전에 Flow 결과물의 상업적 이용 조건을 약관에서 확인한다(아직 미확인).

## 저장소 상태
- 브랜치 `claude/youtube-shorts-episode-02-xinko6`, PR #87 열림. **머지하지 않았다.** 머지하면 운영 사이트가 다시 배포되므로 규훈님께 먼저 묻는다.
- 사진과 영상은 저장소에 넣지 않는다.

# 골프공 vs 수박 (실사풍 3D 시험, 2.8초)

골프공이 수박을 뚫는 순간을 Blender로 사진처럼 그린다. 실제 실험이 아니라 계산으로 만든 연출이므로, 올릴 때 "3D 시뮬레이션"이라고 밝힌다.

## 준비
1. Python 3.13에서 `pip install bpy==5.3.1 scipy pillow`
2. `tex/` 폴더에 Poly Haven(CC0) 파일을 넣는다: 배경 `limpopo_golf_course` 4k → `golf.hdr`, 나무판 `weathered_planks` 2k → `wood_diff.jpg`, `wood_rough.jpg`

## 실행
`python melon.py 시각 출력.png 샘플수 크기% 배경각도` (시각 0 = 충돌 순간). 예: `python melon.py 0.245 hero.png 28 75 90`

시험 영상은 샘플 14, 크기 50%, 배경각도 90으로 뽑았다. CPU만 쓰도록 되어 있어, GPU를 쓰려면 `S.cycles.device='CPU'`를 바꾸고 GPU 설정을 더해야 한다.

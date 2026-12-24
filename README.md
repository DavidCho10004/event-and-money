# Event & Money (이벤트 앤 머니)
## 사건이 터졌을 때, 돈은 어디로 움직이는가

주요 사건(전쟁, 금융위기, 팬데믹, 정책, 기업 사건)이 난 뒤 주식·원자재·환율·금리가 실제로 어떻게 움직였는지를
같은 기준으로 재서 보여 주는 투자 매뉴얼이다. 책 원고, 블로그, 웹앱이 같은 데이터베이스를 쓴다.

- **저자**: 규훈
- **웹앱**: https://event-and-money-production.up.railway.app
- **GitHub**: `DavidCho10004/event-and-money`

이 프로젝트는 매수·매도를 권하지 않는다. "과거에 N건 중 M건이 이랬다"까지만 말하고, 표본이 작으면 작다고 적는다.

---

## 담긴 데이터

DB(`backend/db/eventandmoney.db`)에서 센 값이다. KOSPI·S&P 500 마지막 종가는 2026-12-23.

| 구분 | 내용 |
|---|---|
| 사건 57건 | 매크로 30건(전쟁 8, 금융위기 7, 정책 6, 산업 5, 팬데믹·재난 4) + 한국 기업 사건 27건(상장 12, 자본 이벤트 6, 승계 4, 오너 리스크 2, 기타 3) |
| 자산 98개 | 주가지수 7, 원자재 5, 환율 4, 금리 2, VIX 1, 미국 ETF 19, 한국 ETF 16, 한국 주식 44 |
| 시점 9개 | D-30, D-7, D-1, D0(사건일), D+1, D+7, D+30, D+180, D+365 |
| 출처 | Yahoo Finance 조정 종가. 없는 한국 종목 2개(쌍용C&E, 메리츠화재)는 Naver 금융 종가 |

**수익률 정의** — 기준가는 사건(충격 개시)일 **직전 거래일 종가**다. D+N은 그 기준가에서 N일 뒤(휴장이면 다음 거래일) 종가까지의 변화다.
예외는 직전 종가가 없는 상장 종목이다. 이때는 **상장 첫날 종가**가 기준가이고, D0만 **공모가** 대비로 잰다.
금리는 bp, VIX는 pt, 나머지는 %. 전문은 [backend/services/return_def.py](backend/services/return_def.py), 바꾼 이유는 [docs/data_validation_log.md](docs/data_validation_log.md)에 있다.

---

## 화면

| 묶음 | 주소 | 무엇을 보나 |
|---|---|---|
| 본편 | `/` | 사건 목록. 검색(9·11, 전쟁, B05), 충격 큰 순 정렬 |
| | `/event/<이름>` | 사건 하나의 자산별 반응 |
| | `/insights` | 한눈에 보는 패턴: 유형×자산 표, 우연과 견준 쏠림, 충격·회복 순위, 공모주 요약 |
| | `/assets`, `/asset/<심볼>` | 자산 하나가 사건마다 어떻게 움직였나 |
| | `/heatmap` | 사건×자산 색 지도 |
| | `/compare` | 두 사건 나란히 비교 |
| | `/hypothesis` | 가설 5개 검증 결과 |
| 수급편 | `/supply-demand` | 투자자별 수급 추이 |
| | `/buy-review` | 매수 전 함정 점검 |
| | `/backtest` | 수급 전략 백테스트 |

---

## 실행

Python 3.10 이상. DB 파일이 저장소에 들어 있어 따로 만들 것이 없다.

```bash
pip install -r requirements.txt
python -m backend.main        # http://localhost:8080
```

## 데이터 갱신

프로젝트 루트에서 **이 순서대로** 실행한다. 앞 단계 결과를 뒤 단계가 쓴다.

```bash
python -m backend.db.seed_data             # 1. events.json·assets.json → DB
python scripts/fetch_all_prices.py         # 2. 가격 수집 (새 날짜만. 배당·분할까지 다시 맞추려면 --replace)
python scripts/calc_all_returns.py --force # 3. 수익률 전부 다시 계산
python scripts/generate_event_notes.py     # 4. analysis/by_event/ 사건별 노트
python scripts/generate_asset_notes.py     # 5. analysis/by_asset/ 자산별 노트
python -m pytest tests/ -q                 # 6. 검증 — 통과해야 커밋
```

- 새 사건·자산은 `data/events.json`, `data/assets.json`에 추가하고 1번부터 돌린다.
- 노트의 `<!-- AUTHOR -->` 아래는 저자 글이라 다시 생성해도 지워지지 않는다.
- 수급편 데이터는 별도 파이프라인이다: [docs/README.md](docs/README.md)

## 배포

`master`에 머지하면 Railway가 자동으로 다시 배포한다(설정: `railway.json`). 웹 서버는 가격을 수집하지 않고 커밋된 DB를 읽기만 한다.

---

## 구조

| 위치 | 내용 |
|---|---|
| `data/events.json`, `data/assets.json` | 사건·자산 원본. DB보다 이 파일이 우선이다 |
| `backend/main.py`, `backend/routers/` | FastAPI 화면 |
| `backend/services/` | 계산. `return_def`(정의), `event_metrics`(최저가·회복일), `stats`(검정), `cross_view`(유형·자산별 집계) |
| `backend/templates/` | Jinja2 화면 틀 |
| `scripts/` | 수집·계산·노트 생성 |
| `analysis/by_event/`, `analysis/by_asset/` | 책 원고의 골격 노트 |
| `book/`, `blog/` | 원고 |
| `docs/` | 검증 기록, 한국 기업 사건 규칙([micro_track.md](docs/micro_track.md)), 수급편 문서 |
| `tests/` | 자동 검증 |
| `수급/` | 수급편 수집·백테스트 (저자 PC에서 실행) |

`ARCHITECTURE.md`와 `Event_and_Money_프로젝트_블루프린트.md`는 초기 설계 기록이라 지금 시스템과 다르다. `frontend/`는 쓰지 않는 빈 폴더다.

## 검증하는 가설 5개

1. 회복 속도 가속화: 시장 회복이 시대가 갈수록 빨라지는가
2. 에너지 의존도: 에너지 공급 차질이 낀 사건만 오래 가는가
3. 파급 체인 시차: 1차 변인에서 2차 변인까지 일정한 시차가 있는가
4. 학습 효과: 비슷한 사건이 되풀이되면 초기 하락폭이 줄어드는가
5. 한국 과잉반응: KOSPI가 S&P 500보다 더 크게 반응하는가

결과는 웹앱 `/hypothesis`에 있다.

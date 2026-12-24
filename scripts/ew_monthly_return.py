"""
전 종목 균등가중(EW) 월별 수익률 — 수급편 1장 §9 'v1 벤치마크 오류' 괄호 수치의 재현 원장

목적: v1 대조군(전 종목 EW 무작위)이 이 13개월에 얼마나 올랐는지를 책 본문에 인용할 때,
      "별도 트랙" 수치가 아니라 이 저장소의 detail CSV에서 직접 재계산한 값을 쓰기 위함.

데이터: data/processed/detail/detail_*.csv (종목별 일별 종가). 백테스트 스크립트와 같은 원천.

정의 (두 가지를 모두 기록 — 월 경계 정의에 따라 수치가 달라짐):
- 월말→월말 : 직전 월 마지막 거래일 종가 → 당월 마지막 거래일 종가. 첫 달(2025-07)은 직전 월이 없어 NA.
- 월내 첫→끝: 당월 첫 거래일 종가 → 당월 마지막 거래일 종가 (월초 갭 제외).
- 각 월의 EW 수익률 = 해당 월에 두 종가가 모두 있는 종목의 단순 평균. 종가 ≤ 0 또는 결측은 제외.
- 상폐 종목이 데이터에 없으므로 생존편향(상향)이 있다 — 백테스트 본문과 동일한 한계.

실행 (프로젝트 루트):
    python scripts/ew_monthly_return.py

출력: data/processed/backtest/ew_monthly_return.csv (월, 종목수, 월말→월말%, 월내 첫→끝%, 마지막 행은 단순 평균)
의존성: 표준 라이브러리만.
"""
import csv
import glob
import logging
import statistics
from collections import defaultdict
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DETAIL_GLOB = str(ROOT / "data" / "processed" / "detail" / "detail_*.csv")
OUT_PATH = ROOT / "data" / "processed" / "backtest" / "ew_monthly_return.csv"


def load_closes():
    """코드 → {날짜: 종가}. 종가가 숫자가 아니거나 0 이하이면 제외."""
    closes = defaultdict(dict)
    for p in sorted(glob.glob(DETAIL_GLOB)):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    c = float(r["종가"])
                except (TypeError, ValueError):
                    continue
                if c > 0:
                    closes[str(r["코드"]).zfill(6)][r["날짜"]] = c
    return closes


def ew_monthly(closes):
    """월별 (종목수, 월말→월말 EW %, 월내 첫→끝 EW %) 행 리스트."""
    months = sorted({d[:7] for cd in closes.values() for d in cd})
    rows = []
    for i, m in enumerate(months):
        rets_me, rets_in = [], []
        for cd in closes.values():
            ds = sorted(d for d in cd if d[:7] == m)
            if not ds:
                continue
            if len(ds) >= 2:
                rets_in.append(cd[ds[-1]] / cd[ds[0]] - 1)
            if i > 0:
                prev = sorted(d for d in cd if d[:7] == months[i - 1])
                if prev:
                    rets_me.append(cd[ds[-1]] / cd[prev[-1]] - 1)
        rows.append({
            "월": m,
            "종목수": len(rets_in),
            "월말→월말%": round(statistics.mean(rets_me) * 100, 2) if rets_me else None,
            "월내첫→끝%": round(statistics.mean(rets_in) * 100, 2) if rets_in else None,
        })
    return rows


def main():
    closes = load_closes()
    rows = ew_monthly(closes)
    me = [r["월말→월말%"] for r in rows if r["월말→월말%"] is not None]
    inn = [r["월내첫→끝%"] for r in rows if r["월내첫→끝%"] is not None]
    rows.append({
        "월": f"평균({len(me)}개월/{len(inn)}개월)",
        "종목수": len(closes),
        "월말→월말%": round(statistics.mean(me), 2),
        "월내첫→끝%": round(statistics.mean(inn), 2),
    })
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8-sig", newline="") as f:
        f.write(f"# 전 종목 EW 월별 수익률 (종목 {len(closes)}개, 생존편향 있음). "
                "월말→월말: 직전월 마지막 거래일→당월 마지막 거래일, 첫 달 NA. 월내첫→끝: 당월 첫→마지막 거래일. "
                "마지막 행은 월 단순 평균.\n")
        w = csv.DictWriter(f, fieldnames=["월", "종목수", "월말→월말%", "월내첫→끝%"])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['월']:<20} n={r['종목수']:<5} 월말→월말 {r['월말→월말%']}  월내첫→끝 {r['월내첫→끝%']}")
    logger.info("저장: %s", OUT_PATH)


if __name__ == "__main__":
    main()

"""
사건별 경로 지표: 최저점, 바닥까지 걸린 날, 회복일.

8개 시점 수익률은 '그 날 하루'만 본다. 이 모듈은 가격 경로 전체를 본다.
기준가는 returns 테이블과 같다(return_def.resolve_base = 사건 전일 종가).

정의
  최저점(low_pct)      기준가 대비, anchor부터 window일 안의 가장 낮은 종가. 고점 대비 낙폭(MDD)이 아니다.
  바닥일(low_date)     그 최저 종가의 날짜. days_to_low는 anchor부터의 달력일.
  회복일(recover_date) 바닥 이후 종가가 처음 기준가 이상이 된 날. 창 밖이어도 데이터 끝까지 찾는다.
  status  'no_loss'       창 안에서 기준가 아래로 마감한 적 없음
          'recovered'     회복함
          'not_recovered' 데이터 마지막 날까지 회복하지 못함
  complete             창이 데이터 안에서 끝났는가 (False면 최저점이 바뀔 수 있음)

한계: 365일 창에는 뒤이어 터진 다른 사건의 영향이 섞인다(예: 9/11의 1년 최저점은 닷컴 약세장).
      그래서 30일 창(SHOCK_WINDOW)을 '초기 충격'으로 함께 본다.
"""
from bisect import bisect_left
from datetime import timedelta
from functools import lru_cache
from statistics import median
from types import SimpleNamespace

from backend.db.database import SessionLocal
from backend.models import Asset, Price
from backend.services.return_def import resolve_base

SHOCK_WINDOW = 30
YEAR_WINDOW = 365


@lru_cache(maxsize=128)
def load_closes(symbol):
    """심볼의 (날짜 목록, 종가 목록, 자산군). 운영 DB는 배포 중 바뀌지 않으므로 프로세스에 캐시"""
    with SessionLocal() as db:
        rows = (db.query(Price.trade_date, Price.adj_close)
                .filter(Price.symbol == symbol).order_by(Price.trade_date).all())
        asset_class = db.query(Asset.asset_class).filter(Asset.symbol == symbol).scalar()
    return tuple(r[0] for r in rows), tuple(float(r[1]) for r in rows), asset_class


def path_metrics(dates, closes, anchor, window=YEAR_WINDOW, asset_class=None):
    """가격 경로 지표 dict. 기준가가 없거나 창 안에 가격이 없으면 None"""
    # resolve_base는 anchor 전후 며칠만 보므로 그 구간과 첫 가격일만 넘긴다
    lo, hi = bisect_left(dates, anchor - timedelta(days=15)), bisect_left(dates, anchor + timedelta(days=15))
    near = {dates[i]: SimpleNamespace(trade_date=dates[i], adj_close=closes[i]) for i in range(lo, hi)}
    base, base_kind = resolve_base(near, anchor, asset_class if lo == 0 else None)
    if base is None or base.adj_close <= 0:
        return None

    first = bisect_left(dates, anchor)
    if base_kind == "listing_close":
        first = bisect_left(dates, base.trade_date)
    end_date = anchor + timedelta(days=window)
    last = bisect_left(dates, end_date + timedelta(days=1))
    if first >= last:
        return None

    low_i = min(range(first, last), key=lambda i: closes[i])
    low_pct = (closes[low_i] / base.adj_close - 1) * 100
    result = {
        "window": window, "base_date": base.trade_date, "base_price": base.adj_close, "base_kind": base_kind,
        "low_pct": low_pct, "low_date": dates[low_i], "days_to_low": (dates[low_i] - anchor).days,
        "recover_date": None, "days_to_recover": None,
        "complete": dates[-1] >= end_date, "data_end": dates[-1],
    }
    if low_pct >= 0:
        result["status"] = "no_loss"
        return result
    recover_i = next((i for i in range(low_i + 1, len(dates)) if closes[i] >= base.adj_close), None)
    if recover_i is None:
        result["status"] = "not_recovered"
    else:
        result.update(status="recovered", recover_date=dates[recover_i],
                      days_to_recover=(dates[recover_i] - anchor).days)
    return result


def event_path(event, symbol, window=YEAR_WINDOW):
    """사건 × 자산의 경로 지표. 가격이 없으면 None"""
    dates, closes, asset_class = load_closes(symbol)
    if not dates:
        return None
    return path_metrics(dates, closes, event.anchor, window, asset_class)


def summarize(values):
    """값 목록 요약: n, 평균, 중앙값, 상승 건수, 최소·최대. 비어 있으면 None"""
    xs = [float(v) for v in values if v is not None]
    if not xs:
        return None
    return {"n": len(xs), "mean": sum(xs) / len(xs), "median": median(xs),
            "up": sum(x > 0 for x in xs), "min": min(xs), "max": max(xs)}

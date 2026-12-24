"""
사건 화면(event_insight·event_context·event_view)이 함께 쓰는 재료 — 수익률 행, 대표 자산, 비교군 차이, 재하락.

숫자의 정의는 return_def(기준가·시점)와 event_metrics(최저·회복)를 그대로 따른다.
"""
import json
from bisect import bisect_right
from datetime import timedelta

from backend.models import Return
from backend.services.event_metrics import YEAR_WINDOW, load_closes
from backend.services.return_def import PERIOD_ORDER

CATEGORY_NAMES = {
    "war": "전쟁/군사", "financial": "금융위기", "pandemic": "팬데믹/재난/기타 위기",
    "policy": "정책/통화", "industry": "산업/기술",
    "corporate_scandal": "기업 스캔들", "owner_risk": "오너 리스크",
    "product_safety": "제품/안전", "labor": "노동/파업",
    "succession": "승계/지배구조", "listing_event": "상장/IPO",
    "capital_event": "자본 이벤트",
}

US, KR = "^GSPC", "^KS11"

# 첫 회복 뒤의 재하락을 알리는 기준: 기준가 대비 -5% 이하, 또는 30일 최저의 절반 이상(단 -1%보다 얕으면 무시)
RELAPSE_LOW = -5.0
RELAPSE_SHARE = 0.5
RELAPSE_FLOOR = -1.0


def load_rows(db, event_id):
    """사건의 수익률 행을 {심볼: {시점: Return}}으로"""
    table = {}
    for r in db.query(Return).filter(Return.event_id == event_id).order_by(Return.symbol):
        table.setdefault(r.symbol, {})[r.period] = r
    return table


def entities(event):
    """(직접영향 심볼 목록, 비교군 심볼 목록)"""
    return (json.loads(event.affected_entities) if event.affected_entities else [],
            json.loads(event.comparable_universe) if event.comparable_universe else [])


def lead_symbol(event):
    """문장의 주어가 되는 대표 자산: 매크로 = S&P 500, 마이크로 = 직접영향 첫 종목"""
    if event.scale == "micro":
        affected, _ = entities(event)
        return affected[0] if affected else KR
    return US


def is_listing(event):
    """상장 사건인가 (공모가 → 첫날 종가 구조로 읽는다)"""
    return event.category == "listing_event"


def listing_base(event, path):
    """공모주의 기준 이름. 가격 자료가 상장 뒤 며칠 지나 시작하면(두산밥캣) '첫날 종가'라고 부르지 않는다"""
    if path is not None and path["base_date"] != event.anchor:
        return f"확보된 첫 종가({path['base_date']})"
    return "첫날 종가"


def relapse_path(event, symbol, p30, window=YEAR_WINDOW):
    """첫 회복 뒤 window일 안에 기준가 아래로 뚜렷하게 다시 내려갔으면 그 최저와 재회복일, 아니면 None

    event_path의 회복일은 '처음 기준가 이상이 된 날'이라 하루만 넘었다가 다시 내려간 경우를 가린다.
    그래서 회복일 다음부터 가장 낮은 종가를 따로 잰다. 뚜렷함의 기준은 RELAPSE_LOW·RELAPSE_SHARE.
    반환 키는 event_path와 같다(low_pct, low_date, days_to_low, status, recover_date, days_to_recover …).
    """
    if p30 is None or p30["status"] != "recovered":
        return None
    dates, closes, _ = load_closes(symbol)
    end_date = event.anchor + timedelta(days=window)
    first, last = bisect_right(dates, p30["recover_date"]), bisect_right(dates, end_date)
    if first >= last:
        return None
    base = p30["base_price"]
    low_i = min(range(first, last), key=lambda i: closes[i])
    low_pct = (closes[low_i] / base - 1) * 100
    if low_pct > RELAPSE_FLOOR or not (low_pct <= RELAPSE_LOW or low_pct <= p30["low_pct"] * RELAPSE_SHARE):
        return None
    again = next((i for i in range(low_i + 1, len(dates)) if closes[i] >= base), None)
    return {
        "low_pct": low_pct, "low_date": dates[low_i], "days_to_low": (dates[low_i] - event.anchor).days,
        "status": "not_recovered" if again is None else "recovered",
        "recover_date": None if again is None else dates[again],
        "days_to_recover": None if again is None else (dates[again] - event.anchor).days,
        "complete": dates[-1] >= end_date, "data_end": dates[-1],
    }


def group_mean(rows, symbols, period):
    """심볼들의 같은 시점 % 변화 단순 평균. 한 종목이라도 공모가 기준(ipo_price)이면 비교할 수 없어 None"""
    found = [rows[s][period] for s in symbols if s in rows and period in rows[s]]
    found = [r for r in found if r.unit == "pct"]
    if not found or any(r.base_kind == "ipo_price" for r in found):
        return None
    return sum(float(r.return_pct) for r in found) / len(found)


def diff_table(event, rows):
    """비교군 대비 차이 = 직접영향 평균 − 비교군 평균 (단순 차, 베타 미조정). 값이 하나도 없으면 None"""
    affected, comparable = entities(event)
    result = []
    for p in PERIOD_ORDER:
        a, c = group_mean(rows, affected, p), group_mean(rows, comparable, p)
        result.append({"period": p, "affected": a, "comparable": c,
                       "diff": a - c if a is not None and c is not None else None})
    return result if any(r["diff"] is not None for r in result) else None

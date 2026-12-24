"""
사건을 읽는 데 필요한 맥락 — 같은 유형 안의 순위, 겹친 사건, D+30 상위·하위 자산, 방향이 뒤집힌 자산.
"""
from statistics import median

from backend.models import Event
from backend.services.event_data import (
    CATEGORY_NAMES, KR, US, entities, is_listing, lead_symbol, listing_base,
)
from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path
from backend.services.event_text import josa, pct

MIN_PEERS = 4        # 같은 유형이 이보다 적으면 순위를 말하지 않는다
REVERSAL_MIN = 1.0   # D+7·D+180이 둘 다 이만큼(%) 넘게 움직였을 때만 '방향이 뒤집혔다'고 본다

# D+30 상위·하위 목록 대상: 개별주, KOSPI와 거의 같은 지수 ETF, 레버리지·인버스, 채권·해외지수 ETF는 뺀다
MOVER_CLASSES = ("equity_index", "commodity", "currency", "sector_etf", "thematic_etf",
                 "etf_kr_sector", "etf_kr_theme")
REVERSAL_ASSETS = (US, "^IXIC", KR, "^N225", "CL=F", "GC=F", "DX-Y.NYB", "USDKRW=X")


def build_peers(db, event, names):
    """같은 유형 안에서 30일 최저가 몇 번째로 깊은지. 값이 있는 사건이 MIN_PEERS 미만이면 순위 없음"""
    rows, missing = [], 0
    for other in db.query(Event).filter(Event.category == event.category).order_by(Event.event_date):
        path = event_path(other, lead_symbol(other), SHOCK_WINDOW)
        if path is None or not path["complete"]:
            missing += 1
            path = None
        rows.append({"id": other.id, "name": other.name_ko, "slug": other.slug or other.id,
                     "date": other.event_date, "is_self": other.id == event.id,
                     "asset": names.get(lead_symbol(other), lead_symbol(other)),
                     "low_pct": path["low_pct"] if path else None,
                     # 상장 첫날 종가가 없는 공모주(두산밥캣)는 기준이 달라 목록에 밝힌다
                     "base_note": f"{listing_base(other, path)} 대비"
                     if path and is_listing(other) and path["base_date"] != other.anchor else ""})
    valued = sorted((r for r in rows if r["low_pct"] is not None), key=lambda r: r["low_pct"])
    n = len(valued)
    label = CATEGORY_NAMES.get(event.category, event.category)
    mine = next((r for r in valued if r["is_self"]), None)
    result = {"label": label, "n": n, "missing": missing, "rank": None, "median": None,
              "rows": valued + [r for r in rows if r["low_pct"] is None]}
    metric = "S&P 500의 30일 최저" if event.scale != "micro" else "대표 종목의 30일 최저"
    base = "첫날 종가 대비" if is_listing(event) else "사건 전 종가 대비"
    if mine and mine["base_note"]:
        base = f"이 사건은 {mine['base_note']}, 나머지는 {base}"
    if n < MIN_PEERS or mine is None:
        result["text"] = (f"{label} 유형은 값이 있는 사건이 {n}건뿐이라 순위를 매기지 않는다."
                          if mine else f"{label} 유형 안에서 비교할 이 사건의 30일 최저가 미확보다.")
        return result
    deeper = sum(r["low_pct"] < mine["low_pct"] - 1e-9 for r in valued)
    ties = sum(abs(r["low_pct"] - mine["low_pct"]) <= 1e-9 for r in valued)
    rank = deeper + 1
    result.update(rank=rank, median=median(r["low_pct"] for r in valued))
    place = "가장 깊다" if rank == 1 else "가장 얕다" if deeper + ties == n else f"{rank}번째로 깊다"
    if ties > 1:
        place += f"(동률 {ties}건)"
    result["text"] = (f"{label} {n}건 가운데 {josa(metric, '이', '가')} {place} "
                      f"({pct(mine['low_pct'])}, 유형 중앙값 {pct(result['median'])}, {base}).")
    return result


def _nearby_events(db, event, first, last):
    """anchor + first일 ~ anchor + last일에 시작된 다른 매크로 사건과, 관련 기업 사건.

    관련 기업 사건 = 그 사건의 직접영향 종목이 이 사건의 직접영향 종목이거나 비교군 종목인 것.
    비교군 종목에 다른 사건이 터지면 '비교군 대비 차이'도 흔들리므로 함께 알린다.
    나머지 기업 사건은 빼고, 화면에는 nearby_scope()로 그 범위를 밝힌다.
    """
    mine, peers = (set(symbols) for symbols in entities(event))
    found = []
    for other in db.query(Event).filter(Event.id != event.id):
        days = (other.anchor - event.anchor).days
        if not first <= days <= last:
            continue
        hit = set(entities(other)[0])
        relation = "같은 종목" if mine & hit else "비교군 종목" if peers & hit else ""
        if other.scale == "micro" and not relation:
            continue
        found.append({"id": other.id, "name": other.name_ko, "slug": other.slug or other.id,
                      "days": days, "in_shock": days <= SHOCK_WINDOW, "relation": relation})
    return sorted(found, key=lambda o: (abs(o["days"]), o["id"]))


def nearby_scope(event):
    """겹친 사건을 어디까지 찾았는지 — 목록에 있는데 '없다'고 읽히지 않게 화면과 노트가 함께 쓴다"""
    if event.scale == "micro":
        return "매크로 사건이나 이 종목·비교군 종목의 기업 사건"
    return "다른 매크로 사건"


def build_overlaps(db, event):
    """anchor부터 365일 안에 뒤이어 시작된 사건 — 1년 수치에 영향이 섞인다"""
    return _nearby_events(db, event, 0, YEAR_WINDOW)


def build_prior(db, event):
    """anchor 전 365일 안에 시작된 사건, 가까운 것부터 — 언제 끝났는지는 자료가 없어 영향이 남았는지 모른다"""
    return _nearby_events(db, event, -YEAR_WINDOW, -1)


def build_movers(rows, assets, period="D+30", top=3):
    """D+30에 가장 크게 오른·내린 자산. 대상 자산군은 MOVER_CLASSES, % 단위만"""
    values = [{"symbol": s, "name": assets[s].name_ko, "value": float(got[period].return_pct)}
              for s, got in rows.items()
              if period in got and got[period].unit == "pct"
              and s in assets and assets[s].asset_class in MOVER_CLASSES]
    values.sort(key=lambda v: v["value"])
    return {"n": len(values),
            "up": [v for v in reversed(values) if v["value"] > 0][:top],
            "down": [v for v in values if v["value"] < 0][:top]}


def build_reversals(event, rows, names):
    """D+7과 D+180의 부호가 반대인 핵심 자산 (둘 다 REVERSAL_MIN% 넘게 움직인 경우만)"""
    symbols = (lead_symbol(event), KR) if event.scale == "micro" else REVERSAL_ASSETS
    found = []
    for s in dict.fromkeys(symbols):
        got = rows.get(s, {})
        if "D+7" not in got or "D+180" not in got:
            continue
        week, half = float(got["D+7"].return_pct), float(got["D+180"].return_pct)
        if week * half < 0 and min(abs(week), abs(half)) >= REVERSAL_MIN:
            found.append({"symbol": s, "name": names.get(s, s), "d7": week, "d180": half})
    return found

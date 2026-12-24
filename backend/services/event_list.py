"""
사건 목록(/)의 검색·지표·정렬.

쿼리 수가 사건 수만큼 늘지 않도록 수익률·자산명은 한 번에 읽고,
30일 최저·첫 회복일은 프로세스에 캐시된 종가(event_metrics.load_closes)로 계산한다.
"""
import json
import re

from backend.models import Asset, Return
from backend.services.event_metrics import SHOCK_WINDOW, event_path

BENCHMARK = "^GSPC"
SORTS = ("date_desc", "date_asc", "category", "shock")


def search_key(text):
    """비교용 글자열: 기호·공백을 지우고 소문자로. '9/11'·'9.11'·'9·11' → '911'"""
    return re.sub(r"[\W_]+", "", text or "").casefold()


def matches(event, query, category_name=""):
    """검색어의 모든 낱말이 사건 ID·이름(한/영)·설명·유형명 중 어딘가에 있는가"""
    fields = "\n".join(search_key(t) for t in (
        event.id, event.name_ko, event.name_en, event.description_ko, category_name))
    words = [w for w in (search_key(w) for w in query.split()) if w]
    return bool(words) and all(w in fields for w in words)


def attach_metrics(db, events):
    """사건 목록 → {사건ID: 지표}. 매크로는 S&P 500, 한국 기업 사건은 대표 종목(직접 영향 첫 종목)"""
    symbols = {}
    for e in events:
        affected = json.loads(e.affected_entities or "[]")
        symbols[e.id] = affected[0] if e.scale == "micro" and affected else BENCHMARK
    if not symbols:
        return {}
    names = {a.symbol: a.name_ko for a in db.query(Asset).filter(Asset.symbol.in_(set(symbols.values())))}
    rows = db.query(Return).filter(Return.event_id.in_(list(symbols)), Return.period.in_(("D0", "D+30")),
                                   Return.symbol.in_(set(symbols.values())))
    found = {(r.event_id, r.period): r for r in rows if r.symbol == symbols[r.event_id]}
    return {e.id: {
        "symbol": symbols[e.id], "name": names.get(symbols[e.id], symbols[e.id]),
        "d0": found.get((e.id, "D0")), "d30": found.get((e.id, "D+30")),
        "path": event_path(e, BENCHMARK, SHOCK_WINDOW) if e.scale != "micro" else None,
    } for e in events}


def shock_value(event, metric):
    """'충격 큰 순' 정렬값(작을수록 앞): 매크로 = S&P 500 30일 최저, 기업 사건 = 대표 종목 당일. 없으면 맨 뒤"""
    if event.scale == "micro":
        return float(metric["d0"].return_pct) if metric["d0"] else float("inf")
    return metric["path"]["low_pct"] if metric["path"] else float("inf")


def sort_events(events, sort, metrics):
    """정렬. 같은 값이면 최신순"""
    newest = sorted(events, key=lambda e: e.event_date, reverse=True)
    if sort == "date_asc":
        return newest[::-1]
    if sort == "category":
        return sorted(newest, key=lambda e: e.category)
    if sort == "shock":
        return sorted(newest, key=lambda e: shock_value(e, metrics[e.id]))
    return newest

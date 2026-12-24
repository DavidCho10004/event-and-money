"""
두 사건 비교 화면 라우트.

한쪽 사건의 재료는 _compare_side가 모으고, 계산은 services(event_insight·event_view)가 한다.
"""
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import Asset, Event
from backend.routers.events import PRE_EVENT_COUNT
from backend.services.event_data import CATEGORY_NAMES, KR, lead_symbol, load_rows
from backend.services.event_insight import build_insight
from backend.services.event_text import day_mark, days_text, josa, low_text
from backend.services.event_view import (
    asset_unit, attribution, common_assets, format_gap, missing_reason, path_summary,
)
from backend.services.return_def import PERIOD_ORDER

router = APIRouter()

# 공통 자산 표에서 고를 수 있는 시점
COMPARE_PERIODS = [p for p in PERIOD_ORDER if not p.startswith("D-")]


def _compare_side(db, event_id, assets, override_symbol=None):
    """비교 화면 한쪽의 재료: 사건, 대표 자산, 수익률 행, 경로, 결론 문장. 사건이 없으면 None"""
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        return None
    rows = load_rows(db, event.id)
    # 대표 자산: 고른 것 → 직접영향 첫 종목 또는 S&P 500 → KOSPI → 값이 있는 첫 자산
    candidates = (override_symbol, lead_symbol(event), KR, *rows)
    symbol = next((s for s in candidates if s in rows), None)
    unit = asset_unit(assets, symbol)
    return {
        "event": event,
        "rows": rows,
        "symbol": symbol,
        "asset_name": assets[symbol].name_ko if symbol in assets else (symbol or ""),
        "unit": unit,
        "periods_data": rows.get(symbol, {}),
        "path": path_summary(event, symbol, unit) if symbol else None,
        "has_listing_base": any(r.base_kind != "prev_close" for r in rows.get(symbol, {}).values()),
        "attribution": attribution(event),
        "available": sorted(((s, assets[s].name_ko) for s in rows if s in assets), key=lambda x: x[1]),
        "insight": build_insight(db, event),
    }


@router.get("/compare", response_class=HTMLResponse)
def compare(request: Request,
            a: str = Query(None), b: str = Query(None),
            sa: str = Query(None), sb: str = Query(None),
            p: str = Query("D+30"),
            db: Session = Depends(get_db)):
    """두 사건 비교. a, b = 사건 ID / sa, sb = 각 사건의 대표 자산 / p = 공통 자산 표의 시점"""
    events_all = db.query(Event).order_by(Event.event_date.desc()).all()
    assets = {x.symbol: x for x in db.query(Asset).all()}
    period = p if p in COMPARE_PERIODS else "D+30"

    side_a = _compare_side(db, a, assets, sa) if a else None
    side_b = _compare_side(db, b, assets, sb) if b else None
    common, gaps = None, {}
    if side_a and side_b:
        common = common_assets(side_a["rows"], side_b["rows"], assets, period,
                               first=(side_a["symbol"], side_b["symbol"]))
        # 대표 자산끼리의 차이는 단위가 같고 둘 다 공모가 기준이 아닐 때만 낸다
        for name in PERIOD_ORDER:
            ra, rb = side_a["periods_data"].get(name), side_b["periods_data"].get(name)
            if ra and rb and ra.unit == rb.unit and (ra.base_kind == "ipo_price") == (rb.base_kind == "ipo_price"):
                gaps[name] = float(ra.return_pct) - float(rb.return_pct)

    return request.app.state.templates.TemplateResponse("compare.html", {
        "request": request,
        "events_macro": [e for e in events_all if (e.scale or "macro") == "macro"],
        "events_micro": [e for e in events_all if e.scale == "micro"],
        "side_a": side_a,
        "side_b": side_b,
        "a": a, "b": b,
        "gaps": gaps,
        "common": common,
        "period": period,
        "compare_periods": COMPARE_PERIODS,
        "format_gap": format_gap,
        "missing_reason": missing_reason,
        "day_mark": day_mark,
        "days_text": days_text,
        "josa": josa,
        "low_text": low_text,
        "periods": PERIOD_ORDER,
        "pre_event_count": PRE_EVENT_COUNT,
        "category_names": CATEGORY_NAMES,
    })

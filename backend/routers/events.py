"""
사건 관련 라우트 — 상세, 경로 차트 API, 가격 API, OG 이미지, 두 사건 비교.

계산은 backend/services(event_insight·event_view)가 하고 여기서는 요청을 받아 화면에 넘긴다.
템플릿 환경은 main.py가 app.state.templates에 넣어 둔 것을 함께 쓴다.
"""
import json
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import Asset, Event, Price
from backend.services import return_def
from backend.services.event_insight import (
    CATEGORY_NAMES, KR, US, build_insight, diff_table, entities, is_listing, lead_symbol, load_rows,
)
from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path
from backend.services.event_text import day_mark, days_text, went_deeper
from backend.services.event_view import (
    asset_unit, build_returns_view, common_assets, format_gap, missing_reason, path_summary,
)
from backend.services.return_def import PERIOD_ORDER

router = APIRouter()

# 표에서 사전(D-)과 사건일(D0) 사이에 구분선을 그릴 위치 — D0가 첫 사후 열
PRE_EVENT_COUNT = 3
# 매크로 경로 차트에 겹쳐 그릴 자산
PATH_SYMBOLS = (US, KR, "CL=F")
# 비교 화면에서 고를 수 있는 시점
COMPARE_PERIODS = [p for p in PERIOD_ORDER if not p.startswith("D-")]

EVENTS_JSON = Path(__file__).resolve().parent.parent.parent / "data" / "events.json"


def _load_summaries():
    """사건 요약(what/why/해석)은 DB가 아니라 events.json에서 읽는다"""
    with open(EVENTS_JSON, "r", encoding="utf-8") as f:
        return {e["id"]: e.get("summary") for e in json.load(f)}


SUMMARIES = _load_summaries()

# 차트에서 기준가 종류별로 보여줄 설명
BASE_CAPTIONS = {
    "prev_close": "사건 전일 종가 = 0%",
    "listing_close": "상장 첫날 종가 = 0% (상장 전 가격 없음)",
}


def _find_event(db, key):
    """slug 또는 ID로 사건 찾기"""
    return db.query(Event).filter((Event.slug == key) | (Event.id == key)).first()


def _load_window(db, symbol, start, end):
    """start~end 구간의 가격 행 (날짜순)"""
    return (
        db.query(Price)
        .filter(Price.symbol == symbol, Price.trade_date >= start, Price.trade_date <= end)
        .order_by(Price.trade_date)
        .all()
    )


def _base_dates(event, insight):
    """대표 자산과 KOSPI의 실제 기준 종가일 → [{name, date, note}]. 가격이 없으면 date=None"""
    result = []
    for symbol, name in dict([(insight["lead_symbol"], insight["lead_name"]), (KR, "KOSPI")]).items():
        path = event_path(event, symbol, SHOCK_WINDOW)
        note = ""
        if path and path["base_kind"] == "listing_close":
            note = "상장 첫날 종가" if path["base_date"] == event.anchor else "확보된 첫 종가"
        result.append({"name": name, "date": path["base_date"] if path else None, "note": note})
    return result


def _diff_rows(event, rows):
    """비교군 대비 차이 표. 빈 칸에는 이유(상장 전·아직·—)를 붙인다"""
    table = diff_table(event, rows) if event.scale == "micro" else None
    affected, comparable = entities(event)
    for row in table or []:
        row["affected_gap"] = missing_reason(event, affected[0], row["period"])[1:]
        row["comparable_gap"] = missing_reason(event, comparable[0], row["period"])[1:]
        if is_listing(event) and row["period"] == "D0":
            row["affected_gap"] = ("—", "공모가 대비 값이라 비교군과 빼지 않음")
    return table


def _attribution(event):
    """마이크로 사건의 3축 가중치 (저자 정성 판단). 없으면 None"""
    if event.scale != "micro" or event.attr_political is None:
        return None
    return {"political": event.attr_political, "corporate": event.attr_corporate,
            "macro": event.attr_macro, "rationale": event.attr_rationale}


@router.get("/event/{key}", response_class=HTMLResponse)
def event_detail(request: Request, key: str, db: Session = Depends(get_db)):
    """사건 상세. key는 slug(권장) 또는 ID(하위호환). ID 접근 시 slug로 301 리다이렉트."""
    event = _find_event(db, key)
    if not event:
        return HTMLResponse("<h1>404</h1><p>사건을 찾을 수 없습니다. <a href='/'>목록으로</a></p>", status_code=404)
    if event.slug and key == event.id:  # canonical URL = slug
        return RedirectResponse(f"/event/{event.slug}", status_code=301)

    rows = load_rows(db, event.id)
    assets = {a.symbol: a for a in db.query(Asset).all()}
    comparable = entities(event)[1]
    insight = build_insight(db, event)
    return request.app.state.templates.TemplateResponse("event_detail.html", {
        "request": request,
        "event": event,
        "insight": insight,
        "view": build_returns_view(event, rows, assets, PERIOD_ORDER),
        "diff_rows": _diff_rows(event, rows),
        "comparable_names": [assets[s].name_ko for s in comparable if s in assets and s in rows],
        "format_gap": format_gap,
        "periods": PERIOD_ORDER,
        "pre_event_count": PRE_EVENT_COUNT,
        "category_names": CATEGORY_NAMES,
        "summary": SUMMARIES.get(event.id),
        "attribution": _attribution(event),
        "anchor": event.anchor,
        "base_dates": _base_dates(event, insight),
        "is_listing": is_listing(event),
        "has_listing_base": any(r.base_kind != "prev_close" for got in rows.values() for r in got.values()),
    })


def _path_markers(event, symbol, window):
    """경로 차트에 찍을 점: 30일 최저, 그 뒤 첫 회복, (더 깊어졌다면) 창 안 최저. 창 밖의 날짜는 뺀다"""
    p30, p365 = event_path(event, symbol, SHOCK_WINDOW), event_path(event, symbol, YEAR_WINDOW)
    if p30 is None or p365 is None or p30["status"] == "no_loss":
        marks = []
    else:
        marks = [("low30", "30일 안 최저", p30["low_date"])]
        if p30["recover_date"]:
            marks.append(("recover", "첫 회복", p30["recover_date"]))
    if p30 and p365 and went_deeper(p30, p365):
        marks.append(("low365", "1년 안 최저" if p365["complete"] else "지금까지 최저", p365["low_date"]))
    last = event.anchor + timedelta(days=window)
    return [{"kind": k, "label": label, "date": str(d)} for k, label, d in marks if d <= last]


@router.get("/api/timeline/{event_id}")
def api_timeline(event_id: str, db: Session = Depends(get_db)):
    """사건 페이지의 경로 차트 데이터. 값은 기준가 = 0%인 일별 누적 변화율(%)

    매크로:  S&P 500·KOSPI·WTI, D-30 ~ D+365
    마이크로: 직접영향·비교군, D-45 ~ D+30
             (announce_date가 7일 넘게 앞서면 announce_date - 7부터 — 사전반응을 보기 위해)
    """
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        return JSONResponse({"error": "event not found"}, status_code=404)

    anchor = event.anchor
    if event.scale == "micro":
        affected, comparable = entities(event)
        symbols = list(dict.fromkeys(affected + comparable))  # 순서 유지 + 중복 제거
        marked, window = {lead_symbol(event)}, 30
        start = anchor - timedelta(days=45)
        if event.announce_date and event.announce_date < anchor - timedelta(days=7):
            start = event.announce_date - timedelta(days=7)
    else:
        affected, symbols = [], list(PATH_SYMBOLS)
        marked, window = {US, KR}, YEAR_WINDOW
        start = anchor - timedelta(days=30)
    end = anchor + timedelta(days=window)

    assets_map = {a.symbol: a for a in db.query(Asset).filter(Asset.symbol.in_(symbols)).all()}
    series = []
    for symbol in symbols:
        # 연휴 직후 사건도 기준가를 찾도록 앞을 넉넉히 읽고, 그릴 때만 start부터 자른다
        prices = _load_window(db, symbol, min(start, anchor - timedelta(days=45)), end)
        asset = assets_map.get(symbol)
        base, base_kind = return_def.resolve_base(
            {p.trade_date: p for p in prices}, anchor, asset.asset_class if asset else None)
        if base is None:
            continue
        base_price = float(base.adj_close)
        role = "path" if event.scale != "micro" else "affected" if symbol in affected else "comparable"
        series.append({
            "symbol": symbol,
            "name": asset.name_ko if asset else symbol,
            "role": role,
            "base_date": str(base.trade_date),
            "base_kind": base_kind,
            "markers": _path_markers(event, symbol, window) if symbol in marked else [],
            "data": [
                {"date": str(p.trade_date), "value": round((float(p.adj_close) / base_price - 1) * 100, 2)}
                for p in prices if p.trade_date >= start
            ],
        })

    return JSONResponse({
        "event_id": event_id,
        "event_date": str(event.event_date),
        "anchor": str(anchor),
        "base_caption": BASE_CAPTIONS["prev_close"],
        "announce_date": str(event.announce_date) if event.announce_date else None,
        "series": series,
    })


@router.get("/api/prices/{event_id}/{symbol}")
def api_prices(event_id: str, symbol: str, db: Session = Depends(get_db)):
    """사건 기준 D-30~D+365 가격 데이터를 JSON으로 반환.

    returns 값은 표(returns 테이블)와 같은 기준가·단위를 쓴다: 기준가 = anchor 직전 거래일 종가,
    unit = pct | bp(금리) | pt(VIX).
    """
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        return JSONResponse({"error": "event not found"}, status_code=404)

    asset = db.query(Asset).filter(Asset.symbol == symbol).first()

    anchor = event.anchor
    prices = _load_window(db, symbol, anchor - timedelta(days=45), anchor + timedelta(days=400))
    base, base_kind = return_def.resolve_base(
        {p.trade_date: p for p in prices}, anchor, asset.asset_class if asset else None)
    if base is None:
        return JSONResponse({"error": "기준 종가 미확보"}, status_code=404)

    base_price = float(base.adj_close)
    unit = return_def.unit_for(asset.asset_class if asset else None)

    def change(price):
        """기준가 대비 변화량. 계산 불가면 None (차트에서 빈 칸)"""
        v = return_def.calc_change(base_price, float(price), unit)
        return round(v, 2) if v is not None else None

    return JSONResponse({
        "event_id": event_id,
        "event_date": str(event.event_date),
        "event_name": event.name_ko,
        "symbol": symbol,
        "asset_name": asset.name_ko if asset else symbol,
        "yahoo_symbol": asset.yahoo_symbol if asset else symbol,
        "dates": [str(p.trade_date) for p in prices],
        "unit": unit,
        "returns": [change(p.adj_close) for p in prices],
        "prices": [round(float(p.adj_close), 2) for p in prices],
        "base_price": round(base_price, 2),
        "base_date": str(base.trade_date),
        "base_kind": base_kind,
        "base_caption": BASE_CAPTIONS[base_kind].replace("0%", "0" if unit != "pct" else "0%"),
        "anchor": str(anchor),
    })


@router.get("/og/{key}.png")
def og_image(key: str, db: Session = Depends(get_db)):
    """사건별 OG 이미지(1200x630 PNG) 동적 생성. 30분 캐시."""
    from backend.services.og_image import render_event_og

    event = _find_event(db, key)
    if not event:
        return Response(status_code=404)
    png = render_event_og(event, build_insight(db, event))
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=1800"})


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
        "attribution": _attribution(event),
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
        "periods": PERIOD_ORDER,
        "pre_event_count": PRE_EVENT_COUNT,
        "category_names": CATEGORY_NAMES,
    })

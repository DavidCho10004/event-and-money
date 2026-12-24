"""
Event & Money — FastAPI 웹 서버

실행: python -m backend.main
접속: http://localhost:8000
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import timedelta

from fastapi import FastAPI, Request, Query, Depends
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import Event, Asset, Price, Return
from backend.services.hypothesis import run_all as run_hypotheses
from backend.services.supply_demand import get_supply_demand
from backend.services.buy_review import get_buy_review, get_stock_detail
from backend.services.backtest_view import get_backtest_view

app = FastAPI(title="Event & Money")

TEMPLATES_DIR = Path(__file__).parent / "templates"
OUTPUTS_DIR = Path(__file__).parent.parent / "outputs"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

if OUTPUTS_DIR.exists():
    app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

CATEGORY_NAMES = {
    "war": "전쟁/군사",
    "financial": "금융위기",
    "pandemic": "팬데믹/재난",
    "policy": "정책/통화",
    "industry": "산업/기술",
    # 마이크로 사건 카테고리
    "corporate_scandal": "기업 스캔들",
    "owner_risk": "오너 리스크",
    "product_safety": "제품/안전",
    "labor": "노동/파업",
    "succession": "승계/지배구조",
    "listing_event": "상장/IPO",
    "capital_event": "자본 이벤트",
}

SCALE_NAMES = {"macro": "매크로", "micro": "마이크로"}

PERIOD_ORDER = ["D-30", "D-7", "D-1", "D+1", "D+7", "D+30", "D+180", "D+365"]
# UI에서 D-와 D+ 사이에 시각적 구분선을 그릴 인덱스
PRE_EVENT_COUNT = 3

EVENTS_JSON = Path(__file__).parent.parent / "data" / "events.json"

def _load_summaries():
    with open(EVENTS_JSON, "r", encoding="utf-8") as f:
        return {e["id"]: e.get("summary") for e in json.load(f)}

SUMMARIES = _load_summaries()


@app.get("/", response_class=HTMLResponse)
def index(request: Request, category: str = Query(None), scale: str = Query(None),
          q: str = Query(None), sort: str = Query("date_desc"),
          db: Session = Depends(get_db)):
    if sort not in ("date_asc", "date_desc", "category"):
        sort = "date_desc"

    query = db.query(Event)
    if category:
        query = query.filter(Event.category == category)
    if scale in ("macro", "micro"):
        query = query.filter(Event.scale == scale)
    if q:
        # 사건명(한/영)·설명에서 부분 일치 검색
        like = f"%{q.strip()}%"
        query = query.filter(
            Event.name_ko.ilike(like)
            | Event.name_en.ilike(like)
            | Event.description_ko.ilike(like)
        )

    if sort == "date_asc":
        query = query.order_by(Event.event_date)
    elif sort == "category":
        query = query.order_by(Event.category, Event.event_date.desc())
    else:  # date_desc (기본: 최신순)
        query = query.order_by(Event.event_date.desc())
    events = query.all()

    categories = db.query(Event.category, func.count()).group_by(Event.category).all()
    cat_list = [(c, CATEGORY_NAMES.get(c, c), n) for c, n in sorted(categories)]

    scale_counts = dict(db.query(Event.scale, func.count()).group_by(Event.scale).all())

    return templates.TemplateResponse("index.html", {
        "request": request,
        "events": events,
        "categories": cat_list,
        "current_category": category,
        "current_scale": scale,
        "current_q": q or "",
        "current_sort": sort,
        "scale_counts": scale_counts,
        "category_names": CATEGORY_NAMES,
    })


@app.get("/event/{key}", response_class=HTMLResponse)
def event_detail(request: Request, key: str, db: Session = Depends(get_db)):
    """사건 상세. key는 slug(권장) 또는 ID(하위호환). ID 접근 시 slug로 301 리다이렉트."""
    event = db.query(Event).filter((Event.slug == key) | (Event.id == key)).first()

    if not event:
        return HTMLResponse("<h1>404</h1><p>사건을 찾을 수 없습니다. <a href='/'>목록으로</a></p>", status_code=404)

    # canonical URL = slug
    if event.slug and key == event.id:
        return RedirectResponse(f"/event/{event.slug}", status_code=301)

    event_id = event.id

    returns = (
        db.query(Return)
        .filter(Return.event_id == event_id)
        .order_by(Return.symbol, Return.period)
        .all()
    )

    # symbol별로 그룹핑 + asset 정보 매핑
    assets_map = {a.symbol: a for a in db.query(Asset).all()}
    table = {}
    for r in returns:
        if r.symbol not in table:
            asset = assets_map.get(r.symbol)
            table[r.symbol] = {
                "name_ko": asset.name_ko if asset else r.symbol,
                "asset_class": asset.asset_class if asset else "",
                "role": None,  # 'affected' | 'comparable' | None
                "periods": {},
            }
        table[r.symbol]["periods"][r.period] = r

    # ── 마이크로 사건: 3축 분해 + 직접영향/비교군 + CAR(초과수익률) ──
    attribution = None
    car_table = None
    affected = json.loads(event.affected_entities) if (event and event.affected_entities) else []
    comparable = json.loads(event.comparable_universe) if (event and event.comparable_universe) else []

    if event and event.scale == "micro":
        if event.attr_political is not None:
            attribution = {
                "political": event.attr_political,
                "corporate": event.attr_corporate,
                "macro": event.attr_macro,
                "rationale": event.attr_rationale,
            }

        # 데이터가 아직 없는 affected/comparable도 placeholder 행으로 추가
        # → 사건의 구조(어떤 한국 주식이 영향받는지)가 화면에서 즉시 보임
        for s in (affected + comparable):
            if s not in table:
                asset = assets_map.get(s)
                table[s] = {
                    "name_ko": asset.name_ko if asset else s,
                    "asset_class": asset.asset_class if asset else "",
                    "role": None,
                    "periods": {},  # 빈 dict → 모든 시점 셀이 —로 렌더
                }

        # 직접영향 → 비교군 → 나머지 순으로 테이블 재정렬 + role 태그
        for s in affected:
            if s in table:
                table[s]["role"] = "affected"
        for s in comparable:
            if s in table:
                table[s]["role"] = "comparable"
        order = (
            [s for s in affected if s in table]
            + [s for s in comparable if s in table]
            + [s for s in table if s not in affected and s not in comparable]
        )
        table = {s: table[s] for s in order}

        # CAR = 직접영향 평균 수익률 − 비교군 평균 수익률 (시점별)
        def _avg_return(symbols, period):
            vals = [
                float(table[s]["periods"][period].return_pct)
                for s in symbols
                if s in table and period in table[s]["periods"]
            ]
            return sum(vals) / len(vals) if vals else None

        if affected and comparable:
            car_table = []
            for p in PERIOD_ORDER:
                a = _avg_return(affected, p)
                c = _avg_return(comparable, p)
                car_table.append({
                    "period": p,
                    "affected": a,
                    "comparable": c,
                    "car": (a - c) if (a is not None and c is not None) else None,
                })
            # 데이터가 하나도 없으면 섹션 자체를 숨김
            if all(row["car"] is None for row in car_table):
                car_table = None

    missing_affected = [s for s in affected if s not in table] if affected else []

    return templates.TemplateResponse("event_detail.html", {
        "request": request,
        "event": event,
        "table": table,
        "periods": PERIOD_ORDER,
        "pre_event_count": PRE_EVENT_COUNT,
        "category_names": CATEGORY_NAMES,
        "summary": SUMMARIES.get(event_id),
        "attribution": attribution,
        "car_table": car_table,
        "missing_affected": missing_affected,
    })


@app.get("/api/timeline/{event_id}")
def api_timeline(event_id: str, db: Session = Depends(get_db)):
    """마이크로 사건의 직접영향·비교군 자산 가격 추이를 한 번에 반환 (인라인 차트용).

    윈도우:
      - 기본: 사건일 -45 ~ +30
      - announce_date가 사건일 7일 이상 앞이면 announce_date - 7부터 시작 (트랙C 사전반응)
    값: 사건일(D=0) 가격 = 0%, 이후 일별 누적수익률 (%)
    """
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        return JSONResponse({"error": "event not found"}, status_code=404)

    affected = json.loads(event.affected_entities) if event.affected_entities else []
    comparable = json.loads(event.comparable_universe) if event.comparable_universe else []
    all_symbols = list(dict.fromkeys(affected + comparable))  # 순서 유지 + 중복 제거
    if not all_symbols:
        return JSONResponse({
            "event_id": event_id,
            "event_date": str(event.event_date),
            "announce_date": str(event.announce_date) if event.announce_date else None,
            "series": [],
        })

    # 윈도우 결정
    default_start = event.event_date - timedelta(days=45)
    if event.announce_date and event.announce_date < event.event_date - timedelta(days=7):
        start = event.announce_date - timedelta(days=7)
    else:
        start = default_start
    end = event.event_date + timedelta(days=30)

    assets_map = {a.symbol: a for a in db.query(Asset).filter(Asset.symbol.in_(all_symbols)).all()}

    series = []
    for symbol in all_symbols:
        prices = (
            db.query(Price)
            .filter(Price.symbol == symbol, Price.trade_date >= start, Price.trade_date <= end)
            .order_by(Price.trade_date)
            .all()
        )
        if not prices:
            continue

        # 기준가 = 사건일 당일 또는 직전 거래일 (정상화 기준)
        base = None
        for p in prices:
            if p.trade_date <= event.event_date:
                base = float(p.adj_close)
        if not base:
            continue

        asset = assets_map.get(symbol)
        series.append({
            "symbol": symbol,
            "name": asset.name_ko if asset else symbol,
            "role": "affected" if symbol in affected else "comparable",
            "data": [
                {"date": str(p.trade_date), "value": round((float(p.adj_close) / base - 1) * 100, 2)}
                for p in prices
            ],
        })

    return JSONResponse({
        "event_id": event_id,
        "event_date": str(event.event_date),
        "announce_date": str(event.announce_date) if event.announce_date else None,
        "series": series,
    })


@app.get("/api/prices/{event_id}/{symbol}")
def api_prices(event_id: str, symbol: str, db: Session = Depends(get_db)):
    """사건 기준 D-30~D+365 가격 데이터를 JSON으로 반환"""
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        return JSONResponse({"error": "event not found"}, status_code=404)

    asset = db.query(Asset).filter(Asset.symbol == symbol).first()

    start = event.event_date - timedelta(days=45)
    end = event.event_date + timedelta(days=400)

    prices = (
        db.query(Price)
        .filter(Price.symbol == symbol, Price.trade_date >= start, Price.trade_date <= end)
        .order_by(Price.trade_date)
        .all()
    )

    # 기준가 = event_date 당일 또는 직전 거래일
    base_price = None
    for p in prices:
        if p.trade_date <= event.event_date:
            base_price = float(p.adj_close)

    if not base_price:
        base_price = float(prices[0].adj_close) if prices else 1

    data = {
        "event_id": event_id,
        "event_date": str(event.event_date),
        "event_name": event.name_ko,
        "symbol": symbol,
        "asset_name": asset.name_ko if asset else symbol,
        "yahoo_symbol": asset.yahoo_symbol if asset else symbol,
        "dates": [str(p.trade_date) for p in prices],
        "returns": [round((float(p.adj_close) / base_price - 1) * 100, 2) for p in prices],
        "prices": [round(float(p.adj_close), 2) for p in prices],
        "base_price": round(base_price, 2),
        "base_date": str(event.event_date),
    }
    return JSONResponse(data)


SUMMARY_ASSETS = [
    "^GSPC", "^IXIC", "^KS11", "^N225",
    "CL=F", "GC=F", "DX-Y.NYB",
    "USDKRW=X", "^TNX", "^VIX",
]

# 🇰🇷 한국 사건(마이크로 위주)에서 자주 쓰일 요약 자산
SUMMARY_ASSETS_KR = [
    "^KS11",        # KOSPI
    "^KQ11",        # KOSDAQ
    "069500.KS",    # KODEX 200 (KOSPI 200 추종 ETF)
    "091160.KS",    # KODEX 반도체 (한국 핵심 섹터)
    "091180.KS",    # KODEX 자동차
    "305720.KS",    # KODEX 2차전지산업 (핫 테마)
    "102780.KS",    # KODEX 삼성그룹
    "005930.KS",    # 삼성전자
    "035720.KS",    # 카카오
    "152380.KS",    # KODEX 국고채3년 (한국 금리)
    "USDKRW=X",     # 원달러
    "^TNX",         # 미국 10년 (글로벌 금리 영향)
]


def _is_korean_event(event):
    """affected_entities나 comparable_universe에 .KS 종목이 있으면 한국 사건으로 판정"""
    for field in (event.affected_entities, event.comparable_universe):
        if field and ".KS" in field:
            return True
    return False


def _heatmap_cell_class(v):
    """수익률(%)을 5단계 빨강/파랑 색상 클래스로 매핑. 한국식: 상승=빨강."""
    if v is None:
        return "cell-na"
    if v > 20: return "cell-pos-5"
    if v > 10: return "cell-pos-4"
    if v > 5:  return "cell-pos-3"
    if v > 2:  return "cell-pos-2"
    if v > 0:  return "cell-pos-1"
    if v > -2:  return "cell-neg-1"
    if v > -5:  return "cell-neg-2"
    if v > -10: return "cell-neg-3"
    if v > -20: return "cell-neg-4"
    return "cell-neg-5"


@app.get("/og/{key}.png")
def og_image(key: str, db: Session = Depends(get_db)):
    """사건별 OG 이미지(1200x630 PNG) 동적 생성. 30분 캐시."""
    from backend.services.og_image import render_event_og

    event = db.query(Event).filter((Event.slug == key) | (Event.id == key)).first()

    if not event:
        return Response(status_code=404)

    png = render_event_og(event)
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=1800"})


@app.get("/heatmap", response_class=HTMLResponse)
def heatmap(request: Request,
            scale: str = Query(None),
            period: str = Query("D+30"),
            assets: str = Query(None),
            db: Session = Depends(get_db)):
    """인터랙티브 히트맵 (HTML 테이블).

    필터: scale (all/macro/micro), period (D-30~D+365), assets (summary/korea/all)
    assets 미지정 시: scale=micro면 korea, 그 외엔 summary로 자동 선택
    """
    if period not in PERIOD_ORDER:
        period = "D+30"
    if assets not in ("summary", "korea", "all"):
        assets = "korea" if scale == "micro" else "summary"

    # 사건 (최신순, scale 필터)
    eq = db.query(Event).order_by(Event.event_date.desc())
    if scale in ("macro", "micro"):
        eq = eq.filter(Event.scale == scale)
    events = eq.all()

    # 자산 (asset_class 그룹별 정렬)
    aq = db.query(Asset).order_by(Asset.asset_class, Asset.symbol)
    asset_list = aq.all()
    preset_map = {"summary": SUMMARY_ASSETS, "korea": SUMMARY_ASSETS_KR}
    if assets in preset_map:
        preset = preset_map[assets]
        asset_list = [a for a in asset_list if a.symbol in preset]
        order = {s: i for i, s in enumerate(preset)}
        asset_list.sort(key=lambda a: order.get(a.symbol, 999))
    elif assets == "all" and scale == "micro":
        # 마이크로 사건 + 전체 자산: 한국 종목을 앞으로 배치
        asset_list.sort(key=lambda a: (0 if a.asset_class == "stock_kr" else 1,
                                       a.asset_class, a.symbol))

    # 수익률 매트릭스 한 번에 로드
    event_ids = [e.id for e in events]
    asset_symbols = [a.symbol for a in asset_list]
    returns = []
    if event_ids and asset_symbols:
        returns = (
            db.query(Return)
            .filter(
                Return.period == period,
                Return.event_id.in_(event_ids),
                Return.symbol.in_(asset_symbols),
            )
            .all()
        )
    matrix = {(r.event_id, r.symbol): float(r.return_pct) for r in returns}

    scale_counts = dict(db.query(Event.scale, func.count()).group_by(Event.scale).all())

    rows = []
    for e in events:
        cells = []
        for a in asset_list:
            v = matrix.get((e.id, a.symbol))
            cells.append({"value": v, "cls": _heatmap_cell_class(v)})
        rows.append({"event": e, "cells": cells})

    return templates.TemplateResponse("heatmap.html", {
        "request": request,
        "rows": rows,
        "asset_list": asset_list,
        "scale": scale,
        "period": period,
        "periods": PERIOD_ORDER,
        "assets_mode": assets,
        "scale_counts": scale_counts,
        "category_names": CATEGORY_NAMES,
    })


def _default_compare_symbol(event, returns_by_symbol):
    """비교 화면에서 자동 선택될 대표 자산.

    우선순위:
      1) affected_entities[0] (수익률 데이터가 있을 때)
      2) 한국 사건이면 ^KS11 → ^GSPC 순, 그 외엔 ^GSPC → ^KS11 순
      3) 데이터 있는 첫 자산
    """
    if event.affected_entities:
        affected = json.loads(event.affected_entities)
        for s in affected:
            if s in returns_by_symbol:
                return s
    # 사건 성격에 따라 벤치마크 우선순위 전환
    preferred = ("^KS11", "^GSPC") if _is_korean_event(event) else ("^GSPC", "^KS11")
    for p in preferred:
        if p in returns_by_symbol:
            return p
    return next(iter(returns_by_symbol), None)


def _event_compare_data(db, event_id, override_symbol=None):
    """단일 사건의 비교용 데이터 묶음.

    반환: dict(event, table_row(symbol+periods 매핑), default_symbol, attribution)
    """
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        return None

    returns = (
        db.query(Return)
        .filter(Return.event_id == event_id)
        .order_by(Return.symbol, Return.period)
        .all()
    )
    returns_by_symbol = {}
    for r in returns:
        returns_by_symbol.setdefault(r.symbol, {})[r.period] = r

    symbol = override_symbol if override_symbol in returns_by_symbol \
        else _default_compare_symbol(event, returns_by_symbol)

    asset = db.query(Asset).filter(Asset.symbol == symbol).first() if symbol else None
    periods_data = returns_by_symbol.get(symbol, {}) if symbol else {}

    attribution = None
    if event.scale == "micro" and event.attr_political is not None:
        attribution = {
            "political": event.attr_political,
            "corporate": event.attr_corporate,
            "macro": event.attr_macro,
            "rationale": event.attr_rationale,
        }

    affected = json.loads(event.affected_entities) if event.affected_entities else []
    comparable = json.loads(event.comparable_universe) if event.comparable_universe else []

    return {
        "event": event,
        "symbol": symbol,
        "asset_name": asset.name_ko if asset else (symbol or ""),
        "yahoo_symbol": asset.yahoo_symbol if asset else symbol,
        "periods_data": periods_data,
        "attribution": attribution,
        "available_symbols": sorted(returns_by_symbol.keys()),
        "affected_entities": affected,
        "comparable_universe": comparable,
        "is_korean": any(".KS" in s for s in (affected + comparable)),
    }


@app.get("/hypothesis", response_class=HTMLResponse)
def hypothesis(request: Request, db: Session = Depends(get_db)):
    """5대 가설 검증 결과 페이지 — Return 테이블에서 실시간 산출"""
    results = run_hypotheses(db)
    return templates.TemplateResponse("hypothesis.html", {
        "request": request,
        "r": results,
    })


@app.get("/trap-check")
def trap_check_alias():
    """'함정 점검' 별칭 경로 → /buy-review (영구 이동)"""
    return RedirectResponse("/buy-review", status_code=301)


@app.get("/buy-review", response_class=HTMLResponse)
def buy_review_page(request: Request, market: str = Query("KOSPI"),
                    q: str = Query(None),
                    nopref: bool = Query(False), minamt: bool = Query(False),
                    # 옛 스크리너 파라미터 — 북마크 호환용으로 받기만 하고 무시 (422 방지)
                    p: str = Query(None), sort: str = Query(None),
                    f3: str = Query(None), f5: str = Query(None), pbr: str = Query(None),
                    inst: str = Query(None), indiv: str = Query(None), tri: str = Query(None)):
    """매수 전 함정 점검 (수급) — 종목 검색 + 함정 5종 점검. 매수 후보를 추천하지 않는다."""
    data = get_buy_review(market, q=q, nopref=nopref, minamt=minamt)
    # 검색 결과가 정확히 1건이면 바로 상세(점검 결과)로
    if data.get("q") and len(data.get("matches", [])) == 1:
        return RedirectResponse(f"/buy-review/{data['matches'][0]['code']}", status_code=302)
    return templates.TemplateResponse("buy_review.html", {
        "request": request,
        "data": data,
    })


@app.get("/api/buy-review")
def api_buy_review(market: str = Query("KOSPI"), q: str = Query(None),
                   nopref: bool = Query(False), minamt: bool = Query(False),
                   p: str = Query(None), sort: str = Query(None),
                   f3: str = Query(None), f5: str = Query(None), pbr: str = Query(None),
                   inst: str = Query(None), indiv: str = Query(None), tri: str = Query(None)):
    """함정 점검 JSON (rows: 경고 플래그 켜진 종목, matches: 검색 결과, checks_legend: 5종 범례)"""
    return JSONResponse(get_buy_review(market, q=q, nopref=nopref, minamt=minamt))


@app.get("/buy-review/{code}", response_class=HTMLResponse)
def buy_review_detail_page(request: Request, code: str, p: str = Query("3m")):
    """함정 점검 — 종목 상세 (점검 결과 패널 + 시계열 차트)"""
    data = get_stock_detail(code, p)
    return templates.TemplateResponse("buy_review_detail.html", {
        "request": request,
        "data": data,
    })


@app.get("/backtest", response_class=HTMLResponse)
def backtest_page(request: Request):
    """수급 전략 10년 백테스트 결과 — 성적표/강건성/가설 3종"""
    data = get_backtest_view()
    return templates.TemplateResponse("backtest.html", {
        "request": request,
        "data": data,
    })


@app.get("/supply-demand", response_class=HTMLResponse)
def supply_demand_page(request: Request,
                       market: str = Query("KOSPI"),
                       freq: str = Query("W")):
    """코스피/코스닥 투자자별 수급(개인·외국인·기관) 시계열 + 지수 등락 뷰어"""
    data = get_supply_demand(market, freq)
    return templates.TemplateResponse("supply_demand.html", {
        "request": request,
        "data": data,
    })


@app.get("/api/supply-demand")
def api_supply_demand(market: str = Query("KOSPI"), freq: str = Query("W")):
    """수급 시계열 + 상관계수 JSON (탭/주기 토글 시 재조회용)"""
    return JSONResponse(get_supply_demand(market, freq))


@app.get("/compare", response_class=HTMLResponse)
def compare(request: Request,
            a: str = Query(None), b: str = Query(None),
            sa: str = Query(None), sb: str = Query(None),
            db: Session = Depends(get_db)):
    """두 사건을 나란히 비교. 쿼리: a, b (event_id) / sa, sb (각 사건 대표 자산 override)"""
    events_all = db.query(Event).order_by(Event.event_date.desc()).all()
    # 드롭다운용 그룹화 (매크로/마이크로)
    events_macro = [e for e in events_all if (e.scale or "macro") == "macro"]
    events_micro = [e for e in events_all if e.scale == "micro"]

    side_a = _event_compare_data(db, a, sa) if a else None
    side_b = _event_compare_data(db, b, sb) if b else None

    return templates.TemplateResponse("compare.html", {
        "request": request,
        "events_all": events_all,
        "events_macro": events_macro,
        "events_micro": events_micro,
        "side_a": side_a,
        "side_b": side_b,
        "a": a, "b": b,
        "periods": PERIOD_ORDER,
        "pre_event_count": PRE_EVENT_COUNT,
        "category_names": CATEGORY_NAMES,
    })


if __name__ == "__main__":
    import os
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("backend.main:app", host="0.0.0.0", port=port, reload=True)

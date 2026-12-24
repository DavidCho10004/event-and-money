"""
Event & Money — FastAPI 웹 서버

실행: python -m backend.main
접속: http://localhost:8000
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, Request, Query, Depends
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import Event, Asset, Return
from backend.services import return_def
from backend.services.return_def import PERIOD_ORDER
from backend.services.hypothesis import run_all as run_hypotheses
from backend.services.supply_demand import get_supply_demand
from backend.services.buy_review import get_buy_review, get_stock_detail
from backend.services.backtest_view import get_backtest_view
from backend.routers.compare import router as compare_router
from backend.routers.events import router as events_router
from backend.services import cross_view, event_list
from backend.routers import insights

app = FastAPI(title="Event & Money")

TEMPLATES_DIR = Path(__file__).parent / "templates"
OUTPUTS_DIR = Path(__file__).parent.parent / "outputs"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
app.state.templates = templates           # 라우터 모듈이 같은 템플릿 환경을 쓴다
app.include_router(events_router)         # 사건 상세·차트 API·OG 이미지
app.include_router(compare_router)        # 두 사건 비교
# 수익률 표 공통 표기 — 단위별 포맷·휴장 표시·정의 문구 (정의: backend/services/return_def.py)
templates.env.globals.update(
    format_value=return_def.format_value,
    is_lagged=return_def.is_lagged,
    lag_days=return_def.lag_days,
    return_definition=return_def.DEFINITION_NOTE,
    timezone_note=return_def.TIMEZONE_NOTE,
    lag_note=return_def.LAG_NOTE,
    listing_note=return_def.LISTING_NOTE,
)

insights.register(app, templates)  # /insights, /assets, /asset/{심볼} + 푸터 데이터 기준일

if OUTPUTS_DIR.exists():
    app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

CATEGORY_NAMES = {
    "war": "전쟁/군사",
    "financial": "금융위기",
    "pandemic": "팬데믹/재난/기타 위기",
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


@app.get("/", response_class=HTMLResponse)
def index(request: Request, category: str = Query(None), scale: str = Query(None),
          q: str = Query(None), sort: str = Query("date_desc"),
          db: Session = Depends(get_db)):
    """사건 목록. 검색·지표·정렬은 backend/services/event_list.py"""
    if sort not in event_list.SORTS:
        sort = "date_desc"
    q = (q or "").strip()

    query = db.query(Event)
    if category:
        query = query.filter(Event.category == category)
    if scale in ("macro", "micro"):
        query = query.filter(Event.scale == scale)
    events = query.all()
    if q:
        events = [e for e in events if event_list.matches(e, q, CATEGORY_NAMES.get(e.category, ""))]
    metrics = event_list.attach_metrics(db, events)
    events = event_list.sort_events(events, sort, metrics)

    categories = db.query(Event.category, func.count()).group_by(Event.category).all()
    cat_list = [(c, CATEGORY_NAMES.get(c, c), n) for c, n in sorted(categories)]

    scale_counts = dict(db.query(Event.scale, func.count()).group_by(Event.scale).all())

    return templates.TemplateResponse("index.html", {
        "request": request,
        "events": events,
        "macro_events": [e for e in events if e.scale != "micro"],
        "micro_events": [e for e in events if e.scale == "micro"],
        "metrics": metrics,
        "categories": cat_list,
        "current_category": category,
        "current_scale": scale,
        "current_q": q,
        "current_sort": sort,
        "scale_counts": scale_counts,
        "category_names": CATEGORY_NAMES,
    })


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





@app.get("/heatmap", response_class=HTMLResponse)
def heatmap(request: Request,
            scale: str = Query(None),
            period: str = Query("D+30"),
            assets: str = Query(None),
            sort: str = Query("date"),
            db: Session = Depends(get_db)):
    """인터랙티브 히트맵 (HTML 테이블).

    필터: scale (all/macro/micro), period (D-30~D+365), assets (summary/korea/all)
    assets 미지정 시: scale=micro면 korea, 그 외엔 summary로 자동 선택
    sort: date(최신순) / category(유형별로 묶고 그 안에서 최신순)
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
    sort = sort if sort in ("date", "category") else "date"
    if sort == "category":
        # CATEGORY_NAMES에 적힌 순서(매크로 5유형 → 기업 사건 유형)대로 묶는다
        order = {c: i for i, c in enumerate(CATEGORY_NAMES)}
        events.sort(key=lambda e: order.get(e.category, len(order)))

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
    matrix = {(r.event_id, r.symbol): r for r in returns}

    scale_counts = dict(db.query(Event.scale, func.count()).group_by(Event.scale).all())

    rows = []
    for e in events:
        cells = []
        for a in asset_list:
            r = matrix.get((e.id, a.symbol))
            v = float(r.return_pct) if r else None
            cells.append({"row": r, "value": v,
                          "cls": cross_view.heat_class(v, r.unit if r else "pct", period)})
        rows.append({"event": e, "cells": cells})

    # 맨 아래 요약 행: 자산(열)별 중앙값·상승 건수. 공모가·상장일 기준 값은 뜻이 달라 뺀다
    summary = []
    for a in asset_list:
        values = [matrix[(e.id, a.symbol)].return_pct for e in events
                  if (e.id, a.symbol) in matrix and matrix[(e.id, a.symbol)].base_kind == "prev_close"]
        stat = cross_view.cell_stats(values, return_def.unit_for(a.asset_class))
        summary.append({"stat": stat,
                        "cls": cross_view.heat_class(stat["median"], stat["unit"], period) if stat else "cell-na"})

    return templates.TemplateResponse("heatmap.html", {
        "request": request,
        "rows": rows,
        "summary": summary,
        "sort": sort,
        "thresholds": cross_view.heat_thresholds(period),
        "units": {return_def.unit_for(a.asset_class) for a in asset_list},
        "asset_list": asset_list,
        "scale": scale,
        "period": period,
        "periods": PERIOD_ORDER,
        "assets_mode": assets,
        "scale_counts": scale_counts,
        "category_names": CATEGORY_NAMES,
        "has_listing_base": any(r.base_kind != "prev_close" for r in returns),
    })


@app.get("/hypothesis", response_class=HTMLResponse)
def hypothesis(request: Request, db: Session = Depends(get_db)):
    """가설 8개 검정 결과 페이지 — DB에서 계산해 프로세스에 캐시 (정의: docs/hypotheses_main.md)"""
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


if __name__ == "__main__":
    import os
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("backend.main:app", host="0.0.0.0", port=port, reload=True)

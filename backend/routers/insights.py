"""
사건을 가로질러 보는 화면: /insights(한눈에 보는 패턴), /assets(자산 목록), /asset/{심볼}.

계산은 backend/services/cross_view.py에 있고 여기서는 요청 값 확인과 화면 연결만 한다.
템플릿 환경(공통 표기 함수 포함)은 main.py의 것을 register()로 받아 쓴다.
"""
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import Asset
from backend.services import cross_view

router = APIRouter()
templates = None  # register()에서 main.py의 Jinja2Templates로 채운다


def register(app, shared_templates):
    """앱에 라우터를 붙이고, 데이터 기준일(모든 화면의 푸터)과 표기 함수를 템플릿에 등록한다"""
    global templates
    templates = shared_templates
    templates.env.globals.update(data_as_of=cross_view.data_as_of, core_names=cross_view.CORE_ASSETS,
                                 type_names=cross_view.TYPE_NAMES, josa=cross_view.josa, p_text=cross_view.p_text,
                                 dated_name=cross_view.dated_name)
    app.include_router(router)


def _period(value):
    """지원하지 않는 시점이 오면 기본값 D+30"""
    return value if value in cross_view.VIEW_PERIODS else "D+30"


@router.get("/insights", response_class=HTMLResponse)
def insights(request: Request, period: str = Query("D+30"), db: Session = Depends(get_db)):
    """유형×자산 표, 관찰 문장, 순위 3종, 공모주 요약"""
    period = _period(period)
    events = cross_view.macro_events(db)
    rows = cross_view.pattern_table(db, period)
    return templates.TemplateResponse("insights.html", {
        "request": request,
        "period": period,
        "periods": cross_view.VIEW_PERIODS,
        "phrase": cross_view.PERIOD_PHRASE[period],
        "rows": rows,
        "type_counts": {t: sum(e.category == t for e in events) for t in cross_view.TYPE_NAMES},
        "macro_n": len(events),
        "pending": cross_view.pending_events(events, period),
        "seen": cross_view.observe(rows, period),
        "min_n": cross_view.MIN_N,
        "ranks": cross_view.shock_rankings(events),
        "overlaps": cross_view.overlapping_pairs(events),
        "ipo": cross_view.ipo_table(db),
    })


def _assets_page(request, db, not_found=None):
    """자산 목록 화면. not_found가 있으면 404 상태로 안내 문구를 함께 보여준다"""
    return templates.TemplateResponse("assets.html", {
        "request": request,
        "groups": cross_view.assets_index(db),
        "not_found": not_found,
    }, status_code=404 if not_found else 200)


@router.get("/assets", response_class=HTMLResponse)
def assets(request: Request, db: Session = Depends(get_db)):
    """자산 98개 목록 — 자산군별"""
    return _assets_page(request, db)


@router.get("/asset/{symbol:path}", response_class=HTMLResponse)
def asset_detail(request: Request, symbol: str, period: str = Query("D+30"), sort: str = Query("time"),
                 db: Session = Depends(get_db)):
    """자산 하나의 사건별 반응. 심볼은 URL 인코딩(%5EGSPC, CL%3DF)으로 와도 그대로 와도 된다"""
    asset = db.query(Asset).filter(Asset.symbol == symbol).first()
    if asset is None:
        return _assets_page(request, db, not_found=symbol[:40])
    period, sort = _period(period), sort if sort in ("time", "value") else "time"
    return templates.TemplateResponse("asset.html", {
        "request": request,
        "view": cross_view.asset_view(db, asset, period, sort),
        "periods": cross_view.VIEW_PERIODS,
        "phrase": cross_view.PERIOD_PHRASE[period],
        "sort": sort,
    })

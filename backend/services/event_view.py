"""
사건 상세·비교 화면용 표 만들기 — 핵심 자산 먼저, 나머지는 자산군별로 접기.

빈 칸은 이유를 구분한다.
  prelisting '상장 전'  상장 사건으로 등록된 종목이 아직 상장되지 않은 날짜
  future     '아직'     시점이 아직 오지 않음(데이터 마지막 날 이후)
  none       '—'        가격 없음 (자료 시작 전, 거래 종료, 공모가 미확보, 장기 휴장)
"""
from datetime import timedelta
from functools import lru_cache

from sqlalchemy import func

from backend.db.database import SessionLocal
from backend.models import Event, Price
from backend.services.event_data import (
    KR, US, entities, is_listing, lead_symbol, relapse_path,
)
from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path
from backend.services.return_def import PERIODS, unit_for

OFFSETS = dict(PERIODS)
STALE_DAYS = 10  # 최신 날짜보다 이만큼 뒤처진 종목은 거래가 끝난 것으로 본다

CLASS_NAMES = {
    "equity_index": "주가지수", "commodity": "원자재", "currency": "환율",
    "bond": "금리 (bp)", "volatility": "변동성 (pt)",
    "sector_etf": "미국 섹터 ETF", "thematic_etf": "테마 ETF",
    "etf_kr_index": "국내 지수 ETF", "etf_kr_sector": "국내 섹터 ETF", "etf_kr_theme": "국내 테마 ETF",
    "etf_kr_global": "국내 상장 해외 ETF", "etf_kr_bond": "국내 채권 ETF",
    "etf_kr_inverse": "국내 레버리지·인버스 ETF", "stock_kr": "한국 개별주",
}

# 매크로 사건에서 먼저 보여줄 핵심 자산 (소제목, 심볼)
CORE_GROUPS = (
    ("주가지수", (US, "^IXIC", KR, "^KQ11", "^N225")),
    ("원자재", ("CL=F", "GC=F")),
    ("환율", ("USDKRW=X", "DX-Y.NYB")),
    ("금리·변동성", ("^TNX", "^VIX")),
)
CORE_SYMBOLS = tuple(s for _, symbols in CORE_GROUPS for s in symbols)


@lru_cache(maxsize=1)
def price_spans():
    """심볼별 가격 자료의 (첫 날, 마지막 날). 운영 DB는 배포 중 바뀌지 않으므로 프로세스에 캐시"""
    with SessionLocal() as db:
        rows = db.query(Price.symbol, func.min(Price.trade_date), func.max(Price.trade_date)).group_by(Price.symbol)
        return {s: (first, last) for s, first, last in rows}


@lru_cache(maxsize=1)
def listing_dates():
    """상장 사건의 대표 종목 → 상장일. 그 밖의 종목은 상장일을 알 수 없어 '가격 없음'으로만 표시한다"""
    with SessionLocal() as db:
        events = db.query(Event).filter(Event.category == "listing_event").all()
        return {lead_symbol(e): e.event_date for e in events}


def missing_reason(event, symbol, period):
    """빈 칸의 이유 → (종류, 화면 글자, 설명)"""
    first, last = price_spans().get(symbol, (None, None))
    newest = max((s[1] for s in price_spans().values()), default=None)
    listed = listing_dates().get(symbol)
    offset = OFFSETS[period]
    target = event.anchor + timedelta(days=offset)
    # 계산에 필요한 가장 이른 날짜: 사건 후 시점은 anchor 전날, 사건 전 시점은 그보다 N일 전
    earliest = event.anchor - timedelta(days=1) + timedelta(days=min(offset, 0))
    own_listing = is_listing(event) and symbol == lead_symbol(event)
    if listed and earliest < listed and not (own_listing and offset >= 0):
        return "prelisting", "상장 전", f"{listed} 상장"
    if last and target > last and (newest - last).days <= STALE_DAYS:
        return "future", "아직", f"{target} 이후에 채워짐"
    if last and target > last:
        return "none", "—", f"가격 없음 — 자료가 {last}에 끝남"
    if first and earliest < first:
        return "none", "—", f"가격 없음 — 자료가 {first}부터 있음"
    return "none", "—", "가격 없음 — 목표일 근처 10일 안에 거래 자료가 없음"


def _table_row(event, symbol, rows, assets, periods, role=None):
    """표 한 줄: 자산명·역할·시점별 셀(값이 없으면 이유)"""
    asset = assets.get(symbol)
    cells = []
    for p in periods:
        row = rows.get(symbol, {}).get(p)
        cells.append({"period": p, "row": row, "missing": None if row else missing_reason(event, symbol, p)})
    return {"symbol": symbol, "name": asset.name_ko if asset else symbol, "role": role, "cells": cells}


def build_returns_view(event, rows, assets, periods):
    """{'core': [(소제목, 줄 목록)], 'rest': […], 'rest_count': n} — rest는 화면에서 접는다"""
    affected, comparable = entities(event)
    if event.scale == "micro":
        groups = [("직접영향", [(s, "affected") for s in affected]),
                  ("비교군", [(s, "comparable") for s in comparable if s not in affected]),
                  ("시장", [(s, None) for s in (KR, "USDKRW=X") if s not in affected + comparable])]
    else:
        groups = [(title, [(s, None) for s in symbols]) for title, symbols in CORE_GROUPS]
    # 매크로의 자료 없는 핵심 자산은 뺀다. 마이크로의 직접영향·비교군은 구조가 보이게 빈 줄로 남긴다
    core = [(title, [_table_row(event, s, rows, assets, periods, role)
                     for s, role in members if s in rows or role]) for title, members in groups]
    core = [(title, lines) for title, lines in core if lines]
    shown = {line["symbol"] for _, lines in core for line in lines}

    rest = {}
    for symbol in rows:
        if symbol not in shown and symbol in assets:
            rest.setdefault(assets[symbol].asset_class, []).append(symbol)
    rest_groups = [(CLASS_NAMES.get(c, c), [_table_row(event, s, rows, assets, periods) for s in rest[c]])
                   for c in sorted(rest, key=lambda c: list(CLASS_NAMES).index(c) if c in CLASS_NAMES else 99)]
    return {"core": core, "rest": rest_groups, "rest_count": sum(len(lines) for _, lines in rest_groups)}


# ── 두 사건 비교 ──────────────────────────────────────────

def format_gap(value, unit="pct"):
    """두 변화량의 차이 표기: %는 %p, 금리는 bp, VIX는 pt"""
    if value is None:
        return "—"
    digits, suffix = {"pct": (2, "%p"), "bp": (0, "bp"), "pt": (1, "pt")}[unit]
    text = f"{round(value, digits):+.{digits}f}{suffix}"
    return text if round(value, digits) else f"{0:.{digits}f}{suffix}"


def common_assets(rows_a, rows_b, assets, period, first=()):
    """두 사건에 모두 값이 있는 자산의 A, B, A−B. 핵심 자산을 앞에, 나머지는 자산군 순으로"""
    both = [s for s in rows_a if s in rows_b and s in assets
            and period in rows_a[s] and period in rows_b[s]
            and rows_a[s][period].base_kind != "ipo_price" and rows_b[s][period].base_kind != "ipo_price"]
    head = [s for s in dict.fromkeys((*first, *CORE_SYMBOLS)) if s in both]
    classes = list(CLASS_NAMES)
    tail = sorted((s for s in both if s not in head),
                  key=lambda s: (classes.index(assets[s].asset_class) if assets[s].asset_class in classes else 99, s))

    def line(symbol):
        a, b = rows_a[symbol][period], rows_b[symbol][period]
        return {"symbol": symbol, "name": assets[symbol].name_ko, "a": a, "b": b, "unit": a.unit,
                "gap": float(a.return_pct) - float(b.return_pct)}
    return {"core": [line(s) for s in head], "rest": [line(s) for s in tail]}


def path_summary(event, symbol, unit=None):
    """비교 화면용 30일 최저·첫 회복(과 그 뒤 재하락)·1년 최저. % 단위 자산만 (금리·VIX는 최저점 비교가 맞지 않음)"""
    if unit != "pct":
        return None
    p30 = event_path(event, symbol, SHOCK_WINDOW)
    return {"p30": p30, "p365": event_path(event, symbol, YEAR_WINDOW), "relapse": relapse_path(event, symbol, p30)}


def attribution(event):
    """마이크로 사건의 3축 가중치 (저자 정성 판단). 없으면 None"""
    if event.scale != "micro" or event.attr_political is None:
        return None
    return {"political": event.attr_political, "corporate": event.attr_corporate,
            "macro": event.attr_macro, "rationale": event.attr_rationale}


def asset_unit(assets, symbol):
    """심볼의 변화량 단위"""
    return unit_for(assets[symbol].asset_class) if symbol in assets else "pct"

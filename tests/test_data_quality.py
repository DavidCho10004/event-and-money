"""
데이터 품질 검증 (CLAUDE.md 역할 5)

DB 전체 불변식(invariant) 검사:
- returns 행의 무결성 (NULL, 날짜 순서, 시점 값)
- 단위(unit)·기준가 종류(base_kind)·사건일(D0) 존재
- 이상치(|수익률| > 50%, % 단위만) 플래그 → 실패가 아닌 리포트
- 사건/자산 참조 무결성

실행: pytest tests/test_data_quality.py -v -s
(-s: 이상치 리포트 출력 보기)
"""
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.db.database import SessionLocal
from backend.models import Asset, Event, Price, Return
from backend.services.return_def import PERIOD_ORDER, SEARCH_RANGE, calc_change, unit_for

VALID_PERIODS = set(PERIOD_ORDER)
VALID_UNITS = {"pct", "bp", "pt"}
VALID_BASE_KINDS = {"prev_close", "listing_close", "ipo_price"}
OUTLIER_THRESHOLD = 50.0  # |수익률| > 50% → 수동 확인 대상


@pytest.fixture(scope="module")
def db():
    session = SessionLocal()
    yield session
    session.close()


def test_returns_no_null_pct(db):
    """return_pct가 NULL인 행이 없어야 함"""
    n = db.query(Return).filter(Return.return_pct.is_(None)).count()
    assert n == 0, f"return_pct NULL 행 {n}건"


def test_returns_date_order(db):
    """모든 행에서 date_end > date_base (공모가 대비 D0만 둘 다 상장일로 같다)"""
    bad = (
        db.query(Return)
        .filter(Return.date_end <= Return.date_base, Return.base_kind != "ipo_price")
        .count()
    )
    assert bad == 0, f"date_end <= date_base 행 {bad}건"
    bad_ipo = (
        db.query(Return)
        .filter(Return.base_kind == "ipo_price", Return.date_end != Return.date_base)
        .count()
    )
    assert bad_ipo == 0, f"공모가 D0인데 날짜가 다른 행 {bad_ipo}건"


def test_returns_unit_matches_asset_class(db):
    """unit ∈ {pct, bp, pt} 이고 자산군과 맞아야 함 (금리=bp, VIX=pt)"""
    asset_class = dict(db.query(Asset.symbol, Asset.asset_class).all())
    pairs = db.query(Return.symbol, Return.unit).distinct().all()
    assert {u for _, u in pairs} <= VALID_UNITS
    bad = [(s, u) for s, u in pairs if u != unit_for(asset_class[s])]
    assert not bad, f"자산군과 단위 불일치: {bad}"


def test_returns_base_is_before_anchor(db):
    """직전 종가 기준 행: 기준 종가일 < 사건(충격 개시)일. D-N은 끝점이, 나머지는 시작점이 기준 종가"""
    kinds = {r[0] for r in db.query(Return.base_kind).distinct().all()}
    assert kinds <= VALID_BASE_KINDS, f"정의되지 않은 base_kind: {kinds - VALID_BASE_KINDS}"

    anchors = {e.id: e.anchor for e in db.query(Event).all()}
    bad = []
    for r in db.query(Return).filter(Return.base_kind == "prev_close"):
        base_date = r.date_end if r.period.startswith("D-") else r.date_base
        if base_date >= anchors[r.event_id]:
            bad.append((r.event_id, r.symbol, r.period, str(base_date)))
    assert not bad, f"기준 종가가 사건 전이 아닌 행 {len(bad)}건 (예: {bad[:3]})"


def test_prev_close_pairs_have_d0_and_d1(db):
    """직전 종가가 있는 (사건, 자산)에는 D0·D+1이 모두 있어야 함.

    예외는 둘뿐: 아직 오지 않은 시점, 그리고 목표일부터 10일간 가격이 실제로 없는 경우(거래정지).
    후자는 가격 테이블을 직접 조회해 확인한다 (예: M015 × 쌍용C&E 2020-11-12~12-03 거래 없음).
    """
    anchors = {e.id: e.anchor for e in db.query(Event).all()}
    periods = defaultdict(set)
    for event_id, symbol, period in (
        db.query(Return.event_id, Return.symbol, Return.period)
        .filter(Return.base_kind == "prev_close")
    ):
        periods[(event_id, symbol)].add(period)
    assert periods, "검증할 행이 없음"

    bad = []
    for (event_id, symbol), got in periods.items():
        for period, days in (("D0", 0), ("D+1", 1)):
            target = anchors[event_id] + timedelta(days=days)
            if period in got or target > date.today():
                continue
            traded = db.query(Price).filter(
                Price.symbol == symbol,
                Price.trade_date.between(target, target + timedelta(days=SEARCH_RANGE)),
            ).count()
            if traded:
                bad.append((event_id, symbol, period))
    assert not bad, f"가격이 있는데 D0/D+1이 빠진 쌍: {bad[:5]}"


def test_returns_valid_periods(db):
    """period 값은 정의된 9개(D0 포함) 중 하나"""
    rows = db.query(Return.period).distinct().all()
    got = {r[0] for r in rows}
    unknown = got - VALID_PERIODS
    assert not unknown, f"정의되지 않은 period: {unknown}"


def test_returns_reference_integrity(db):
    """returns의 event_id/symbol이 실제 events/assets에 존재"""
    event_ids = {e.id for e in db.query(Event.id).all()}
    symbols = {a.symbol for a in db.query(Asset.symbol).all()}

    ret_events = {r[0] for r in db.query(Return.event_id).distinct().all()}
    ret_symbols = {r[0] for r in db.query(Return.symbol).distinct().all()}

    orphan_events = ret_events - event_ids
    orphan_symbols = ret_symbols - symbols
    assert not orphan_events, f"고아 event_id: {orphan_events}"
    assert not orphan_symbols, f"고아 symbol: {orphan_symbols}"


def test_returns_formula_consistency(db):
    """저장된 값이 price_base/price_end에서 단위별로 재계산한 값과 일치 (단위마다 샘플 500행)"""
    rows = [
        r for unit in sorted(VALID_UNITS)
        for r in db.query(Return)
        .filter(Return.unit == unit, Return.price_base.isnot(None), Return.price_end.isnot(None))
        .limit(500)
    ]
    assert rows, "검증할 행이 없음"
    mismatches = []
    for r in rows:
        expected = calc_change(float(r.price_base), float(r.price_end), r.unit)
        if abs(float(r.return_pct) - expected) > 0.01:  # 반올림 여유
            mismatches.append((r.event_id, r.symbol, r.period,
                               float(r.return_pct), round(expected, 4)))
    assert not mismatches, f"공식 불일치 {len(mismatches)}건 (예: {mismatches[:3]})"


# 음수 가격이 역사적으로 실재하는 예외 (docs/data_validation_log.md 참조)
# - CL=F 2020-04-20: WTI 선물 -$37.63 (사상 첫 마이너스 유가)
# - ^IRX 2020-03-19~27: 코로나 패닉기 미국 3개월물 마이너스 금리
NEGATIVE_PRICE_EXEMPT_SYMBOLS = {"CL=F", "^IRX", "^TNX"}


def test_prices_positive(db):
    """가격은 0 이하일 수 없음 — 단, 선물·금리 지표는 역사적 음수 실재로 예외"""
    rows = (
        db.query(Price)
        .filter(Price.adj_close <= 0)
        .filter(Price.symbol.notin_(NEGATIVE_PRICE_EXEMPT_SYMBOLS))
        .all()
    )
    detail = [(p.symbol, str(p.trade_date), float(p.adj_close)) for p in rows[:10]]
    assert not rows, f"예외 목록 외 0 이하 가격 {len(rows)}건: {detail}"


def test_events_have_required_fields(db):
    """모든 사건에 이름·날짜·카테고리·slug 존재"""
    for e in db.query(Event).all():
        assert e.name_ko and e.event_date and e.category, f"{e.id} 필수 필드 누락"
        assert e.slug, f"{e.id} slug 없음"


def test_micro_attribution_sums_to_100(db):
    """마이크로 사건의 3축 가중치 합 = 100"""
    bad = []
    for e in db.query(Event).filter(Event.scale == "micro").all():
        if e.attr_political is None:
            continue
        total = (e.attr_political or 0) + (e.attr_corporate or 0) + (e.attr_macro or 0)
        if total != 100:
            bad.append((e.id, total))
    assert not bad, f"가중치 합 ≠ 100: {bad}"


def test_report_outliers(db):
    """이상치(|수익률| > 50%) 리포트 — 실패시키지 않고 출력만. 금리(bp)·VIX(pt)는 제외.

    ±50% 초과 수익률은 오류가 아니라 실제 급변일 수 있으므로
    (예: 1973 오일쇼크 유가 4배), 수동 확인 대상으로 나열만 한다.
    """
    outliers = (
        db.query(Return)
        .filter(Return.unit == "pct")
        .filter((Return.return_pct > OUTLIER_THRESHOLD)
                | (Return.return_pct < -OUTLIER_THRESHOLD))
        .order_by(Return.return_pct.desc())
        .all()
    )
    print(f"\n[이상치 리포트] |수익률| > {OUTLIER_THRESHOLD}%: {len(outliers)}건")
    for r in outliers[:20]:
        print(f"  {r.event_id} × {r.symbol} {r.period}: {float(r.return_pct):+.1f}%"
              f"  ({r.date_base} → {r.date_end})")
    if len(outliers) > 20:
        print(f"  ... 외 {len(outliers) - 20}건")
    # 이상치 비율이 전체 5%를 넘으면 데이터 오염 의심 → 실패
    total = db.query(Return).filter(Return.unit == "pct").count()
    ratio = len(outliers) / total if total else 0
    assert ratio < 0.05, f"이상치 비율 {ratio:.1%} — 데이터 오염 의심"


def test_usdkrw_dates_match_known_day():
    """원/달러 날짜가 밀리지 않았는지: 브렉시트 개표일(2016-06-24)의 급등이 그날 값에 있어야 한다"""
    import sqlite3
    db = sqlite3.connect(Path(__file__).resolve().parent.parent / "backend/db/eventandmoney.db")
    rate = dict(db.execute("SELECT trade_date, adj_close FROM prices WHERE symbol='USDKRW=X' "
                           "AND trade_date BETWEEN '2016-06-23' AND '2016-06-24'"))
    db.close()
    assert float(rate["2016-06-24"]) / float(rate["2016-06-23"]) - 1 > 0.02


def test_naver_fx_skips_unfinished_day():
    """새벽 3시(한국 시각) 전에는 전날 고시환율을 아직 확정값으로 보지 않는다"""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from datetime import date, datetime
    from fetch_all_prices import parse_naver_fx
    items = [{"localTradedAt": "2026-12-24", "closePrice": "1,334.30"},
             {"localTradedAt": "2026-12-23", "closePrice": "1,338.50"}]
    assert [r[0] for r in parse_naver_fx(items, datetime(2026, 12, 25, 1, 0))] == [date(2026, 12, 23)]
    assert parse_naver_fx(items, datetime(2026, 12, 25, 4, 0))[0] == (date(2026, 12, 24), 1334.30, None)


def test_eurusd_moves_with_dollar_index_on_same_day():
    """유로/달러 날짜가 밀리지 않았는지: 2011년 이후 달러지수와 같은 날 반대로 움직여야 한다"""
    import sqlite3
    from backend.services.stats import pearson
    db = sqlite3.connect(Path(__file__).resolve().parent.parent / "backend/db/eventandmoney.db")
    eur, dxy = ({d: float(v) for d, v in db.execute(
        "SELECT trade_date, adj_close FROM prices WHERE symbol=? AND trade_date>='2011-01-01'", (s,))}
        for s in ("EURUSD=X", "DX-Y.NYB"))
    db.close()
    days = sorted(set(eur) & set(dxy))
    pairs = [(eur[b] / eur[a] - 1, dxy[b] / dxy[a] - 1) for a, b in zip(days, days[1:])]
    assert pearson(*zip(*pairs)) < -0.8


def test_undo_late_dates():
    """경계의 중복 값은 하나로 합치고, 월요일은 금요일로 당긴다"""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from fetch_all_prices import undo_late_dates
    rows = [(date(2010, 8, 3), 1.0, None), (date(2010, 8, 4), 1.0, None), (date(2010, 8, 9), 2.0, None)]
    assert [r[0] for r in undo_late_dates(rows, date(2010, 8, 4))] == [date(2010, 8, 3), date(2010, 8, 6)]

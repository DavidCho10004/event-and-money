"""
수익률 계산 로직 단위 테스트 (CLAUDE.md 역할 5)

대상: scripts/calc_all_returns.py
- 기준가/종료가 탐색 (주말·공휴일·장기 폐장 대응)
- 기준가 = 사건일 직전 거래일 종가, D0 / D+N / D-N 수익률 공식
- 충격 개시일(shock_date), 상장 종목(listing_close·ipo_price), 단위(bp·pt)
- 저장: --force 교체의 원자성, 증분 추가
- 경계 조건 (데이터 없음, 0원 가격, 미래 시점)

실행: pytest tests/ -v
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from calc_all_returns import calc_returns_for_pair, save_returns

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.database import Base
from backend.models import Event, Price, Return
from backend.services.return_def import (
    PERIOD_ORDER,
    SEARCH_RANGE,
    find_price_on_or_after,
    find_price_on_or_before,
    format_value,
)


# ── 테스트 픽스처 ──────────────────────────────

def make_price(symbol, trade_date, adj_close):
    """DB에 저장하지 않는 Price 객체"""
    return Price(symbol=symbol, trade_date=trade_date, adj_close=adj_close)


def make_event(event_id, event_date, **fields):
    """DB에 저장하지 않는 Event 객체 (합성 데이터)"""
    return Event(id=event_id, event_date=event_date, **fields)


def calc_by_period(event, price_dict, asset_class=None):
    """{시점: Return} 로 정리한 계산 결과"""
    return {r.period: r for r in calc_returns_for_pair(event, price_dict, asset_class)}


def make_price_dict(start, days, base=100.0, daily_step=1.0, skip_weekends=True,
                    closed_dates=()):
    """
    영업일 가격 딕셔너리 생성.
    base에서 시작해 거래일마다 daily_step씩 증가.
    closed_dates는 임시 폐장일 (9/11 시나리오용).
    """
    prices = {}
    price = base
    d = start
    for _ in range(days):
        is_weekend = skip_weekends and d.weekday() >= 5
        if not is_weekend and d not in closed_dates:
            prices[d] = make_price("TEST", d, price)
            price += daily_step
        d += timedelta(days=1)
    return prices


# ── find_price_on_or_before / after ──────────────────────────────

def test_find_on_or_before_exact_day():
    """거래일 당일이면 그대로 반환"""
    monday = date(2024, 1, 8)
    pd_ = make_price_dict(monday, 10)
    got = find_price_on_or_before(pd_, monday)
    assert got.trade_date == monday


def test_find_on_or_before_weekend_falls_back():
    """토요일 기준 → 직전 금요일 가격"""
    monday = date(2024, 1, 8)
    pd_ = make_price_dict(monday, 10)
    saturday = date(2024, 1, 13)
    got = find_price_on_or_before(pd_, saturday)
    assert got.trade_date == date(2024, 1, 12)  # 금요일


def test_find_on_or_after_weekend_rolls_forward():
    """일요일 기준 → 다음 월요일 가격"""
    monday = date(2024, 1, 8)
    pd_ = make_price_dict(monday, 10)
    sunday = date(2024, 1, 14)
    got = find_price_on_or_after(pd_, sunday)
    assert got.trade_date == date(2024, 1, 15)


def test_find_on_or_after_long_closure_911_style():
    """9/11형 시나리오: 6일 폐장 후 재개 첫 거래일을 찾는다"""
    start = date(2001, 9, 3)
    closed = tuple(date(2001, 9, 11) + timedelta(days=i) for i in range(6))
    pd_ = make_price_dict(start, 30, skip_weekends=True, closed_dates=closed)
    got = find_price_on_or_after(pd_, date(2001, 9, 11))
    assert got is not None
    assert got.trade_date == date(2001, 9, 17)  # 재개일 (월요일)


def test_find_returns_none_beyond_search_range():
    """SEARCH_RANGE(10일)를 넘는 공백이면 None"""
    monday = date(2024, 1, 8)
    pd_ = make_price_dict(monday, 5)  # 1/8~1/12만 존재
    too_far = date(2024, 2, 20)
    assert find_price_on_or_before(pd_, monday - timedelta(days=SEARCH_RANGE + 5)) is None
    assert find_price_on_or_after(pd_, too_far) is None


# ── 기준가 = 사건일 직전 거래일 종가 ──────────────────────────────

def test_base_is_previous_close_not_event_day():
    """평일 사건: 모든 D0·D+N의 기준가는 사건 전 거래일 종가"""
    event_date = date(2020, 1, 8)  # 수요일
    pd_ = make_price_dict(event_date - timedelta(days=60), 600)
    r = calc_by_period(make_event("T01", event_date), pd_)
    assert list(r) == PERIOD_ORDER  # 9개 시점 전부
    for period in ("D0", "D+1", "D+7", "D+30", "D+180", "D+365"):
        assert r[period].date_base == date(2020, 1, 7)
        assert r[period].base_kind == "prev_close"
        assert r[period].base_lag == 0
    assert r["D0"].date_end == event_date
    assert r["D+1"].date_end == date(2020, 1, 9)


def test_shock_day_move_is_included_in_all_later_periods():
    """사건 당일 −20% 폭락 후 횡보 → D0도 D+N도 −20% (옛 정의에서는 D+N이 0%였다)"""
    event_date = date(2020, 1, 8)
    pd_ = make_price_dict(event_date - timedelta(days=60), 600, daily_step=0.0)
    for d, p in pd_.items():
        if d >= event_date:
            p.adj_close = 80.0
    r = calc_by_period(make_event("T02", event_date), pd_)
    for period in ("D0", "D+1", "D+7", "D+30", "D+180", "D+365"):
        assert r[period].return_pct == pytest.approx(-20.0)
    for period in ("D-30", "D-7", "D-1"):
        assert r[period].return_pct == pytest.approx(0.0)  # 당일 충격이 사전반응에 섞이지 않는다


@pytest.mark.parametrize("event_date", [date(2020, 1, 11), date(2020, 1, 12), date(2020, 1, 13)])
def test_weekend_and_monday_events_use_friday_close(event_date):
    """토·일·월 사건 모두 기준가 = 금요일 종가, D0 = 월요일 종가"""
    pd_ = make_price_dict(date(2019, 11, 1), 600)
    r = calc_by_period(make_event("T03", event_date), pd_)
    assert r["D0"].date_base == date(2020, 1, 10)
    assert r["D0"].date_end == date(2020, 1, 13)
    assert r["D0"].base_lag == (event_date - timedelta(days=1) - date(2020, 1, 10)).days
    assert r["D0"].end_lag == (date(2020, 1, 13) - event_date).days


def test_long_closure_d0_is_reopening_day():
    """9/11형: 기준가 = 폐장 전 마지막 종가, D0 = 재개일 종가, end_lag에 폐장 일수"""
    closed = tuple(date(2001, 9, 11) + timedelta(days=i) for i in range(6))
    pd_ = make_price_dict(date(2001, 7, 2), 500, closed_dates=closed)
    r = calc_by_period(make_event("T04", date(2001, 9, 11)), pd_)
    assert r["D0"].date_base == date(2001, 9, 10)
    assert r["D0"].date_end == date(2001, 9, 17)
    assert r["D0"].end_lag == 6


def test_shock_date_overrides_event_date():
    """shock_date가 있으면 그 날이 기준 — event_date는 계산에 쓰이지 않는다"""
    pd_ = make_price_dict(date(2019, 12, 2), 600)
    shocked = calc_by_period(
        make_event("T05", date(2020, 3, 11), shock_date=date(2020, 2, 20)), pd_)
    direct = calc_by_period(make_event("T06", date(2020, 2, 20)), pd_)
    assert shocked["D0"].date_base == date(2020, 2, 19)
    assert shocked["D0"].date_end == date(2020, 2, 20)
    assert {p: r.return_pct for p, r in shocked.items()} == {p: r.return_pct for p, r in direct.items()}


def test_d_plus_returns_monotonic_in_uptrend():
    """지속 상승 시나리오면 D+30 > D+7 > D+1 > D0 > 0"""
    event_date = date(2020, 1, 6)
    pd_ = make_price_dict(event_date - timedelta(days=40), 600)
    r = {p: x.return_pct for p, x in calc_by_period(make_event("T07", event_date), pd_).items()}
    assert r["D+30"] > r["D+7"] > r["D+1"] > r["D0"] > 0


# ── D-N (사전반응) ──────────────────────────────

@pytest.mark.parametrize("offset", range(7))
def test_d_minus_exists_and_ends_at_base_for_every_weekday(offset):
    """월~일 어느 요일의 사건이든 D-1·D-7·D-30이 모두 생기고, 끝점은 기준 종가일"""
    event_date = date(2020, 3, 2) + timedelta(days=offset)
    pd_ = make_price_dict(date(2019, 12, 2), 600)
    r = calc_by_period(make_event("T08", event_date), pd_)
    base_date = r["D0"].date_base
    assert base_date < event_date
    for period, days in (("D-1", 1), ("D-7", 7), ("D-30", 30)):
        assert r[period].date_end == base_date
        target = base_date - timedelta(days=days)
        assert r[period].date_base <= target
        assert r[period].end_lag == (target - r[period].date_base).days


def test_d_minus_smaller_window_smaller_return():
    """상승 추세에서 0 < D-1 < D-7 < D-30"""
    event_date = date(2020, 3, 2)
    pd_ = make_price_dict(event_date - timedelta(days=60), 600)
    r = {p: x.return_pct for p, x in calc_by_period(make_event("T09", event_date), pd_).items()}
    assert 0 < r["D-1"] < r["D-7"] < r["D-30"]


# ── 상장 종목 (직전 종가 없음) ──────────────────────────────

LISTING = date(2022, 1, 27)  # 목요일


def _ipo_event(**fields):
    return make_event("I01", LISTING, affected_entities=json.dumps(["TEST", "PARENT"]), **fields)


def test_listing_uses_first_close_and_has_no_pre_event_periods():
    """상장일부터 가격이 있으면 기준가 = 상장 첫날 종가, D-N·D0 없음"""
    pd_ = make_price_dict(LISTING, 500)
    r = calc_by_period(_ipo_event(), pd_, "stock_kr")
    assert set(r) == {"D+1", "D+7", "D+30", "D+180", "D+365"}
    assert all(x.base_kind == "listing_close" and x.date_base == LISTING for x in r.values())
    assert r["D+1"].return_pct == pytest.approx(1.0)  # 100 → 101


def test_listing_d0_is_against_ipo_price():
    """공모가·상장일 종가가 모두 있으면 D0 = 종가/공모가 − 1 (수정종가와 무관한 미조정 가격)"""
    pd_ = make_price_dict(LISTING, 500)
    r = calc_by_period(_ipo_event(ipo_price=300000, close_d0=505000), pd_, "stock_kr")
    d0 = r["D0"]
    assert d0.base_kind == "ipo_price" and d0.unit == "pct"
    assert (d0.price_base, d0.price_end) == (300000, 505000)
    assert d0.date_base == d0.date_end == LISTING
    assert d0.return_pct == pytest.approx(68.3333)
    assert r["D+1"].base_kind == "listing_close"  # D+N은 그대로 상장 첫날 종가 기준


@pytest.mark.parametrize("fields", [{"ipo_price": 300000}, {"close_d0": 505000}])
def test_listing_d0_missing_when_either_price_unknown(fields):
    """둘 중 하나라도 미확보면 D0를 만들지 않는다"""
    assert "D0" not in calc_by_period(_ipo_event(**fields), make_price_dict(LISTING, 500), "stock_kr")


def test_listing_d0_only_for_lead_symbol():
    """대표 종목(affected_entities[0])이 아니면 공모가를 적용하지 않는다"""
    pd_ = make_price_dict(LISTING, 500)
    for p in pd_.values():
        p.symbol = "PARENT"
    r = calc_by_period(_ipo_event(ipo_price=300000, close_d0=505000), pd_, "stock_kr")
    assert "D0" not in r and "D+1" in r


def test_unrelated_new_listing_gets_no_rows():
    """직접영향 종목이 아닌데 비슷한 시기에 상장한 종목은 행을 만들지 않는다"""
    pd_ = make_price_dict(LISTING, 500)
    for p in pd_.values():
        p.symbol = "OTHER"
    assert calc_by_period(_ipo_event(), pd_, "stock_kr") == {}


def test_ipo_fields_ignored_when_previous_close_exists():
    """직전 종가가 있는 종목은 공모가 필드가 있어도 일반 정의를 쓴다"""
    pd_ = make_price_dict(LISTING - timedelta(days=60), 600)
    r = calc_by_period(_ipo_event(ipo_price=300000, close_d0=505000), pd_, "stock_kr")
    assert r["D0"].base_kind == "prev_close"


def test_history_starting_long_after_event_gives_nothing():
    """가격 이력이 사건 10일 뒤보다 늦게 시작하면 '미확보' — 아무 행도 만들지 않는다"""
    pd_ = make_price_dict(LISTING + timedelta(days=SEARCH_RANGE + 1), 500)
    assert calc_returns_for_pair(_ipo_event(), pd_) == []


def test_trading_halt_is_not_listing():
    """상장된 지 오래됐지만 사건 전후 거래가 끊긴 종목에는 상장 기준가를 쓰지 않는다"""
    pd_ = make_price_dict(LISTING - timedelta(days=100), 60)          # 사건 40일 전에 끊김
    pd_.update(make_price_dict(LISTING + timedelta(days=5), 100))     # 사건 5일 뒤 재개
    assert calc_returns_for_pair(_ipo_event(), pd_) == []


# ── 단위 (bp / pt / pct) ──────────────────────────────

def _two_day_prices(before, after):
    """기준일 전날·당일 두 가격만 있는 시리즈"""
    d = date(2021, 9, 20)
    return make_event("U01", d), {
        d - timedelta(days=3): make_price("X", d - timedelta(days=3), before),
        d: make_price("X", d, after),
    }


def test_bond_change_in_bp():
    """금리 1.50% → 1.62% = +12bp"""
    event, pd_ = _two_day_prices(1.50, 1.62)
    d0 = calc_by_period(event, pd_, "bond")["D0"]
    assert d0.unit == "bp" and d0.return_pct == pytest.approx(12.0)


def test_bond_zero_or_negative_base_is_still_defined():
    """0%·마이너스 금리에서 출발해도 bp 차이는 계산된다"""
    for before in (0.0, -0.05):
        event, pd_ = _two_day_prices(before, 0.10)
        assert calc_by_period(event, pd_, "bond")["D0"].return_pct == pytest.approx((0.10 - before) * 100)


def test_volatility_change_in_points():
    """VIX 20.0 → 25.2 = +5.2pt"""
    event, pd_ = _two_day_prices(20.0, 25.2)
    d0 = calc_by_period(event, pd_, "volatility")["D0"]
    assert d0.unit == "pt" and d0.return_pct == pytest.approx(5.2)


def test_other_classes_in_pct():
    """그 외 자산군은 %"""
    event, pd_ = _two_day_prices(200.0, 190.0)
    d0 = calc_by_period(event, pd_, "equity_index")["D0"]
    assert d0.unit == "pct" and d0.return_pct == pytest.approx(-5.0)


@pytest.mark.parametrize("value, unit, expected", [
    (1.234, "pct", "+1.23%"), (112.4, "bp", "+112bp"), (-5.24, "pt", "-5.2pt"),
    (0, "pct", "0.00%"), (-0.001, "pct", "0.00%"), (None, "pct", "—"),
])
def test_format_value(value, unit, expected):
    """화면·노트 공용 표기"""
    assert format_value(value, unit) == expected


# ── 저장 (--force 원자성 / 증분) ──────────────────────────────

@pytest.fixture
def mem_db():
    """메모리 SQLite — 실제 DB를 건드리지 않는다"""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _row(period, value, event_id="S01"):
    return Return(event_id=event_id, symbol="X", period=period, return_pct=value)


def test_force_replaces_only_given_events(mem_db):
    """--force는 대상 사건만 교체하고 다른 사건 행은 남긴다"""
    save_returns(mem_db, [_row("D+1", 1), _row("D+7", 7), _row("D+1", 9, "S02")], ["S01", "S02"], True)
    assert save_returns(mem_db, [_row("D+1", 2)], ["S01"], True) == (2, 1)
    got = {(r.event_id, r.period): float(r.return_pct) for r in mem_db.query(Return)}
    assert got == {("S01", "D+1"): 2.0, ("S02", "D+1"): 9.0}


def test_force_failure_keeps_existing_rows(mem_db):
    """입력 도중 실패하면(중복 키) 삭제까지 되돌려 기존 행이 유지된다"""
    save_returns(mem_db, [_row("D+1", 1)], ["S01"], True)
    with pytest.raises(Exception):
        save_returns(mem_db, [_row("D+7", 1), _row("D+7", 2)], ["S01"], True)
    assert [(r.period, float(r.return_pct)) for r in mem_db.query(Return)] == [("D+1", 1.0)]


def test_incremental_adds_only_missing_periods(mem_db):
    """같은 (사건, 자산)에 일부 시점만 있어도 빠진 시점은 추가된다 (쌍 단위 스킵 아님)"""
    save_returns(mem_db, [_row("D+1", 1)], ["S01"], True)
    assert save_returns(mem_db, [_row("D+1", 99), _row("D0", 5)], ["S01"], False) == (0, 1)
    got = {r.period: float(r.return_pct) for r in mem_db.query(Return)}
    assert got == {"D+1": 1.0, "D0": 5.0}


# ── 경계 조건 ──────────────────────────────

def test_no_prices_returns_empty():
    """가격 데이터가 아예 없으면 빈 리스트"""
    assert calc_returns_for_pair(make_event("T10", date(2020, 1, 6)), {}) == []


def test_zero_base_price_skipped():
    """기준가 0이면 % 계산 없이 빈 리스트 (0으로 나누기 방지)"""
    event, pd_ = _two_day_prices(0.0, 10.0)
    assert calc_returns_for_pair(event, pd_, "equity_index") == []


def test_future_periods_skipped():
    """오늘 이후 시점(D+365가 미래)은 결과에서 제외"""
    event_date = date.today() - timedelta(days=10)
    pd_ = make_price_dict(event_date - timedelta(days=60), 70)
    periods = set(calc_by_period(make_event("T11", event_date), pd_))
    assert {"D0", "D+1"} <= periods
    assert "D+365" not in periods
    assert "D+180" not in periods


def test_price_history_too_short_for_d_minus30():
    """사건 전 데이터가 부족하면 D-30만 빠지고 나머지는 정상"""
    event_date = date(2020, 3, 2)
    # 사건 15일 전부터만 데이터 존재
    pd_ = make_price_dict(event_date - timedelta(days=15), 500)
    periods = set(calc_by_period(make_event("T12", event_date), pd_))
    assert "D-30" not in periods
    assert {"D-7", "D0", "D+30"} <= periods


def test_known_numbers_hand_computed():
    """손으로 계산한 값과 일치 (golden test)"""
    d0 = date(2024, 7, 2)  # 화요일
    pd_ = {day: make_price("T", day, price) for day, price in (
        (date(2024, 6, 28), 125.0),   # 금 — D-1 시작 (기준 종가일 7/1의 하루 전 = 일요일 → 금요일)
        (date(2024, 7, 1), 100.0),    # 월 — 기준가
        (date(2024, 7, 2), 90.0),     # 화 — 사건일
        (date(2024, 7, 3), 95.0),     # 수 — D+1
        (date(2024, 7, 9), 110.0),    # 다음 화 — D+7
    )}
    r = {p: x.return_pct for p, x in calc_by_period(make_event("T13", d0), pd_).items()}
    assert r["D-1"] == pytest.approx(-20.0)   # 100/125 − 1
    assert r["D0"] == pytest.approx(-10.0)    # 90/100 − 1
    assert r["D+1"] == pytest.approx(-5.0)    # 95/100 − 1
    assert r["D+7"] == pytest.approx(10.0)    # 110/100 − 1


# ── 상장 기준가 적용 범위와 지연 표시 (2026-12-24) ──────────────────────

def test_listing_base_only_for_individual_stocks():
    """이력이 사건 직후 시작해도 지수는 상장이 아니라 데이터 시작일 → 기준가 없음"""
    from backend.services.return_def import resolve_base
    anchor = date(1997, 7, 2)
    prices = make_price_dict(anchor, 5)
    assert resolve_base(prices, anchor, "equity_index") == (None, None)
    base, kind = resolve_base(prices, anchor, "stock_kr")
    assert kind == "listing_close" and base.trade_date == anchor


def test_late_listing_price_is_flagged():
    """상장 당일 가격이면 표시 없음, 상장일보다 늦은 가격으로 시작하면 † 표시"""
    from types import SimpleNamespace
    from backend.services.return_def import is_lagged, lag_days
    on_time = SimpleNamespace(base_kind="listing_close", base_lag=-1, end_lag=0)
    late = SimpleNamespace(base_kind="listing_close", base_lag=-5, end_lag=0)
    assert lag_days(on_time) == 0 and not is_lagged(on_time)
    assert lag_days(late) == 4 and is_lagged(late)

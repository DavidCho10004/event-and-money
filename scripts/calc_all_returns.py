"""
수익률 계산 → returns 테이블 적재

정의 (코드는 backend/services/return_def.py — 웹·노트와 공유):
  anchor = event.shock_date(있으면) 또는 event.event_date
  기준가(base) = anchor 직전 거래일 종가 (anchor−1일 이하의 가장 가까운 거래일, Adj Close)

    D0   : 기준가 → anchor 당일(휴장이면 직후 거래일) 종가
    D+N  : 기준가 → anchor+N일(휴장이면 직후 거래일) 종가
    D−N  : (기준 종가일 − N일) 이하 거래일 종가 → 기준가
           저장: date_base = 시작 거래일, date_end = 기준 종가일

  단위 (unit 컬럼, 값은 모두 return_pct 컬럼에 저장):
    pct = (end/base − 1) × 100      … 주식·지수·ETF·원자재·환율
    bp  = (end − base) × 100        … 채권금리 ^TNX·^IRX (% 단위 레벨)
    pt  = end − base                … 변동성 ^VIX

  기준가 종류 (base_kind 컬럼):
    prev_close    : 직전 거래일 종가 (기본)
    listing_close : 상장 전이라 직전 종가가 없는 종목 → 상장 첫 거래일 종가. D+N만 만들고 D−N은 없음
                    (가격 이력이 anchor~anchor+10일 사이에 시작하는 심볼에만 적용)
    ipo_price     : 상장 종목의 D0 = 상장일 종가 / 공모가 − 1 (둘 다 미조정 가격).
                    사건의 대표 종목(affected_entities[0])이고 ipo_price·close_d0가 모두 있을 때만.
                    없으면 D0를 만들지 않는다(미확보).

  휴장 영향 (일수):
    base_lag = (anchor−1일) − 기준 종가일          (상장 종목은 기준가가 상장일이라 음수)
    end_lag  = 종료 거래일 − 목표일 (D−N은 목표 시작일 − 실제 시작일)

시차 한계:
  D0는 각 시장의 현지 날짜 기준이다. 한국 장 마감 뒤 터진 미국·유럽발 사건은
  ^KS11의 D0가 사건 전 움직임이고, 첫 반응은 D+1이다.

2026-12-24 변경 이유:
  이전에는 기준가가 '사건일 당일(또는 직전 거래일) 종가'여서, 장중 발생 사건의 충격 당일 움직임이
  모든 D+N에서 빠졌다 (블랙먼데이 S&P 500 D+30 = +9.21%로 표시, 직전 거래일 기준이면 −13.14%).
  휴장 여부에 따라 KOSPI는 사건 전, S&P는 사건 후가 기준이 되어 시장 간 비교도 어긋났다.
  금리·VIX는 레벨인데 %로 계산해 '+12,872%' 같은 값이 나왔다.

실행 방법 (프로젝트 루트에서, 새 컬럼이 없는 DB라면 python -m backend.db.seed_data 먼저):
    python scripts/calc_all_returns.py            # 없는 (사건, 자산, 시점)만 추가
    python scripts/calc_all_returns.py --force    # 전부 다시 계산해 한 번에 교체 (정의가 바뀌었을 때)
    python scripts/calc_all_returns.py --pilot    # 5개 사건만
"""
import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db.database import SessionLocal
from backend.models import Event, Asset, Price, Return
from backend.services.return_def import (
    PERIODS,
    calc_change,
    find_price_on_or_after,
    find_price_on_or_before,
    resolve_base,
    unit_for,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

PILOT_EVENTS = ["A04", "A08", "B05", "C02", "D06"]


def load_prices_for_symbol(db, symbol):
    """해당 심볼의 모든 가격을 메모리에 로드 → {date: Price} 딕셔너리"""
    prices = db.query(Price).filter(Price.symbol == symbol).all()
    return {p.trade_date: p for p in prices}


def _make_return(event, symbol, period, start, end, unit, **meta):
    """(시작 가격, 날짜) → (종료 가격, 날짜) 한 행 생성. 계산할 수 없으면 None"""
    (start_price, start_date), (end_price, end_date) = start, end
    value = calc_change(start_price, end_price, unit)
    if value is None:
        return None
    return Return(
        event_id=event.id,
        symbol=symbol,
        period=period,
        return_pct=round(value, 4),
        unit=unit,
        price_base=start_price,
        price_end=end_price,
        date_base=start_date,
        date_end=end_date,
        **meta,
    )


def _ipo_d0(event, base):
    """상장 종목의 D0 = 상장일 종가 / 공모가 − 1 (둘 다 미조정). 대표 종목이 아니거나 미확보면 None"""
    affected = json.loads(event.affected_entities) if event.affected_entities else []
    if not affected or affected[0] != base.symbol:
        return None
    if event.ipo_price is None or event.close_d0 is None:
        return None
    # 상장일은 사건일. 가격 이력의 첫날(base)은 소스에 따라 며칠 늦을 수 있다 (예: 두산밥캣)
    listing_day = event.event_date
    return _make_return(
        event, base.symbol, "D0",
        (float(event.ipo_price), listing_day), (float(event.close_d0), listing_day), "pct",
        base_kind="ipo_price",
        base_lag=(event.anchor - timedelta(days=1) - listing_day).days,
        end_lag=(listing_day - event.anchor).days,
    )


def calc_returns_for_pair(event, price_dict, asset_class=None):
    """단일 사건 × 단일 자산의 시점별 변화량 계산 (정의는 모듈 docstring 참조)"""
    anchor = event.anchor
    unit = unit_for(asset_class)
    base, base_kind = resolve_base(price_dict, anchor, asset_class)
    if base is None:
        return []
    # 상장 기준가는 그 사건의 직접영향 종목에만 쓴다. 우연히 비슷한 시기에 상장한 무관한 종목
    # (예: 카카오뱅크 사건 4일 뒤 상장한 크래프톤)은 사건 전 가격이 없으므로 '없음'으로 둔다.
    if base_kind == "listing_close" and base.symbol not in json.loads(event.affected_entities or "[]"):
        return []

    base_point = (float(base.adj_close), base.trade_date)
    base_lag = (anchor - timedelta(days=1) - base.trade_date).days

    results = []
    for period, days in PERIODS:
        if days < 0:
            if base_kind != "prev_close":
                continue  # 상장 전 가격은 없다
            # 기준 종가일에서 N일 거슬러 간다 (anchor−N으로 잡으면 D−1의 시작이 기준가와 같아진다)
            target = base.trade_date + timedelta(days=days)
            other = find_price_on_or_before(price_dict, target)
            if other is None:
                continue
            start, end = (float(other.adj_close), other.trade_date), base_point
            end_lag = (target - other.trade_date).days
        elif days == 0 and base_kind == "listing_close":
            results.append(_ipo_d0(event, base))
            continue
        else:
            target = anchor + timedelta(days=days)
            if target > date.today():
                continue
            other = find_price_on_or_after(price_dict, target)
            if other is None or other.trade_date <= base.trade_date:
                continue
            start, end = base_point, (float(other.adj_close), other.trade_date)
            end_lag = (other.trade_date - target).days

        results.append(_make_return(
            event, base.symbol, period, start, end, unit,
            base_kind=base_kind, base_lag=base_lag, end_lag=end_lag,
        ))

    return [r for r in results if r is not None]


def build_returns(db, events, assets):
    """사건 × 자산 전체의 Return 객체 목록을 메모리에서 생성 (DB에는 쓰지 않음)"""
    rows = []
    for asset in assets:
        price_dict = load_prices_for_symbol(db, asset.symbol)
        if not price_dict:
            logger.warning("  %s: 가격 데이터 없음", asset.symbol)
            continue
        count = len(rows)
        for event in events:
            rows.extend(calc_returns_for_pair(event, price_dict, asset.asset_class))
        logger.info("  %s: %d건 계산", asset.symbol, len(rows) - count)
    return rows


def save_returns(db, rows, event_ids, force):
    """rows → returns 테이블. (삭제, 입력) 건수 반환.

    force: 해당 사건의 기존 행 삭제와 새 행 입력을 한 트랜잭션으로 처리 — 실패하면 기존 데이터 유지.
    비-force: 이미 있는 (사건, 자산, 시점)은 건너뛰고 없는 것만 추가.
    """
    deleted = 0
    try:
        if force:
            deleted = (
                db.query(Return)
                .filter(Return.event_id.in_(event_ids))
                .delete(synchronize_session=False)
            )
        else:
            existing = {tuple(k) for k in db.query(Return.event_id, Return.symbol, Return.period)}
            rows = [r for r in rows if (r.event_id, r.symbol, r.period) not in existing]
        db.add_all(rows)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return deleted, len(rows)


def main():
    parser = argparse.ArgumentParser(description="수익률 계산")
    parser.add_argument("--pilot", action="store_true", help="5개 파일럿 사건만")
    parser.add_argument("--force", action="store_true", help="전부 다시 계산해 기존 데이터를 교체")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        query = db.query(Event)
        if args.pilot:
            query = query.filter(Event.id.in_(PILOT_EVENTS))
        events = query.all()
        assets = db.query(Asset).all()

        # base_lag가 빈 행 = 2026-12-24 이전 정의로 계산된 행. 그 위에 추가하면 두 정의가 섞인다
        if not args.force and db.query(Return).filter(Return.base_lag.is_(None)).first():
            logger.error("이전 정의로 계산된 행이 남아 있습니다. --force 로 전체를 다시 계산하세요.")
            sys.exit(1)

        logger.info("계산: %d개 사건 x %d개 자산 x %d개 시점", len(events), len(assets), len(PERIODS))
        logger.info("=" * 60)
        rows = build_returns(db, events, assets)
        deleted, inserted = save_returns(db, rows, [e.id for e in events], args.force)
    finally:
        db.close()

    logger.info("=" * 60)
    logger.info("완료: %d건 삭제 / %d건 입력 / %d건 기존 유지",
                deleted, inserted, len(rows) - inserted)


if __name__ == "__main__":
    main()

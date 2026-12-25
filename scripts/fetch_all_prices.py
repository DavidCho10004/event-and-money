"""
가격 데이터 수집 → prices 테이블 적재 (역할 1: 데이터 엔지니어)

엔진 (--engine):
  api  (기본) Yahoo Finance v8 chart JSON을 requests로 직접 호출. 외부 라이브러리 불필요.
       값은 Adjusted Close(배당·분할 소급 조정) — 프로젝트 기준.
  (예외) 원/달러(USDKRW=X)는 항상 Naver 고시환율을 쓴다 — Yahoo 날짜가 하루가량 밀려 있음.
  yf   yfinance 라이브러리 사용 (설치돼 있을 때만). 결과는 api와 동일 기준.

폴백: 6자리 한국 종목코드가 Yahoo에 없을 때(상장폐지 등)만 Naver 금융 차트 API 종가를 사용한다.
  Naver 종가는 분할은 소급 수정되지만 배당은 미반영 → 로그와 docs/data_validation_log.md에 명시.
  (데이터가 어디에도 없으면 '없음'으로 둔다. 추정·합성값은 넣지 않는다.)

실행 방법 (프로젝트 루트에서):
    python scripts/fetch_all_prices.py                      # 전체 자산, 기존 날짜는 스킵(증분)
    python scripts/fetch_all_prices.py --replace            # 자산별 전체 시계열 재수집(조정계수 일관성 확보)
    python scripts/fetch_all_prices.py --symbols 005930.KS,^KS11
    python scripts/fetch_all_prices.py --pilot              # 5개 사건 범위만 (검증용)
    python scripts/fetch_all_prices.py --engine yf          # yfinance 사용

원본은 data/raw/<심볼>.csv 로도 저장(gitignore 대상).
"""
import sys
import csv
import json
import re
import argparse
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

# 프로젝트 루트를 Python 경로에 추가
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.db.database import SessionLocal
from backend.models import Event, Asset, Price

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PILOT_EVENTS = ["A04", "A08", "B05", "C02", "D06"]
BUFFER_BEFORE = 45    # 사건일 - 45일 (D-30 수익률 + 주말/공휴일/휴장 여유)
BUFFER_AFTER = 400    # 사건일 + 400일 (D+365 + 주말/공휴일 여유)
MAX_RETRIES = 4
RETRY_DELAY = 3       # 초 (시도마다 배수 증가)
RAW_DIR = ROOT / "data" / "raw"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
YAHOO_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
NAVER_URL = "https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count={count}&requestType=0"
NAVER_FX_URL = "https://api.stock.naver.com/marketindex/exchange/{code}/prices?page={page}&pageSize=60"
# Yahoo 대신 Naver 고시환율을 쓰는 심볼. Yahoo USDKRW=X는 2011년 이후 날짜가 하루가량 밀려 있다
# (근거: docs/data_validation_log.md 2026-12-24). 실패해도 Yahoo로 대체하지 않는다 — 날짜가 다른 값이 섞이기 때문.
NAVER_FX = {"USDKRW=X": "FX_USDKRW"}
# Yahoo 날짜가 실제보다 하루 늦게 찍히는 환율과 그 시작일. 2010-08-03 값이 08-04에 한 번 더 나오면서
# 그 뒤로 전부 하루씩 밀렸다 (달러지수와의 상관으로 확인: docs/data_validation_log.md 2026-12-25).
YAHOO_LATE_FROM = {"USDJPY=X": date(2010, 8, 4), "EURUSD=X": date(2010, 8, 4)}
NAVER_FX_WORKERS = 4  # 동시에 읽는 쪽 수
NAVER_MAX_ROWS = 3000  # Naver 차트 API가 돌려주는 최대 일봉 수(실측)


def get_date_range(events):
    """사건 목록에서 필요한 전체 날짜 범위 계산"""
    starts = [e.event_date - timedelta(days=BUFFER_BEFORE) for e in events]
    ends = [e.event_date + timedelta(days=BUFFER_AFTER) for e in events]
    return min(starts), min(max(ends), date.today())


def _epoch(d):
    """date → UTC 자정 epoch 초"""
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def fetch_yahoo_api(yahoo_symbol, fetch_start, fetch_end):
    """Yahoo v8 chart API → [(date, adj_close, volume)]. 429/5xx는 재시도, 404(심볼 없음)는 빈 리스트."""
    params = {
        "period1": _epoch(fetch_start),
        "period2": _epoch(fetch_end + timedelta(days=1)),
        "interval": "1d",
        "events": "div,split",
    }
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(YAHOO_URL.format(symbol=yahoo_symbol), params=params,
                                headers={"User-Agent": UA}, timeout=40)
            if resp.status_code == 404:
                return []
            if resp.status_code in (429, 500, 502, 503):
                raise RuntimeError(f"HTTP {resp.status_code}")
            resp.raise_for_status()
            result = resp.json()["chart"]["result"]
            if not result:
                return []
            r = result[0]
            ts = r.get("timestamp") or []
            # 날짜는 거래소 현지 기준(yfinance와 동일). 환율은 런던 자정(BST 땐 23:00 UTC)에 찍히므로
            # UTC 날짜를 쓰면 여름철에 하루 밀린다 → exchangeTimezoneName 으로 변환, 없으면 gmtoffset
            meta = r.get("meta") or {}
            try:
                tz = ZoneInfo(meta.get("exchangeTimezoneName") or "UTC")
            except (KeyError, ValueError):
                tz = timezone(timedelta(seconds=int(meta.get("gmtoffset") or 0)))
            quote = r["indicators"]["quote"][0]
            adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose") or quote.get("close") or []
            vols = quote.get("volume") or [None] * len(ts)
            today_local = datetime.now(tz).date()
            by_date = {}
            for t, a, v in zip(ts, adj, vols):
                if a is None:
                    continue
                d = datetime.fromtimestamp(t, tz=tz).date()
                if d >= today_local:
                    continue  # 거래소 현지 기준 오늘 봉은 장중 값일 수 있어 저장하지 않는다
                if d in by_date:
                    logger.warning("  같은 날짜 중복 봉 %s %s → 마지막 값 사용", yahoo_symbol, d)
                by_date[d] = (d, float(a), int(v) if v is not None else None)
            return [by_date[d] for d in sorted(by_date)]
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as e:
            logger.warning("  Yahoo 시도 %d/%d 실패: %s", attempt, MAX_RETRIES, e)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
    return []


def fetch_naver(code, fetch_start, fetch_end):
    """Naver 차트 API(일봉) → [(date, close, volume)]. 한국 6자리 종목코드 전용 폴백.
    종가는 분할 소급 수정, 배당 미반영."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(NAVER_URL.format(code=code, count=NAVER_MAX_ROWS), timeout=30)
            resp.raise_for_status()
            rows = []
            for m in re.finditer(r'data="(\d{8})\|(\d+)\|(\d+)\|(\d+)\|(\d+)\|(\d+)"', resp.text):
                d = datetime.strptime(m.group(1), "%Y%m%d").date()
                close, vol = int(m.group(5)), int(m.group(6))
                # 거래 없는 날(시가·고가·저가·거래량 0)은 제외
                if close <= 0 or (m.group(2) == "0" and vol == 0):
                    continue
                if fetch_start <= d <= fetch_end:
                    rows.append((d, float(close), vol))
            return rows
        except (requests.RequestException, ValueError) as e:
            logger.warning("  Naver 시도 %d/%d 실패: %s", attempt, MAX_RETRIES, e)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
    return []


def undo_late_dates(rows, late_from):
    """late_from부터의 행을 직전 평일로 하루 당긴다. 겹치는 날(경계의 중복 값)은 당긴 쪽을 쓴다"""
    fixed = {}
    for d, value, volume in rows:
        if d >= late_from:
            d -= timedelta(days=3 if d.weekday() == 0 else 1)
        fixed[d] = (d, value, volume)
    return [fixed[d] for d in sorted(fixed)]


def parse_naver_fx(items, now_kst):
    """Naver 환율 JSON 한 쪽 → [(date, 고시환율, None)]. 아직 고시가 끝나지 않은 날은 뺀다.

    2024-07부터 서울 외환시장이 새벽 2시까지 열리므로, 새벽 3시가 지나야 전날 값이 확정된 것으로 본다.
    """
    unfinished = (now_kst - timedelta(hours=3)).date()
    rows = []
    for item in items:
        d = date.fromisoformat(item["localTradedAt"][:10])
        if d < unfinished:
            rows.append((d, float(item["closePrice"].replace(",", "")), None))
    return rows


def fetch_naver_fx(code, fetch_start, fetch_end):
    """Naver 고시환율 이력 → [(date, 환율, None)]. 한 쪽이라도 실패하면 빈 리스트(중간이 빈 시계열 방지)"""
    now_kst = datetime.now(ZoneInfo("Asia/Seoul"))

    def one_page(page):
        """한 쪽(60일) 수집. 끝을 지난 쪽은 빈 리스트, 실패는 None"""
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = requests.get(NAVER_FX_URL.format(code=code, page=page), headers={"User-Agent": UA}, timeout=30)
                resp.raise_for_status()
                return parse_naver_fx(resp.json(), now_kst)
            except (requests.RequestException, ValueError, KeyError) as e:
                logger.warning("  Naver 환율 %d쪽 시도 %d/%d 실패: %s", page, attempt, MAX_RETRIES, e)
                time.sleep(RETRY_DELAY * attempt)
        return None

    by_date, page = {}, 1
    with ThreadPoolExecutor(max_workers=NAVER_FX_WORKERS) as pool:
        while True:
            pages = list(pool.map(one_page, range(page, page + NAVER_FX_WORKERS)))
            if any(rows is None for rows in pages):
                return []
            found = [r for rows in pages for r in rows]
            by_date.update({r[0]: r for r in found if fetch_start <= r[0] <= fetch_end})
            if not found or min(r[0] for r in found) <= fetch_start:
                break
            page += NAVER_FX_WORKERS
    return [by_date[d] for d in sorted(by_date)]


def fetch_yfinance(yahoo_symbol, fetch_start, fetch_end):
    """yfinance 엔진 → [(date, adj_close, volume)]"""
    import yfinance as yf  # 선택 의존성
    import pandas as pd
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            df = yf.download(yahoo_symbol, start=str(fetch_start), end=str(fetch_end + timedelta(days=1)),
                             progress=False, auto_adjust=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.droplevel(1)
            col = "Adj Close" if "Adj Close" in df.columns else "Close"
            rows = []
            for td, row in df.iterrows():
                if pd.isna(row.get(col)):
                    continue
                v = row.get("Volume")
                rows.append((td.date(), float(row[col]), int(v) if pd.notna(v) else None))
            return rows
        except Exception as e:  # yfinance는 다양한 예외를 던짐
            logger.warning("  yfinance 시도 %d/%d 실패: %s", attempt, MAX_RETRIES, e)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
    return []


def save_raw_csv(symbol, rows, source):
    """원본 CSV 저장 (data/raw/, gitignore 대상)"""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", symbol)
    with open(RAW_DIR / f"{safe}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "adj_close", "volume", "source"])
        for d, a, v in rows:
            w.writerow([d.isoformat(), a, v if v is not None else "", source])


def save_prices_to_db(db, symbol, rows, replace=False):
    """rows → prices 테이블. replace=True면 해당 심볼 전체 삭제 후 적재, 아니면 기존 날짜 스킵."""
    if not rows:
        return 0
    existing = set()
    if replace:
        db.query(Price).filter(Price.symbol == symbol).delete()  # 아래 commit과 한 트랜잭션
    else:
        existing = {r[0] for r in db.query(Price.trade_date).filter(Price.symbol == symbol).all()}

    objs = [Price(symbol=symbol, trade_date=d, adj_close=round(a, 6), volume=v)
            for d, a, v in rows if d not in existing]
    try:
        if objs:
            db.add_all(objs)
        db.commit()
    except Exception:
        db.rollback()  # 삭제까지 되돌려 기존 데이터 보존
        raise
    return len(objs)


def fetch_asset(asset, fetch_start, fetch_end, engine):
    """자산 하나 수집. (rows, source) 반환. source ∈ {'yahoo','yfinance','naver','naver_fx',None}"""
    if asset.symbol in NAVER_FX:
        rows = fetch_naver_fx(NAVER_FX[asset.symbol], fetch_start, fetch_end)
        return rows, ("naver_fx" if rows else None)
    fetcher = fetch_yfinance if engine == "yf" else fetch_yahoo_api
    rows = fetcher(asset.yahoo_symbol or asset.symbol, fetch_start, fetch_end)
    if asset.symbol in YAHOO_LATE_FROM:
        rows = undo_late_dates(rows, YAHOO_LATE_FROM[asset.symbol])
    if rows:
        return rows, ("yfinance" if engine == "yf" else "yahoo")
    # 한국 종목코드(6자리)면 Naver 폴백
    code = (asset.symbol or "").split(".")[0]
    if re.fullmatch(r"\d{6}", code):
        rows = fetch_naver(code, fetch_start, fetch_end)
        if rows:
            return rows, "naver"
    return [], None


def main():
    parser = argparse.ArgumentParser(description="가격 데이터 수집")
    parser.add_argument("--pilot", action="store_true", help="5개 파일럿 사건 범위만")
    parser.add_argument("--engine", choices=["api", "yf"], default="api", help="수집 엔진 (기본 api)")
    parser.add_argument("--symbols", default=None, help="특정 심볼만 (콤마 구분)")
    parser.add_argument("--replace", action="store_true", help="심볼별 전체 시계열 삭제 후 재수집")
    parser.add_argument("--sleep", type=float, default=0.8, help="요청 간 대기(초) — 429 방지")
    args = parser.parse_args()

    db = SessionLocal()
    events = db.query(Event).filter(Event.id.in_(PILOT_EVENTS)).all() if args.pilot else db.query(Event).all()
    global_start, global_end = get_date_range(events)
    logger.info("사건 %d건 → 수집 범위 %s ~ %s (엔진 %s%s)", len(events), global_start, global_end,
                args.engine, ", 전체 교체" if args.replace else ", 증분")

    assets = db.query(Asset).all()
    if args.symbols:
        wanted = {s.strip() for s in args.symbols.split(",")}
        assets = [a for a in assets if a.symbol in wanted]
    logger.info("자산 %d개", len(assets))
    logger.info("=" * 60)

    total, failed, naver_used = 0, [], []
    for i, asset in enumerate(assets, 1):
        fetch_start = max(global_start, asset.data_start) if asset.data_start else global_start
        if fetch_start >= global_end:
            logger.info("[%02d/%d] %s — 범위 밖, 스킵", i, len(assets), asset.symbol)
            continue
        logger.info("[%02d/%d] %s (%s) %s~ 수집 중...", i, len(assets), asset.symbol, asset.name_ko, fetch_start)
        rows, source = fetch_asset(asset, fetch_start, global_end, args.engine)
        if not rows:
            logger.warning("  → 데이터 없음 (Yahoo·Naver 모두)")
            failed.append(asset.symbol)
            time.sleep(args.sleep)
            continue
        if source == "naver":
            naver_used.append(asset.symbol)
            logger.warning("  → Naver 폴백 사용 (분할 수정·배당 미반영 종가)")
        save_raw_csv(asset.symbol, rows, source)
        try:
            n = save_prices_to_db(db, asset.symbol, rows, replace=args.replace)
        except Exception as e:  # 한 자산의 적재 실패가 전체 수집을 멈추지 않게
            logger.error("  → DB 적재 실패, 기존 데이터 유지: %s", e)
            failed.append(asset.symbol)
            time.sleep(args.sleep)
            continue
        total += n
        logger.info("  → %d건 저장 (수신 %d행, %s~%s, %s)", n, len(rows), rows[0][0], rows[-1][0], source)
        time.sleep(args.sleep)

    db.close()
    logger.info("=" * 60)
    logger.info("수집 완료: 총 %d건 저장", total)
    if naver_used:
        logger.warning("Naver 폴백 자산 (배당 미반영 종가): %s", naver_used)
    if failed:
        logger.warning("데이터 없는 자산: %s", failed)


if __name__ == "__main__":
    main()

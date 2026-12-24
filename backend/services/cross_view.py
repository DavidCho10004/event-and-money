"""
사건을 가로질러 보는 집계 — 유형×자산 패턴, 순위, 공모주, 자산별 화면의 계산.

화면(/insights, /assets, /asset/<심볼>, /heatmap)과 노트(scripts/generate_asset_notes.py)가
같은 함수를 쓴다. 수익률은 returns 테이블, 최저가·회복일은 event_metrics, 검정은 stats를 그대로 쓴다.

집계 규칙
  대상        매크로 사건만. 한국 기업 사건은 그 기업의 일이라 유형별 통계에 섞지 않는다.
  상승 M/N건  M = 기준가보다 오른 건수, N = 값이 있는 건수.
  표본 부족   N이 MIN_N(4)건 미만.
  쏠림        N ≥ 4이고 같은 방향이 75% 이상.
  부호검정    귀무가설 '오를 확률 50%'. 변화가 정확히 0인 건은 방향이 없으므로 검정에서만 뺀다.
  평소 비율   사건과 무관하게 모든 거래일을 '사건일'로 놓고 같은 방식으로 잰 상승 비율.
  평소 기준   귀무가설 '오를 확률 = 그 자산의 평소 비율'인 이항검정. 기간이 길면 자산은 원래 오른 날이 많아
              50% 기준으로는 평소와 똑같은 결과도 유의하게 나온다(예: 금 365일 뒤). 그래서 둘을 함께 보인다.
"""
import json
import math
from bisect import bisect_left
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from sqlalchemy import func

from backend.db.database import SessionLocal
from backend.models import Asset, Event, Price, Return
from backend.services.event_metrics import SHOCK_WINDOW, event_path, load_closes, summarize
from backend.services.return_def import PERIODS, SEARCH_RANGE, format_value, unit_for
from backend.services.stats import sign_test_p

# 핵심 자산 10개와 화면용 짧은 이름
CORE_ASSETS = {
    "^GSPC": "S&P 500", "^IXIC": "나스닥", "^KS11": "KOSPI", "^N225": "닛케이",
    "CL=F": "WTI", "GC=F": "금", "DX-Y.NYB": "달러지수", "USDKRW=X": "원/달러",
    "^TNX": "미 10년물", "^VIX": "VIX",
}
TYPE_NAMES = {"war": "전쟁", "financial": "금융위기", "pandemic": "팬데믹·재난", "policy": "정책", "industry": "산업"}
VIEW_PERIODS = ("D0", "D+7", "D+30", "D+180", "D+365")
PERIOD_PHRASE = {"D0": "사건 당일", "D+7": "7일 뒤", "D+30": "30일 뒤", "D+180": "180일 뒤", "D+365": "365일 뒤"}
CLASS_NAMES = {
    "equity_index": "주가지수", "commodity": "원자재", "currency": "환율", "bond": "금리", "volatility": "변동성",
    "sector_etf": "미국 섹터 ETF", "thematic_etf": "미국 테마 ETF", "stock_kr": "한국 주식",
    "etf_kr_index": "한국 지수 ETF", "etf_kr_sector": "한국 섹터 ETF", "etf_kr_theme": "한국 테마 ETF",
    "etf_kr_bond": "한국 채권 ETF", "etf_kr_global": "한국 상장 해외 ETF", "etf_kr_inverse": "한국 레버리지·인버스 ETF",
}
MIN_N = 4          # 이보다 적으면 '표본 부족'
LEAN_SHARE = 0.75  # 같은 방향 비율이 이 이상이면 '쏠림'
ALPHA = 0.05
RANK_SIZE = 5
STOPPED_DAYS = 30  # 마지막 가격일이 데이터 기준일보다 이만큼 넘게 이르면 상장폐지 등으로 끊긴 것으로 본다

# 히트맵 색 경계 — 시점이 길수록, 단위에 따라 '큰 변동'의 크기가 다르다
HEAT_THRESHOLDS = {
    "short": {"pct": (0.5, 1, 2, 4), "bp": (2, 5, 10, 20), "pt": (1, 2, 4, 8)},          # D-7 ~ D+7
    "mid": {"pct": (2, 5, 10, 20), "bp": (10, 25, 50, 100), "pt": (2, 5, 10, 20)},       # D±30
    "long": {"pct": (5, 10, 20, 40), "bp": (25, 50, 100, 200), "pt": (2, 5, 10, 20)},    # D+180, D+365
}


# ── 공통 도구 ─────────────────────────────────────────────

def josa(word, with_final, without_final):
    """낱말 끝소리에 맞는 조사를 붙인다: ('금','은','는') → '금은', ('KOSPI','은','는') → 'KOSPI는'"""
    core = word.split("(")[0].strip() or word
    last = core[-1]
    if "가" <= last <= "힣":
        has_final = (ord(last) - ord("가")) % 28 != 0
    else:
        has_final = last.upper() in "013678LMNR"  # 영·일·삼·육·칠·팔 / 엘·엠·엔·알
    return word + (with_final if has_final else without_final)


def dated_name(event):
    """사건명(연도). 이름에 이미 연도가 있으면 되풀이하지 않는다"""
    year = str(event.event_date.year)
    return event.name_ko if year in event.name_ko else f"{event.name_ko}({year})"


def p_text(p):
    """p값 표기: 'p=0.063'. 0.0625가 0.062로 작게 보이지 않도록 일반 반올림(5는 올림)을 쓴다"""
    rounded = Decimal(repr(p)).quantize(Decimal("0.001"), ROUND_HALF_UP)
    return f"p={rounded}" if rounded else "p<0.001"


@lru_cache(maxsize=1)
def price_ranges():
    """심볼 → (첫 가격일, 마지막 가격일). 전체 가격표를 훑으므로 프로세스에 한 번만 계산한다"""
    with SessionLocal() as db:
        rows = db.query(Price.symbol, func.min(Price.trade_date), func.max(Price.trade_date)).group_by(Price.symbol)
        return {symbol: (first, last) for symbol, first, last in rows}


@lru_cache(maxsize=1)
def data_as_of():
    """데이터 기준일 = KOSPI와 S&P 500 종가가 모두 있는 마지막 날. 없으면 None"""
    with SessionLocal() as db:
        lasts = [db.query(func.max(Price.trade_date)).filter(Price.symbol == s).scalar() for s in ("^KS11", "^GSPC")]
    return None if None in lasts else min(lasts)


def heat_class(value, unit="pct", period="D+30"):
    """변화량 → 색 클래스. 상승=빨강(cell-pos-1~5), 하락=파랑(cell-neg-1~5), 0=흰색, 없음=회색"""
    if value is None:
        return "cell-na"
    if value == 0:
        return "cell-zero"
    level = 1 + sum(abs(value) > t for t in heat_thresholds(period)[unit or "pct"])
    return f"cell-{'pos' if value > 0 else 'neg'}-{level}"


def heat_thresholds(period):
    """시점에 맞는 색 경계 묶음 {'pct': …, 'bp': …, 'pt': …}"""
    days = abs(dict(PERIODS)[period])
    return HEAT_THRESHOLDS["short" if days <= 7 else "mid" if days <= 30 else "long"]


# ── 칸 하나의 통계 ─────────────────────────────────────────

def cell_stats(values, unit="pct"):
    """값 목록 → 칸 통계 dict(n, median, up, min, max, p, small, lean …). 값이 없으면 None"""
    s = summarize(values)
    if s is None:
        return None
    moved = sum(1 for v in values if v is not None and float(v) != 0)
    down = moved - s["up"]
    small = s["n"] < MIN_N
    lean = None
    if not small:
        lean = "up" if s["up"] / s["n"] >= LEAN_SHARE else "down" if down / s["n"] >= LEAN_SHARE else None
    return {**s, "unit": unit, "down": down, "moved": moved, "p": sign_test_p(s["up"], moved),
            "small": small, "lean": lean}


def _binom_pmf(n, rate):
    """오를 확률이 rate일 때 n건 중 0~n건이 오를 확률 목록"""
    return [math.comb(n, k) * rate ** k * (1 - rate) ** (n - k) for k in range(n + 1)]


def binom_test_p(up, n, rate):
    """양측 정확 이항검정 p. 귀무가설: 오를 확률 = rate. 관측만큼 또는 그보다 드문 결과의 확률 합"""
    pmf = _binom_pmf(n, rate)
    return min(1.0, sum(q for q in pmf if q <= pmf[up] * (1 + 1e-9)))


def chance_rate(n, rate=0.5, alpha=ALPHA):
    """오를 확률이 실제로 rate일 때, rate를 귀무가설로 둔 검정에서 우연히 p < alpha가 나올 확률.

    표본이 작으면 0.05보다 훨씬 작다. 예) 5건은 전부 같은 방향이어도 50% 기준 p=0.0625라 0이다.
    """
    return sum(q for k, q in enumerate(_binom_pmf(n, rate)) if binom_test_p(k, n, rate) < alpha)


def lean_rate(n, rate=0.5):
    """오를 확률이 rate일 때 n건 중 75% 이상이 같은 방향일 확률. 50%·4건이면 62.5%나 된다"""
    return sum(q for k, q in enumerate(_binom_pmf(n, rate)) if max(k, n - k) / n >= LEAN_SHARE) if n else 0.0


def significance(cells):
    """칸들의 쏠림·p<0.05 개수와 각각의 우연 기대치. 표본 부족 칸은 뺀다.

    base_로 시작하는 값은 50% 대신 각 자산의 평소 상승 비율을 기준으로 잰 것이다(attach_baseline이 붙인 값 사용).
    """
    tested = [c for c in cells if c and not c["small"]]
    based = [c for c in tested if c.get("base_rate") is not None]
    hits = [c for c in tested if c["p"] is not None and c["p"] < ALPHA]
    base_hits = [c for c in based if c["p_base"] < ALPHA]
    return {"tested": len(tested), "n_range": (min(c["n"] for c in tested), max(c["n"] for c in tested)) if tested else None,
            "hits": hits, "base_hits": base_hits, "flagged": [c for c in tested if c in hits or c in base_hits],
            "expected": sum(chance_rate(c["moved"]) for c in tested),
            "base_expected": sum(chance_rate(c["n"], c["base_rate"]) for c in based),
            "leaning": sorted((c for c in tested if c["lean"]), key=lambda c: (c["p"], -c["n"])),
            "lean_expected": sum(lean_rate(c["n"]) for c in tested),
            "lean_base_expected": sum(lean_rate(c["n"], c["base_rate"]) for c in based)}


@lru_cache(maxsize=1024)
def baseline_up_rate(symbol, period):
    """평소 상승 비율: 모든 거래일을 사건일로 놓고 returns와 같은 방식으로 잰 (비율, 날 수). 없으면 None"""
    dates, closes, _ = load_closes(symbol)
    offset = dict(PERIODS)[period]
    up = total = 0
    for i in range(1, len(dates)):
        target = dates[i] + timedelta(days=offset)
        j = i if offset == 0 else bisect_left(dates, target, i)
        if j >= len(dates):
            break
        if (dates[j] - target).days > SEARCH_RANGE:
            continue
        up += closes[j] > closes[i - 1]
        total += 1
    return (up / total, total) if total else None


# ── (a) 유형 × 자산 표와 (b) 관찰 문장 ─────────────────────

def macro_events(db):
    """매크로 사건 목록 (오래된 순)"""
    return db.query(Event).filter(Event.scale == "macro").order_by(Event.event_date).all()


def build_pattern_rows(records, assets):
    """records = [(심볼, 유형, 값)] → 자산별 행. assets = {심볼: (이름, 단위)}. DB와 무관한 순수 집계"""
    rows = []
    for symbol, (name, unit) in assets.items():
        mine = [(t, v) for s, t, v in records if s == symbol]
        cells = {}
        for t in TYPE_NAMES:
            cell = cell_stats([v for tt, v in mine if tt == t], unit)
            if cell:
                cell.update(symbol=symbol, asset=name, type=t, type_name=TYPE_NAMES[t])
            cells[t] = cell
        total = cell_stats([v for _, v in mine], unit)
        if total:
            total.update(symbol=symbol, asset=name, type=None, type_name="전체")
        rows.append({"symbol": symbol, "name": name, "unit": unit, "cells": cells, "total": total})
    return rows


def attach_baseline(row, baseline):
    """자산 행과 그 칸들에 평소 상승 비율과 평소 기준 p를 붙인다. baseline = (비율, 날 수) 또는 None"""
    row["baseline"] = baseline
    for c in (row["total"], *row["cells"].values()):
        if c:
            c["base_rate"] = baseline[0] if baseline else None
            c["p_base"] = binom_test_p(c["up"], c["n"], baseline[0]) if baseline else None
    return row


def pattern_table(db, period):
    """핵심 자산 10개 × 사건 유형 표 (행 = 자산). 평소 상승 비율을 함께 붙인다"""
    q = (db.query(Return.symbol, Event.category, Return.return_pct).join(Event, Event.id == Return.event_id)
         .filter(Event.scale == "macro", Return.period == period, Return.symbol.in_(CORE_ASSETS)))
    classes = dict(db.query(Asset.symbol, Asset.asset_class).filter(Asset.symbol.in_(CORE_ASSETS)))
    assets = {s: (name, unit_for(classes.get(s))) for s, name in CORE_ASSETS.items()}
    rows = build_pattern_rows([(s, c, float(v)) for s, c, v in q], assets)
    return [attach_baseline(row, baseline_up_rate(row["symbol"], period)) for row in rows]


def pending_events(events, period):
    """그 시점이 아직 오지 않아(마지막 가격일 뒤) 핵심 자산 표에서 빠진 사건"""
    ranges = price_ranges()
    return [e for e in events
            if any(missing_reason(e, period, *ranges.get(s, (None, None))) == "after" for s in CORE_ASSETS)]


def observe(rows, period, limit=5):
    """표에서 한쪽으로 쏠린 칸을 골라 문장으로 만들고, 우연 기대치와 견준다"""
    types = significance([c for r in rows for c in r["cells"].values()])
    lines = []
    for c in types["leaning"][:limit]:
        k, word = (c["up"], "높았다") if c["lean"] == "up" else (c["down"], "낮았다")
        lines.append({"cell": c, "text": (
            f"{c['type_name']} {c['n']}건 중 {k}건에서 {PERIOD_PHRASE[period]} 종가가 사건 전날보다 {word}"
            f" (중앙값 {format_value(c['median'], c['unit'])}, 부호검정 {p_text(c['p'])}).")})
    return {"lines": lines, "types": types, "totals": significance([r["total"] for r in rows])}


# ── (c) 순위 ──────────────────────────────────────────────

def shock_rankings(events, size=RANK_SIZE):
    """초기 충격(30일 창) 순위 3종. 가격이 없는 사건은 빠진다"""
    sp, both = [], []
    for e in events:
        s, k = event_path(e, "^GSPC", SHOCK_WINDOW), event_path(e, "^KS11", SHOCK_WINDOW)
        if s:
            sp.append({"event": e, "path": s})
        if s and k:
            both.append({"event": e, "sp": s, "kospi": k, "gap": k["low_pct"] - s["low_pct"]})

    def wait_days(row):
        """회복까지 걸린 날. 미회복이면 데이터 끝까지의 날 수"""
        p = row["path"]
        return p["days_to_recover"] if p["status"] == "recovered" else (p["data_end"] - row["event"].anchor).days

    lost = [r for r in sp if r["path"]["status"] != "no_loss"]
    deeper = sorted((r for r in both if r["gap"] < 0), key=lambda r: r["gap"])
    return {
        "deepest": sorted(lost, key=lambda r: r["path"]["low_pct"])[:size],
        "slowest": sorted(lost, key=wait_days, reverse=True)[:size],
        "kospi_deeper": deeper[:size],
        "sp_n": len(sp), "sp_lost_n": len(lost), "both_n": len(both), "kospi_deeper_n": len(deeper),
    }


def overlapping_pairs(events, days=30):
    """기준일이 days일 이내로 겹치는 사건 쌍 → [(사건1, 사건2, 일수)]. 같은 시장 구간이 두 번 세어진다"""
    pairs = []
    for i, a in enumerate(events):
        for b in events[i + 1:]:
            gap = abs((b.anchor - a.anchor).days)
            if gap <= days:
                pairs.append((a, b, gap))
    return pairs


# ── (d) 공모주 ────────────────────────────────────────────

def ipo_table(db):
    """상장 사건의 대표 종목: 공모가→첫날 종가(D0), 첫날 종가→D+30·D+365, 그리고 각 열의 통계"""
    events = db.query(Event).filter(Event.category == "listing_event").order_by(Event.event_date).all()
    symbols = {e.id: json.loads(e.affected_entities)[0] for e in events if e.affected_entities}
    names = dict(db.query(Asset.symbol, Asset.name_ko).filter(Asset.symbol.in_(symbols.values())))
    wanted = ("D0", "D+30", "D+365")
    found = {(r.event_id, r.period): r for r in db.query(Return).filter(
        Return.event_id.in_(symbols), Return.period.in_(wanted)) if r.symbol == symbols[r.event_id]}
    rows = [{"event": e, "symbol": symbols[e.id], "name": names.get(symbols[e.id], symbols[e.id]),
             "cells": {p: found.get((e.id, p)) for p in wanted}} for e in events if e.id in symbols]
    stats = {p: cell_stats([r["cells"][p].return_pct for r in rows if r["cells"][p]]) for p in wanted}
    # 상장일 종가가 가격표에 없어 며칠 뒤 종가를 기준으로 쓴 종목 (예: 두산밥캣)
    late = [(r["name"], r["cells"]["D+30"].date_base) for r in rows
            if r["cells"]["D+30"] and r["cells"]["D+30"].date_base != r["event"].event_date]
    return {"rows": rows, "stats": stats, "periods": wanted, "late": late}


# ── 자산별 화면 ────────────────────────────────────────────

def assets_index(db, period="D+30"):
    """자산 목록: 자산군별 묶음, 각 자산의 매크로 사건 통계와 첫 가격일"""
    q = (db.query(Return.symbol, Return.return_pct).join(Event, Event.id == Return.event_id)
         .filter(Event.scale == "macro", Return.period == period))
    values = {}
    for symbol, v in q:
        values.setdefault(symbol, []).append(v)
    ranges = price_ranges()
    groups = {c: [] for c in CLASS_NAMES}
    core = list(CORE_ASSETS)  # 핵심 자산을 각 묶음의 앞에 둔다
    for a in sorted(db.query(Asset), key=lambda a: (core.index(a.symbol) if a.symbol in core else len(core), a.symbol)):
        groups.setdefault(a.asset_class, []).append({
            "asset": a, "stat": cell_stats(values.get(a.symbol, []), unit_for(a.asset_class)),
            "first_date": ranges.get(a.symbol, (None, None))[0]})
    return [{"name": CLASS_NAMES.get(c, c), "key": c, "rows": rows} for c, rows in groups.items() if rows]


def missing_reason(event, period, first_date, last_date):
    """수익률이 없는 까닭: 'before' 데이터 시작 전 | 'after' 그 시점의 가격이 아직(더는) 없음 | 'gap' 그 밖"""
    if first_date is None or first_date >= event.anchor:
        return "before"
    if event.anchor + timedelta(days=dict(PERIODS)[period]) > last_date:
        return "after"
    return "gap"


def asset_view(db, asset, period="D+30", sort="time"):
    """자산 하나가 매크로 사건마다 어떻게 움직였는지. 화면과 노트가 같이 쓴다"""
    events = macro_events(db)
    unit = unit_for(asset.asset_class)
    found = {(r.event_id, r.period): r for r in db.query(Return).filter(Return.symbol == asset.symbol)}
    first, last = price_ranges().get(asset.symbol, (None, None))

    rows, missing = [], {"before": [], "after": [], "gap": []}
    for e in events:
        r = found.get((e.id, period))
        if r is None:
            missing[missing_reason(e, period, first, last)].append(e)
            continue
        rows.append({"event": e, "ret": r, "value": float(r.return_pct),
                     "path": event_path(e, asset.symbol, SHOCK_WINDOW) if unit == "pct" else None})
    if sort == "value":
        rows.sort(key=lambda x: x["value"], reverse=True)
    else:
        rows.reverse()  # 최신 사건이 위로

    # 막대 좌표: 0점 위치와 각 막대의 왼쪽·너비(%)
    values = [x["value"] for x in rows]
    lo, hi = min(values + [0]), max(values + [0])
    span = (hi - lo) or 1
    for x in rows:
        x["left"], x["width"] = (min(x["value"], 0) - lo) / span * 100, abs(x["value"]) / span * 100

    by_type = {t: cell_stats([x["value"] for x in rows if x["event"].category == t], unit) for t in TYPE_NAMES}
    direct = [e for e in db.query(Event).filter(Event.scale == "micro").order_by(Event.event_date.desc())
              if asset.symbol in json.loads(e.affected_entities or "[]")]
    view = {"asset": asset, "unit": unit, "period": period, "rows": rows, "zero": -lo / span * 100,
            "by_type": by_type, "total": cell_stats(values, unit), "missing": missing, "macro_n": len(events),
            "first_date": first, "last_date": last,
            "stopped": bool(last and data_as_of() and (data_as_of() - last).days > STOPPED_DAYS), "baseline": baseline_up_rate(asset.symbol, period),
            "direct": direct, "returns": found, "leveraged": asset.asset_class == "etf_kr_inverse"}
    view["sentences"] = headline(view)
    return view


def headline(view):
    """맨 위 요약 문장들 (계산값으로만 조립)"""
    total, phrase = view["total"], PERIOD_PHRASE[view["period"]]
    name = CORE_ASSETS.get(view["asset"].symbol, view["asset"].name_ko)
    if total is None:
        return [f"{josa(name, '은', '는')} 매크로 사건 기간의 가격 데이터가 없다(미확보)."]
    out = [f"{josa(name, '은', '는')} 매크로 사건 {total['n']}건 중 {total['up']}건에서 {phrase} 올랐다"
           f"(중앙값 {format_value(total['median'], total['unit'])})."]
    types = [f"{TYPE_NAMES[t]} {c['n']}건 중 {c['up']}건" for t, c in view["by_type"].items() if c]
    out.append("유형별 상승 건수는 " + ", ".join(types) + "이다.")
    if view["baseline"]:
        rate, _ = view["baseline"]
        out.append(f"참고로 사건과 무관하게 아무 거래일이나 잡아도 {phrase.replace('사건 ', '')} 오른 비율은 {rate * 100:.0f}%였다.")
    return out

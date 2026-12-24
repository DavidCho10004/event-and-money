"""
사건 페이지의 '그래서 무슨 일이 있었나' — 한두 문장 결론과 근거 카드를 DB 값으로 조립한다.

문장은 전부 규칙으로 만든다(손으로 쓴 숫자 없음). 숫자의 정의는 두 모듈을 그대로 따른다.
  return_def     기준가 = 사건(충격 개시)일 직전 거래일 종가, 시점별 변화량
  event_metrics  30일·365일 창의 최저 종가와 회복일

주어
  매크로   S&P 500 + KOSPI
  마이크로  직접영향 목록의 첫 종목(대표 종목) + 비교군 평균과의 단순 차이
  공모주   공모가 → 첫날 종가, 그 뒤는 첫날 종가 대비
"""
import json
import re
from datetime import timedelta
from statistics import median

from backend.models import Asset, Event, Return
from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path, load_closes
from backend.services.event_text import (
    day_mark, days_text, describe_first_days, describe_path, josa, low_text, pct, went_deeper,
)
from backend.services.return_def import PERIOD_ORDER

CATEGORY_NAMES = {
    "war": "전쟁/군사", "financial": "금융위기", "pandemic": "팬데믹/재난/기타 위기",
    "policy": "정책/통화", "industry": "산업/기술",
    "corporate_scandal": "기업 스캔들", "owner_risk": "오너 리스크",
    "product_safety": "제품/안전", "labor": "노동/파업",
    "succession": "승계/지배구조", "listing_event": "상장/IPO",
    "capital_event": "자본 이벤트",
}

US, KR = "^GSPC", "^KS11"
MIN_PEERS = 4        # 같은 유형이 이보다 적으면 순위를 말하지 않는다
REVERSAL_MIN = 1.0   # D+7·D+180이 둘 다 이만큼(%) 넘게 움직였을 때만 '방향이 뒤집혔다'고 본다

# D+30 상위·하위 목록 대상: 개별주, KOSPI와 거의 같은 지수 ETF, 레버리지·인버스, 채권·해외지수 ETF는 뺀다
MOVER_CLASSES = ("equity_index", "commodity", "currency", "sector_etf", "thematic_etf",
                 "etf_kr_sector", "etf_kr_theme")
REVERSAL_ASSETS = (US, "^IXIC", KR, "^N225", "CL=F", "GC=F", "DX-Y.NYB", "USDKRW=X")


# ── 사건 하나에 필요한 재료 ───────────────────────────────

def load_rows(db, event_id):
    """사건의 수익률 행을 {심볼: {시점: Return}}으로"""
    table = {}
    for r in db.query(Return).filter(Return.event_id == event_id).order_by(Return.symbol):
        table.setdefault(r.symbol, {})[r.period] = r
    return table


def entities(event):
    """(직접영향 심볼 목록, 비교군 심볼 목록)"""
    return (json.loads(event.affected_entities) if event.affected_entities else [],
            json.loads(event.comparable_universe) if event.comparable_universe else [])


def lead_symbol(event):
    """문장의 주어가 되는 대표 자산: 매크로 = S&P 500, 마이크로 = 직접영향 첫 종목"""
    if event.scale == "micro":
        affected, _ = entities(event)
        return affected[0] if affected else KR
    return US


def is_listing(event):
    """상장 사건인가 (공모가 → 첫날 종가 구조로 읽는다)"""
    return event.category == "listing_event"


def group_mean(rows, symbols, period):
    """심볼들의 같은 시점 % 변화 단순 평균. 한 종목이라도 공모가 기준(ipo_price)이면 비교할 수 없어 None"""
    found = [rows[s][period] for s in symbols if s in rows and period in rows[s]]
    found = [r for r in found if r.unit == "pct"]
    if not found or any(r.base_kind == "ipo_price" for r in found):
        return None
    return sum(float(r.return_pct) for r in found) / len(found)


def diff_table(event, rows):
    """비교군 대비 차이 = 직접영향 평균 − 비교군 평균 (단순 차, 베타 미조정). 값이 하나도 없으면 None"""
    affected, comparable = entities(event)
    result = []
    for p in PERIOD_ORDER:
        a, c = group_mean(rows, affected, p), group_mean(rows, comparable, p)
        result.append({"period": p, "affected": a, "comparable": c,
                       "diff": a - c if a is not None and c is not None else None})
    return result if any(r["diff"] is not None for r in result) else None


# ── 결론 문장 ─────────────────────────────────────────────

def reacts_next_day(event):
    """사건일 장 마감 뒤에 알려져 첫 반응이 D+1인 사건인가 (날짜 근거 date_basis에 그렇게 적힌 경우만)"""
    return bool(re.search(r"(반응|충격)은 (D\+1|다음 거래일)", event.date_basis or ""))


def _d30(rows, symbol):
    """D+30 변화율(%). 없으면 None"""
    row = rows.get(symbol, {}).get("D+30")
    return float(row.return_pct) if row is not None else None


def _no_price_text(symbol, anchor):
    """경로를 만들 수 없는 이유를 문장으로"""
    dates, _, _ = load_closes(symbol)
    if dates and dates[-1] < anchor:
        return f"가격 자료가 {dates[-1]}까지라 사건 뒤의 값이 아직 없다"
    if dates and dates[0] >= anchor:
        return f"가격 자료가 {dates[0]}부터 있어 이 사건의 값이 미확보다"
    return "이 사건의 값이 미확보다"


def _subject_sentence(event, symbol, name, rows):
    """'S&P 500은 당일 …, 30일 안 최저 …' 한 문장. 가격이 없으면 없다고 말한다"""
    topic = josa(name, "은", "는")
    p30, p365 = event_path(event, symbol, SHOCK_WINDOW), event_path(event, symbol, YEAR_WINDOW)
    if p30 is None or p365 is None:
        return f"{topic} {_no_price_text(symbol, event.anchor)}."
    first = describe_first_days(rows.get(symbol, {}), event.anchor,
                                always_next=symbol == KR or reacts_next_day(event))
    path = describe_path(p30, p365, event.anchor, _d30(rows, symbol))
    return f"{topic} {first + ', ' if first else ''}{path}."


def _diff_sentence(event, rows, names):
    """'직접영향 평균은 비교군 평균보다 당일 …%p 낮았고 …' 문장. 비교군 값이 없으면 None"""
    table = {r["period"]: r for r in diff_table(event, rows) or []}
    affected, comparable = entities(event)
    lead_row = rows.get(affected[0], {}).get("D0") if affected else None
    first_day = "당일" if lead_row is not None and lead_row.date_end == event.anchor else "첫 거래일"
    parts = []
    for period, label in (("D0", first_day), ("D+30", "30일째")):
        diff = table.get(period, {}).get("diff")
        if diff is not None:
            size = f"{abs(diff):.1f}"
            parts.append(f"{label} 같았" if size == "0.0" else
                         f"{label} {size}%p {'높았' if diff > 0 else '낮았'}")
    if not parts:
        return None
    measured = [s for s in affected if s in rows]
    subject = f"직접영향 {len(measured)}종목 평균은 " if len(measured) > 1 else ""
    comps = "·".join(names.get(s, s) for s in comparable if s in rows)
    average = " 평균" if comps.count("·") else ""
    return f"{subject}비교군({comps}){average}보다 {'고 '.join(parts)}다."


def _listing_sentences(event, symbol, name, rows):
    """공모가 대비 첫날 종가 → 그 뒤 30일 (첫날 종가 대비)"""
    d0 = rows.get(symbol, {}).get("D0")
    p30, p365 = event_path(event, symbol, SHOCK_WINDOW), event_path(event, symbol, YEAR_WINDOW)
    topic = josa(name, "은", "는")
    if d0 is not None and d0.base_kind == "ipo_price":
        first = (f"{topic} 공모가 {float(d0.price_base):,.0f}원 대비 {pct(d0.return_pct)}인 "
                 f"{float(d0.price_end):,.0f}원에 첫날을 마쳤다.")
    else:
        first = f"{topic} 공모가 또는 첫날 종가가 미확보다."
    if p30 is None or p365 is None:
        return [first, f"상장 뒤 가격은 {_no_price_text(symbol, event.anchor)}."]
    base = "첫날 종가"
    if p30["base_date"] != event.anchor:
        base = f"확보된 첫 종가({p30['base_date']})"
    return [first, f"그 뒤 {describe_path(p30, p365, event.anchor, _d30(rows, symbol), base, '상장')}."]


def headline_sentences(event, rows, names):
    """사건의 결론 문장 목록 (매크로 S&P·KOSPI / 마이크로 대표 종목·비교군 / 공모주 첫날·그 뒤)"""
    lead = lead_symbol(event)
    name = names.get(lead, lead)
    if is_listing(event):
        return _listing_sentences(event, lead, name, rows)
    first = _subject_sentence(event, lead, name, rows)
    if event.shock_date and event.shock_date != event.event_date:
        first = f"충격 개시일({event.shock_date}) 기준으로 {first}"
    second = (_diff_sentence(event, rows, names) if event.scale == "micro"
              else _subject_sentence(event, KR, names.get(KR, KR), rows))
    return [first, second] if second else [first]


# ── 근거 카드 ─────────────────────────────────────────────

def _fact(name, value, text, note=""):
    """카드 한 줄. value는 색을 정할 때 쓰는 숫자(없으면 None)"""
    return {"name": name, "value": value, "text": text, "note": note}


def _period_fact(name, row, note=""):
    """시점 수익률 한 줄"""
    if row is None:
        return _fact(name, None, "미확보", note)
    # 화면에 0.0%로 보이는 값은 색도 중립이 되도록 표시 자릿수로 반올림해 넘긴다
    v = round(float(row.return_pct), 1)
    return _fact(name, v, pct(v), note or str(row.date_end))


def _recover_fact(name, p30, p365):
    """첫 회복까지 걸린 날"""
    if p30 is None:
        return _fact(name, None, "미확보")
    if p30["status"] == "no_loss":
        return _fact(name, None, "하락 없음", "30일 안 기준가 아래 마감 없음")
    if p30["status"] == "not_recovered":
        return _fact(name, None, "미회복", f"{p30['data_end']}까지")
    note = str(p30["recover_date"])
    if went_deeper(p30, p365) and p365["low_date"] > p30["recover_date"]:
        again = "미회복" if p365["status"] == "not_recovered" else f"D+{p365['days_to_recover']} 재회복"
        note += f" · 이후 다시 하락, {again}"
    return _fact(name, None, days_text(p30["days_to_recover"]), note)


def build_facts(event, rows, names):
    """카드 4장: 첫 거래일 / 30일 최저 / 첫 회복 / 1년 뒤. 각 카드에 대표 자산과 KOSPI를 나란히"""
    lead = lead_symbol(event)
    listing = is_listing(event)
    cards = {k: [] for k in ("day0", "low30", "recover", "year")}
    for symbol in dict.fromkeys((lead, KR)):
        name, got = names.get(symbol, symbol), rows.get(symbol, {})
        p30, p365 = event_path(event, symbol, SHOCK_WINDOW), event_path(event, symbol, YEAR_WINDOW)
        d0, d1 = got.get("D0"), got.get("D+1")
        note = ""
        if d0 is not None and d0.base_kind == "ipo_price":
            note = f"공모가 {float(d0.price_base):,.0f}원 대비"
        elif d0 is not None and d1 is not None and d1.date_end != d0.date_end:
            note = f"{d0.date_end} · D+1 {pct(d1.return_pct)}"
        cards["day0"].append(_period_fact(name, d0, note))
        cards["low30"].append(
            _fact(name, None, "미확보") if p30 is None else
            _fact(name, round(p30["low_pct"], 1), pct(p30["low_pct"]),
                  f"{p30['low_date']} · {day_mark(p30['days_to_low'])}" + ("" if p30["complete"] else " · 30일 미경과")))
        cards["recover"].append(_recover_fact(name, p30, p365))
        year = got.get("D+365")
        year_low = "" if p365 is None else f"{'1년' if p365['complete'] else '지금까지'} 최저 {low_text(p365)}"
        target = event.anchor + timedelta(days=YEAR_WINDOW)
        if year is None and p365 is not None and p365["data_end"] < target:
            cards["year"].append(_fact(name, None, "아직", f"{target} 이후 · {year_low}"))
        else:
            cards["year"].append(_period_fact(name, year, year_low))
    labels = {"day0": "첫 거래일", "low30": "30일 안 최저", "recover": "30일 최저 뒤 첫 회복", "year": "1년 뒤"}
    base = "상장 종목은 첫날 종가 대비, 첫날만 공모가 대비" if listing else "사건 전 종가 대비"
    return {"cards": [{"key": k, "label": labels[k], "rows": cards[k]} for k in labels], "base": base}


# ── 같은 유형 비교 · 겹친 사건 · 자산 움직임 ─────────────

def build_peers(db, event, names):
    """같은 유형 안에서 30일 최저가 몇 번째로 깊은지. 값이 있는 사건이 MIN_PEERS 미만이면 순위 없음"""
    rows, missing = [], 0
    for other in db.query(Event).filter(Event.category == event.category).order_by(Event.event_date):
        path = event_path(other, lead_symbol(other), SHOCK_WINDOW)
        if path is None or not path["complete"]:
            missing += 1
            path = None
        rows.append({"id": other.id, "name": other.name_ko, "slug": other.slug or other.id,
                     "date": other.event_date, "is_self": other.id == event.id,
                     "asset": names.get(lead_symbol(other), lead_symbol(other)),
                     "low_pct": path["low_pct"] if path else None})
    valued = sorted((r for r in rows if r["low_pct"] is not None), key=lambda r: r["low_pct"])
    n = len(valued)
    label = CATEGORY_NAMES.get(event.category, event.category)
    mine = next((r for r in valued if r["is_self"]), None)
    result = {"label": label, "n": n, "missing": missing, "rank": None, "median": None,
              "rows": valued + [r for r in rows if r["low_pct"] is None]}
    metric = "S&P 500의 30일 최저" if event.scale != "micro" else "대표 종목의 30일 최저"
    base = "첫날 종가 대비" if is_listing(event) else "사건 전 종가 대비"
    if n < MIN_PEERS or mine is None:
        result["text"] = (f"{label} 유형은 값이 있는 사건이 {n}건뿐이라 순위를 매기지 않는다."
                          if mine else f"{label} 유형 안에서 비교할 이 사건의 30일 최저가 미확보다.")
        return result
    deeper = sum(r["low_pct"] < mine["low_pct"] - 1e-9 for r in valued)
    ties = sum(abs(r["low_pct"] - mine["low_pct"]) <= 1e-9 for r in valued)
    rank = deeper + 1
    result.update(rank=rank, median=median(r["low_pct"] for r in valued))
    place = "가장 깊다" if rank == 1 else "가장 얕다" if deeper + ties == n else f"{rank}번째로 깊다"
    if ties > 1:
        place += f"(동률 {ties}건)"
    result["text"] = (f"{label} {n}건 가운데 {josa(metric, '이', '가')} {place} "
                      f"({pct(mine['low_pct'])}, 유형 중앙값 {pct(result['median'])}, {base}).")
    return result


def build_overlaps(db, event):
    """anchor 다음 날부터 365일 안에 시작된 다른 사건. 마이크로는 직접영향 종목이 겹치는 기업 사건도 포함"""
    mine = set(entities(event)[0])
    found = []
    for other in db.query(Event).filter(Event.id != event.id):
        days = (other.anchor - event.anchor).days
        if not 0 <= days <= YEAR_WINDOW:
            continue
        shared = mine & set(entities(other)[0])
        if other.scale == "micro" and not shared:
            continue
        found.append({"id": other.id, "name": other.name_ko, "slug": other.slug or other.id,
                      "days": days, "in_shock": days <= SHOCK_WINDOW, "shared": sorted(shared)})
    return sorted(found, key=lambda o: (o["days"], o["id"]))


def build_movers(rows, assets, period="D+30", top=3):
    """D+30에 가장 크게 오른·내린 자산. 대상 자산군은 MOVER_CLASSES, % 단위만"""
    values = [{"symbol": s, "name": assets[s].name_ko, "value": float(got[period].return_pct)}
              for s, got in rows.items()
              if period in got and got[period].unit == "pct"
              and s in assets and assets[s].asset_class in MOVER_CLASSES]
    values.sort(key=lambda v: v["value"])
    return {"n": len(values),
            "up": [v for v in reversed(values) if v["value"] > 0][:top],
            "down": [v for v in values if v["value"] < 0][:top]}


def build_reversals(event, rows, names):
    """D+7과 D+180의 부호가 반대인 핵심 자산 (둘 다 REVERSAL_MIN% 넘게 움직인 경우만)"""
    symbols = (lead_symbol(event), KR) if event.scale == "micro" else REVERSAL_ASSETS
    found = []
    for s in dict.fromkeys(symbols):
        got = rows.get(s, {})
        if "D+7" not in got or "D+180" not in got:
            continue
        week, half = float(got["D+7"].return_pct), float(got["D+180"].return_pct)
        if week * half < 0 and min(abs(week), abs(half)) >= REVERSAL_MIN:
            found.append({"symbol": s, "name": names.get(s, s), "d7": week, "d180": half})
    return found


def build_notes(event, rows, names):
    """이 사건의 숫자를 읽을 때 조심할 점 (해당될 때만)"""
    notes = []
    basis = event.date_basis or ""
    if "확인 필요" in basis:
        text = re.split(r"확인 필요\s*[:—]\s*", basis, maxsplit=1)[-1]
        text = re.split(r"\s*출처:", text)[0].strip()
        notes.append(f"기준일 확인 필요: {text}")
    if reacts_next_day(event):
        notes.append("사건일 장 마감 뒤(또는 결과가 나오기 전)라 D0는 사건 전 움직임이고, 첫 반응은 D+1에 나타난다.")
    lead = lead_symbol(event)
    for s in dict.fromkeys((lead, KR)):
        row, path = rows.get(s, {}).get("D+30"), event_path(event, s, SHOCK_WINDOW)
        if row is None or path is None or float(row.return_pct) >= path["low_pct"] - 0.05:
            continue
        notes.append(f"{names.get(s, s)}의 D+30 값({pct(row.return_pct)})은 D+30이 휴장이어서 "
                     f"{row.date_end}(D+{(row.date_end - event.anchor).days}) 종가다. 그래서 30일 안 최저보다 낮다.")
    path = event_path(event, lead, SHOCK_WINDOW)
    if path and path["base_kind"] == "listing_close" and path["base_date"] != event.anchor:
        notes.append(f"{names.get(lead, lead)} 가격 자료는 상장 {(path['base_date'] - event.anchor).days}일 뒤인 "
                     f"{path['base_date']}부터라, 첫날 이후 수치는 그날 종가가 기준이다.")
    return notes


def build_insight(db, event):
    """사건 한 건의 결론·근거·비교·주의를 한 번에. 모든 값은 DB 계산값"""
    assets = {a.symbol: a for a in db.query(Asset).all()}
    names = {s: a.name_ko for s, a in assets.items()}
    rows = load_rows(db, event.id)
    lead = lead_symbol(event)
    sentences = headline_sentences(event, rows, names)
    return {
        "lead_symbol": lead,
        "lead_name": names.get(lead, lead),
        "headline": " ".join(sentences),
        "sentences": sentences,
        "facts": build_facts(event, rows, names),
        "peers": build_peers(db, event, names),
        "movers": build_movers(rows, assets) if event.scale != "micro" else None,
        "reversals": build_reversals(event, rows, names),
        "overlaps": build_overlaps(db, event),
        "notes": build_notes(event, rows, names),
    }

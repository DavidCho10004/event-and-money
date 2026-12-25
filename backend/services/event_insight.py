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
import re
from datetime import timedelta

from backend.models import Asset
from backend.services.event_context import (
    build_movers, build_overlaps, build_peers, build_prior, build_reversals, nearby_scope,
)
from backend.services.event_data import (
    KR, diff_table, entities, is_listing, lead_symbol, listing_base, load_rows, relapse_path,
)
from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path, load_closes
from backend.services.event_text import (
    day_mark, days_text, describe_first_days, describe_path, josa, low_text, pct,
)


BIG_GAP = 10.0       # 비교군과의 차이가 이만큼(%p) 이상이면 두 평균값을 함께 적는다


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
    path = describe_path(p30, p365, event.anchor, _d30(rows, symbol), relapse=relapse_path(event, symbol, p30))
    return f"{topic} {first + ', ' if first else ''}{path}."


def _diff_sentence(event, rows, names):
    """'직접영향 평균은 비교군 평균보다 당일 …%p 낮았고 …' 문장. 비교군 값이 없으면 None

    차이가 BIG_GAP 이상이면 두 평균을 함께 적는다 — 비교군이 크게 움직여 생긴 차이일 수 있어서다.
    """
    table = {r["period"]: r for r in diff_table(event, rows) or []}
    affected, comparable = entities(event)
    lead_row = rows.get(affected[0], {}).get("D0") if affected else None
    first_day = "당일" if lead_row is not None and lead_row.date_end == event.anchor else "첫 거래일"
    measured = [s for s in affected if s in rows]
    comps = [names.get(s, s) for s in comparable if s in rows]
    mine = "직접영향 평균" if len(measured) > 1 else names.get(affected[0], affected[0]) if affected else ""
    theirs = "비교군 평균" if len(comps) > 1 else "비교군"
    parts, levels = [], []
    for period, label in (("D0", first_day), ("D+30", "30일째")):
        row = table.get(period, {})
        diff = row.get("diff")
        if diff is not None:
            size = f"{abs(diff):.1f}"
            parts.append(f"{label} 같았" if size == "0.0" else
                         f"{label} {size}%p {'높았' if diff > 0 else '낮았'}")
            if abs(diff) >= BIG_GAP:
                levels.append(f"{josa(label, '은', '는')} {mine} {pct(row['affected'])}, {theirs} {pct(row['comparable'])}")
    if not parts:
        return None
    subject = f"직접영향 {len(measured)}종목 평균은 " if len(measured) > 1 else ""
    average = " 평균" if len(comps) > 1 else ""
    detail = f" {', '.join(levels)}였다." if levels else ""
    return f"{subject}비교군({'·'.join(comps)}){average}보다 {'고 '.join(parts)}다.{detail}"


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
    path = describe_path(p30, p365, event.anchor, _d30(rows, symbol), listing_base(event, p30), "상장",
                         relapse=relapse_path(event, symbol, p30))
    return [first, f"그 뒤 {path}."]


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
    sentences = [first, second] if second else [first]
    if reacts_next_day(event):
        sentences.append("사건이 장 마감 뒤에 알려져, 당일 값은 사건 전 움직임이다.")
    return sentences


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


def _recover_fact(name, p30, relapse):
    """첫 회복까지 걸린 날. 그 뒤 다시 뚜렷하게 내려갔으면(relapse) 그 최저와 재회복일을 덧붙인다"""
    if p30 is None:
        return _fact(name, None, "미확보")
    if p30["status"] == "no_loss":
        return _fact(name, None, "하락 없음", "30일 안 기준가 아래 마감 없음")
    if p30["status"] == "not_recovered":
        return _fact(name, None, "미회복", f"{p30['data_end']}까지")
    note = str(p30["recover_date"])
    if relapse:
        again = "미회복" if relapse["status"] == "not_recovered" else f"D+{relapse['days_to_recover']} 재회복"
        note += f" · 이후 다시 {low_text(relapse)}, {again}"
    return _fact(name, None, days_text(p30["days_to_recover"]), note)


def _holiday_close(event, row, low_path):
    """목표일이 휴장이라 그 뒤 종가를 쓴 탓에 시점 값이 창 안 최저보다 낮은 행인가 (예: B04의 D+365)"""
    return row is not None and low_path is not None and float(row.return_pct) < low_path["low_pct"] - 0.05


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
        cards["recover"].append(_recover_fact(name, p30, relapse_path(event, symbol, p30)))
        year = got.get("D+365")
        year_low = "" if p365 is None else f"{'1년' if p365['complete'] else '지금까지'} 최저 {low_text(p365)}"
        target = event.anchor + timedelta(days=YEAR_WINDOW)
        if year is None and p365 is not None and p365["data_end"] < target:
            cards["year"].append(_fact(name, None, "아직", f"{target} 이후 · {year_low}"))
        elif _holiday_close(event, year, p365):  # '1년 최저'를 나란히 적으면 모순처럼 보여 날짜와 이유를 적는다
            cards["year"].append(_period_fact(name, year, f"{year.date_end} 종가(D+365 휴장)"))
        else:
            cards["year"].append(_period_fact(name, year, year_low))
    labels = {"day0": "첫 거래일", "low30": "30일 안 최저", "recover": "30일 최저 뒤 첫 회복", "year": "1년 뒤"}
    base = "사건 전 종가 대비"
    if listing:
        base = f"상장 종목은 {listing_base(event, event_path(event, lead, SHOCK_WINDOW))} 대비, 첫날만 공모가 대비"
    return {"cards": [{"key": k, "label": labels[k], "rows": cards[k]} for k in labels], "base": base}


def build_notes(event, rows, names):
    """이 사건의 숫자를 읽을 때 조심할 점 (해당될 때만)"""
    notes = []
    basis = event.date_basis or ""
    if "확인 필요" in basis:
        text = re.split(r"확인 필요\s*[:—]\s*", basis, maxsplit=1)[-1]
        text = re.split(r"\s*출처:", text)[0].strip()
        notes.append(f"기준일 확인 필요: {text}")
    elif "참고:" in basis:
        text = re.split(r"\s*출처:", basis.split("참고:", 1)[1])[0].strip()
        notes.append(f"기준일: {text}")
    if reacts_next_day(event):
        notes.append("사건일 장 마감 뒤(또는 결과가 나오기 전)라 D0는 사건 전 움직임이고, 첫 반응은 D+1에 나타난다.")
    lead = lead_symbol(event)
    for s in dict.fromkeys((lead, KR)):
        for period, window, label in (("D+30", SHOCK_WINDOW, "30일"), ("D+365", YEAR_WINDOW, "1년")):
            row, path = rows.get(s, {}).get(period), event_path(event, s, window)
            if _holiday_close(event, row, path):
                notes.append(f"{names.get(s, s)}의 {period} 값({pct(row.return_pct)})은 {josa(period, '이', '가')} 휴장이어서 "
                             f"{row.date_end}(D+{(row.date_end - event.anchor).days}) 종가다. "
                             f"그래서 {label} 안 최저 {low_text(path)}보다 낮다.")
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
        "prior": build_prior(db, event),
        "nearby_scope": nearby_scope(event),
        "notes": build_notes(event, rows, names),
    }

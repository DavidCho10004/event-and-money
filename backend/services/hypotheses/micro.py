"""
마이크로 가설: m1 물적분할, m2 따상, m3 오너 리스크.

표본은 손으로 고르지 않고 events.hyp_tags로 뽑는다(규칙: docs/micro_track.md 5장).
모두 저자가 고른 유명 사례라 표본이 2~6건이고, 대부분 '사례만'이 정상이다.
"""
from statistics import mean, median

from backend.services.event_metrics import SHOCK_WINDOW, load_closes, path_metrics
from backend.services.hypotheses.common import (
    CASES, KOSDAQ, KOSPI, REJECT, SUPPORT, UNCLEAR, boot_diff_ci, case_row, fmt_ci, fmt_p, judge, lead_symbol, ret,
    result, sens, with_tag)
from backend.services.stats import perm_test_p, sign_test_p

SELECTION_LIMIT = "저자가 결과를 알고 고른 유명 사례다. 조용히 지나간 비슷한 사건은 들어 있지 않다(선택·생존편향)."


def relative_pct(symbol, market, start, end):
    """start 종가 → end 종가 구간의 (종목 수익률 − 시장 수익률) %p. 둘 중 하나라도 그날 종가가 없으면 None"""
    changes = []
    for s in (symbol, market):
        dates, closes, _ = load_closes(s)
        prices = dict(zip(dates, closes))
        if start not in prices or end not in prices:
            return None
        changes.append((prices[end] / prices[start] - 1) * 100)
    return changes[0] - changes[1]


def market_of(asset):
    """종목의 시장 지수 — 코스닥 상장이면 ^KQ11, 아니면 ^KS11 (assets.description·yahoo_symbol로 판별)"""
    on_kosdaq = (asset.yahoo_symbol or "").endswith(".KQ") or "코스닥 상장" in (asset.description or "")
    return KOSDAQ if on_kosdaq else KOSPI


# ── m1 물적분할 ──────────────────────────────────────────────

def m1_split(events, matrix, assets):
    """마이크로 1: 물적분할 발표 뒤 모회사가 KOSPI보다 뒤처지는가"""
    rows, excluded = [], []
    for e in with_tag(events, "m1"):
        symbol = lead_symbol(e)
        gap = {}
        for period in ("D+7", "D+30", "D+180"):
            stock, market = ret(matrix, e.id, symbol, period), ret(matrix, e.id, KOSPI, period)
            gap[period] = stock - market if stock is not None and market is not None else None
        if gap["D+30"] is None or gap["D+180"] is None:
            excluded.append((e.id, "모회사 또는 KOSPI의 D+30·D+180 미확보"))
            continue
        rows.append(case_row(e, stock=assets[symbol].name_ko, d7=gap["D+7"], d30=gap["D+30"], d180=gap["D+180"]))

    def test(key):
        """KOSPI보다 뒤처진 건수의 부호검정"""
        xs = [r[key] for r in rows if r[key] is not None]
        k = sum(x < 0 for x in xs)
        p = sign_test_p(k, len(xs))
        return len(xs), k, p, judge(2 * k - len(xs), p, [len(xs)])

    n, k30, p, verdict = test("d30")
    _, k180, p180, v180 = test("d180")
    n7, k7, p7, v7 = test("d7")
    detail = " / ".join(f"{r['stock']} D+30 {r['d30']:+.1f}%p, D+180 {r['d180']:+.1f}%p" for r in rows)
    headline = {SUPPORT: "모회사가 KOSPI보다 뒤처지는 경향이 확인된다", REJECT: "가설과 반대로 모회사가 KOSPI를 앞섰다",
                UNCLEAR: "뒤처진다고 말할 수 없다", CASES: f"사례가 {n}건뿐이라 물적분할의 일반적인 효과는 말할 수 없다"}[verdict]
    return result(
        id="m1", title="물적분할하면 모회사는 뒤처지나",
        question="배터리 같은 핵심 사업을 떼어 낸다고 발표하면 모회사 주가가 시장보다 뒤처지는가?",
        definition="태그 m1 사건의 모회사(대표 종목) 수익률에서 KOSPI 수익률을 뺀 값, D+30과 D+180.",
        n=n, n_text=f"{n}건", groups=[n], excluded=excluded,
        effect=median([r["d30"] for r in rows]) if rows else None, effect_label="KOSPI보다 뒤처진 사건",
        effect_text=f"D+30 {n}건 중 {k30}건, D+180 {n}건 중 {k180}건",
        ci=None, ci_text=fmt_ci(None), p=p, test="부호검정(D+30)", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(f"KOSPI보다 뒤처진 모회사는 D+30에 {n}건 중 {k30}건, D+180에 {n}건 중 {k180}건이다"
                     f"(KOSPI와의 차이: {detail})."),
        limits_ko=[SELECTION_LIMIT,
                   "M016은 분할 '검토'를 공식화한 날 기준이다. 이사회 의결은 약 한 달 뒤인 2021-08-03이었다.",
                   "두 사건 모두 배터리 사업을 떼어 낸 경우라, 분할의 영향과 2차전지 업황의 영향을 가를 수 없다."],
        sensitivity=[sens("D+180 기준", n, f"{n}건 중 {k180}건이 뒤처짐", p180, v180),
                     sens("D+7 기준", n7, f"{n7}건 중 {k7}건이 뒤처짐", p7, v7)],
        columns=[("event", "사건", "event"), ("stock", "모회사", "text"), ("d7", "D+7 차이", "pp"),
                 ("d30", "D+30 차이", "pp"), ("d180", "D+180 차이", "pp")],
        rows=rows,
    )


# ── m2 따상 ─────────────────────────────────────────────────

def _m2_row(e, group, matrix, assets):
    """상장 사건 한 건 → (근거 행, 첫날 종가를 못 구한 이유 또는 None)"""
    symbol = lead_symbol(e)
    stock_row = matrix.get((e.id, symbol, "D+30"))
    market = market_of(assets[symbol])
    first_day = ret(matrix, e.id, symbol, "D0")  # 공모가 대비 첫날 종가(base_kind = ipo_price)
    row = case_row(e, group=group, group_text=group, stock=assets[symbol].name_ko, market="KOSDAQ" if market == KOSDAQ else "KOSPI",
                   first_day=first_day, d30=None, stock_d30=None)
    if stock_row is None:
        return row, "D+30 미확보"
    # 시장 수익률도 종목과 같은 날 종가에서 시작해 같은 날 끝나야 한다 (returns의 지수 행은 전일 종가 기준이라 쓰지 않는다)
    row["stock_d30"] = float(stock_row.return_pct)
    row["d30"] = relative_pct(symbol, market, stock_row.date_base, stock_row.date_end)
    if stock_row.date_base != e.anchor:
        return row, f"DB 가격이 상장 첫날이 아니라 {stock_row.date_base}부터라 첫날 종가 기준 수익률을 만들 수 없음"
    return row, None


def m2_limit_up(events, matrix, assets):
    """마이크로 2: 따상으로 마감한 새내기주가 이후 한 달 시장보다 더 부진한가"""
    rows, excluded, late = [], [], []
    for tag, group in (("m2", "따상"), ("m2_control", "비따상")):
        for e in with_tag(events, tag):
            row, why = _m2_row(e, group, matrix, assets)
            if why:
                excluded.append((e.id, why))
                late.append({**row, "group_text": f"{group}(제외)"})
            else:
                rows.append(row)

    def compare(sample, stat):
        """두 집단의 D+30 시장 대비 수익 비교 → (따상 값, 대조 값, 차이, p, 판정)"""
        a = [r["d30"] for r in sample if r["group"] == "따상" and r["d30"] is not None]
        b = [r["d30"] for r in sample if r["group"] == "비따상" and r["d30"] is not None]
        if not a or not b:
            return a, b, None, None, CASES
        diff, q = stat(a) - stat(b), perm_test_p(a, b, stat=stat)
        return a, b, diff, q, judge(-diff, q, [len(a), len(b)])

    up, ctrl, diff, p, verdict = compare(rows, mean)
    ci = boot_diff_ci(up, ctrl, stat=mean)
    sensitivity, alt = [], []
    for label, sample, stat in (("평균 대신 중앙값", rows, median), ("첫날 가격이 없는 사건도 포함", rows + late, mean)):
        a, b, d, q, v = compare(sample, stat)
        alt.append(d)
        sensitivity.append(sens(label, f"{len(a)} 대 {len(b)}", f"차이 {d:+.1f}%p", q, v))
    # 평균과 중앙값의 부호가 다르면 앞세운 평균 차이를 믿을 수 없으므로 한계 첫 줄과 접힌 칸 제목에 밝힌다
    flipped = diff * alt[0] < 0
    headline = {SUPPORT: "따상 종목이 이후 한 달 더 부진했다", REJECT: "가설과 반대로 따상 종목이 이후 한 달 더 나았다",
                UNCLEAR: "따상 여부로 이후 한 달이 갈린다고 말할 수 없다",
                CASES: f"따상 사례가 {len(up)}건뿐이라 따상이 이후 성과를 가르는지 말할 수 없다"}[verdict]

    def listed(xs):
        return f"{len(xs)}건 중 {sum(x < 0 for x in xs)}건"

    return result(
        id="m2", title="따상 다음 한 달",
        question="첫날 따상(공모가 2배로 시작해 상한가 마감)한 새내기주는 이후 한 달 더 부진한가?",
        definition=("상장 첫날 종가부터 D+30까지의 수익률에서 같은 기간 시장지수(코스닥 종목은 KOSDAQ) 수익률을 뺀 값. "
                    "태그 m2(따상)와 m2_control(비따상)의 평균을 비교한다."),
        n=len(rows), n_text=f"따상 {len(up)}건 · 비따상 {len(ctrl)}건",
        groups=[len(up), len(ctrl)], excluded=excluded,
        effect=diff, effect_label="평균 차이(따상 − 비따상)", effect_text=f"{diff:+.1f}%p",
        ci=ci, ci_text=fmt_ci(ci, "+.1f", "%p"), p=p, test="평균 차이 순열검정", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(f"상장 첫날 종가부터 한 달 동안 시장보다 뒤처진 종목은 따상 {listed(up)}, 비따상 {listed(ctrl)}이다"
                     f"(시장 대비 평균 {mean(up):+.1f}%p 대 {mean(ctrl):+.1f}%p)."),
        limits_ko=[(f"평균 차이는 {diff:+.1f}%p지만 중앙값으로 비교하면 {alt[0]:+.1f}%p로 부호가 뒤집힌다. "
                    "어느 쪽이 더 나았는지 이 표본으로는 읽을 수 없다." if flipped else None),
                   SELECTION_LIMIT,
                   "따상은 2023-06-26 가격제한 개편 전 제도에서만 성립한다. 그 뒤 상장한 종목은 어느 쪽에도 넣지 않았다.",
                   "'첫날 종가 이후'와 '공모가 대비'는 다른 질문이다. 공모주를 배정받은 사람의 수익은 첫날 열(공모가 대비)에 있다."],
        sensitivity=sensitivity, sens_note="중앙값이면 부호가 반대" if flipped else None,
        columns=[("event", "사건", "event"), ("group_text", "구분", "text"), ("first_day", "첫날(공모가 대비)", "pct"),
                 ("stock_d30", "첫날 종가→D+30", "pct"), ("d30", "시장 대비", "pp"), ("market", "비교 시장", "text")],
        rows=rows + late,
    )


# ── m3 오너 리스크 ───────────────────────────────────────────

def relative_path(event, symbol, market=KOSPI, window=SHOCK_WINDOW):
    """종목 ÷ 시장지수의 상대가격 경로 지표 (event_metrics와 같은 정의). 상대가격이 기준을 되찾으면 회복"""
    (d1, c1, asset_class), (d2, c2, _) = load_closes(symbol), load_closes(market)
    market_price = dict(zip(d2, c2))
    common = [(d, c / market_price[d]) for d, c in zip(d1, c1) if d in market_price]
    if not common:
        return None
    dates, ratio = zip(*common)
    return path_metrics(dates, ratio, event.anchor, window, asset_class)


def m3_owner(events, matrix, assets):
    """마이크로 3: 오너·기업 책임 사건으로 생긴 KOSPI 대비 낙폭은 회복되는가"""
    rows, excluded = [], []
    for e in with_tag(events, "m3"):
        symbol = lead_symbol(e)
        rel = relative_path(e, symbol)
        if rel is None:
            excluded.append((e.id, "대표 종목 가격 미확보"))
            continue
        dates, closes, asset_class = load_closes(symbol)
        own = path_metrics(dates, closes, e.anchor, SHOCK_WINDOW, asset_class)
        rows.append(case_row(e, stock=assets[symbol].name_ko, low=rel["low_pct"], days_to_low=rel["days_to_low"],
                             recovered=rel["status"] == "recovered", days=rel["days_to_recover"],
                             data_end=rel["data_end"].isoformat(), own_low=own["low_pct"],
                             own_recovered=own["status"] == "recovered", own_days=own["days_to_recover"]))

    def test(key):
        """회복한 건수의 부호검정"""
        k = sum(r[key] for r in rows)
        q = sign_test_p(k, len(rows))
        return k, q, judge(2 * k - len(rows), q, [len(rows)])

    n = len(rows)
    k, p, verdict = test("recovered")
    k_own, p_own, v_own = test("own_recovered")
    lows = [r["low"] for r in rows]
    detail = ", ".join(
        f"{r['stock']} {r['low']:+.1f}% {format(r['days'], ',') + '일 만에 회복' if r['recovered'] else '미회복'}"
        for r in rows)
    headline = {SUPPORT: "낙폭은 대체로 회복됐다", REJECT: "낙폭은 대체로 회복되지 않았다",
                UNCLEAR: "회복된다고도 안 된다고도 말할 수 없다",
                CASES: f"사례가 {n}건뿐이라 오너 리스크가 회복되는지 일반화할 수 없다"}[verdict]
    return result(
        id="m3", title="오너 리스크는 회복되나",
        question="오너·기업 책임이 큰 사건 뒤, 대표 종목은 KOSPI 대비 잃은 만큼을 되찾는가?",
        definition=("태그 m3 사건의 대표 종목 가격을 KOSPI로 나눈 상대가격. 30일 최저와, "
                    "그 뒤 상대가격이 사건 전일 수준을 되찾았는지를 데이터 끝까지 본다."),
        n=n, n_text=f"{n}건", groups=[n], excluded=excluded,
        effect=k / n if n else None, effect_label="KOSPI 대비 회복한 사건", effect_text=f"{n}건 중 {k}건",
        ci=None, ci_text=fmt_ci(None), p=p, test="부호검정(회복 대 미회복)", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(f"KOSPI 대비 상대가격을 되찾은 종목은 {n}건 중 {k}건이다"
                     f"(30일 최저와 회복: {detail})."),
        limits_ko=[SELECTION_LIMIT,
                   "회복은 데이터 끝까지 기다린 결과라, 오래된 사건일수록 회복할 시간이 길었다.",
                   "회복 시점의 주가에는 경영권 분쟁·매각·업황처럼 사건과 무관한 재료가 섞여 있을 수 있다."],
        sensitivity=[sens("KOSPI와 견주지 않은 주가 그대로", n, f"{n}건 중 {k_own}건 회복", p_own, v_own)],
        columns=[("event", "사건", "event"), ("stock", "대표 종목", "text"), ("low", "KOSPI 대비 30일 최저", "pct"),
                 ("days", "KOSPI 대비 회복", "recover"), ("own_low", "주가 30일 최저", "pct"),
                 ("own_days", "주가 회복", "recover")],
        rows=rows, extra_stats={"low_range": (min(lows), max(lows)) if lows else None},
    )

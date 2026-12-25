"""
매크로 가설: h1 회복 가속, h2 에너지, h4 학습 효과, h5 한국 과잉반응 (h3은 oil_lag.py)

지표 정의는 stats.py·event_metrics.py·return_def.py를 그대로 쓴다.
'30일 최저'는 기준가(사건 전일 종가) 대비 최저 종가이지 고점 대비 낙폭이 아니다.
"""
from bisect import bisect_right
from statistics import mean, median, stdev

from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path, load_closes
from backend.services.hypotheses.common import (
    CASES, KOSPI, REJECT, SPX, SUPPORT, UNCLEAR, boot_diff_ci, case_row, fmt_ci, fmt_p, judge, overlap_note, ret,
    result, sens)
from backend.services.stats import boot_ci, perm_test_p, sign_test_p, spearman


# ── h1 회복 가속 ─────────────────────────────────────────────

def _h1_sample(events, threshold, window):
    """임계 이하로 밀린 사건 → (회복 사건 [(사건, 경로)], 제외 [(id, 사유)])"""
    used, excluded = [], []
    for e in events:
        path = event_path(e, SPX, window)
        if path is None:
            excluded.append((e.id, "S&P 500 가격 미확보"))
        elif path["low_pct"] > threshold:
            excluded.append((e.id, f"{window}일 최저가 기준가 대비 {threshold:.0f}%보다 얕음"))
        elif path["status"] != "recovered":
            excluded.append((e.id, "데이터 끝까지 기준가를 회복하지 못함"))
        else:
            used.append((e, path))
    return used, excluded


def _h1_test(used):
    """연도와 회복 일수의 스피어만 (rho, p)"""
    return spearman([e.anchor.year for e, _ in used], [p["days_to_recover"] for _, p in used])


def _rho_ci(used):
    """사건을 재표집한 rho의 부트스트랩 구간. 재표집본이 한 값뿐이면 상관 0으로 본다"""
    pairs = [(e.anchor.year, p["days_to_recover"]) for e, p in used]
    return boot_ci(pairs, stat=lambda s: spearman(*zip(*s), iters=0)[0] or 0.0) if len(pairs) >= 5 else None


def h1_recovery(events):
    """가설 1: 최근 사건일수록 S&P 500이 기준가를 더 빨리 되찾는가"""
    used, excluded = _h1_sample(events, -5, SHOCK_WINDOW)
    rho, p = _h1_test(used)
    n = len(used)
    verdict = judge(-(rho or 0), p, [n])
    days = [path["days_to_recover"] for _, path in used]
    headline = {
        SUPPORT: "최근 사건일수록 회복이 빨랐다", REJECT: "최근 사건일수록 오히려 회복이 느렸다",
        UNCLEAR: "회복이 빨라졌다고도 느려졌다고도 말할 수 없다", CASES: "표본이 작아 사례로만 읽어야 한다",
    }[verdict]
    unrecovered = [i for i, why in excluded if "회복하지 못함" in why]
    depth_rho, depth_p = spearman([path["low_pct"] for _, path in used], days)
    evidence = (
        f"S&P 500이 사건 뒤 30일 안에 기준가보다 5% 이상 내려간 {n}건에서 연도와 회복 일수의 순위상관은 {rho:+.2f}이고, "
        f"회복까지 짧게는 {min(days)}일, 길게는 {max(days):,}일(중앙값 {median(days):,.0f}일)이 걸렸다."
    )

    sensitivity = []
    for label, threshold, window in (("임계 −3%", -3, SHOCK_WINDOW), ("임계 −10%", -10, SHOCK_WINDOW),
                                     ("365일 창 최저점 뒤 회복일", -5, YEAR_WINDOW)):
        alt, _ = _h1_sample(events, threshold, window)
        r, q = _h1_test(alt)
        sensitivity.append(sens(label, len(alt), f"순위상관 {r:+.2f}" if r is not None else "계산 불가",
                                q, judge(-(r or 0), q, [len(alt)])))
    ci = _rho_ci(used)
    return result(
        id="h1", title="회복은 빨라지고 있나",
        question="최근에 일어난 사건일수록 시장이 더 빨리 회복하는가?",
        definition=("매크로 사건 중 S&P 500의 30일 최저가 기준가 대비 −5% 이하인 사건. "
                    "사건 연도와 회복 일수(바닥 뒤 종가가 처음 기준가 이상이 된 날까지의 달력일)의 스피어만 상관."),
        n=n, n_text=f"{n}건", groups=[n], excluded=excluded,
        effect=rho, effect_label="순위상관(음수 = 최근일수록 빠름)", effect_text=f"{rho:+.2f}",
        ci=ci, ci_text=fmt_ci(ci, "+.2f"), p=p, test="스피어만 순위상관, 순열검정", verdict=verdict,
        headline_ko=headline, evidence_ko=evidence,
        limits_ko=[
            (f"데이터 끝까지 회복하지 못해 빠진 사건이 {len(unrecovered)}건 있다. 최근 사건이 빠지면 '회복이 빨라졌다'는 "
             "쪽으로 치우칠 수 있다." if unrecovered else None),
            "회복은 배당을 뺀 지수 종가 기준이다. 뒤이은 다른 사건이 회복을 늦춘 경우도 이 사건의 회복 일수로 센다.",
            (f"사건마다 하락 깊이가 다른데 이를 맞춰 비교하지 않았다. 이 표본에서 깊이와 회복 일수의 순위상관은 "
             f"{depth_rho:+.2f}({fmt_p(depth_p)}, 음수 = 깊을수록 오래 걸림)다." if depth_rho is not None else None),
            overlap_note([e for e, _ in used], SHOCK_WINDOW),
        ],
        sensitivity=sensitivity,
        columns=[("event", "사건", "event"), ("low", "30일 최저", "pct"), ("low_date", "바닥일", "text"),
                 ("days", "회복까지", "days")],
        rows=[case_row(e, low=q["low_pct"], low_date=q["low_date"].isoformat(), days=q["days_to_recover"])
              for e, q in used],
    )


# ── h2 에너지 공급 충격 ───────────────────────────────────────

def _h2_compare(groups, stat):
    """(공급 충격, 비에너지) 값 목록 → (통계량 차이, p, 판정). 가설 방향 = 공급 충격이 더 낮음"""
    a, b = groups
    if not a or not b:
        return None, None, CASES
    diff, p = stat(a) - stat(b), perm_test_p(a, b, stat=stat)
    return diff, p, judge(-diff, p, [len(a), len(b)])


def h2_energy(events, matrix):
    """가설 2: 에너지 공급 충격 사건의 1년 뒤 S&P 500이 다른 사건보다 낮은가"""
    names = {"supply": "공급 충격", "none": "비에너지"}
    rows, excluded = [], []
    for e in events:
        d365 = ret(matrix, e.id, SPX, "D+365")
        if e.energy_shock not in names:
            excluded.append((e.id, {"demand": "수요 붕괴형 — 공급 충격과 성격이 다름",
                                    "accident": "에너지 시설 사고 — 공급 충격과 성격이 다름"}
                             .get(e.energy_shock, "energy_shock 분류 없음")))
        elif d365 is None:
            excluded.append((e.id, "사건 뒤 1년이 지나지 않아 D+365 미확보"))
        else:
            rows.append(case_row(e, group=names[e.energy_shock], d180=ret(matrix, e.id, SPX, "D+180"), d365=d365))
    rows.sort(key=lambda r: (r["group"] != "공급 충격", r["d365"]))
    supply, none = ([r["d365"] for r in rows if r["group"] == g] for g in names.values())
    diff, p, verdict = _h2_compare((supply, none), median)
    ci = boot_diff_ci(supply, none)

    def by(period, pick):
        """시점과 분류 함수로 두 집단 값을 다시 뽑는다. pick(e)=True면 에너지 쪽, None이면 제외"""
        out = {True: [], False: []}
        for e in events:
            value, key = ret(matrix, e.id, SPX, period), pick(e)
            if value is not None and key is not None:
                out[key].append(value)
        return out[True], out[False]

    def shock(e):
        return {"supply": True, "none": False}.get(e.energy_shock)

    sensitivity = []
    for label, groups, stat, word in (
            ("중앙값 대신 평균", (supply, none), mean, "평균"),
            ("D+365 대신 D+180", by("D+180", shock), median, "중앙값"),
            ("옛 분류(energy_impact 예/아니오)", by("D+365", lambda e: bool(e.energy_impact)), median, "중앙값")):
        d, q, v = _h2_compare(groups, stat)
        sensitivity.append(sens(label, f"{len(groups[0])} 대 {len(groups[1])}", f"{word} 차이 {d:+.1f}%p", q, v))

    up = sum(v > 0 for v in supply)
    headline = {
        SUPPORT: "에너지 공급 충격 뒤 1년 성과가 더 낮았다", REJECT: "가설과 반대로 공급 충격 뒤 1년 성과가 더 높았다",
        UNCLEAR: "에너지 충격이라서 1년 뒤가 더 나쁘다고 말할 근거가 없다", CASES: "표본이 작아 사례로만 읽어야 한다",
    }[verdict]
    return result(
        id="h2", title="에너지 충격만 오래가나",
        question="에너지 공급이 끊긴 사건만 1년 뒤까지 주가에 흔적을 남기는가?",
        definition=("사건을 에너지 공급 충격과 비에너지로 나눠(events.energy_shock의 supply와 none) "
                    "S&P 500 D+365 수익률의 중앙값을 비교한다."),
        n=len(rows), n_text=f"공급 충격 {len(supply)}건 · 비에너지 {len(none)}건",
        groups=[len(supply), len(none)], excluded=excluded,
        effect=diff, effect_label="1년 뒤 중앙값 차이(공급 − 비에너지)", effect_text=f"{diff:+.1f}%p",
        ci=ci, ci_text=fmt_ci(ci, "+.1f", "%p"), p=p, test="중앙값 차이 순열검정", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(
            f"1년 뒤 S&P 500 중앙값은 공급 충격 {len(supply)}건 {median(supply):+.1f}%, 비에너지 {len(none)}건 "
            f"{median(none):+.1f}%로 {abs(diff):.1f}%p 차이다. "
            f"공급 충격 {len(supply)}건 중 {up}건은 1년 뒤 기준가보다 높았다."),
        limits_ko=[
            f"공급 충격이 {len(supply)}건뿐이라 한두 건만 달라도 결과가 크게 바뀔 수 있다.",
            "1년 사이에는 다른 사건이 여러 번 일어난다. 여기서 재는 값은 사건 하나의 효과가 아니라 그해의 결과다.",
            "A02(2차 오일쇼크)는 하루로 특정되지 않아 이란 국왕이 출국한 1979-01-16을 대표일로 쓴다.",
        ],
        sensitivity=sensitivity,
        columns=[("event", "사건", "event"), ("group", "구분", "text"), ("d180", "S&P D+180", "pct"),
                 ("d365", "S&P D+365", "pct")],
        rows=rows,
    )


# ── h4 학습 효과 ─────────────────────────────────────────────

def neighbor_pairs(events):
    """같은 sub_type 안에서 시간순으로 이웃한 (앞, 뒤) 사건 쌍 전부"""
    groups = {}
    for e in sorted(events, key=lambda e: e.anchor):
        if e.sub_type:
            groups.setdefault(e.sub_type, []).append(e)
    return [(a, b) for evts in groups.values() for a, b in zip(evts, evts[1:])]


def _sign_result(diffs):
    """차이 목록 → (양수 건수, 0이 아닌 건수, 부호검정 p, 판정). 차이가 0이면 부호가 없어 뺀다"""
    nonzero = [d for d in diffs if d != 0]
    k, n = sum(d > 0 for d in nonzero), len(nonzero)
    p = sign_test_p(k, n)
    return k, n, p, judge(2 * k - n, p, [n])


def h4_learning(events, matrix):
    """가설 4: 같은 유형의 두 번째 사건은 앞 사건보다 덜 내려가는가"""
    lows = {e.id: (event_path(e, SPX, SHOCK_WINDOW) or {}).get("low_pct") for e in events}
    pairs = neighbor_pairs(events)
    paired = {e.id for pair in pairs for e in pair}
    excluded = [(e.id, "같은 유형의 이웃 사건이 없음") for e in events if e.id not in paired]
    excluded += [(b.id, f"앞뒤 사건 중 S&P 500 가격 미확보({a.id}→{b.id})")
                 for a, b in pairs if lows[a.id] is None or lows[b.id] is None]
    pairs = [(a, b) for a, b in pairs if lows[a.id] is not None and lows[b.id] is not None]

    diffs = [lows[b.id] - lows[a.id] for a, b in pairs]
    k, n, p, verdict = _sign_result(diffs)
    ci = boot_ci(diffs)

    sensitivity = []
    for period in ("D0", "D+7", "D+30"):
        d = [ret(matrix, b.id, SPX, period) - ret(matrix, a.id, SPX, period) for a, b in pairs
             if ret(matrix, a.id, SPX, period) is not None and ret(matrix, b.id, SPX, period) is not None]
        sk, sn, sp, sv = _sign_result(d)
        sensitivity.append(sens(f"30일 최저 대신 {period} 수익률", sn, f"{sn}쌍 중 {sk}쌍에서 뒤가 덜 나쁨", sp, sv))

    headline = {
        SUPPORT: "같은 유형이 반복되면 충격이 얕아졌다", REJECT: "같은 유형이 반복되면 오히려 충격이 깊어졌다",
        UNCLEAR: "두 번째라서 덜 아프다고도 더 아프다고도 말할 수 없다", CASES: "표본이 작아 사례로만 읽어야 한다",
    }[verdict]
    return result(
        id="h4", title="두 번째는 덜 아픈가",
        question="비슷한 사건이 되풀이되면 처음 충격이 얕아지는가?",
        definition=("같은 세부 유형(sub_type) 안에서 시간순으로 이웃한 두 사건을 모두 짝지어, "
                    "뒤 사건의 S&P 500 30일 최저가 앞 사건보다 얕은지 센다."),
        n=n, n_text=f"{n}쌍(유형 {len({b.sub_type for _, b in pairs})}개)", groups=[n], excluded=excluded,
        effect=k / n if n else None, effect_label="뒤 사건이 더 얕았던 쌍", effect_text=f"{n}쌍 중 {k}쌍",
        ci=ci, ci_text=f"30일 최저 차이 중앙값 {fmt_ci(ci, '+.1f', '%p')}", p=p, test="부호검정", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(f"같은 유형으로 이웃한 {n}쌍 중 {k}쌍에서 뒤 사건의 S&P 500 30일 최저가 더 얕았고, "
                     f"뒤 사건과 앞 사건의 차이 중앙값은 {median(diffs):+.1f}%p다."),
        limits_ko=[
            f"유형 구분은 저자가 정한 것이고, {n}쌍 중 {sum(b.sub_type == 'energy_war' for _, b in pairs)}쌍이 "
            "에너지 전쟁 한 유형에서 나왔다. 이 쌍들은 사건을 서로 공유해 완전히 독립이 아니다.",
            "사건마다 충격의 크기가 다르다. 얕아졌더라도 시장이 배워서인지 이번 충격이 작아서인지 가를 수 없다.",
        ],
        sensitivity=sensitivity,
        columns=[("event", "뒤 사건", "event"), ("prev", "앞 사건", "event_ref"), ("low_prev", "앞 30일 최저", "pct"),
                 ("low", "뒤 30일 최저", "pct"), ("shallower", "뒤가 더 얕음", "bool")],
        rows=[case_row(b, sub_type=b.sub_type, prev={"id": a.id, "name": a.name_ko, "year": a.anchor.year},
                       low_prev=lows[a.id], low=lows[b.id], shallower=lows[b.id] > lows[a.id]) for a, b in pairs],
    )


# ── h5 한국 과잉반응 ──────────────────────────────────────────

VOL_DAYS = 250


def pre_event_vol(symbol, base_date, days=VOL_DAYS):
    """기준 종가일까지 직전 250거래일 일별 수익률(%)의 표준편차. 가격이 모자라면 None"""
    dates, closes, _ = load_closes(symbol)
    end = bisect_right(dates, base_date)
    if end < days + 1:
        return None
    window = closes[end - days - 1:end]
    return stdev((b / a - 1) * 100 for a, b in zip(window, window[1:]))


def h5_korea(events, matrix):
    """가설 5: 같은 사건에서 KOSPI가 S&P 500보다 더 깊이 내려가는가"""
    rows, excluded = [], []
    for e in events:
        ks, us = event_path(e, KOSPI, SHOCK_WINDOW), event_path(e, SPX, SHOCK_WINDOW)
        if ks is None or us is None:
            excluded.append((e.id, "KOSPI 가격 미확보(1997-07-01부터 있음)"))
            continue
        # 30일 내내 기준가 위였으면(low_pct 양수) 하락은 0이다
        drop_ks, drop_us = max(0.0, -ks["low_pct"]), max(0.0, -us["low_pct"])
        vol_ks, vol_us = pre_event_vol(KOSPI, ks["base_date"]), pre_event_vol(SPX, us["base_date"])
        std = (drop_ks / vol_ks, drop_us / vol_us) if vol_ks and vol_us else (None, None)
        rows.append(case_row(e, kospi=ks["low_pct"], spx=us["low_pct"], drop_ks=drop_ks, drop_us=drop_us,
                             diff=drop_ks - drop_us, std_ks=std[0], std_us=std[1]))
    diffs = [r["diff"] for r in rows]
    k, n, p, verdict = _sign_result(diffs)
    ties = len(rows) - n
    ci = boot_ci(diffs)

    sum_ratio = sum(r["drop_ks"] for r in rows) / sum(r["drop_us"] for r in rows)
    ratios = [r["drop_ks"] / r["drop_us"] for r in rows if r["drop_us"] > 0]
    std_rows = [r for r in rows if r["std_ks"] is not None]
    sk, sn, sp, sv = _sign_result([r["std_ks"] - r["std_us"] for r in std_rows])
    std_ratio = sum(r["std_ks"] for r in std_rows) / sum(r["std_us"] for r in std_rows)
    sensitivity = [sens(f"사건 전 {VOL_DAYS}거래일 일별 변동성으로 나눈 하락", sn,
                        f"{sn}건 중 {sk}건에서 KOSPI가 큼, 합의 비율 {std_ratio:.2f}배", sp, sv)]
    for period in ("D+7", "D+30", "D+180"):
        both = [(abs(a), abs(b)) for e in events
                if (a := ret(matrix, e.id, KOSPI, period)) is not None
                and (b := ret(matrix, e.id, SPX, period)) is not None]
        dk, dn, dp, dv = _sign_result([a - b for a, b in both])
        ratio = sum(a for a, _ in both) / sum(b for _, b in both)
        sensitivity.append(sens(f"{period} 변동 크기(오른 것도 포함)", dn,
                                f"{dn}건 중 {dk}건에서 KOSPI가 큼, 합의 비율 {ratio:.2f}배", dp, dv))

    headline = {
        SUPPORT: "KOSPI가 더 깊이 내려가는 경향이 확인된다", REJECT: "가설과 반대로 S&P 500이 더 깊이 내려가는 경향이 있다",
        UNCLEAR: "'한국이 더 크게 떨어진다'고 말할 수 없다", CASES: "표본이 작아 사례로만 읽어야 한다",
    }[verdict]
    return result(
        id="h5", title="한국은 과잉반응하나",
        question="같은 사건에서 KOSPI가 S&P 500보다 더 깊이 내려가는가?",
        definition=("두 지수 가격이 모두 있는 사건에서 30일 최저까지의 하락 크기를 짝지어 비교한다. "
                    "30일 내내 기준가 위였으면 하락 0으로 친다. 표의 '평소 변동'은 사건 전 250거래일의 일별 변동성이다."),
        n=n, n_text=f"{len(rows)}건" + (f"(차이 0인 {ties}건은 부호검정에서 제외)" if ties else ""), groups=[n], excluded=excluded,
        effect=median(diffs), effect_label="KOSPI가 더 깊었던 사건",
        effect_text=f"{n}건 중 {k}건, 차이 중앙값 {median(diffs):+.1f}%p",
        ci=ci, ci_text=f"차이 중앙값 {fmt_ci(ci, '+.1f', '%p')}", p=p, test="부호검정", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(
            f"{n}건 중 {k}건에서 KOSPI의 30일 하락이 S&P 500보다 컸다. 하락폭을 모두 더해 견주면 "
            f"S&P 500의 {sum_ratio:.2f}배, 사건별 비율의 중앙값은 {median(ratios):.2f}배다."),
        limits_ko=[
            "한국 장 마감 뒤 터진 해외 사건은 KOSPI의 첫 반응이 하루 늦어, 30일 창에서 실제로 반응한 거래일이 하루 적다.",
            f"사건별 비율은 S&P 500이 기준가 아래로 내려간 {len(ratios)}건에서만 정의된다. "
            "분모가 0에 가까운 사건이 평균을 부풀리므로 비율의 평균은 쓰지 않는다.",
            "사건 목록이 세계적 사건 위주라 한국 안에서 시작된 충격은 들어 있지 않다.",
            overlap_note([e for e in events if e.id in {r["id"] for r in rows}], SHOCK_WINDOW),
        ],
        sensitivity=sensitivity,
        columns=[("event", "사건", "event"), ("kospi", "KOSPI 30일 최저", "pct"), ("spx", "S&P 30일 최저", "pct"),
                 ("diff", "하락 차이(%p)", "diff"), ("std_ks", "KOSPI 하락÷평소 변동", "num"), ("std_us", "S&P 하락÷평소 변동", "num")],
        rows=sorted(rows, key=lambda r: -r["diff"]),
        extra_stats={"sum_ratio": sum_ratio, "median_ratio": median(ratios), "std_sum_ratio": std_ratio,
                     "n_ratio": len(ratios), "k": k,
                     # 참고(8개 검정에 넣지 않음): 두 지수의 30일 최저 순위가 함께 가는 정도 (rho, p)
                     "low_rho": spearman([r["kospi"] for r in rows], [r["spx"] for r in rows])},
    )

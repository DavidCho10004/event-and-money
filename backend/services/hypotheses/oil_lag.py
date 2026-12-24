"""
가설 h3: 사건 뒤 유가(CL=F)와 S&P 500(^GSPC)은 같은 날 어느 방향으로 움직이는가, 시차가 있는가.

일별 수익률 처리 규칙
  창            기준일(anchor)부터 45 달력일. 첫 수익률은 기준일 직전 공통 거래일 → 창 안 첫 공통 거래일.
  날짜 맞추기   두 자산 모두 종가가 있는 날만 남기고, 남은 날 사이의 단순 수익률을 구한다.
                한쪽만 열린 날의 봉은 버리므로 두 수익률은 항상 같은 기간을 잰다.
  음수 유가     종가가 0 이하인 날(WTI 2020-04-20)이 시작이나 끝인 수익률은 정의되지 않아 양쪽 모두 뺀다.
  시차(lag)     corr(유가 t일, 주가 t+k일). k>0이면 유가가 먼저, k<0이면 주가가 먼저. 창 밖 값은 쓰지 않는다.
"""
from bisect import bisect_left, bisect_right
from datetime import timedelta
from statistics import mean, median

from backend.services.event_metrics import load_closes
from backend.services.hypotheses.common import (
    CASES, OIL, REJECT, SPX, SUPPORT, UNCLEAR, boot_diff_ci, case_row, fmt_ci, fmt_p, judge,
    overlap_note, result, sens)
from backend.services.stats import pearson, perm_test_p, sign_test_p

WINDOW_DAYS = 45
MAX_LAG = 10
MIN_PAIRS = 15  # 창 안 공통 거래일이 이보다 적으면 상관을 내지 않는다


def aligned_returns(oil, spx, anchor, after=WINDOW_DAYS, before=0, skip_first=False):
    """공통 거래일 수익률 쌍 → ([(날짜, 유가 %, 주가 %)], 음수 유가로 뺀 개수).

    oil, spx: (날짜 튜플, 종가 튜플). before>0이면 기준일 전 before일부터 본다.
    기준일 전 공통 거래일이 10일 안에 없으면 빈 목록(기준가 미확보).
    """
    start, end = anchor - timedelta(days=before), anchor + timedelta(days=after)

    def near(series):
        lo, hi = bisect_left(series[0], start - timedelta(days=10)), bisect_right(series[0], end)
        return dict(zip(series[0][lo:hi], series[1][lo:hi]))

    a, b = near(oil), near(spx)
    days = sorted(a.keys() & b.keys())
    first = bisect_left(days, start)
    if first == 0:
        return [], 0
    out, dropped = [], 0
    for prev, day in zip(days[first - 1:], days[first:]):
        if min(a[prev], a[day], b[prev], b[day]) <= 0:
            dropped += 1
            continue
        out.append((day, (a[day] / a[prev] - 1) * 100, (b[day] / b[prev] - 1) * 100))
    return (out[1:] if skip_first else out), dropped


def lag_correlations(pairs, max_lag=MAX_LAG):
    """시차별 상관 {k: corr(유가 t, 주가 t+k)}. 계산할 수 없는 시차는 뺀다"""
    oil, spx = [p[1] for p in pairs], [p[2] for p in pairs]
    n, out = len(pairs), {}
    for k in range(-max_lag, max_lag + 1):
        r = pearson(oil[:n - k], spx[k:]) if k >= 0 else pearson(oil[-k:], spx[:n + k])
        if r is not None:
            out[k] = r
    return out


def _collect(events, **window):
    """사건별 동시 상관 → ([(사건, 상관, 수익률 쌍)], 제외, 음수 유가로 뺀 수익률 수)"""
    oil, spx = load_closes(OIL)[:2], load_closes(SPX)[:2]
    used, excluded, dropped = [], [], 0
    for e in events:
        pairs, gone = aligned_returns(oil, spx, e.anchor, **window)
        r = pearson([p[1] for p in pairs], [p[2] for p in pairs]) if len(pairs) >= MIN_PAIRS else None
        if r is None:
            excluded.append((e.id, "WTI 선물 가격 미확보(2000-08-23부터 있음)"))
            continue
        used.append((e, r, pairs))
        dropped += gone
    return used, excluded, dropped


def _regime(used, stat=mean):
    """전쟁 대 비전쟁 동시 상관 → (전쟁 값, 비전쟁 값, 차이, p, 판정). 가설 방향 = 전쟁이 더 낮음"""
    war = [r for e, r, _ in used if e.category == "war"]
    other = [r for e, r, _ in used if e.category != "war"]
    if not war or not other:
        return war, other, None, None, CASES
    diff, p = stat(war) - stat(other), perm_test_p(war, other, stat=stat)
    return war, other, diff, p, judge(-diff, p, [len(war), len(other)])


def h3_oil(events):
    """가설 3: 전쟁 때는 유가와 주가가 반대로 움직이는가 + 유가가 며칠 먼저 움직이는가"""
    used, excluded, dropped = _collect(events)
    war, other, diff, p, verdict = _regime(used)
    ci = boot_diff_ci(war, other, stat=mean)

    sensitivity = []
    for label, stat, window in (("평균 대신 중앙값", median, {}), ("사건일(D0) 제외", mean, {"skip_first": True}),
                                ("창 30일", mean, {"after": 30}), ("사건 전후 45일(이전 정의의 창)", mean, {"before": 45})):
        w, o, d, q, v = _regime(_collect(events, **window)[0] if window else used, stat)
        sensitivity.append(sens(label, f"{len(w)} 대 {len(o)}", f"상관 차이 {d:+.2f}", q, v))

    # 시차 질문: 사건별로 |상관|이 가장 큰 시차 하나를 고른다
    rows, by_lag = [], {}
    for e, r, pairs in used:
        lags = lag_correlations(pairs)
        best = max(lags, key=lambda k: abs(lags[k]))
        by_lag.setdefault(best, []).append(e.id)
        rows.append(case_row(e, group="전쟁" if e.category == "war" else "비전쟁", corr=r,
                             opposite=sum(a * b < 0 for _, a, b in pairs), days=len(pairs),
                             best_lag=best, best_corr=lags[best]))
    rows.sort(key=lambda r: (r["group"] != "전쟁", r["corr"]))
    days_text = {}
    for group in ("전쟁", "비전쟁"):
        opposite, total = (sum(r[k] for r in rows if r["group"] == group) for k in ("opposite", "days"))
        days_text[group] = f"{total}거래일 중 {opposite}일({opposite / total * 100:.0f}%)" if total else "미확보"
    oil_first = sum(len(v) for k, v in by_lag.items() if k > 0)
    spx_first = sum(len(v) for k, v in by_lag.items() if k < 0)
    lag_n = oil_first + spx_first
    lag_p = sign_test_p(oil_first, lag_n)
    lag_verdict = judge(oil_first - spx_first, lag_p, [lag_n])
    same_day = len(by_lag.get(0, []))
    lag_ending = {
        SUPPORT: "유가가 먼저 움직인 사건이 더 많다", REJECT: "오히려 주가가 먼저 움직인 사건이 더 많다",
        UNCLEAR: "일관된 시차는 보이지 않는다", CASES: "시차가 갈린 사건이 적어 사례로만 읽어야 한다",
    }[lag_verdict]
    lag_conclusion = (
        f"{lag_ending}. 상관이 가장 강한 시차를 사건마다 하나씩 고르면 같은 날 {same_day}건, 유가 먼저 {oil_first}건, "
        f"주가 먼저 {spx_first}건이다({fmt_p(lag_p)}).")

    headline = {
        SUPPORT: ("전쟁 뒤에는 유가와 주가가 대체로 반대로, 다른 사건 뒤에는 대체로 같은 방향으로 움직였다"
                  if mean(war) < 0 < mean(other) else "전쟁 뒤에는 유가와 주가의 같은 날 상관이 다른 사건보다 낮았다"),
        REJECT: "가설과 반대로 전쟁 때 유가와 주가가 더 나란히 움직였다",
        UNCLEAR: "전쟁이라서 유가와 주가의 관계가 달라졌다고 말할 수 없다", CASES: "표본이 작아 사례로만 읽어야 한다",
    }[verdict]
    return result(
        id="h3", title="유가와 주가, 같은 날 어느 쪽으로",
        question="전쟁이 나면 유가와 주가가 반대로 움직이는가? 유가가 며칠 먼저 움직이는가?",
        definition=(f"사건 뒤 {WINDOW_DAYS}일 동안 WTI와 S&P 500 일별 수익률의 같은 날 상관을 사건마다 구해, "
                    "전쟁과 비전쟁의 평균을 비교한다."),
        n=len(used), n_text=f"전쟁 {len(war)}건 · 비전쟁 {len(other)}건",
        groups=[len(war), len(other)], excluded=excluded,
        effect=diff, effect_label="평균 상관 차이(전쟁 − 비전쟁)", effect_text=f"{diff:+.2f}",
        ci=ci, ci_text=fmt_ci(ci, "+.2f"), p=p, test="평균 차이 순열검정", verdict=verdict,
        headline_ko=headline,
        evidence_ko=(
            f"사건 뒤 {WINDOW_DAYS}일 동안 유가와 주가가 반대로 움직인 날은 전쟁 {len(war)}건 합계 {days_text['전쟁']}, "
            f"비전쟁 {len(other)}건 합계 {days_text['비전쟁']}이다. "
            f"같은 날 상관의 평균은 전쟁 {mean(war):+.2f}, 비전쟁 {mean(other):+.2f}이다."),
        limits_ko=[
            "상관은 방향이 같은지 다른지만 말한다. 유가가 주가를 움직였다는 뜻이 아니다.",
            "WTI 선물 정산가(뉴욕 오후 2시 30분)와 S&P 500 종가(오후 4시)는 찍히는 시각이 달라, 그 사이에 나온 소식은 하루 어긋나 잡힌다.",
            overlap_note([e for e, _, _ in used], WINDOW_DAYS),
            f"종가가 0 이하인 날(WTI 2020-04-20)의 수익률은 뺀다. 이번 창에서 실제로 빠진 수익률은 {dropped}개다.",
            f"시차마다 상관을 {2 * MAX_LAG + 1}개씩 구해 가장 큰 것을 고르므로, 아무 관계가 없어도 어느 시차 하나는 커 보인다.",
        ],
        sensitivity=sensitivity,
        columns=[("event", "사건", "event"), ("group", "구분", "text"), ("corr", "같은 날 상관", "corr"),
                 ("opposite", "반대로 움직인 날", "of_days"), ("best_lag", "|상관| 최대 시차", "lag"), ("best_corr", "그때 상관", "corr")],
        rows=rows,
        extra=[{"title": "사건별 |상관|이 가장 큰 시차의 분포 (＋ 유가 먼저, − 주가 먼저)",
                "columns": [("lag", "시차(거래일)", "lag"), ("count", "사건 수", "num0"), ("ids", "사건", "ids")],
                "rows": [{"lag": k, "count": len(v), "ids": v} for k, v in sorted(by_lag.items())]}],
        lag={"oil_first": oil_first, "spx_first": spx_first, "same_day": same_day, "n": lag_n, "p": lag_p,
             "p_text": fmt_p(lag_p), "verdict": lag_verdict, "conclusion_ko": lag_conclusion},
        extra_stats={"war_mean": mean(war), "other_mean": mean(other), "opposite_days": days_text},
    )
